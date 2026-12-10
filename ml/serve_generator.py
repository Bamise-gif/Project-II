"""GEN-001 model service (port 5000): the single place where health is computed.

Data layer: replays one held-out simulated generator (never seen in training) as
GEN-001, one 5-minute DSE reading per tick. All twin residuals, rolling windows,
fault probabilities, remaining life and the health score are computed with the
same code as training (train_generator_twin.add_basic / residual_features), once
at start-up, so serving a request is only a lookup.

Endpoints
  GET  /generator/state        latest reading, expected values, prediction, health
  GET  /generator/trend?n=60   recent history for the live chart
  POST /predict                score one reading sent by the caller (no history:
                               the windows hold only this reading, see "note")
  GET  /demo                   demo status and the faults that can be injected
  POST /demo/fault             {"fault": "<name>", "command": "start" | "reset"}
  GET  /health                 service status

Replay timing: one 5-minute reading per tick (GEN_TICK_SECONDS, default 1 s). The replay only
has readings while the generator runs, so between two runs it shows "off" for GEN_OFF_TICKS
ticks (default 3). In the first 30 minutes of each run the windows are still filling: the last
full result is shown, labelled phase "starting" (like a controller's start-up delay).

Every response carries data_origin. Replayed simulator data is "simulated".
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from flask import Flask, jsonify, request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ml"))
import generator_demo as D  # noqa: E402  (fault-injection demo)
import generator_health as H  # noqa: E402  (shared health score, part colours, alerts)
import twin_decisions as TD  # noqa: E402
import acoustic as AC  # noqa: E402  (sound of the generator: what it says, what to do)  (suggested fixes, what-if scenarios, DTDL twin)
import train_generator_twin as T  # noqa: E402  (shared feature code)

MODEL_DIR = ROOT / "ml" / "models" / "generator"
SIM_PATH = ROOT / "data" / "processed" / "generator_sim.csv.gz"
REPLAY_UNIT = os.environ.get("GEN_REPLAY_UNIT", "SIM-11")   # held-out test generator
TICK_SECONDS = float(os.environ.get("GEN_TICK_SECONDS", "1"))
OFF_TICKS = int(os.environ.get("GEN_OFF_TICKS", "3"))      # ticks showing "generator off" between runs
ASSET = {"id": "GEN-001", "name": "Main Generator", "location": "Comp. Sci Annex", "model": "Mikano SP-20 (20 kVA / 16 kW)"}

twin = joblib.load(MODEL_DIR / "twin.joblib")
clf_bundle = joblib.load(MODEL_DIR / "fault_classifier.joblib")
with open(MODEL_DIR / "rul_survival.json") as _fh:   # remaining life v3: survival range + shutdown headroom
    SURVIVAL = json.load(_fh)
CLF, FEATS = clf_bundle["model"], clf_bundle["features"]
CLASSES = list(CLF.classes_)
SETTINGS = H.load_settings()


def score_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Twin residuals, windows, fault probabilities, remaining life and health for each row."""
    df, feats = T.residual_features(df, twin["models"], twin["resid_std"])
    assert feats == FEATS, "feature list differs from the trained classifier"
    for s in T.SIGNALS:
        df[f"exp_{s}"] = twin["models"][s].predict(df[T.CONDITIONS])
    ready = df[FEATS].notna().all(axis=1)
    proba = np.full((len(df), len(CLASSES)), np.nan)
    proba[ready.values] = CLF.predict_proba(df.loc[ready, FEATS])
    for k, c in enumerate(CLASSES):
        df[f"p_{c}"] = proba[:, k]
    df["pred"] = np.where(ready, np.array(CLASSES)[np.nan_to_num(proba).argmax(1)], "warming_up")
    df["confidence"] = np.nanmax(np.where(np.isnan(proba), -1, proba), axis=1)
    scored = H.add_health(df[ready].copy(), SETTINGS, CLASSES)
    # remaining life (see train_generator_rul.py): only while a fault-type alert is on
    state = scored["alert_state"].astype(str)
    episode = state.ne(state.shift()).cumsum()
    scored["alert_since"] = scored.groupby(episode)["time"].transform("min")
    scored["headroom"] = H.shutdown_headroom(scored, state)
    for c in scored.columns.difference(df.columns):
        df[c] = scored[c]
    return df


def load_raw() -> pd.DataFrame:
    df = pd.read_csv(SIM_PATH, parse_dates=["time"])
    df = df[df.unit == REPLAY_UNIT].sort_values("time").reset_index(drop=True)
    if df.empty:
        raise RuntimeError(f"replay unit {REPLAY_UNIT} not found in {SIM_PATH}")
    return df


def finish(df: pd.DataFrame) -> pd.DataFrame:
    """Score a frame and note, for every reading, the last reading that had a full result."""
    df = score_frame(T.add_basic(df))
    ready_idx = pd.Series(np.where(df["pred"] != "warming_up", np.arange(len(df)), np.nan))
    df["last_ready"] = ready_idx.ffill().to_numpy()
    return df


t0 = time.time()
RAW = load_raw()
REPLAY = finish(RAW.copy())
print(f"GEN-001 replay ready: {REPLAY_UNIT}, {len(REPLAY):,} readings scored in {time.time() - t0:.1f} s", flush=True)

# ---------- fault-injection demo scenarios (see generator_demo.py) ----------
# Each scenario = this generator's own-normal period (so the per-generator baseline is the same as in
# the replay) followed by one long healthy run with the fault injected. Scored once, here.
t0 = time.time()
_ready_count = (REPLAY["pred"] != "warming_up").cumsum()
_base_end = int((_ready_count >= SETTINGS["baseline_rows"] + 12).idxmax())
_base_end = int(REPLAY.index[REPLAY.run_segment == REPLAY.run_segment.iat[_base_end]].max()) + 1
DEMO_SEGMENT = D.pick_healthy_run(REPLAY, _base_end)
_run = RAW[(REPLAY.run_segment == DEMO_SEGMENT).to_numpy()]
_warmup = int((REPLAY.loc[_run.index, "pred"] == "warming_up").sum())
DEMOS, DEMO_BANDS = {}, {}


def _score_demo(fault: str, sev: np.ndarray) -> pd.DataFrame:
    scored = finish(pd.concat([RAW.iloc[:_base_end], D.inject(_run, fault, sev)], ignore_index=True))
    return scored.iloc[_base_end:].reset_index(drop=True)


for _f, _info in D.FAULTS.items():
    # pass 1: slow straight ramp, to measure the fault sizes over which health actually falls
    _sev = D.measuring_profile(len(_run), _warmup, _info["severity_max"])
    _lo, _hi = D.health_band(_sev, _score_demo(_f, _sev)["health"].to_numpy())
    DEMO_BANDS[_f] = (round(_lo, 3), round(_hi, 3))
    # pass 2: the demo itself, paced so health falls over about a minute
    _demo = _score_demo(_f, D.gradual_profile(len(_run), _warmup, _lo, _hi, _info["severity_max"]))
    _demo["last_ready"] = _demo["last_ready"] - _base_end   # positions inside the demo frame (start-up shows the baseline's last result as unavailable)
    _demo.loc[_demo["last_ready"] < 0, "last_ready"] = np.nan
    DEMOS[_f] = _demo
def _alert_after(d: pd.DataFrame):
    on = d.alert_state.fillna("none").astype(str) != "none"
    return int(d.index[on][0]) - _warmup if on.any() else None


_first_alert = {f: _alert_after(d) for f, d in DEMOS.items()}
print(f"demo scenarios ready in {time.time() - t0:.1f} s: healthy run of {len(_run)} readings from "
      f"{_run.time.iloc[0]}; alert fires after (seconds): {_first_alert}; "
      f"fault size where health falls (start, zero): {DEMO_BANDS}", flush=True)

# Normal replay = healthy runs only, so GEN-001 only turns critical when a fault is injected with
# Start demo. REPLAY_FAULTS=1 replays the whole year, including its built-in fault episodes.
FULL_REPLAY = REPLAY
if os.environ.get("REPLAY_FAULTS", "0") != "1":
    REPLAY = H.healthy_view(FULL_REPLAY, "run_segment", (FULL_REPLAY["pred"] != "warming_up").to_numpy())
    print(f"normal replay: healthy runs only, {len(REPLAY):,} of {len(FULL_REPLAY):,} readings "
          f"(set REPLAY_FAULTS=1 to include the built-in fault episodes)", flush=True)

_start = os.environ.get("GEN_REPLAY_START")  # optional ISO time to start the replay at (rehearsals)
_cursor = {"i": int(REPLAY.time.searchsorted(pd.Timestamp(_start))) % len(REPLAY) if _start else 0,
           "off": 0,                       # ticks left in the "generator off" pause between runs
           "demo": None, "demo_i": 0, "demo_started": None}
if _start:
    print(f"replay starts at {REPLAY.time.iloc[_cursor['i']]} (GEN_REPLAY_START={_start})", flush=True)
_lock = threading.Lock()


def _ticker():
    """Every tick: next reading. Between two runs the generator shows as off for OFF_TICKS ticks.
    The replay keeps moving during a demo, so Stop demo returns to where it would be."""
    while True:
        time.sleep(TICK_SECONDS)
        with _lock:
            i = _cursor["i"]
            if _cursor["off"] > 0:
                _cursor["off"] -= 1
                if _cursor["off"] == 0:
                    _cursor["i"] = (i + 1) % len(REPLAY)
            else:
                nxt = (i + 1) % len(REPLAY)
                if OFF_TICKS > 0 and REPLAY.run_segment.iat[nxt] != REPLAY.run_segment.iat[i]:
                    _cursor["off"] = OFF_TICKS
                else:
                    _cursor["i"] = nxt
            if _cursor["demo"] and _cursor["demo_i"] < len(DEMOS[_cursor["demo"]]) - 1:
                _cursor["demo_i"] += 1


threading.Thread(target=_ticker, daemon=True).start()


def _num(v, nd=2):
    return None if v is None or (isinstance(v, float) and np.isnan(v)) else round(float(v), nd)


def remaining_life(r: pd.Series, alert) -> dict | None:
    """Act-within and typical days left while a fault-type alert is on (None otherwise)."""
    if not alert or alert.startswith("part:") or alert not in H.SHUTDOWN:
        return None
    elapsed = (r["time"] - r["alert_since"]).total_seconds() / 86400
    est = H.survival_estimate(SURVIVAL["alert_to_shutdown_days"], alert, elapsed)
    headroom = None if pd.isna(r["headroom"]) else float(r["headroom"])
    imminent = headroom is not None and headroom < SURVIVAL["headroom_imminent"]
    label = H.SHUTDOWN[alert]["label"]
    if imminent:
        note = f"{label} has used {100 * (1 - headroom):.0f}% of its room before the shutdown limit: it may trip at the next heavy load"
    else:
        note = f"based on {est['based_on']} past {alert.replace('_', ' ')} alerts that lasted at least as long as this one"
    return {
        "act_within_days": 0.0 if imminent else est["cautious"],
        "typical_days": est["typical"],
        "shutdown_imminent": imminent,
        "headroom_pct": None if headroom is None else round(100 * min(headroom, 1.0)),
        "alert_on_for_days": round(elapsed, 2),
        "note": note,
    }


def _readings(r: pd.Series) -> dict:
    return {
        "load_kw": _num(r["kw"]), "load_frac": _num(r["load_frac"], 3), "coolant_c": _num(r["coolant_c"], 1),
        "oil_bar": _num(r["oil_bar"]), "battery_v": _num(r["battery_v"]), "freq_hz": _num(r["freq_hz"]),
        "voltage_v": _num(r["v_avg"], 1), "current_a": _num((r["i_l1"] + r["i_l2"] + r["i_l3"]) / 3, 1),
        "engine_rpm": _num(r["engine_rpm"], 0), "ambient_c": _num(r["ambient_c"], 1),
        "minutes_running": int(r["minutes_running"]), "fuel_pct": _num(r["fuel_pct"], 0),
    }


def _scored_state(r: pd.Series) -> dict:
    d = H.describe(r, SETTINGS)
    alert = d["alert_state"]
    life = remaining_life(r, alert)
    return {
        "status": r["status"],
        "health_score": int(r["health"]),
        "anomaly": bool(r["alert"]),
        "alert": alert,
        "predicted_fault": r["pred"],
        "confidence": _num(r["confidence"], 3),
        "reason": d["reason"],
        "parts": d["parts"],
        "remaining_life_days": life["act_within_days"] if life else None,
        "remaining_life_hours": round(life["act_within_days"] * 24) if life else None,
        "remaining_life": life,
        "suggested_fix": TD.suggest(alert, r["status"], life),
        "result_time": r["time"].isoformat(),     # time of the reading this result was computed on
    }


def row_state(r: pd.Series, frame: pd.DataFrame | None = None) -> dict:
    """phase "running": full result for this reading.
    phase "starting": first 30 minutes of a run; the windows are still filling, so the last full
    result (from the previous run) is shown and labelled."""
    out = {
        "asset": ASSET,
        "data_origin": "simulated",
        "replay_unit": REPLAY_UNIT,
        "time": r["time"].isoformat(),
        "phase": "running",
        "readings": _readings(r),
        "expected": {s: _num(r[f"exp_{s}"]) for s in T.SIGNALS},
        "truth": {"fault_type": r["fault_type"], "severity": _num(r["severity"], 3)},  # simulator label, for evaluation
    }
    if r["pred"] != "warming_up":
        out.update(_scored_state(r))
        return out
    minutes = int(r["minutes_running"])
    out["phase"] = "starting"
    last = r.get("last_ready")
    if frame is not None and last is not None and not pd.isna(last):
        prev = frame.iloc[int(last)]
        out.update(_scored_state(prev))
        out["reason"] = (f"Generator just started ({minutes} of 30 min, windows filling). "
                         f"Last result, from {prev['time']:%d %b %H:%M}: {out['reason']}")
    else:
        out.update({"status": "starting", "health_score": None, "anomaly": False, "alert": None, "predicted_fault": None,
                    "confidence": None, "reason": f"Generator just started ({minutes} of 30 min): collecting readings",
                    "parts": None, "remaining_life_days": None, "remaining_life_hours": None, "remaining_life": None,
                    "result_time": None})
    return out


def current() -> tuple[pd.DataFrame, int, dict]:
    """The frame and position on screen now, plus the demo / off information."""
    with _lock:
        c = dict(_cursor)
    if c["demo"]:
        f = c["demo"]
        info = D.FAULTS[f]
        sev = float(DEMOS[f].severity.iat[c["demo_i"]])
        demo = {"active": True, "fault": f, "label": info["label"], "what": info["what"],
                "severity": round(sev, 2), "severity_max": info["severity_max"],
                "seconds": c["demo_i"] - _warmup, "started": c["demo_started"],
                "note": "Simulated fault: injected into a healthy run with the simulator's fault physics; "
                        "health and alerts are computed by the real models"}
        return DEMOS[f], c["demo_i"], {"demo": demo, "off": 0}
    return REPLAY, c["i"], {"demo": None, "off": c["off"]}


app = Flask(__name__)


@app.get("/generator/state")
def generator_state():
    frame, i, extra = current()
    out = row_state(frame.iloc[i], frame)
    out["demo"] = extra["demo"]
    out["mode"] = "demo" if extra["demo"] else "replay"
    if extra["off"]:
        nxt = REPLAY.time.iat[(i + 1) % len(REPLAY)]
        hours = (nxt - frame.time.iat[i]).total_seconds() / 3600
        out["phase"] = "off"
        out["readings"] = {**out["readings"], "load_kw": 0.0, "load_frac": 0.0, "engine_rpm": 0, "current_a": 0.0,
                           "freq_hz": 0.0, "voltage_v": 0.0, "minutes_running": 0}
        out["reason"] = (f"Generator off: grid power is back. Stopped at {frame.time.iat[i]:%d %b %H:%M}; "
                         f"next outage in {hours:.0f} h. Last result: {out['reason']}")
    return jsonify(out)


@app.get("/generator/trend")
def generator_trend():
    n = max(1, min(int(request.args.get("n", 60)), 500))
    frame, i, _ = current()
    w = frame.iloc[max(0, i - n + 1): i + 1]
    points = [{"time": r.time.isoformat(), **{s: _num(getattr(r, s)) for s in T.SIGNALS},
               **{f"exp_{s}": _num(getattr(r, f"exp_{s}")) for s in T.SIGNALS},
               "health_score": None if pd.isna(r.health) else int(r.health),
               "status": None if pd.isna(getattr(r, "status", None)) else r.status} for r in w.itertuples()]
    return jsonify({"data_origin": "simulated", "asset": ASSET["id"], "points": points})


@app.get("/demo")
def demo_status():
    _, _, extra = current()
    return jsonify({"active": bool(extra["demo"]), "demo": extra["demo"],
                    "faults": [{"fault": f, "label": v["label"], "what": v["what"]} for f, v in D.FAULTS.items()],
                    "alert_after_seconds": _first_alert})


@app.post("/demo/fault")
def demo_fault():
    """PRD: takes a fault name and a command, start or reset."""
    p = request.get_json(silent=True) or {}
    command = str(p.get("command", "start")).lower()
    if command == "reset":
        with _lock:
            _cursor.update({"demo": None, "demo_i": 0, "demo_started": None})
        return jsonify({"ok": True, "active": False, "message": "Demo stopped: back to the normal replay"})
    if command != "start":
        return jsonify({"ok": False, "error": "command must be 'start' or 'reset'"}), 400
    fault = p.get("fault")
    if fault not in DEMOS:
        return jsonify({"ok": False, "error": f"unknown fault {fault!r}", "faults": list(DEMOS)}), 400
    with _lock:
        _cursor.update({"demo": fault, "demo_i": _warmup, "demo_started": pd.Timestamp.now().isoformat(timespec="seconds")})
    return jsonify({"ok": True, "active": True, "fault": fault, "label": D.FAULTS[fault]["label"],
                    "alert_expected_after_seconds": _first_alert[fault]})


@app.get("/twin")
def twin_graph():
    """The generator as a DTDL twin graph (properties, telemetry, components, relationships) with live values."""
    frame, i, extra = current()
    st = row_state(frame.iloc[i], frame)
    st["demo"] = extra["demo"]
    return jsonify(TD.twin_instance(st))


@app.post("/twin/whatif")
def twin_whatif():
    """Run the twin at chosen conditions: {load_frac, ambient_c, minutes_running, hours_since_service, keep_wear}."""
    p = request.get_json(silent=True) or {}
    frame, i, _ = current()
    r = frame.iloc[i]
    if pd.isna(r.get(f"exp_{T.SIGNALS[0]}")):
        return jsonify({"error": "The generator has no full reading yet; try again in a few seconds"}), 409
    now = {"conditions": {c: float(r[c]) for c in T.CONDITIONS},
           "readings": {s: (None if pd.isna(r[s]) else float(r[s])) for s in T.SIGNALS},
           "expected": {s: float(r[f"exp_{s}"]) for s in T.SIGNALS}}
    scenario = {c: p.get(c) for c in T.CONDITIONS}
    scenario["fault"], scenario["severity"] = p.get("fault"), p.get("severity")
    try:
        out = TD.what_if(twin, T.SIGNALS, T.CONDITIONS, now, scenario, bool(p.get("keep_wear", True)))
    except (TypeError, ValueError) as e:
        return jsonify({"error": f"Bad scenario value: {e}"}), 400
    out["time"] = r["time"].isoformat()
    out["data_origin"] = "simulated"
    return jsonify(out)


@app.post("/predict")
def predict():
    """Score one reading. Without history the 30-minute and 3-hour windows hold only this reading."""
    p = request.get_json(silent=True) or {}
    num = lambda *keys, d=np.nan: next((float(p[k]) for k in keys if p.get(k) not in (None, "")), d)
    load_kw = num("load_kw", "load")
    v = num("voltage_v", "voltage", d=230.0)
    i = num("current_a", "current", d=np.nan)
    row = {
        "unit": "request", "time": pd.Timestamp.now(),
        "load_frac": float(np.clip((load_kw if not np.isnan(load_kw) else 0.0) / 16.0, 0, 1.05)),
        "ambient_c": num("ambient_c", d=27.0), "minutes_running": num("minutes_running", d=120.0),
        "hours_since_service": num("hours_since_service", d=120.0),
        "coolant_c": num("coolant_c", "coolant"), "oil_bar": num("oil_bar", "oil"), "battery_v": num("battery_v", "battery"),
        "freq_hz": num("freq_hz", "frequency", d=50.0), "v_l1": v, "v_l2": v, "v_l3": v,
        "i_l1": i, "i_l2": i, "i_l3": i, "kw": load_kw, "engine_rpm": np.nan, "fuel_pct": np.nan,
        "fault_type": None, "severity": np.nan,
    }
    df = finish(pd.DataFrame([row] * 6))  # six identical rows satisfy the window minimums
    out = row_state(df.iloc[-1], df)
    out.pop("truth"); out.pop("replay_unit")
    out["data_origin"] = str(p.get("data_origin", "simulated"))
    out["note"] = "single reading: windows contain only this reading, so window features are approximate"
    return jsonify(out)


# ---------------------------------------------------------------------------------------------
# Acoustic monitoring: the browser sends mono float32 samples at 16 kHz (decoded from a recording or the mic)
def _samples():
    raw = request.get_data(cache=False)
    if len(raw) < AC.SR * 4 * 3:
        raise ValueError("Need at least 3 seconds of sound")
    x = np.frombuffer(raw[: len(raw) - len(raw) % 4], dtype="<f4").astype(np.float64)
    if not np.isfinite(x).all():
        raise ValueError("The sound data is damaged")
    return x


@app.post("/acoustic/analyze")
def acoustic_analyze():
    try:
        out = AC.analyse(_samples())
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    out["source"] = request.args.get("source", "upload")
    out["filename"] = request.args.get("filename")
    return jsonify(out)


@app.post("/acoustic/baseline")
def acoustic_set_baseline():
    try:
        feat = AC.features(_samples())
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    d = AC.diagnose(feat, None)
    if not d["running"]:
        return jsonify({"error": "No engine rhythm found in this recording, so it cannot be this generator's normal"}), 400
    AC.save_baseline(feat, note=request.args.get("note") or request.args.get("filename") or "saved normal")
    return jsonify({"ok": True, "rpm": feat["rpm"], "level_db": feat["level_db"]})


@app.delete("/acoustic/baseline")
def acoustic_clear_baseline():
    try:
        os.remove(AC._baseline_path("GEN-001"))
    except OSError:
        pass
    return jsonify({"ok": True})


@app.get("/health")
def service_health():
    with _lock:
        c = dict(_cursor)
    return jsonify({"status": "ok", "service": "generator-ml", "data_origin": "simulated",
                    "replay_unit": REPLAY_UNIT, "position": c["i"], "readings": len(REPLAY), "demo": c["demo"]})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False, threaded=True)
