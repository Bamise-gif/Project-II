"""Build one aligned DSE dataset from both the real and simulated generator sources.

This is intentionally narrow: it does not change the existing model code. It only
creates a single clean table with common signal names, a common 5-minute interval,
real/sim labels, and anomaly/RUL fields where available.
"""

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REAL_PATH = ROOT / "data" / "processed" / "generator.csv"
SIM_PATH = ROOT / "data" / "processed" / "generator_sim.csv.gz"
OUT_PATH = ROOT / "data" / "processed" / "generator_dse_aligned.csv.gz"

COMMON_COLUMNS = [
    "data_origin",
    "run_id",
    "time",
    "load_kw",
    "coolant_c",
    "oil_bar",
    "oil_pressure_raw",
    "battery_v",
    "freq_hz",
    "voltage_v",
    "current_a",
    "anomaly_label",
    "rul_days",
]


def read_real_dataset(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    if "source_file" not in df.columns:
        raise ValueError(f"Real dataset missing source_file: {path}")
    if "t_sec" not in df.columns:
        raise ValueError(f"Real dataset missing t_sec: {path}")

    df = df.copy()
    df["run_id"] = df["source_file"].astype(str)
    df["time"] = pd.to_datetime("2025-01-01") + pd.to_timedelta(df["t_sec"], unit="s")
    df["data_origin"] = "real"

    # Keep raw DSE-like signals from the real source and map them into a common schema.
    df["load_kw"] = pd.to_numeric(df.get("load_kw", np.nan), errors="coerce")
    df["coolant_c"] = pd.to_numeric(df.get("coolant_temp_out_c", np.nan), errors="coerce")
    df["oil_pressure_raw"] = pd.to_numeric(df.get("lube_oil_pressure_v", np.nan), errors="coerce")
    df["battery_v"] = pd.to_numeric(df.get("battery_v", np.nan), errors="coerce")
    df["freq_hz"] = pd.to_numeric(df.get("freq_hz", np.nan), errors="coerce")
    df["voltage_v"] = pd.to_numeric(df.get("voltage_v", np.nan), errors="coerce")
    df["current_a"] = pd.to_numeric(df.get("current_a", np.nan), errors="coerce")

    # The real source has a fault label but no direct RUL target; keep it explicit.
    df["anomaly_label"] = df.get("fault_type", "none").fillna("none")
    df["rul_days"] = np.nan

    df["oil_bar"] = np.nan
    return df[["data_origin", "run_id", "time", "load_kw", "coolant_c", "oil_bar", "oil_pressure_raw",
               "battery_v", "freq_hz", "voltage_v", "current_a",
               "anomaly_label", "rul_days"]].sort_values(["run_id", "time"]).reset_index(drop=True)


def read_sim_dataset(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["time"])
    df = df.copy()
    df["run_id"] = df["unit"].astype(str)
    df["data_origin"] = "simulated"

    df["load_kw"] = (df["load_frac"] * 16.0).clip(0, 16)
    df["coolant_c"] = pd.to_numeric(df["coolant_c"], errors="coerce")
    df["oil_bar"] = pd.to_numeric(df["oil_bar"], errors="coerce")
    df["oil_pressure_raw"] = np.nan
    df["battery_v"] = pd.to_numeric(df["battery_v"], errors="coerce")
    df["freq_hz"] = pd.to_numeric(df["freq_hz"], errors="coerce")
    df["voltage_v"] = df[["v_l1", "v_l2", "v_l3"]].mean(axis=1)
    df["current_a"] = df[["i_l1", "i_l2", "i_l3"]].mean(axis=1)
    df["anomaly_label"] = df.get("fault_type", "none").fillna("none")
    df["rul_days"] = pd.to_numeric(df.get("days_to_failure", np.nan), errors="coerce")

    return df[["data_origin", "run_id", "time", "load_kw", "coolant_c", "oil_bar", "oil_pressure_raw",
               "battery_v", "freq_hz", "voltage_v", "current_a",
               "anomaly_label", "rul_days"]].sort_values(["run_id", "time"]).reset_index(drop=True)


def resample_by_run(df: pd.DataFrame, interval: str = "5min") -> pd.DataFrame:
    frames = []
    for _, g in df.groupby("run_id", sort=True):
        g = g.sort_values("time").copy()
        g["bin_time"] = g["time"].dt.floor(interval)

        bin_rows = []
        for bin_ts, chunk in g.groupby("bin_time", sort=True):
            chunk = chunk.copy()
            non_none = chunk[chunk["anomaly_label"].fillna("none").astype(str).str.lower() != "none"]
            if non_none.empty:
                label = "none"
            else:
                if "severity" in non_none.columns:
                    sev = pd.to_numeric(non_none["severity"], errors="coerce").fillna(0)
                else:
                    sev = pd.Series(0.0, index=non_none.index)
                max_sev = sev.max()
                label = non_none.loc[sev == max_sev, "anomaly_label"].mode().iloc[0]

            mean_rul = pd.to_numeric(chunk["rul_days"], errors="coerce").mean()
            bin_rows.append({
                "data_origin": g["data_origin"].iloc[0],
                "run_id": g["run_id"].iloc[0],
                "time": bin_ts,
                "load_kw": pd.to_numeric(chunk["load_kw"], errors="coerce").mean(),
                "coolant_c": pd.to_numeric(chunk["coolant_c"], errors="coerce").mean(),
                "oil_bar": pd.to_numeric(chunk["oil_bar"], errors="coerce").mean(),
                "oil_pressure_raw": pd.to_numeric(chunk["oil_pressure_raw"], errors="coerce").mean(),
                "battery_v": pd.to_numeric(chunk["battery_v"], errors="coerce").mean(),
                "freq_hz": pd.to_numeric(chunk["freq_hz"], errors="coerce").mean(),
                "voltage_v": pd.to_numeric(chunk["voltage_v"], errors="coerce").mean(),
                "current_a": pd.to_numeric(chunk["current_a"], errors="coerce").mean(),
                "anomaly_label": label,
                "rul_days": mean_rul,
            })

        if not bin_rows:
            continue
        frames.append(pd.DataFrame(bin_rows)[COMMON_COLUMNS].sort_values(["data_origin", "run_id", "time"]).reset_index(drop=True))

    if not frames:
        return pd.DataFrame(columns=COMMON_COLUMNS)

    out = pd.concat(frames, ignore_index=True)
    return out[COMMON_COLUMNS].sort_values(["data_origin", "run_id", "time"]).reset_index(drop=True)


def main():
    real = read_real_dataset(REAL_PATH)
    sim = read_sim_dataset(SIM_PATH)

    aligned = pd.concat([resample_by_run(real), resample_by_run(sim)], ignore_index=True)
    aligned.to_csv(OUT_PATH, index=False, compression="gzip")

    print(f"real rows loaded: {len(real):,}")
    print(f"sim rows loaded: {len(sim):,}")
    print(f"aligned rows written: {len(aligned):,}")
    print(f"common columns: {aligned.columns.tolist()}")
    print(aligned.groupby("data_origin").size().to_dict())
    print("RUL training scope: simulated runs only; real-source RUL is unavailable.")
    print("Oil signal note: real lube oil pressure is a raw sensor voltage (oil_pressure_raw), while the simulator stores oil_bar in bar.")
    print("Simulated load scale: load_frac * 16 kW, which matches the target SP-20 generator rating of 16 kW and is not off for the project generator.")
    print(aligned.head(3).to_dict(orient="records"))

    print("\nSample time series for three simulated runs:")
    sample_runs = aligned[aligned["data_origin"] == "simulated"]["run_id"].drop_duplicates().head(3)
    for run_id in sample_runs:
        run_rows = aligned[aligned["run_id"] == run_id][["time", "anomaly_label", "rul_days"]].sort_values("time")
        print(f"\nRUN: {run_id}")
        print(run_rows.head(12).to_string(index=False))


if __name__ == "__main__":
    main()
