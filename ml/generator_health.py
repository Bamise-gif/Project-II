"""Health score, part colours and alerts for GEN-001. Shared by the model service and
the calibration script, so the live score and the evaluated score are the same code.

Inputs per reading (from train_generator_twin.residual_features and the classifier):
  z_<signal>_30m  : 30-minute mean deviation from the digital twin, in healthy spreads
  p_<fault>       : classifier probabilities (p_none = healthy)

Limits live in ml/models/generator/health_settings.json (written by
ml/calibrate_generator_health.py from healthy and faulty test data).

Each generator learns its own normal: the median 30-minute deviation over its first
baseline_rows running readings (24 running hours) is its offset, and part colours use the
deviation from that offset ("d_<signal>"). This matches commissioning a real machine.

Rules, kept simple so a technician can follow them:
  - part colour: green while every reading of the part is within its amber limit,
    amber up to the red limit, red beyond it (engine: green below 10 % fault probability)
  - part score: 100 at the amber limit, 50 at the red limit, 0 at twice the red limit
  - engine score: 100 x (1 - fault probability averaged over 30 minutes)
  - overall health: the lowest part score (so the worst part is always visible)
  - alert: the same fault predicted with probability >= alarm_prob for 30 minutes,
    or a part red for 30 minutes; the reason names the fault or the part
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

SETTINGS_PATH = Path(__file__).resolve().parent / "models" / "generator" / "health_settings.json"

PARTS = {  # part -> readings it depends on (PRD "Part colour rule")
    "cooling": ["coolant_c"],
    "oil": ["oil_bar"],
    "alternator": ["v_avg", "freq_hz"],
    "battery": ["battery_v"],
}
FAULT_PART = {
    "cooling_system": "cooling", "lubrication": "oil", "avr_voltage": "alternator",
    "charging_alternator": "battery", "fuel_system": "engine",
}
SIGNALS = ["coolant_c", "oil_bar", "battery_v", "freq_hz", "v_avg"]
READABLE = {"coolant_c": "coolant temperature", "oil_bar": "oil pressure", "v_avg": "voltage",
            "freq_hz": "frequency", "battery_v": "battery voltage"}
STATUS_LIMITS = {"healthy": 80, "attention": 50}  # overall health >= 80 healthy, >= 50 attention, else critical


def load_settings(path: Path = SETTINGS_PATH) -> dict:
    with open(path) as fh:
        return json.load(fh)


def reading_score(absz, amber, red):
    """100 at the amber limit, 50 at the red limit, 0 at twice the red limit."""
    absz = np.asarray(absz, float)
    s = np.where(absz <= amber, 100.0,
                 np.where(absz <= red, 100 - 50 * (absz - amber) / (red - amber),
                          50 - 50 * (absz - red) / red))
    return np.clip(s, 0, 100)


def add_baseline_deviation(df: pd.DataFrame, baseline_rows: int) -> None:
    """d_<signal> = 30-minute deviation minus this generator's own normal offset."""
    order = df.groupby("unit").cumcount()
    for s in SIGNALS:
        base = df[f"z_{s}_30m"].where(order < baseline_rows).groupby(df["unit"]).transform("median")
        df[f"base_{s}"] = base
        df[f"d_{s}"] = df[f"z_{s}_30m"] - base


def add_health(df: pd.DataFrame, settings: dict, classes: list[str]) -> pd.DataFrame:
    """Adds part scores and colours, overall health, status, alert and reason. Rows must be in time order;
    windows restart at each run (unit, run_segment) exactly like the training features."""
    lim = settings["limits"]
    grp = [df["unit"], df["run_segment"]]
    add_baseline_deviation(df, settings["baseline_rows"])
    for part, signals in PARTS.items():
        scores = [reading_score(df[f"d_{s}"].abs(), lim[s]["amber"], lim[s]["red"]) for s in signals]
        df[f"score_{part}"] = np.minimum.reduce(scores) if len(scores) > 1 else scores[0]
        absz = np.maximum.reduce([df[f"d_{s}"].abs() / lim[s]["red"] for s in signals])
        df[f"red_{part}"] = absz > 1
    p_fault = 1 - df["p_none"]
    df["p_fault_30m"] = p_fault.groupby(grp).transform(lambda x: x.rolling(6, min_periods=1).mean())
    df["score_engine"] = 100 * (1 - df["p_fault_30m"])
    part_cols = [f"score_{p}" for p in list(PARTS) + ["engine"]]
    df["health"] = df[part_cols].min(axis=1).round()

    # sustained classifier alert: same non-normal class with p >= alarm_prob for alarm_rows rows
    probs = df[[f"p_{c}" for c in classes]].to_numpy()
    top = np.array(classes)[np.nan_to_num(probs).argmax(1)]
    strong = (top != "none") & (np.nan_to_num(probs).max(1) >= settings["alarm_prob"])
    if settings.get("confirm_with_part", False):
        # the fault's own part must agree: beyond its amber limit against this generator's own normal
        # (a generator that simply runs with low oil pressure is not a lubrication fault)
        part_off = np.ones(len(df), bool)
        for fault, part in FAULT_PART.items():
            if part in PARTS:
                m = top == fault
                part_off[m] = (df[f"score_{part}"].to_numpy()[m] < 100)
        strong = strong & part_off
    cand = pd.Series(np.where(strong, top, "none"), index=df.index)
    key = cand.ne(cand.groupby(grp).shift()).cumsum()
    run_len = cand.groupby(key).cumcount() + 1
    df["fault_alert"] = np.where((cand != "none") & (run_len >= settings["alarm_rows"]), cand, "none")

    # sustained red part
    df["part_alert"] = "none"
    for part in PARTS:
        red = df[f"red_{part}"]
        k = red.ne(red.groupby(grp).shift()).cumsum()
        n = red.groupby(k).cumcount() + 1
        df.loc[red & (n >= settings["alarm_rows"]) & (df["part_alert"] == "none"), "part_alert"] = part
    # Latch, like a controller alarm: a confirmed alert stays on across restarts until the generator
    # is healthy again (classifier p_none >= clear_p_none and overall health in the healthy band).
    confirmed = np.where(df["fault_alert"] != "none", df["fault_alert"],
                         np.where(df["part_alert"] != "none", "part:" + df["part_alert"], None))
    cleared = (df["p_none"] >= settings.get("clear_p_none", 0.9)) & (df["health"] >= STATUS_LIMITS["healthy"])
    event = pd.Series(np.where(pd.notna(confirmed), confirmed, np.where(cleared, "none", None)), index=df.index)
    df["alert_state"] = event.groupby(df["unit"]).ffill().fillna("none")
    df["alert"] = df["alert_state"] != "none"
    df["status"] = np.select([df["health"] >= STATUS_LIMITS["healthy"], df["health"] >= STATUS_LIMITS["attention"]],
                             ["healthy", "attention"], "critical")
    return df


def healthy_view(frame: pd.DataFrame, run_col: str, ready: np.ndarray) -> pd.DataFrame:
    """Keep only whole runs that are healthy from start to finish: no simulated fault, no alert, and
    no attention or critical reading. Used for the normal replay on the dashboard, so a machine only
    turns critical when a fault is injected with Start demo (the full replay, with its fault episodes,
    is still available with REPLAY_FAULTS=1). Rows are renumbered and last_ready recomputed."""
    alert = frame["alert_state"].fillna("none").astype(str)
    bad = (frame["fault_type"].astype(str) != "none") | (alert != "none") | frame["status"].isin(["attention", "critical"])
    bad_runs = set(frame.loc[bad, run_col])
    keep = ~frame[run_col].isin(bad_runs)
    view = frame[keep.to_numpy()].reset_index(drop=True)
    ready_kept = np.asarray(ready)[keep.to_numpy()]
    view["last_ready"] = pd.Series(np.where(ready_kept, np.arange(len(view)), np.nan)).ffill().to_numpy()
    return view


RUL_DAY_ROWS = 288        # 24 running hours of 5-minute readings
RUL_WEEK_ROWS = 2016      # 7 running days
RUL_SMOOTH_ROWS = 12      # remaining life shown = median of the last hour of running estimates


def add_rul_features(df: pd.DataFrame, classes: list[str]) -> list[str]:
    """Slow, multi-day features for remaining life (faults develop over days, not minutes).
    Windows run per generator across restarts, because wear carries over from one run to the next.
    Needs d_<signal> from add_baseline_deviation and p_<class> from the classifier."""
    g = df.groupby("unit", group_keys=False)
    feats = []
    for s in SIGNALS:
        d = f"d_{s}"
        df[f"{d}_24h"] = g[d].transform(lambda x: x.rolling(RUL_DAY_ROWS, min_periods=36).mean())
        df[f"{d}_7d"] = g[d].transform(lambda x: x.rolling(RUL_WEEK_ROWS, min_periods=RUL_DAY_ROWS).mean())
        df[f"{d}_trend"] = df[f"{d}_24h"] - df.groupby("unit")[f"{d}_24h"].shift(RUL_DAY_ROWS)
        feats += [f"{d}_24h", f"{d}_7d", f"{d}_trend"]
    for c in classes:
        if c == "none":
            continue
        df[f"p_{c}_24h"] = g[f"p_{c}"].transform(lambda x: x.rolling(RUL_DAY_ROWS, min_periods=36).mean())
        feats.append(f"p_{c}_24h")
    # how fast running hours pile up: calendar days covered by the last 24 running hours
    span = df["time"] - df.groupby("unit")["time"].shift(RUL_DAY_ROWS)
    df["days_per_24h_running"] = span.dt.total_seconds() / 86400
    feats += ["days_per_24h_running", "hours_since_service"]
    feats += [f"d_{s}" for s in SIGNALS]   # fast: where each reading is right now
    # margin to the DSE shutdown limit (worst value over the last 3 running hours) and how fast it closes
    w = lambda col, how: g[col].transform(lambda x: getattr(x.rolling(36, min_periods=1), how)())
    df["volt_off"] = (df["v_avg"] - 230.0).abs()
    margins = {
        "margin_coolant": 98.0 - w("coolant_c", "max"),
        "margin_oil": w("oil_bar", "min") - 1.5,
        "margin_battery": w("battery_v", "min") - 12.0,
        "margin_freq": w("freq_hz", "min") - 47.5,
        "margin_voltage": 23.0 - w("volt_off", "max"),
    }
    for m, v in margins.items():
        df[m] = v
        df[f"{m}_trend"] = v - df.groupby("unit")[m].shift(RUL_DAY_ROWS)   # change over 24 running hours
        feats += [m, f"{m}_trend"]
    return feats


# DSE shutdown limit and normal running level of the reading each fault drives towards its trip
SHUTDOWN = {
    "cooling_system": {"reading": "coolant_c", "limit": 98.0, "normal": 82.0, "label": "coolant temperature"},
    "lubrication": {"reading": "oil_bar", "limit": 1.5, "normal": 3.8, "label": "oil pressure"},
    "charging_alternator": {"reading": "battery_v", "limit": 12.0, "normal": 14.0, "label": "battery voltage"},
    "fuel_system": {"reading": "freq_hz", "limit": 47.5, "normal": 50.0, "label": "frequency"},
    "avr_voltage": {"reading": "volt_off", "limit": 23.0, "normal": 0.0, "label": "voltage"},
}
HEADROOM_IMMINENT = 0.25   # under a quarter of the normal room left -> may trip at the next heavy load


def shutdown_headroom(df: pd.DataFrame, fault) -> np.ndarray:
    """Share of the normal room before the shutdown limit still left, using the worst value of the
    last 3 running hours (1 = normal, 0 = at the limit). Rows must be in time order per unit."""
    g = df.groupby("unit")
    worst = {
        "coolant_c": g["coolant_c"].transform(lambda x: x.rolling(36, min_periods=1).max()),
        "oil_bar": g["oil_bar"].transform(lambda x: x.rolling(36, min_periods=1).min()),
        "battery_v": g["battery_v"].transform(lambda x: x.rolling(36, min_periods=1).min()),
        "freq_hz": g["freq_hz"].transform(lambda x: x.rolling(36, min_periods=1).min()),
        "volt_off": (df["v_avg"] - 230.0).abs().groupby(df["unit"]).transform(lambda x: x.rolling(36, min_periods=1).max()),
    }
    fault = pd.Series(fault, index=df.index).astype(str)
    out = np.full(len(df), np.nan)
    for f, s in SHUTDOWN.items():
        m = (fault == f).values
        out[m] = ((worst[s["reading"]][m] - s["limit"]) / (s["normal"] - s["limit"])).clip(lower=0).values
    return out


def survival_estimate(table: dict, fault: str, elapsed_days: float) -> dict:
    """Cautious (10th percentile) and typical (median) days left, from past alerts of the same fault
    that had lasted at least as long as this one. Falls back to all faults when fewer than 4 remain."""
    def left(days):
        return np.array([d - elapsed_days for d in days if d > elapsed_days])
    r = left(table.get(fault, []))
    if len(r) < 4:
        r = left([d for v in table.values() for d in v])
    if len(r) == 0:
        return {"cautious": 0.0, "typical": 0.0, "based_on": 0}
    return {"cautious": round(float(np.quantile(r, 0.1)), 2), "typical": round(float(np.median(r)), 2), "based_on": int(len(r))}


def smooth_rul(raw: pd.Series, unit: pd.Series) -> pd.Series:
    return raw.groupby(unit).transform(lambda x: x.rolling(RUL_SMOOTH_ROWS, min_periods=1).median())


def part_colour(score: float, part: str = "") -> str:
    green = 90 if part == "engine" else 99.5   # engine: fault probability below 10 % is green
    return "green" if score >= green else ("amber" if score > 50 else "red")


def describe(row: pd.Series, settings: dict) -> dict:
    """Per-part status and a plain-language reason for one scored reading."""
    lim = settings["limits"]
    parts = {}
    for part, signals in PARTS.items():
        parts[part] = {
            "status": part_colour(row[f"score_{part}"], part), "score": int(round(row[f"score_{part}"])),
            "readings": {s: {"deviation": None if pd.isna(row[f"d_{s}"]) else round(float(row[f"d_{s}"]), 2),
                             "amber_limit": lim[s]["amber"], "red_limit": lim[s]["red"]} for s in signals},
        }
    parts["engine"] = {"status": part_colour(row["score_engine"], "engine"), "score": int(round(row["score_engine"])),
                       "fault_probability_30m": round(float(row["p_fault_30m"]), 3)}
    def off(p):  # the reading of a part that is furthest from the twin, in words
        sig = max(PARTS[p], key=lambda s: abs(row[f"d_{s}"]) / lim[s]["red"])
        return f"{READABLE[sig]} {'above' if row[f'd_{sig}'] > 0 else 'below'} the digital twin"

    state = row.get("alert_state", "none")
    worst = min(parts, key=lambda p: parts[p]["score"])
    if state != "none" and not state.startswith("part:"):
        reason = f"Alert: {state.replace('_', ' ')} confirmed ({FAULT_PART[state]} part)"
    elif state.startswith("part:"):
        p = state[5:]
        reason = f"Alert: {off(p)} for 30 minutes ({p} part)" if p in PARTS else f"Alert: {p} part"
    elif parts[worst]["status"] == "red":
        reason = (f"{worst} part far off: confirming" if worst == "engine"
                  else f"{off(worst)} (far off): confirming over 30 minutes ({worst} part)")
    elif parts[worst]["status"] == "amber":
        what = off(worst) if worst != "engine" else "a faint fault pattern in the readings"
        reason = (f"Healthy, {what} slightly" if worst != "engine" and row["health"] >= STATUS_LIMITS["healthy"]
                  else f"Healthy, {what}" if row["health"] >= STATUS_LIMITS["healthy"]
                  else f"Attention: {what} ({worst} part)")
    else:
        reason = "All readings match the digital twin"
    return {"parts": parts, "reason": reason, "alert_state": None if state == "none" else state}
