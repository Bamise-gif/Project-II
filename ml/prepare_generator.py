"""Prepare the generator training data from the Marine Engine Fault dataset.

Source: BahooToroody et al. (2026), Marine Engine Fault Dataset v1.0, Zenodo,
https://doi.org/10.5281/zenodo.19857425, CC BY 4.0. Real test-bench measurements
from a Matsui MU323DGSC marine diesel engine with induced faults.

The zip is read directly (no extraction). Output: data/processed/generator.csv

Approach - "change from this machine's own normal":
The test engine is much larger than the Mikano SP-20, so raw values do not transfer.
Every scenario run starts healthy (Anomaly State = 0) at a fixed load before the fault
is introduced. Each channel is expressed as a z-score against that healthy start:
  dev = (value - healthy mean) / healthy spread
This is also how the deployed system will work: each generator learns its own
healthy baseline first, then watches for deviations.

Excluded and why:
  - Reference_Data.csv: a load programme with no fault segment (load keeps changing,
    so there is no single healthy baseline to compare against).
  - Injector_Nozzle files: anomalous from the first row (no healthy start to compare).
"""
import csv
import io
import os
import zipfile

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZIP = os.path.join(ROOT, "data", "external", "marine_engine_zenodo", "Marine_Engine_Fault_Data_v1.zip")
OUT_DIR = os.path.join(ROOT, "data", "processed")
PREFIX = "Marine_Engine_Fault_Data/"

# Source column -> our name. Only channels a genset controller or low-cost sensor could provide.
CHANNELS = {
    "Shaft Power": "load_kw",
    "Cooling Water Temp. Engine In": "coolant_temp_in_c",
    "Cooling Water Temp. Engine Out I": "coolant_temp_out_c",
    "LO Temp. Engine Out": "lube_oil_temp_c",
    "LO Circulating Pump Press.": "lube_oil_pressure_v",       # raw sensor voltage in the source
    "Sea Cooling Water Press.": "coolant_pump_pressure_v",     # raw voltage; outlet of the pump that cavitates
    "Fresh Cooling Water Press.": "coolant_circuit_pressure_v",
    "Compressor Filter Loss": "air_filter_dp_pa",              # pressure drop across the air filter
    "Fuel Flow": "fuel_flow_m3h",
}
EXHAUST = ["No.1 Exh.Gas Temp.", "No.2 Exh.Gas Temp.", "No.3 Exh.Gas Temp."]

FAULTS = {  # folder -> (label, can occur on a small non-turbocharged genset)
    "AF_Clogging": ("air_filter_clogging", True),
    "Pump_Cavitation": ("coolant_pump_cavitation", True),
    "AC_Fouling": ("charge_air_cooler_fouling", False),
    "Turbine_Degradation": ("turbocharger_degradation", False),
}
SMOOTH_ROWS = 15   # 15 rows x 2 s = 30 s rolling median
Z_CLIP = 50.0


def read_csv(zf, name):
    rows = list(csv.reader(io.StringIO(zf.read(name).decode("utf-8"))))
    return pd.DataFrame(rows[3:], columns=rows[0]).apply(pd.to_numeric, errors="coerce")


def main():
    zf = zipfile.ZipFile(ZIP)
    frames = []
    for name in sorted(zf.namelist()):
        folder = name[len(PREFIX):].split("/")[0]
        if folder not in FAULTS or not name.endswith(".csv"):
            continue
        label, applies = FAULTS[folder]
        raw = read_csv(zf, name)
        df = raw[list(CHANNELS)].rename(columns=CHANNELS)
        df["exhaust_temp_c"] = raw[EXHAUST].mean(axis=1)
        feats = list(df.columns)
        df[feats] = df[feats].rolling(SMOOTH_ROWS, min_periods=1).median()

        healthy = raw["Anomaly State"].values == 0
        base_mean = df.loc[healthy, feats].mean()
        base_std = df.loc[healthy, feats].std()
        # spread floor: 0.5 % of the healthy level, so near-constant channels do not explode
        base_std = np.maximum(base_std.fillna(0), base_mean.abs() * 0.005).replace(0, 1.0)
        for c in feats:
            if c == "load_kw":
                continue
            df[f"dev_{c}"] = ((df[c] - base_mean[c]) / base_std[c]).clip(-Z_CLIP, Z_CLIP)

        df["source_file"] = name[len(PREFIX):]
        df["t_sec"] = raw["Time_rel"].values
        df["fault_type"] = np.where(healthy, "none", label)
        df["applies_to_small_genset"] = applies
        df["nominal_load_pct"] = int(name.split("_")[-2])
        # position within the fault segment: 0 = fault just introduced, 1 = end of test
        seg = (~healthy).cumsum()
        df["fault_progress"] = np.where(healthy, np.nan, seg / max(seg.max(), 1))
        frames.append(df)

    data = pd.concat(frames, ignore_index=True)
    os.makedirs(OUT_DIR, exist_ok=True)
    data.to_csv(os.path.join(OUT_DIR, "generator.csv"), index=False)
    print(f"rows: {len(data):,} from {data.source_file.nunique()} runs")
    print(data.groupby("fault_type").size().rename("rows").to_string())
    missing = data.groupby("source_file")["air_filter_dp_pa"].apply(lambda s: s.isna().mean())
    print("runs without air-filter pressure drop recorded:", ", ".join(missing[missing > 0.9].index))
    print("wrote data/processed/generator.csv")


if __name__ == "__main__":
    main()
