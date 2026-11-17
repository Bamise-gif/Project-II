"""Model service for PUMP-001, AC-001 and FAN-001 (port 5001). GEN-001 keeps its own service (port 5000).

Run in the VS Code terminal from the project folder:
    python ml/serve_assets.py

Each asset replays one held-out test unit (never used for training or calibration), one
5-minute reading per tick, scored once at build time by ml/asset_pipeline.py with the same
code as the evaluation. Responses have the same shape as /generator/state, plus "part_info"
(part names, readings and units) so the teardown page can draw any asset.

Endpoints (asset = pump | ac | fan, or PUMP-001 | AC-001 | FAN-001)
  GET  /assets                       list of loaded assets
  GET  /asset/<asset>/state          latest reading, expected values, health, parts, alert, remaining life
  GET  /asset/<asset>/trend?n=36     recent history for the chart
  GET  /asset/<asset>/demo           demo status and the faults that can be injected
  POST /asset/<asset>/demo/fault     {"fault": "<name>", "command": "start" | "reset"}
"""
from __future__ import annotations

import os
import sys
import threading
import time

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asset_pipeline as P  # noqa: E402
import generator_health as H  # noqa: E402  (healthy_view: normal replay without fault episodes)
import live_readings as L  # noqa: E402  (real readings uploaded as CSV)
from asset_specs import BY_ID, SPECS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TICK_SECONDS = float(os.environ.get("ASSET_TICK_SECONDS", "1"))
ORIGIN_LABEL = {"hybrid": "hybrid", "simulated": "simulated"}

A = {}
for key, spec in SPECS.items():
    path = os.path.join(ROOT, "ml", "models", key, "replay.pkl")
    if not os.path.exists(path):
        print(f"{key}: no model yet (run python ml/asset_pipeline.py {key})", flush=True)
        continue
    art = __import__("joblib").load(os.path.join(ROOT, "ml", "models", key, "model.joblib"))
    pack = pd.read_pickle(path)
    for f in [pack["replay"], *pack["demos"].values()]:
        ready_pos = np.where(f["ready"].to_numpy(), np.arange(len(f)), np.nan)
        f["last_ready"] = pd.Series(ready_pos).ffill().to_numpy()
    full = pack["replay"]
    # Normal replay = healthy runs only, so a machine only turns critical when a fault is injected with
    # Start demo. REPLAY_FAULTS=1 replays everything, including the built-in fault episodes.
    replay = full if os.environ.get("REPLAY_FAULTS", "0") == "1" else H.healthy_view(full, "run_id", full["ready"].to_numpy())
    A[key] = {"spec": spec, "art": art, "replay": replay, "demos": pack["demos"], "unit": pack["replay_unit"],
              "cursor": {"i": min(spec["baseline_rows"] + 5, len(replay) - 1), "demo": None, "demo_i": 0, "demo_started": None}}
    print(f"{spec['asset']['id']}: replaying {pack['replay_unit']} ({len(replay):,} of {len(full):,} readings"
          f"{'' if replay is full else ', healthy runs only'}), {len(pack['demos'])} demo faults", flush=True)
_lock = threading.Lock()
LIVE = L.LiveStore()
for _aid in L.LIVE_SPECS:
    if LIVE.is_live(_aid):
        print(f"{_aid}: LIVE mode, {len(LIVE.raw[_aid]):,} saved real readings", flush=True)


def live_id(asset):
    """GEN-001 / gen / PUMP-001 / pump -> the live asset id, or None."""
    for aid, sp in L.LIVE_SPECS.items():
        if asset in (aid, sp["asset"]["key"]):
            return aid
    return None


def _ticker():
    while True:
        time.sleep(TICK_SECONDS)
        with _lock:
            for a in A.values():
                c = a["cursor"]
                c["i"] = (c["i"] + 1) % len(a["replay"])
                if c["demo"] and c["demo_i"] < len(a["demos"][c["demo"]]) - 1:
                    c["demo_i"] += 1


threading.Thread(target=_ticker, daemon=True).start()


def _num(v, nd=2):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) or pd.isna(v) else round(float(v), nd)


def colour(score):
    return "green" if score >= 99.5 else ("amber" if score > 50 else "red")


def describe(r, spec, art):
    lim, parts = art["limits"], {}
    for p, info in spec["parts"].items():
        parts[p] = {"status": colour(r[f"score_{p}"]), "score": int(round(r[f"score_{p}"])),
                    "readings": {s: {"deviation": _num(r[f"d_{s}"]), "amber_limit": lim[s]["amber"], "red_limit": lim[s]["red"]}
                                 for s in info["signals"]}}

    def off(p):
        s = max(spec["parts"][p]["signals"], key=lambda s: abs(r[f"d_{s}"]) / lim[s]["red"])
        return f"{spec['signals'][s]['label'].lower()} {'above' if r[f'd_{s}'] > 0 else 'below'} the digital twin"

    state = r["alert_state"] if isinstance(r["alert_state"], str) else "none"
    worst = min(parts, key=lambda p: parts[p]["score"])
    if state != "none" and not state.startswith("part:"):
        f = spec["faults"][state]
        reason = f"Alert: {f['label'].lower()} confirmed ({spec['parts'][f['part']]['label'].lower()}): {f['what']}"
    elif state.startswith("part:"):
        p = state[5:]
        reason = f"Alert: {off(p)} for {spec['alarm_rows']} readings ({spec['parts'][p]['label'].lower()})"
    elif parts[worst]["status"] == "red":
        reason = f"{off(worst)} (far off): confirming ({spec['parts'][worst]['label'].lower()})"
    elif parts[worst]["status"] == "amber":
        reason = (f"Healthy, {off(worst)} slightly" if r["health"] >= P.STATUS["healthy"]
                  else f"Attention: {off(worst)} ({spec['parts'][worst]['label'].lower()})")
    else:
        reason = "All readings match the digital twin"
    return parts, reason, (None if state == "none" else state)


def remaining_life(r, a, alert, frame):
    spec = a["spec"]
    if not alert or alert.startswith("part:") or alert not in spec["faults"]:
        return None
    st = frame["alert_state"].astype(str)
    i = int(r.name)
    j = i
    while j > 0 and st.iat[j - 1] == alert:
        j -= 1
    elapsed = (r["time"] - frame["time"].iat[j]).total_seconds() / 86400
    est = P.survival(a["art"]["survival"], alert, elapsed)
    hr = None if pd.isna(r.get("headroom", np.nan)) else float(r["headroom"])
    imminent = hr is not None and hr < 0.25
    sig = spec["faults"][alert]["trip"][0]
    note = (f"{spec['signals'][sig]['label'].lower()} has used {100 * (1 - hr):.0f}% of its room before the trip limit"
            if imminent else f"based on {est['based_on']} past {spec['faults'][alert]['label'].lower()} alerts that lasted at least as long as this one")
    return {"act_within_days": 0.0 if imminent else est["cautious"], "typical_days": est["typical"], "shutdown_imminent": imminent,
            "headroom_pct": None if hr is None else round(100 * min(hr, 1.0)), "alert_on_for_days": round(elapsed, 2), "note": note}


def state_of(a, frame, i, extra):
    spec, art = a["spec"], a["art"]
    r = frame.iloc[i]
    sig = list(spec["signals"])
    out = {
        "asset": {**spec["asset"], "key": spec["key"]},
        "data_origin": spec["data_origin"], "origin_note": spec["origin_note"],
        "replay_unit": a["unit"], "time": r["time"].isoformat(), "phase": "running",
        "readings": {**{s: _num(r[s]) for s in sig}, **{c: _num(r[c]) for c in spec["conditions"]}},
        "expected": {s: _num(r.get(f"exp_{s}")) for s in sig},
        "truth": {"fault_type": r["fault_type"], "severity": _num(r["severity"], 3)},
        "part_info": {p: {"label": v["label"], "signals": [{"key": s, **spec["signals"][s]} for s in v["signals"]]}
                      for p, v in spec["parts"].items()},
        "signal_info": spec["signals"],
        "fault_info": {f: {"label": v["label"], "part": v["part"], "task": v["task"], "what": v["what"]} for f, v in spec["faults"].items()},
        **extra,
    }
    src = r
    if not bool(r["ready"]):
        last = r["last_ready"]
        if pd.isna(last):
            out.update({"phase": "starting", "status": "starting", "health_score": None, "anomaly": False, "alert": None,
                        "predicted_fault": None, "confidence": None, "parts": None, "remaining_life": None,
                        "remaining_life_days": None, "remaining_life_hours": None, "result_time": None,
                        "reason": "Just started: collecting readings for the deviation windows"})
            return out
        src = frame.iloc[int(last)]
        out["phase"] = "starting"
    parts, reason, alert = describe(src, spec, art)
    life = remaining_life(src, a, alert, frame)
    if out["phase"] == "starting":
        reason = f"Just started, windows filling. Last result, from {src['time']:%d %b %H:%M}: {reason}"
    out.update({"status": src["status"], "health_score": int(src["health"]), "anomaly": alert is not None, "alert": alert,
                "predicted_fault": src["pred"], "confidence": _num(src["confidence"], 3), "reason": reason, "parts": parts,
                "remaining_life": life, "remaining_life_days": life["act_within_days"] if life else None,
                "remaining_life_hours": round(life["act_within_days"] * 24) if life else None,
                "result_time": src["time"].isoformat()})
    return out


def current(a):
    c = a["cursor"]
    if c["demo"]:
        f = c["demo"]
        info = a["spec"]["faults"][f]
        d = a["demos"][f]
        sev = float(d.severity.iat[c["demo_i"]])
        demo = {"active": True, "fault": f, "label": info["label"], "what": info["what"], "severity": round(sev, 3),
                "severity_max": info.get("demo_severity", P.DEMO_SEV), "seconds": c["demo_i"], "started": c["demo_started"],
                "note": "injected fault on a healthy stretch of the replay, scored by the real models"}
        return d, c["demo_i"], {"demo": demo, "mode": "demo"}
    return a["replay"], c["i"], {"demo": None, "mode": "replay"}


def get(asset):
    key = asset if asset in A else BY_ID.get(asset, {}).get("key")
    if key not in A:
        return None
    return A[key]


app = Flask(__name__)


@app.get("/assets")
def assets():
    return jsonify([{"key": k, **a["spec"]["asset"], "data_origin": a["spec"]["data_origin"]} for k, a in A.items()])


@app.get("/asset/<asset>/state")
def asset_state(asset):
    lid = live_id(asset)
    if lid and LIVE.is_live(lid):
        with _lock:
            return jsonify(L.state(LIVE, lid))
    if lid == "GEN-001":
        return jsonify({"asset": {"id": "GEN-001"}, "live": False, "mode": "replay",
                        "note": "GEN-001 is not in live mode: its replay is served by the generator service (port 5000)"})
    a = get(asset)
    if a is None:
        return jsonify({"error": f"unknown or untrained asset {asset!r}", "assets": list(A)}), 404
    with _lock:
        frame, i, extra = current(a)
    return jsonify(state_of(a, frame, i, extra))


@app.get("/asset/<asset>/trend")
def asset_trend(asset):
    lid = live_id(asset)
    if lid and LIVE.is_live(lid):
        n = max(1, min(int(request.args.get("n", 36)), 500))
        with _lock:
            return jsonify(L.trend(LIVE, lid, n))
    a = get(asset)
    if a is None:
        return jsonify({"error": f"unknown asset {asset!r}"}), 404
    n = max(1, min(int(request.args.get("n", 36)), 500))
    with _lock:
        frame, i, _ = current(a)
    sig = list(a["spec"]["signals"])
    cols = ["time", "health", "status"] + sig + [f"exp_{s}" for s in sig]
    w = frame[cols].iloc[max(0, i - n + 1): i + 1].to_dict("records")   # only the chart's columns: fast
    pts = [{"time": r["time"].isoformat(), **{s: _num(r[s]) for s in sig}, **{f"exp_{s}": _num(r[f"exp_{s}"]) for s in sig},
            "health_score": None if pd.isna(r["health"]) else int(r["health"]),
            "status": None if pd.isna(r["status"]) else r["status"]} for r in w]
    return jsonify({"data_origin": a["spec"]["data_origin"], "asset": a["spec"]["asset"]["id"], "points": pts})


@app.get("/asset/<asset>/demo")
def asset_demo(asset):
    a = get(asset)
    if a is None:
        return jsonify({"error": f"unknown asset {asset!r}"}), 404
    with _lock:
        _, _, extra = current(a)
    return jsonify({"active": bool(extra["demo"]), "demo": extra["demo"],
                    "faults": [{"fault": f, "label": v["label"], "what": v["what"]} for f, v in a["spec"]["faults"].items()]})


@app.post("/asset/<asset>/demo/fault")
def asset_demo_fault(asset):
    a = get(asset)
    if a is None:
        return jsonify({"error": f"unknown asset {asset!r}"}), 404
    p = request.get_json(silent=True) or {}
    command = str(p.get("command", "start")).lower()
    with _lock:
        if command == "reset":
            a["cursor"].update({"demo": None, "demo_i": 0, "demo_started": None})
            return jsonify({"ok": True, "active": False, "message": "Demo stopped: back to the normal replay"})
        if command != "start" or p.get("fault") not in a["demos"]:
            return jsonify({"ok": False, "error": "need command start|reset and a known fault", "faults": list(a["demos"])}), 400
        a["cursor"].update({"demo": p["fault"], "demo_i": 0, "demo_started": pd.Timestamp.now().isoformat(timespec="seconds")})
    return jsonify({"ok": True, "active": True, "fault": p["fault"], "label": a["spec"]["faults"][p["fault"]]["label"]})


@app.get("/asset/<asset>/live")
def live_status(asset):
    lid = live_id(asset)
    if not lid:
        return jsonify({"error": f"live readings are set up for {list(L.LIVE_SPECS)} only"}), 404
    on = LIVE.is_live(lid)
    return jsonify({"asset": lid, "live": on, "mode": LIVE.mode.get(lid, "replay"), "source": LIVE.source.get(lid),
                    "readings_stored": int(len(LIVE.raw[lid])) if lid in LIVE.raw else 0, "data_origin": LIVE.origin.get(lid),
                    "signals": list(L.LIVE_SPECS[lid]["signals"]),
                    "template": "time," + ",".join(L.LIVE_SPECS[lid]["signals"])})


@app.post("/asset/<asset>/live/upload")
def live_upload(asset):
    """Body: the CSV text. Query: filename=<name>, replace=1 to drop earlier live readings."""
    lid = live_id(asset)
    if not lid:
        return jsonify({"error": f"live readings are set up for {list(L.LIVE_SPECS)} only"}), 404
    text = request.get_data(as_text=True)
    if not text.strip():
        return jsonify({"error": "empty upload: send the CSV file as the request body"}), 400
    try:
        with _lock:
            summary = LIVE.upload(lid, text, request.args.get("filename", "uploaded.csv"), request.args.get("replace") == "1")
    except Exception as e:  # noqa: BLE001  (bad file: say what is wrong)
        return jsonify({"error": f"could not read the CSV: {e}"}), 400
    return jsonify({"ok": True, "asset": lid, **summary})


@app.post("/asset/<asset>/live/mode")
def live_mode(asset):
    lid = live_id(asset)
    if not lid:
        return jsonify({"error": "unknown live asset"}), 404
    mode = (request.get_json(silent=True) or {}).get("mode")
    if mode not in ("live", "replay"):
        return jsonify({"error": "mode must be live or replay"}), 400
    if mode == "live" and lid not in LIVE.scored:
        return jsonify({"error": "no live readings uploaded yet"}), 400
    LIVE.mode[lid] = mode
    return jsonify({"ok": True, "asset": lid, "mode": mode})


@app.delete("/asset/<asset>/live")
def live_clear(asset):
    lid = live_id(asset)
    if not lid:
        return jsonify({"error": "unknown live asset"}), 404
    with _lock:
        LIVE.clear(lid)
    return jsonify({"ok": True, "asset": lid, "mode": "replay", "message": "live readings deleted, back to the replay"})


@app.get("/health")
def health():
    return jsonify({"status": "ok", "service": "assets-ml", "assets": list(A)})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001, debug=False, threaded=True)
