"""Asset definitions for PUMP-001, AC-001 and FAN-001: readings, parts, faults and simulator physics.

Same design as GEN-001 (ml/simulate_generator.py), kept simple: each asset is simulated as a
fleet of similar units with a fixed random seed. Each unit has healthy running time and
gradual faults that grow from nothing (severity 0) until the unit trips its protection
(severity reaches the trip condition) or fails at the end of the episode. Every simulated
reading carries data_origin = "simulated".

Real data used to anchor the simulation (never claimed as the asset's own readings):
  PUMP: Water Pump Dataset (Zenodo 13808085, CC BY-SA 4.0), NeWater Pump 2, July 2023 -
        June 2024: run lengths, start hours, motor current and phase imbalance, vibration
        and temperature levels (when downloaded), documented pump-failure days.
  AC:   LBNL Fault Detection and Diagnostics data sets (DOI 10.25984/1881324, CC BY 4.0),
        rooftop-unit fault cases: relative size of refrigerant, airflow, compressor and
        condenser faults (lab simulation, see ml/prepare_lbnl_rtu.py).
  FAN:  VBL-VA001 lab vibration data set (Zenodo 7006575, CC BY 4.0): vibration grows about
        3-4x with unbalance and 2-3x with a bearing fault, bearing faults are spikier.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

STEP_MIN = 5


def diurnal(ts: pd.DatetimeIndex, mean: float, amp: float, peak_hour: float = 15.0) -> np.ndarray:
    h = ts.hour + ts.minute / 60
    return mean + amp * np.cos(2 * np.pi * (h - peak_hour) / 24)


# ------------------------------------------------------------------ PUMP-001 ----
PUMP = {
    "key": "pump",
    "asset": {"id": "PUMP-001", "name": "Water Pump", "location": "Glass House",
              "model": "Atlas centrifugal pump, 3-phase (about 7.5 kW class)"},
    "data_origin": "hybrid",
    "origin_note": "Simulated pump readings anchored to the real university Water Pump Dataset "
                   "(Zenodo 13808085): run lengths, start times, motor current, vibration and temperature levels",
    "units": 40, "days": 540, "seed": 11,
    "conditions": ["tank_level", "ambient_c", "minutes_running"],
    "signals": {
        "flow_m3h": {"label": "Flow", "unit": "m³/h"},
        "discharge_bar": {"label": "Discharge pressure", "unit": "bar"},
        "current_a": {"label": "Motor current", "unit": "A"},
        "motor_temp_c": {"label": "Motor temperature", "unit": "°C"},
        "vibration_mms": {"label": "Vibration", "unit": "mm/s"},
    },
    "parts": {
        "motor": {"label": "Motor", "signals": ["current_a", "motor_temp_c"]},
        "bearings": {"label": "Bearings", "signals": ["vibration_mms"]},
        "impeller": {"label": "Impeller", "signals": ["flow_m3h"]},
        "seal": {"label": "Seal", "signals": ["discharge_bar"]},
    },
    "faults": {
        "bearing_wear": {"label": "Bearing wear", "part": "bearings", "days": (30, 90), "shape": (1.6, 2.6),
                         "what": "worn bearing: vibration and motor temperature rise",
                         "trip": ("vibration_mms", ">", 4.5, 0.75), "task": "Bearing Replacement"},
        "impeller_blockage": {"label": "Impeller blockage", "part": "impeller", "days": (10, 40), "shape": (1.3, 2.2),
                              "what": "debris in the impeller: flow and current fall",
                              "trip": ("flow_m3h", "<", 7.0, 18.0), "task": "Impeller Cleaning"},
        "seal_leak": {"label": "Seal leak", "part": "seal", "days": (15, 60), "shape": (1.4, 2.4),
                      "what": "leaking mechanical seal: discharge pressure falls",
                      "trip": ("discharge_bar", "<", 1.9, 3.2), "task": "Seal Replacement"},
        "dry_running": {"label": "Dry running", "part": "motor", "days": (1, 4), "shape": (1.0, 1.4),
                        "what": "tank too low (late or failed level switch): no flow, motor heats up",
                        "trip": ("motor_temp_c", ">", 60.0, 31.0), "task": "Level Switch / Dry-Run Protection Check"},
    },
    "window_per_run": False,      # runs last about 9 minutes, so windows run across runs
    "baseline_rows": 60,          # first ~2 weeks of running readings = this pump's own normal
    "alarm_rows": 3,              # confirmed over 3 readings (pump runs are short, about 2 readings each)
    "short_rows": 3, "long_rows": 12,
}


def pump_schedule(rng, start, days, real_runs: pd.DataFrame | None):
    """Running 5-minute rows: run start hours and lengths drawn from the real NeWater Pump 2 runs."""
    if real_runs is not None and len(real_runs):
        hours = real_runs.start.dt.hour.to_numpy()
        mins = real_runs.minutes.clip(5, 40).to_numpy()
        per_day = real_runs.groupby(real_runs.start.dt.date).size().to_numpy()
    else:
        hours, mins, per_day = np.arange(24), np.array([9]), np.array([2])
    rows = []
    for d in range(days):
        day = start + pd.Timedelta(days=d)
        for _ in range(int(rng.choice(per_day))):
            t0 = day + pd.Timedelta(hours=int(rng.choice(hours)), minutes=int(rng.integers(0, 60)))
            n = max(1, int(round(float(rng.choice(mins)) / STEP_MIN)))
            for k in range(n):
                rows.append((t0 + pd.Timedelta(minutes=STEP_MIN * k), STEP_MIN * (k + 1)))
    df = pd.DataFrame(rows, columns=["time", "minutes_running"]).sort_values("time").drop_duplicates("time")
    return df.reset_index(drop=True)


def pump_conditions(df, rng):
    ts = pd.DatetimeIndex(df.time)
    df["ambient_c"] = diurnal(ts, 28.5, 4.0) + rng.normal(0, 0.6, len(df))
    df["tank_level"] = np.clip(rng.beta(4, 2, len(df)), 0.1, 1.0)   # suction tank level at start (share full)
    return df


def pump_unit_params(rng, anchors):
    return {"flow": rng.normal(18.0, 0.8), "pres": rng.normal(3.2, 0.12), "cur": rng.normal(anchors.get("current_a", 14.76), 0.25),
            "rise": rng.normal(8.0, 1.0), "vib": rng.normal(anchors.get("vibration_mms", 0.75), 0.06)}


def pump_readings(df, sev, fault, noise, p):
    s = lambda f: np.where(fault == f, sev, 0.0)
    bw, ib, sl, dr = s("bearing_wear"), s("impeller_blockage"), s("seal_leak"), s("dry_running")
    head = 0.25 * (1 - df.tank_level.to_numpy())              # low tank -> a little less flow
    warm = 1 - np.exp(-df.minutes_running.to_numpy() / 18.0)   # motor warms over a run
    flow = p["flow"] * (1 - head) * (1 - 0.6 * ib) * (1 - 0.15 * sl) * (1 - 0.9 * dr)
    pres = p["pres"] * (1 + 0.15 * head) * (1 - 0.45 * sl) * (1 - 0.15 * ib) * (1 - 0.7 * dr)
    cur = p["cur"] * (1 - 0.05 * head) * (1 - 0.15 * ib) * (1 + 0.03 * sl) * (1 + 0.03 * bw) * (1 - 0.35 * dr)
    temp = df.ambient_c.to_numpy() + p["rise"] * warm * (1 + 0.5 * bw) + 55 * dr * (0.5 + 0.5 * warm)
    vib = p["vib"] * (1 + 0.1 * head) * (1 + 6.0 * bw) * (1 + 0.3 * ib) * (1 + 0.6 * dr)   # real pump: failure days ~7x healthy
    return {"flow_m3h": flow + noise[0] * 0.35, "discharge_bar": pres + noise[1] * 0.04, "current_a": cur + noise[2] * 0.08,
            "motor_temp_c": temp + noise[3] * 0.5, "vibration_mms": vib * (1 + noise[4] * 0.06)}


PUMP.update({"schedule": pump_schedule, "conditions_fn": pump_conditions, "params": pump_unit_params, "readings": pump_readings})


# ------------------------------------------------------------------ AC-001 ----
AC = {
    "key": "ac",
    "asset": {"id": "AC-001", "name": "Server AC", "location": "Comp. Sci Annex",
              "model": "Haier Thermocool split unit, 2 HP (about 5 kW cooling), R410A"},
    "data_origin": "simulated",
    "origin_note": "Simulated split-AC readings. The low-refrigerant fault is sized on real LBNL field data "
                   "(a rooftop unit measured normal and 40 % undercharged); other fault sizes are engineering estimates",
    "units": 24, "days": 240, "seed": 21, "gap_days": (8, 25),
    "conditions": ["outdoor_c", "it_load", "minutes_running"],
    "signals": {
        "supply_c": {"label": "Supply air temperature", "unit": "°C"},
        "return_c": {"label": "Return air temperature", "unit": "°C"},
        "comp_current_a": {"label": "Compressor current", "unit": "A"},
        "suction_bar": {"label": "Suction pressure", "unit": "bar"},
        "discharge_bar": {"label": "Discharge pressure", "unit": "bar"},
        "fan_current_a": {"label": "Condenser fan current", "unit": "A"},
    },
    "parts": {
        "compressor": {"label": "Compressor", "signals": ["comp_current_a"]},
        "condenser_fan": {"label": "Condenser fan", "signals": ["fan_current_a", "discharge_bar"]},
        "evaporator": {"label": "Evaporator / filter", "signals": ["supply_c", "return_c"]},
        "refrigerant": {"label": "Refrigerant circuit", "signals": ["suction_bar"]},
    },
    "faults": {
        "low_refrigerant": {"label": "Low refrigerant", "part": "refrigerant", "days": (20, 70), "shape": (1.4, 2.4),
                            "what": "slow leak: suction pressure falls, supply air gets warmer",
                            "trip": ("suction_bar", "<", 4.5, 8.6), "task": "Refrigerant Leak Check & Recharge",
                            "demo_severity": 0.85},   # early low charge mainly warms the supply air (LBNL field data)
        "dirty_filter": {"label": "Dirty filter", "part": "evaporator", "days": (20, 60), "shape": (1.2, 2.0),
                         "what": "clogged filter / coil: less air, very cold supply, coil may freeze",
                         "trip": ("supply_c", "<", 5.5, 13.0), "task": "Filter & Coil Cleaning"},
        "compressor_wear": {"label": "Compressor wear", "part": "compressor", "days": (30, 90), "shape": (1.6, 2.6),
                            "what": "worn valves / windings: current rises, cooling falls",
                            "trip": ("comp_current_a", ">", 11.0, 7.6), "task": "Compressor Inspection"},
        "condenser_fan_failure": {"label": "Condenser fan failure", "part": "condenser_fan", "days": (8, 30), "shape": (1.3, 2.2),
                                  "what": "failing fan motor / capacitor: head pressure and current rise",
                                  "trip": ("discharge_bar", ">", 38.0, 27.5), "task": "Condenser Fan Motor Repair"},
    },
    "window_per_run": False,
    "baseline_rows": 288,
    "alarm_rows": 6,
    "short_rows": 6, "long_rows": 36,
}


def ac_schedule(rng, start, days, _real=None):
    ts = pd.date_range(start, periods=days * 288, freq="5min")
    keep = rng.random(len(ts)) > 0.004            # short power cuts / sensor gaps
    df = pd.DataFrame({"time": ts[keep]})
    gap = df.time.diff().gt(pd.Timedelta(minutes=STEP_MIN)).cumsum()
    df["minutes_running"] = (df.groupby(gap).cumcount() + 1) * STEP_MIN
    return df


def ac_conditions(df, rng):
    ts = pd.DatetimeIndex(df.time)
    day = (ts - ts[0]).days.to_numpy()
    df["outdoor_c"] = diurnal(ts, 28.0 + 2.0 * np.sin(2 * np.pi * day / 365), 5.0) + rng.normal(0, 0.5, len(df))
    office = ((ts.hour >= 8) & (ts.hour < 18) & (ts.dayofweek < 5)).astype(float)
    df["it_load"] = np.clip(0.62 + 0.18 * office + rng.normal(0, 0.03, len(df)), 0.4, 1.0)
    return df


def ac_unit_params(rng, anchors):
    return {"suc": rng.normal(8.6, 0.25), "dis": rng.normal(27.5, 0.8), "cur": rng.normal(7.6, 0.25),
            "fan": rng.normal(0.62, 0.03), "sup": rng.normal(13.0, 0.4), "room": rng.normal(23.5, 0.5)}


def ac_readings(df, sev, fault, noise, p):
    # low refrigerant is calibrated on the LBNL field unit (data/processed/ac_lbnl_anchors.json): at 40 % charge
    # loss suction pressure barely moves (-0.4 %), discharge pressure and compressor power fall ~3 %, supply
    # air is ~0.9 C warmer. The effects only become large near the end (low-pressure cut-out).
    s = lambda f: np.where(fault == f, sev, 0.0)
    lr, df_, cw, cf = s("low_refrigerant"), s("dirty_filter"), s("compressor_wear"), s("condenser_fan_failure")
    out = df.outdoor_c.to_numpy() - 28.0
    load = df.it_load.to_numpy() - 0.7
    pull = 1 - np.exp(-df.minutes_running.to_numpy() / 25.0)          # after a restart the room is warm
    suc = p["suc"] * (1 + 0.012 * out) * (1 + 0.15 * load) * (1 - 0.01 * lr - 0.75 * lr ** 4) * (1 - 0.30 * df_) * (1 + 0.08 * cw) * (1 + 0.05 * cf)
    dis = p["dis"] * (1 + 0.022 * out) * (1 + 0.08 * load) * (1 - 0.075 * lr) * (1 - 0.06 * df_) * (1 - 0.14 * cw) * (1 + 0.5 * cf)
    cur = p["cur"] * (1 + 0.018 * out) * (1 + 0.25 * load) * (1 - 0.075 * lr - 0.15 * lr ** 3) * (1 - 0.06 * df_) * (1 + 0.55 * cw) * (1 + 0.22 * cf)
    fan = p["fan"] * (1 + 0.004 * out) * (1 + 0.9 * cf)
    sup = p["sup"] + 1.5 * load + 0.08 * out + 2.0 * lr + 6.0 * lr ** 3 - 9.0 * df_ + 6.0 * cw + 3.0 * cf + 4.0 * (1 - pull)
    ret = p["room"] + 3.0 * load + 0.05 * out + 0.5 * lr + 2.0 * lr ** 3 + 2.0 * df_ + 2.5 * cw + 1.5 * cf + 3.0 * (1 - pull)
    return {"supply_c": sup + noise[0] * 0.25, "return_c": ret + noise[1] * 0.25, "comp_current_a": cur + noise[2] * 0.08,
            "suction_bar": suc + noise[3] * 0.08, "discharge_bar": dis + noise[4] * 0.25, "fan_current_a": fan + noise[5] * 0.01}


AC.update({"schedule": ac_schedule, "conditions_fn": ac_conditions, "params": ac_unit_params, "readings": ac_readings})


# ------------------------------------------------------------------ FAN-001 ----
FAN = {
    "key": "fan",
    "asset": {"id": "FAN-001", "name": "Ceiling Fans", "location": "NLT 450(A)",
              "model": "Thermocool 56-inch ceiling fan, about 75 W, 5 speeds"},
    "data_origin": "simulated",
    "origin_note": "Simulated ceiling-fan readings; vibration fault sizes follow the VBL-VA001 lab vibration data set",
    "units": 24, "days": 300, "seed": 31,
    "conditions": ["speed_setting", "ambient_c", "minutes_running"],
    "signals": {
        "current_a": {"label": "Motor current", "unit": "A"},
        "speed_rpm": {"label": "Speed", "unit": "rpm"},
        "motor_temp_c": {"label": "Motor temperature", "unit": "°C"},
        "vib_1x_mms": {"label": "Vibration at running speed", "unit": "mm/s"},
        "vib_hf_g": {"label": "High-frequency vibration", "unit": "g"},
    },
    "parts": {
        "motor": {"label": "Motor", "signals": ["current_a", "motor_temp_c", "speed_rpm"]},
        "blades": {"label": "Blades", "signals": ["vib_1x_mms"]},
        "bearings": {"label": "Bearings", "signals": ["vib_hf_g"]},
    },
    "faults": {
        "bearing_wear": {"label": "Bearing wear", "part": "bearings", "days": (30, 90), "shape": (1.6, 2.6),
                         "what": "dry / worn bearing: high-frequency vibration and heat rise",
                         "trip": ("vib_hf_g", ">", 0.24, 0.06), "task": "Fan Bearing Replacement"},
        "imbalance": {"label": "Imbalance", "part": "blades", "days": (15, 60), "shape": (1.3, 2.2),
                      "what": "bent or loose blade: wobble at running speed",
                      "trip": ("vib_1x_mms", ">", 3.5, 1.0), "task": "Blade Balancing / Tightening"},
        "motor_overheating": {"label": "Motor overheating", "part": "motor", "days": (10, 40), "shape": (1.4, 2.4),
                              "what": "failing capacitor / winding: slower, more current, hotter",
                              "trip": ("motor_temp_c", ">", 85.0, 50.0), "task": "Capacitor / Winding Check"},
    },
    "window_per_run": True,       # a fan starts cold every morning
    "baseline_rows": 240,
    "alarm_rows": 6,
    "short_rows": 6, "long_rows": 36,
}


def fan_schedule(rng, start, days, _real=None):
    rows = []
    for d in range(days):
        day = start + pd.Timedelta(days=d)
        if day.dayofweek >= 5 and rng.random() < 0.8:
            continue
        on, off = rng.uniform(7.5, 9.5), rng.uniform(15.5, 19.0)
        t = pd.date_range(day + pd.Timedelta(hours=on), day + pd.Timedelta(hours=off), freq="5min").round("5min")
        rows.append(pd.DataFrame({"time": t, "minutes_running": np.arange(1, len(t) + 1) * STEP_MIN}))
    return pd.concat(rows, ignore_index=True).drop_duplicates("time").reset_index(drop=True)


def fan_conditions(df, rng):
    ts = pd.DatetimeIndex(df.time)
    df["ambient_c"] = diurnal(ts, 29.0, 3.5) + rng.normal(0, 0.5, len(df))
    # speed knob: hotter -> faster; changes now and then during the day
    base = np.clip(np.round((df.ambient_c.to_numpy() - 22) / 3), 1, 5)
    change = rng.random(len(df)) < 0.04
    df["speed_setting"] = pd.Series(np.where(change, np.clip(base + rng.integers(-1, 2, len(df)), 1, 5), np.nan)).ffill().fillna(pd.Series(base)).to_numpy()
    return df


def fan_unit_params(rng, anchors):
    return {"cur": rng.normal(0.33, 0.015), "rpm": rng.normal(300, 8), "rise": rng.normal(16, 1.5),
            "v1": rng.normal(1.0, 0.1), "hf": rng.normal(0.06, 0.006)}


def fan_readings(df, sev, fault, noise, p):
    s = lambda f: np.where(fault == f, sev, 0.0)
    bw, im, mo = s("bearing_wear"), s("imbalance"), s("motor_overheating")
    k = df.speed_setting.to_numpy() / 5.0
    warm = 1 - np.exp(-df.minutes_running.to_numpy() / 30.0)
    rpm = p["rpm"] * (0.25 + 0.75 * k) * (1 - 0.30 * mo) * (1 - 0.04 * bw)
    cur = p["cur"] * (0.35 + 0.65 * k) * (1 + 0.35 * mo) * (1 + 0.06 * bw) * (1 + 0.03 * im)
    temp = df.ambient_c.to_numpy() + p["rise"] * (0.5 + 0.5 * k) * warm * (1 + 0.25 * bw) + 55 * mo * warm
    v1 = p["v1"] * (0.3 + 0.7 * k ** 2) * (1 + 3.5 * im) * (1 + 0.3 * bw)       # VBL: unbalance ~3-4x
    hf = p["hf"] * (0.6 + 0.4 * k) * (1 + 3.5 * bw) * (1 + 0.2 * im)            # VBL: bearing ~2-3x, spikier
    spikes = 1 + np.abs(noise[4]) * (0.06 + 0.5 * bw)
    return {"current_a": cur + noise[0] * 0.004, "speed_rpm": rpm + noise[1] * 2.0, "motor_temp_c": temp + noise[2] * 0.4,
            "vib_1x_mms": v1 * (1 + noise[3] * 0.05), "vib_hf_g": hf * spikes}


FAN.update({"schedule": fan_schedule, "conditions_fn": fan_conditions, "params": fan_unit_params, "readings": fan_readings})

SPECS = {"pump": PUMP, "ac": AC, "fan": FAN}
BY_ID = {s["asset"]["id"]: s for s in SPECS.values()}
