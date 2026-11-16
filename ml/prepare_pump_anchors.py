"""Real levels from the NeWater Pump 2 sensors, used to anchor the simulated pump.

Run: python ml/prepare_pump_anchors.py
Reads whatever vibration / temperature / pressure files are in data/external/water_pump_zenodo
(complete or partial downloads), matches them by minute to the running flag in
data/processed/pump_minutes.csv, and writes data/processed/pump_anchors.json with the
median while running and while stopped, and the documented failure-day comparison.
"""
import glob
import json
import os
import re

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "external", "water_pump_zenodo")
OUT = os.path.join(ROOT, "data", "processed", "pump_anchors.json")

FILES = {  # anchor name -> file name start (complete file preferred over a partial one)
    "vibration_x_mms": "Vibration Sensor - NeWater Pump 2 X-Axis Speed.csv",
    "vibration_y_mms": "Vibration Sensor - NeWater Pump 2 Y-Axis Speed.csv",
    "vibration_z_mms": "Vibration Sensor - NeWater Pump 2 Z-Axis Speed.csv",
    "sensor_temp_c": "Vibration Sensor - NeWater Pump 2 Temperature.csv",
    "incoming_pressure": "Pressure Sensor - NeWater Incoming Pump 2.csv",
    "outgoing_pressure": "Pressure Sensor - NeWater Outgoing Pump.csv",
}


def read(path):
    df = pd.read_csv(path, skiprows=1, on_bad_lines="skip", encoding="utf-8-sig")
    df.columns = ["time", "value"]
    df["time"] = pd.to_datetime(df.time, errors="coerce")
    df["value"] = pd.to_numeric(df.value.astype(str).str.extract(r"(-?[\d.]+)")[0], errors="coerce")
    return df.dropna()


def main():
    mins = pd.read_csv(os.path.join(ROOT, "data", "processed", "pump_minutes.csv"), parse_dates=["time"],
                       usecols=["time", "running", "pump_failure_day"])
    out = {"source": "Water Pump Dataset, Zenodo 13808085 (CC BY-SA 4.0), NeWater Pump 2", "signals": {}}
    for name, fname in FILES.items():
        cands = [p for p in glob.glob(os.path.join(SRC, glob.escape(fname) + "*")) if not p.endswith(".dl")]
        cands.sort(key=lambda p: (not p.endswith(".csv"), -os.path.getsize(p)))
        if not cands:
            print(f"{name:20s} missing")
            continue
        d = read(cands[0])
        d["time"] = d.time.dt.floor("min")
        d = d.groupby("time").value.mean().reset_index().merge(mins, on="time", how="inner")
        run, idle = d[d.running], d[~d.running]
        fail = run[run.pump_failure_day]
        out["signals"][name] = {
            "file": os.path.basename(cands[0]), "complete": cands[0].endswith(".csv"),
            "from": str(d.time.min()), "to": str(d.time.max()), "minutes_matched": int(len(d)),
            "running_median": round(float(run.value.median()), 3) if len(run) else None,
            "running_p95": round(float(run.value.quantile(0.95)), 3) if len(run) else None,
            "stopped_median": round(float(idle.value.median()), 3) if len(idle) else None,
            "failure_day_running_median": round(float(fail.value.median()), 3) if len(fail) else None,
        }
        print(f"{name:20s}", out["signals"][name])
    # Steady running vibration (Y axis, first 2 minutes of each run left out), split into the documented
    # failure period and the healthy months after it. Jul-Oct 2023 was already high (worn pump before the
    # documented failures), Nov-Dec 2023 is the healthy reference used for the simulated pump.
    y = os.path.join(SRC, "Vibration Sensor - NeWater Pump 2 Y-Axis Speed.csv")
    if os.path.exists(y):
        v = read(y)
        v["time"] = v.time.dt.floor("min")
        v = v.groupby("time").value.mean().reset_index()
        v["running"] = v.value >= 0.3
        start = (v.running & ~v.running.shift(fill_value=False)) | (v.time.diff() > pd.Timedelta(minutes=10))
        v["t0"] = v.time.where(start).ffill()
        st = v[v.running & ((v.time - v.t0) >= pd.Timedelta(minutes=2))].copy()
        fail_days = set(mins.loc[mins.pump_failure_day, "time"].dt.normalize())
        st["fail"] = st.time.dt.normalize().isin(fail_days)
        healthy = st[(st.time >= "2023-11-01") & ~st.fail]
        out["steady_vibration"] = {
            "healthy_nov_dec_2023_median": round(float(healthy.value.median()), 3),
            "failure_days_median": round(float(st[st.fail].value.median()), 3),
            "jul_oct_2023_non_failure_median": round(float(st[(st.time < "2023-11-01") & ~st.fail].value.median()), 3),
            "minutes": int(len(st)),
        }
        out["vibration_mms"] = out["steady_vibration"]["healthy_nov_dec_2023_median"]
        out["vibration_failure_ratio"] = round(out["steady_vibration"]["failure_days_median"] / out["vibration_mms"], 2)
        print("steady vibration:", out["steady_vibration"], "| failure / healthy =", out["vibration_failure_ratio"])
    with open(OUT, "w") as fh:
        json.dump(out, fh, indent=2)
    print("saved", OUT)


if __name__ == "__main__":
    main()
