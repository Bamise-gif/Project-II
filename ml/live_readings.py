"""Live (real) readings uploaded as CSV for GEN-001 (vibration) and PUMP-001 (vibration + temperature).

Used by ml/serve_assets.py. The trained models are not changed: a live machine is scored on
the readings it actually has, against its OWN normal, learned from its first hours of running.

CSV format (one row per reading, any sampling rate, header names are flexible):
    time,vibration_mms,temperature_c
    2026-11-14 09:00:00,2.31,41.2
  time         : date and time of the reading (also accepted: timestamp, datetime, date)
  vibration_mms: vibration velocity RMS in mm/s, what a vibration meter or the university pump
                 dataset reports (also accepted: vibration, vib, velocity, vibration_rms, y_speed)
  temperature_c: surface temperature in degrees C (pump only; also accepted: temp, temperature,
                 motor_temp_c, sensor_temp_c)
  running      : optional 1/0. Without it, readings with vibration below the stopped level count
                 as stopped and are left out (a stopped machine says nothing about its health).
  data_origin  : optional. "real" (the default) or "synthetic" / "simulated" / "demo". Files marked
                 synthetic are shown as "Sample data (simulated)", never as live sensor readings.
  GEN-001 also accepts temperature_c (engine / coolant temperature, DSE limits 95 C alarm, 98 C shutdown).

How it scores (same rules as the trained assets, so the screens read the same):
  1. readings are averaged into 5-minute rows (the common schema), stopped rows dropped
  2. 30-minute mean of each reading (6 rows)
  3. the machine's normal = median and spread of its first BASELINE_ROWS running rows ("learning")
  4. deviation = (30-minute mean - normal) / spread; amber at the 99.5th percentile of the
     learning period's deviation (at least 3 spreads), red at 2 x amber, as for the other assets
  5. absolute limits on top: vibration above the ISO 10816 zone C/D boundary for the machine
     class, or a surface temperature above 80 C, is red whatever the machine's normal is
  6. health = lowest part score; alert when a part stays red for ALERT_ROWS rows (15 minutes),
     latched until every part has been green for ALERT_ROWS rows
No fault type and no remaining-life countdown are given in live mode: naming a fault needs real
recorded failures, which do not exist yet for these machines.
"""
from __future__ import annotations

import io
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIVE_DIR = os.path.join(ROOT, "data", "live")
BASELINE_ROWS = 48        # 4 running hours of 5-minute rows = this machine's normal
MIN_BASELINE_ROWS = 12    # at least 1 running hour before any colour is shown
SHORT_ROWS = 6            # 30-minute window
ALERT_ROWS = 3            # 15 minutes red -> alert
STARTUP_MINUTES = 2       # the first minutes of each run are a start-up transient, not steady running

ALIASES = {
    "time": ["time", "timestamp", "datetime", "date", "date_time"],
    "vibration_mms": ["vibration_mms", "vibration", "vib", "velocity", "vibration_rms", "vib_mms", "y_speed", "vibration_mm_s"],
    "temperature_c": ["temperature_c", "temp", "temperature", "motor_temp_c", "sensor_temp_c", "temp_c"],
    "running": ["running", "on", "is_running"],
    "data_origin": ["data_origin", "origin", "source_type"],
}

LIVE_SPECS = {
    "GEN-001": {
        "asset": {"id": "GEN-001", "key": "gen", "name": "Main Generator", "location": "Comp. Sci Annex",
                  "model": "Mikano SP-20 (20 kVA / 16 kW)"},
        # no fixed limit: a diesel generating set vibrates more than a pump; ISO 8528-9 sets its limits. Add one here
        # ("absolute_amber"/"absolute_red") once the value for this set is confirmed. Until then: its own learned normal.
        "signals": {"vibration_mms": {"label": "Engine vibration", "unit": "mm/s", "floor": 0.05, "stopped_below": 0.3},
                    "temperature_c": {"label": "Engine temperature", "unit": "°C", "floor": 0.3,
                                      "absolute_amber": 95.0, "absolute_red": 98.0,
                                      "absolute_note": "DSE high coolant temperature: alarm 95 °C, shutdown 98 °C"}},
        "parts": {"vibration": {"label": "Engine vibration", "signals": ["vibration_mms"]},
                  "cooling": {"label": "Cooling", "signals": ["temperature_c"]}},
    },
    "PUMP-001": {
        "asset": {"id": "PUMP-001", "key": "pump", "name": "Water Pump", "location": "Glass House",
                  "model": "Atlas centrifugal pump, 3-phase (about 7.5 kW class)"},
        # ISO 10816-1 class I (small machines up to 15 kW): A/B 0.71, B/C 1.8, C/D 4.5 mm/s. The real NeWater Pump 2
        # ran at about 0.7 mm/s on normal days and 5.2 mm/s on its documented failure days (steady running).
        "signals": {"vibration_mms": {"label": "Vibration", "unit": "mm/s", "floor": 0.05, "stopped_below": 0.3,
                                      "absolute_amber": 1.8, "absolute_red": 4.5, "absolute_note": "ISO 10816 class I zone C/D (4.5 mm/s)"},
                    "temperature_c": {"label": "Surface temperature", "unit": "°C", "floor": 0.3,
                                      "absolute_red": 80.0, "absolute_note": "80 °C surface limit"}},
        "parts": {"bearings": {"label": "Bearings", "signals": ["vibration_mms"]},
                  "motor": {"label": "Motor", "signals": ["temperature_c"]}},
    },
}


def parse_csv(text: str, spec: dict) -> tuple[pd.DataFrame, dict]:
    """Read an uploaded CSV, map flexible header names, strip units like '2.3 mm/sec'."""
    lines = text.lstrip("﻿").splitlines()
    if lines and lines[0].lower().startswith("sep="):
        lines = lines[1:]
    raw = pd.read_csv(io.StringIO("\n".join(lines)))
    cols = {c.strip().lower().replace(" ", "_").replace(".", "_"): c for c in raw.columns}
    found, out = {}, pd.DataFrame()
    for name, names in ALIASES.items():
        hit = next((cols[a] for a in names if a in cols), None)
        if hit is not None:
            found[name] = hit
    if "time" not in found:
        raise ValueError("no time column (expected one of: " + ", ".join(ALIASES["time"]) + ")")
    wanted = [s for s in spec["signals"] if s in found]
    if not wanted:
        raise ValueError("no reading column for this machine (expected: " + ", ".join(spec["signals"]) + ")")
    out["time"] = pd.to_datetime(raw[found["time"]], errors="coerce", dayfirst=False)
    for s in wanted:
        out[s] = pd.to_numeric(raw[found[s]].astype(str).str.extract(r"(-?\d+(?:\.\d+)?)")[0], errors="coerce")
    if "running" in found:
        out["running"] = pd.to_numeric(raw[found["running"]], errors="coerce").fillna(1) > 0
    origin = "real"
    if "data_origin" in found:
        vals = set(raw[found["data_origin"]].astype(str).str.strip().str.lower())
        if vals & {"synthetic", "simulated", "demo", "sim"}:
            origin = "synthetic"
    bad = out["time"].isna() | out[wanted].isna().all(axis=1)
    info = {"rows_in_file": int(len(raw)), "rows_rejected": int(bad.sum()), "columns_used": {k: str(v) for k, v in found.items()},
            "signals": wanted, "data_origin": origin}
    return out[~bad].sort_values("time").reset_index(drop=True), info


def to_rows(readings: pd.DataFrame, spec: dict) -> pd.DataFrame:
    """Average raw readings into running 5-minute rows."""
    r = readings.copy()
    if "running" not in r:
        stop = spec["signals"].get("vibration_mms", {}).get("stopped_below")
        r["running"] = (r["vibration_mms"] >= stop) if (stop is not None and "vibration_mms" in r) else True
    # leave out the start-up transient: readings in the first STARTUP_MINUTES of each run
    start = (r["running"] & ~r["running"].shift(fill_value=False)) | (r["time"].diff() > pd.Timedelta(minutes=10))
    run_start = r["time"].where(start).ffill()
    r = r[r["running"] & ((r["time"] - run_start) >= pd.Timedelta(minutes=STARTUP_MINUTES))]
    sig = [s for s in spec["signals"] if s in r]
    rows = r.set_index("time")[sig].resample("5min").agg(["mean", "count"])
    rows.columns = [f"{a}" if b == "mean" else f"n_{a}" for a, b in rows.columns]
    rows = rows[rows[[f"n_{s}" for s in sig]].sum(axis=1) > 0].reset_index()
    return rows


def reading_score(absz, amber, red):
    absz = np.asarray(absz, float)
    s = np.where(absz <= amber, 100.0, np.where(absz <= red, 100 - 50 * (absz - amber) / (red - amber), 50 - 50 * (absz - red) / red))
    return np.clip(s, 0, 100)


def score(rows: pd.DataFrame, spec: dict) -> tuple[pd.DataFrame, dict]:
    """Deviation from this machine's own normal, part scores, health, latched alert."""
    df = rows.copy()
    sig = [s for s in spec["signals"] if s in df]
    learn = df.head(BASELINE_ROWS)
    norm = {}
    for s in sig:
        df[f"{s}_30m"] = df[s].rolling(SHORT_ROWS, min_periods=2).mean()
        base = learn[s].dropna()
        med = float(base.median()) if len(base) else np.nan
        spread = max(float(1.4826 * (base - med).abs().median()) if len(base) else np.nan, spec["signals"][s]["floor"])
        lb = ((learn[s].rolling(SHORT_ROWS, min_periods=2).mean() - med) / spread).abs().dropna()
        amber = max(3.0, float(np.percentile(lb, 99.5)) if len(lb) else 3.0)
        norm[s] = {"normal": med, "spread": spread, "amber": round(amber, 2), "red": round(2 * amber, 2)}
        df[f"exp_{s}"] = med
        df[f"d_{s}"] = (df[f"{s}_30m"] - med) / spread
    ready = len(learn) >= MIN_BASELINE_ROWS
    df["ready"] = ready & df[[f"d_{s}" for s in sig]].notna().all(axis=1)
    for part, info in spec["parts"].items():
        ss = [s for s in info["signals"] if s in sig]
        if not ss:
            continue
        scores = []
        for s in ss:
            sc = reading_score(df[f"d_{s}"].abs(), norm[s]["amber"], norm[s]["red"])
            absamb, absred = spec["signals"][s].get("absolute_amber"), spec["signals"][s].get("absolute_red")
            if absamb is not None:
                sc = np.where(df[f"{s}_30m"] >= absamb, np.minimum(sc, 75.0), sc)
            if absred is not None:
                sc = np.where(df[f"{s}_30m"] >= absred, np.minimum(sc, 40.0), sc)
            scores.append(sc)
        df[f"score_{part}"] = np.minimum.reduce(scores)
    parts = [p for p in spec["parts"] if f"score_{p}" in df]
    df["health"] = df[[f"score_{p}" for p in parts]].min(axis=1).round()
    red_part = pd.Series(None, index=df.index, dtype=object)
    for p in parts:
        red = df[f"score_{p}"] <= 50
        n = red.groupby(red.ne(red.shift()).cumsum()).cumcount() + 1
        red_part = red_part.where(red_part.notna(), pd.Series(np.where(red & (n >= ALERT_ROWS), "part:" + p, None), index=df.index))
    green = (df[[f"score_{p}" for p in parts]] >= 100).all(axis=1)
    gn = green.groupby(green.ne(green.shift()).cumsum()).cumcount() + 1
    ev = pd.Series(np.where(red_part.notna(), red_part, np.where(green & (gn >= ALERT_ROWS), "none", None)), index=df.index)
    df["alert_state"] = ev.ffill().fillna("none")
    df.loc[~df["ready"], ["health", "alert_state"]] = [np.nan, "none"]
    df["status"] = np.select([df.health >= 80, df.health >= 50], ["healthy", "attention"], "critical")
    df.loc[df.health.isna(), "status"] = "learning"
    return df, {"normal": norm, "parts": parts, "signals": sig, "learning_rows": int(len(learn))}


class LiveStore:
    """In-memory live readings per asset, saved to data/live/<asset>.csv so a restart keeps them."""

    def __init__(self):
        os.makedirs(LIVE_DIR, exist_ok=True)
        self.raw, self.scored, self.meta, self.mode, self.source, self.origin = {}, {}, {}, {}, {}, {}
        for aid, spec in LIVE_SPECS.items():
            p = os.path.join(LIVE_DIR, f"{aid}.csv")
            if os.path.exists(p):
                df = pd.read_csv(p, parse_dates=["time"])
                self.origin[aid] = "synthetic" if "data_origin" in df and (df["data_origin"] == "synthetic").any() else "real"
                self.raw[aid] = df.drop(columns=["data_origin"], errors="ignore")
                self.source[aid] = "saved live readings"
                self._rescore(aid)
                self.mode[aid] = "live"

    def _rescore(self, aid):
        rows = to_rows(self.raw[aid], LIVE_SPECS[aid])
        self.scored[aid], self.meta[aid] = score(rows, LIVE_SPECS[aid]) if len(rows) else (rows, {})

    def upload(self, aid: str, text: str, filename: str, replace: bool) -> dict:
        spec = LIVE_SPECS[aid]
        new, info = parse_csv(text, spec)
        if new.empty:
            raise ValueError("no usable readings in the file")
        old = None if replace or aid not in self.raw else self.raw[aid]
        df = new if old is None else pd.concat([old, new]).drop_duplicates("time", keep="last").sort_values("time")
        self.raw[aid] = df.reset_index(drop=True)
        # one synthetic file makes the whole stored set synthetic: real and demo readings are never mixed silently
        self.origin[aid] = "synthetic" if info["data_origin"] == "synthetic" or (old is not None and self.origin.get(aid) == "synthetic") else "real"
        self.raw[aid].assign(data_origin=self.origin[aid]).to_csv(os.path.join(LIVE_DIR, f"{aid}.csv"), index=False)
        self.source[aid] = filename
        self._rescore(aid)
        self.mode[aid] = "live"
        s = self.scored[aid]
        return {**info, "rows_accepted": int(len(new)), "readings_stored": int(len(self.raw[aid])),
                "running_5min_rows": int(len(s)), "from": str(df.time.min()), "to": str(df.time.max()),
                "learning_rows": f"{min(len(s), BASELINE_ROWS)}/{BASELINE_ROWS}",
                "ready": bool(len(s) and s["ready"].any())}

    def clear(self, aid):
        for d in (self.raw, self.scored, self.meta, self.mode, self.source, self.origin):
            d.pop(aid, None)
        p = os.path.join(LIVE_DIR, f"{aid}.csv")
        if os.path.exists(p):
            os.remove(p)

    def is_live(self, aid):
        return self.mode.get(aid) == "live" and aid in self.scored and len(self.scored[aid]) > 0


def _num(v, nd=2):
    return None if v is None or pd.isna(v) else round(float(v), nd)


def state(store: LiveStore, aid: str, i: int | None = None) -> dict:
    spec = LIVE_SPECS[aid]
    df, meta = store.scored[aid], store.meta[aid]
    r = df.iloc[-1 if i is None else i]
    sig = meta["signals"]
    raw = store.raw[aid]
    out = {
        "asset": spec["asset"], "data_origin": store.origin.get(aid, "real"), "mode": "live", "demo": None,
        "origin_note": f"{'Sample readings, simulated (not from a sensor)' if store.origin.get(aid) == 'synthetic' else 'Real readings'} uploaded from {store.source.get(aid)}: {len(raw):,} readings, "
                       f"{raw.time.min():%d %b %Y %H:%M} to {raw.time.max():%d %b %Y %H:%M}",
        "time": r["time"].isoformat(), "phase": "running",
        "readings": {s: _num(r[s]) for s in sig}, "expected": {s: _num(r[f"exp_{s}"]) for s in sig},
        "part_info": {p: {"label": spec["parts"][p]["label"], "signals": [{"key": s, **{k: v for k, v in spec["signals"][s].items() if k in ("label", "unit")}}
                                                                         for s in spec["parts"][p]["signals"] if s in sig]}
                      for p in meta["parts"]},
        "signal_info": {s: {"label": spec["signals"][s]["label"], "unit": spec["signals"][s]["unit"]} for s in sig},
        "fault_info": {}, "predicted_fault": None, "confidence": None,
        "remaining_life": None, "remaining_life_days": None, "remaining_life_hours": None,
        "learning": {"rows": meta["learning_rows"], "needed": BASELINE_ROWS, "normal": meta["normal"]},
        "result_time": r["time"].isoformat(),
    }
    if not bool(r["ready"]):
        out.update({"phase": "learning", "status": "starting", "health_score": None, "anomaly": False, "alert": None, "parts": None,
                    "reason": f"Learning this machine's normal: {meta['learning_rows']} of {MIN_BASELINE_ROWS} running 5-minute rows needed before colours appear"})
        return out
    lim = meta["normal"]
    parts = {}
    for p in meta["parts"]:
        sc = float(r[f"score_{p}"])
        parts[p] = {"status": "green" if sc >= 99.5 else ("amber" if sc > 50 else "red"), "score": int(round(sc)),
                    "readings": {s: {"deviation": _num(r[f"d_{s}"]), "amber_limit": lim[s]["amber"], "red_limit": lim[s]["red"]}
                                 for s in spec["parts"][p]["signals"] if s in sig}}
    alert = None if r["alert_state"] == "none" else r["alert_state"]
    worst = min(parts, key=lambda p: parts[p]["score"])

    def words(p):
        s = max([s for s in spec["parts"][p]["signals"] if s in sig], key=lambda s: abs(r[f"d_{s}"] or 0) / lim[s]["red"])
        absred = spec["signals"][s].get("absolute_red")
        over = absred is not None and r[f"{s}_30m"] >= absred
        return (f"{spec['signals'][s]['label'].lower()} {r[f'{s}_30m']:.2f} {spec['signals'][s]['unit']} "
                f"{'above' if r[f'd_{s}'] > 0 else 'below'} this machine's normal {lim[s]['normal']:.2f}"
                + (f", over the {spec['signals'][s]['absolute_note']} limit" if over else ""))
    if alert:
        reason = f"Alert: {words(alert[5:])} for {ALERT_ROWS * 5} minutes ({spec['parts'][alert[5:]]['label'].lower()})"
    elif parts[worst]["status"] == "red":
        reason = f"{words(worst)} (far off): confirming"
    elif parts[worst]["status"] == "amber":
        reason = f"Healthy, {words(worst)} slightly" if r["health"] >= 80 else f"Attention: {words(worst)}"
    else:
        reason = "All live readings match this machine's normal"
    if len(df) < BASELINE_ROWS:
        reason += f" (still learning its normal: {len(df)} of {BASELINE_ROWS} rows)"
    out.update({"status": r["status"], "health_score": int(r["health"]), "anomaly": alert is not None, "alert": alert,
                "parts": parts, "reason": reason})
    return out


def trend(store: LiveStore, aid: str, n: int) -> dict:
    df = store.scored[aid]
    sig = store.meta[aid]["signals"]
    w = df.tail(n).to_dict("records")
    pts = [{"time": r["time"].isoformat(), **{s: _num(r[s]) for s in sig}, **{f"exp_{s}": _num(r[f"exp_{s}"]) for s in sig},
            "health_score": None if pd.isna(r["health"]) else int(r["health"]), "status": r["status"]} for r in w]
    return {"data_origin": store.origin.get(aid, "real"), "asset": aid, "points": pts}
