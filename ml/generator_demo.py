"""Fault-injection demo for GEN-001 (PRD: "Fault injection for the demo").

What "Start demo" does
  1. Takes one long, healthy run of the replayed generator (a real outage in the replay year,
     no fault, no alert).
  2. Adds the chosen fault to that run's readings using the SAME fault physics as the simulator
     (ml/simulate_generator.py), growing from nothing to a clear fault:
        ~ 5 readings  generator starting (30-minute windows filling)
        10 readings   healthy
        45 readings   fault grows (severity 0 -> SEVERITY_MAX), one reading per second on screen
        rest of run   fault held at that level
  3. Scores every reading with the real twin, classifier, health score and alert rules
     (serve_generator.score_frame). Nothing on screen is scripted: health falls and the alert
     fires only if the models see the fault.

The injected severity stays below each fault's DSE shutdown limit, so the demo shows a
developing fault with an alert, not a shutdown. Every injected reading is labelled simulated
and the API marks the demo clearly ("demo": {...}).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

HEALTHY_LEAD = 10       # healthy readings after warm-up, before the fault starts growing
RAMP = 45               # readings over which the fault grows (PRD: 30 to 60 seconds at 1 reading/s)
RATED_KW, V_LN, REST_V = 16.0, 230.0, 12.65

# label for the buttons, the part it affects, and the size the fault grows to.
# severity_max = 70 % of the smallest fault size at which a simulated generator actually shut down
# (data/processed/generator_sim.csv.gz, rows with failure_event): clearly critical, but still inside
# what the models were trained on. Larger sizes made the classifier name the wrong fault (a cooling
# demo flipped to "lubrication" once the hot, thin oil also dropped the oil pressure).
FAULTS = {
    "cooling_system": {"label": "Cooling system", "part": "cooling", "severity_max": 0.29,
                       "what": "radiator clogging: coolant runs hotter, more at high load"},
    "lubrication": {"label": "Lubrication", "part": "oil", "severity_max": 0.50,
                    "what": "worn oil pump / leak: oil pressure falls"},
    "charging_alternator": {"label": "Charging alternator", "part": "battery", "severity_max": 0.59,
                            "what": "worn belt / failing regulator: battery stops charging"},
    "fuel_system": {"label": "Fuel system", "part": "engine", "severity_max": 0.25,
                    "what": "clogged fuel filter: engine slows and cannot hold its load"},
    "avr_voltage": {"label": "AVR voltage", "part": "alternator", "severity_max": 0.46,
                    "what": "failing voltage regulator: voltage drifts and becomes unstable"},
}


HEALTH_DROP = 60        # seconds over which health should fall from about 100 to about 0
AFTER_DROP = 20         # seconds of further growth up to severity_max


def severity_profile(n_rows: int, warmup: int, severity_max: float) -> np.ndarray:
    """0 during warm-up and the healthy lead, then a straight ramp to severity_max, then held.
    Used for the measuring pass only (see gradual_profile)."""
    sev = np.zeros(n_rows)
    start = warmup + HEALTHY_LEAD
    k = np.arange(n_rows) - start
    sev[k >= 0] = np.minimum(1.0, (k[k >= 0] + 1) / RAMP) * severity_max
    return sev


def measuring_profile(n_rows: int, warmup: int, severity_max: float) -> np.ndarray:
    """Slow straight ramp over the whole run: used once at start-up to see at which fault size
    health starts to fall and at which it reaches zero."""
    sev = np.zeros(n_rows)
    start = warmup + HEALTHY_LEAD
    k = np.arange(n_rows) - start
    sev[k >= 0] = np.minimum(1.0, (k[k >= 0] + 1) / max(1, n_rows - start)) * severity_max
    return sev


def health_band(sev: np.ndarray, health: np.ndarray) -> tuple[float, float]:
    """(fault size where health first drops below 97, fault size where it first reaches 5)."""
    h = pd.Series(health).ffill().to_numpy()
    lo = sev[np.argmax(h < 97)] if (h < 97).any() else 0.0
    hi = sev[np.argmax(h <= 5)] if (h <= 5).any() else sev.max()
    lo = max(0.0, lo * 0.8)                     # start a little before the first visible drop
    return float(lo), float(max(hi * 1.1, lo + 0.02))


def gradual_profile(n_rows: int, warmup: int, lo: float, hi: float, severity_max: float) -> np.ndarray:
    """Healthy lead, a quick 5-second rise to `lo`, then HEALTH_DROP seconds from `lo` to `hi`
    (the range where health actually falls), then AFTER_DROP seconds up to severity_max, then held.
    So the audience sees health fall steadily over about a minute instead of in a few seconds."""
    start = warmup + HEALTHY_LEAD
    pts_t = [0, start, start + 5, start + 5 + HEALTH_DROP, start + 5 + HEALTH_DROP + AFTER_DROP]
    pts_s = [0.0, 0.0, lo, hi, max(hi, severity_max)]
    return np.interp(np.arange(n_rows), pts_t, pts_s)


def inject(run: pd.DataFrame, fault: str, sev: np.ndarray, seed: int = 7) -> pd.DataFrame:
    """Apply the simulator's fault effects to raw readings (before add_basic). Returns a copy."""
    rng = np.random.default_rng(seed)
    r = run.copy()
    load = r["load_frac"].to_numpy()
    v_cols, i_cols = ["v_l1", "v_l2", "v_l3"], ["i_l1", "i_l2", "i_l3"]
    v_old = r[v_cols].to_numpy(float)
    if fault == "cooling_system":
        rise = sev * (15 + 6 * load) + sev * 0.4 * np.clip(r["ambient_c"].to_numpy() - 27, 0, None)
        r["coolant_c"] = (r["coolant_c"] + rise).round()
        r["oil_bar"] = (r["oil_bar"] - 0.015 * rise).round(1)          # hotter oil is thinner
    elif fault == "lubrication":
        r["oil_bar"] = (r["oil_bar"] * (1 - 0.82 * sev)).round(1)
        r["coolant_c"] = (r["coolant_c"] + 2.5 * sev).round()
    elif fault == "charging_alternator":
        b = r["battery_v"].to_numpy()
        mins = r["minutes_running"].to_numpy()
        b = b - (b - REST_V) * sev - 1.8 * np.clip(sev - 0.7, 0, None) / 0.3 * np.minimum(1.0, mins / 120)
        r["battery_v"] = np.round(b + rng.normal(0, 0.03, len(b)), 2)
    elif fault == "fuel_system":
        cap = 1.0 - 0.55 * sev
        short = np.clip(load - cap, 0, None)
        f = r["freq_hz"].to_numpy() - 4.0 * sev - 9.0 * short + rng.normal(0, 1, len(r)) * 0.25 * sev
        r["freq_hz"] = np.round(f, 1)
        r["engine_rpm"] = (r["freq_hz"] * 30).round()
        v_new = v_old - 25 * short[:, None]
        r[v_cols] = np.round(v_new)
        kw_new = RATED_KW * np.minimum(load, cap + 0.02) * (np.clip(f, 1, None) / 50) ** 0.5
        scale = kw_new / np.clip(r["kw"].to_numpy(), 0.05, None)
        r[i_cols] = np.round(r[i_cols].to_numpy() * scale[:, None] * v_old / np.clip(v_new, 1, None), 1)
        r["kw"] = np.round(kw_new, 2)
    elif fault == "avr_voltage":
        v_new = v_old + 21 * sev[:, None] + rng.normal(0, 1, v_old.shape) * 7 * sev[:, None]
        r[v_cols] = np.round(v_new)
        r[i_cols] = np.round(r[i_cols].to_numpy() * v_old / np.clip(v_new, 1, None), 1)   # same power, higher voltage
    else:
        raise ValueError(f"unknown fault {fault!r}")
    r["fault_type"] = np.where(sev > 0, fault, "none")
    r["severity"] = np.round(sev, 3)
    r["days_to_failure"] = np.nan
    return r


def pick_healthy_run(scored: pd.DataFrame, min_index: int) -> pd.Series:
    """The longest run after the baseline period with no fault and no alert at any point."""
    d = scored.iloc[min_index:]
    ok = d.groupby("run_segment").apply(
        lambda g: (g.fault_type == "none").all() and (g.alert_state.fillna("none").astype(str) == "none").all()
                  and len(g) >= HEALTHY_LEAD + RAMP + 30, include_groups=False)
    good = ok[ok].index
    if len(good) == 0:
        raise RuntimeError("no healthy run long enough for the demo")
    sizes = d[d.run_segment.isin(good)].groupby("run_segment").size()
    return sizes.idxmax()
