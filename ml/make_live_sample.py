"""Make upload-ready CSV files in the live-readings format.

Run: python ml/make_live_sample.py
Writes data/live_samples/pump_real_newater_pump2.csv: REAL readings from the university Water Pump
Dataset (Zenodo 13808085, NeWater Pump 2): vibration speed (Y axis, mm/s) and sensor temperature,
matched by minute, July - December 2023. Upload it on the PUMP-001 page to test the live path with
real data, or use it as the template for your own sensor files:
    time,vibration_mms,temperature_c
"""
import glob
import os

import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "external", "water_pump_zenodo")
OUT = os.path.join(ROOT, "data", "live_samples")


def read(prefix):
    path = sorted(glob.glob(os.path.join(SRC, glob.escape(prefix) + "*")), key=lambda p: (not p.endswith(".csv"), -os.path.getsize(p)))
    path = [p for p in path if not p.endswith(".dl")][0]
    d = pd.read_csv(path, skiprows=1, on_bad_lines="skip", encoding="utf-8-sig")
    d.columns = ["time", "value"]
    d["time"] = pd.to_datetime(d.time, errors="coerce").dt.floor("min")
    d["value"] = pd.to_numeric(d.value.astype(str).str.extract(r"(-?[\d.]+)")[0], errors="coerce")
    return d.dropna().groupby("time").value.mean(), os.path.basename(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    vib, vf = read("Vibration Sensor - NeWater Pump 2 Y-Axis Speed.csv")
    tmp, tf = read("Vibration Sensor - NeWater Pump 2 Temperature.csv")
    df = pd.concat({"vibration_mms": vib, "temperature_c": tmp}, axis=1).dropna().reset_index()
    p = os.path.join(OUT, "pump_real_newater_pump2.csv")
    df.to_csv(p, index=False, date_format="%Y-%m-%d %H:%M:%S")
    print(f"saved {p}: {len(df):,} real readings, {df.time.min()} to {df.time.max()} (from {vf} and {tf})")
    print(f"running minutes (vibration >= 0.3 mm/s): {(df.vibration_mms >= 0.3).sum():,}")


if __name__ == "__main__":
    main()
