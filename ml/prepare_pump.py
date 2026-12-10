"""Prepare the water-pump data from the university water-supply dataset.

Source: "Water Pump Dataset for a Water Supply System", Zenodo,
https://doi.org/10.5281/zenodo.13808085, CC BY-SA 4.0. Real field data, one reading
per minute, July 2023 - June 2024. We use NeWater (non-potable) Pump 2.

Inputs (data/external/water_pump_zenodo/): current and power are required; vibration
speed (X/Y/Z), sensor temperature, incoming pressure and tank level are added when present.

Outputs (data/processed/):
  pump_minutes.csv - one row per minute with readings, running flag and event labels
  pump_runs.csv    - one row per pump run (start, duration, current, vibration, ...)
  pump_days.csv    - one row per day with run statistics and event labels

Notes on the source data:
  - Files start with an Excel "sep=," line; values carry units ("0.29 A"); dates are
    YYYY-MM-DD (the description says DD/MM/YYYY).
  - Power reads about 3 per phase while the pump draws about 14.7 A, which only fits
    if those values are kW although labelled W. Power is kept as recorded and not used
    for modelling; current is used instead.
  - 97-day recording gap from 2023-12-07 to 2024-03-13.
  - Event dates come from the dataset description. They are day-level and do not say
    which of the two NeWater pumps failed.
  - June 2024 has far more running time than any other month and no documented event;
    it is flagged and kept out of the "normal" reference.
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "external", "water_pump_zenodo")
OUT = os.path.join(ROOT, "data", "processed")
RUN_CURRENT_A = 5.0  # mean phase current above this = pump running (idle about 0.3 A, running about 14.7 A)

FILES = {  # file name -> {source column: our column}
    "Current Sensor - NeWater Pump 2.csv": {"power.i1": "current_l1_a", "power.i2": "current_l2_a", "power.i3": "current_l3_a"},
    "Power Sensor - NeWater Pump 2.csv": {"power.p1": "power_l1_raw", "power.p2": "power_l2_raw", "power.p3": "power_l3_raw"},
    "Vibration Sensor - NeWater Pump 2 X-Axis Speed.csv": {"*": "vib_x_mm_s"},
    "Vibration Sensor - NeWater Pump 2 Y-Axis Speed.csv": {"*": "vib_y_mm_s"},
    "Vibration Sensor - NeWater Pump 2 Z-Axis Speed.csv": {"*": "vib_z_mm_s"},
    "Vibration Sensor - NeWater Pump 2 Temperature.csv": {"*": "sensor_temp_c"},
    "Pressure Sensor - NeWater Incoming Pump 2.csv": {"*": "inlet_pressure_bar"},
    "Water Level Sensor - NeWater Tank.csv": {"*": "tank_level_mm"},
}
REQUIRED = list(FILES)[:2]

PUMP_FAILURE_DAYS = (["2023-08-06"] * 0
                     + [f"2023-09-{d:02d}" for d in (8, 11, 12, 13, 18, 20, 21, 22, 23, 25, 26, 27, 28, 29, 30)]
                     + [f"2023-10-{d:02d}" for d in (1, 2, 3, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 30)]
                     + ["2024-03-13"])
LATE_START_DAYS = (["2023-08-06"]
                   + [f"2023-09-{d:02d}" for d in (10, 11, 12, 13, 14, 17, 19, 20, 21, 22, 23, 25, 26, 27, 28, 29, 30)]
                   + [f"2023-10-{d:02d}" for d in (2, 3, 4, 5, 7, 8, 9, 10, 11, 12, 16, 17, 18, 19, 20, 23, 24, 25, 26)])


def load(name, mapping):
    df = pd.read_csv(os.path.join(SRC, name), skiprows=1, encoding="utf-8-sig")
    df["Time"] = pd.to_datetime(df["Time"], format="%Y-%m-%d %H:%M:%S", errors="coerce")
    df = df.dropna(subset=["Time"]).drop_duplicates("Time").set_index("Time")
    if "*" in mapping:  # single-value files: take the only data column
        df = df.iloc[:, :1]
        df.columns = [mapping["*"]]
    else:
        df = df[list(mapping)].rename(columns=mapping)
    for c in df.columns:
        df[c] = pd.to_numeric(df[c].astype(str).str.extract(r"(-?\d+(?:\.\d+)?)")[0], errors="coerce")
    return df


def main():
    present = [n for n in FILES if os.path.exists(os.path.join(SRC, n))]
    missing = [n for n in FILES if n not in present]
    for n in REQUIRED:
        if n not in present:
            raise SystemExit(f"required file missing: {n}")
    m = pd.concat([load(n, FILES[n]) for n in present], axis=1).sort_index()
    m = m[m[["current_l1_a", "current_l2_a", "current_l3_a"]].notna().all(axis=1)]

    m["current_a"] = m[["current_l1_a", "current_l2_a", "current_l3_a"]].mean(axis=1)
    m["current_imbalance"] = (m[["current_l1_a", "current_l2_a", "current_l3_a"]].max(axis=1)
                              - m[["current_l1_a", "current_l2_a", "current_l3_a"]].min(axis=1)) / m.current_a.clip(lower=0.01)
    if {"vib_x_mm_s", "vib_y_mm_s", "vib_z_mm_s"} <= set(m.columns):
        m["vibration_mm_s"] = np.sqrt(m.vib_x_mm_s ** 2 + m.vib_y_mm_s ** 2 + m.vib_z_mm_s ** 2)
    m["running"] = m.current_a > RUN_CURRENT_A

    day = m.index.normalize()
    m["pump_failure_day"] = day.isin(pd.to_datetime(PUMP_FAILURE_DAYS))
    m["late_start_day"] = day.isin(pd.to_datetime(LATE_START_DAYS))
    m["unexplained_june_2024"] = (m.index >= "2024-06-01") & (m.index < "2024-07-01")
    m["gap_before_min"] = m.index.to_series().diff().dt.total_seconds().div(60).values

    # ---- runs ----
    run_id = (m.running != m.running.shift()).cumsum()
    m["run_id"] = np.where(m.running, run_id, np.nan)
    agg = {"start": ("current_a", lambda s: s.index[0]), "end": ("current_a", lambda s: s.index[-1]),
           "minutes": ("current_a", "size"), "current_a": ("current_a", "mean"),
           "current_max_a": ("current_a", "max"), "current_imbalance": ("current_imbalance", "mean")}
    for c in ("vibration_mm_s", "sensor_temp_c", "inlet_pressure_bar"):
        if c in m.columns:
            agg[c] = (c, "mean")
    runs = m[m.running].groupby("run_id").agg(**agg).reset_index(drop=True)
    runs["minutes_since_prev_run"] = (runs.start - runs.end.shift()).dt.total_seconds().div(60)
    # a run is only trustworthy if no recording gap cut it
    runs["cut_by_gap"] = [bool((m.loc[s:e, "gap_before_min"] > 2).any()) for s, e in zip(runs.start, runs.end)]
    rd = runs.start.dt.normalize()
    runs["pump_failure_day"] = rd.isin(pd.to_datetime(PUMP_FAILURE_DAYS))
    runs["late_start_day"] = rd.isin(pd.to_datetime(LATE_START_DAYS))
    runs["unexplained_june_2024"] = (runs.start >= "2024-06-01") & (runs.start < "2024-07-01")

    # ---- days ----
    days = runs.assign(day=rd).groupby("day").agg(
        runs=("minutes", "size"), run_minutes=("minutes", "sum"), shortest_run=("minutes", "min"),
        median_run=("minutes", "median"), short_runs=("minutes", lambda s: int((s < 5).sum())),
        current_a=("current_a", "mean"))
    days["pump_failure_day"] = days.index.isin(pd.to_datetime(PUMP_FAILURE_DAYS))
    days["late_start_day"] = days.index.isin(pd.to_datetime(LATE_START_DAYS))
    days["unexplained_june_2024"] = (days.index >= "2024-06-01") & (days.index < "2024-07-01")

    os.makedirs(OUT, exist_ok=True)
    m.drop(columns=["run_id"]).to_csv(os.path.join(OUT, "pump_minutes.csv"), index_label="time")
    runs.to_csv(os.path.join(OUT, "pump_runs.csv"), index=False)
    days.to_csv(os.path.join(OUT, "pump_days.csv"), index_label="day")

    print(f"files used: {len(present)} of {len(FILES)}" + (f" (missing: {', '.join(missing)})" if missing else ""))
    print(f"minutes: {len(m):,}  {m.index.min()} -> {m.index.max()}  running {m.running.mean():.1%}")
    print(f"runs: {len(runs)} ({int(runs.cut_by_gap.sum())} cut by recording gaps)  days with running: {len(days)}")
    print(f"labelled days among running days: pump failure {int(days.pump_failure_day.sum())}, late start {int(days.late_start_day.sum())}")
    print("wrote pump_minutes.csv, pump_runs.csv, pump_days.csv")


if __name__ == "__main__":
    main()
