"""Build and test the generator fault rules on data/processed/generator.csv.

Why rules instead of a trained classifier: the dataset has only 1-4 runs per fault,
and the same fault looks very different at different loads (coolant-pump cavitation
moves the pump pressure by about -20 healthy spreads at 85 % load but only about -2.6
at 60 % load). A classifier fitted on one run does not carry over. Rules calibrated on
healthy data only are honest to evaluate (every fault run is unseen) and each alert
names the reading that caused it, which is what a technician needs.

Method:
  - features are z-score deviations from the run's own healthy start (prepare_generator.py)
  - a 5-minute rolling mean is applied so short spikes do not raise alarms
  - each alarm limit is the 99.9th percentile of healthy calibration rows
  - calibration: healthy rows of all runs except the 60 % load runs
  - false alarms are measured on the healthy rows of the held-out 60 % load runs
Output: ml/models/generator/rules.json
"""
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "processed", "generator.csv")
OUT = os.path.join(ROOT, "ml", "models", "generator")
WINDOW_ROWS = 150          # 150 x 2 s = 5 minutes
HOLDOUT_SUFFIX = "_60_Load.csv"

READABLE = {
    "dev_coolant_temp_in_c": "coolant temperature (engine in)",
    "dev_coolant_temp_out_c": "coolant temperature (engine out)",
    "dev_lube_oil_temp_c": "lube oil temperature",
    "dev_lube_oil_pressure_v": "lube oil pressure",
    "dev_coolant_pump_pressure_v": "coolant pump pressure",
    "dev_coolant_circuit_pressure_v": "coolant circuit pressure",
    "dev_air_filter_dp_pa": "air filter pressure drop",
    "dev_exhaust_temp_c": "exhaust temperature",
}
# Specific fault rules: (feature, direction). Direction -1 means "lower than normal".
FAULT_RULES = {
    "air_filter_clogging": ("dev_air_filter_dp_pa", +1),
    "coolant_pump_cavitation": ("dev_coolant_pump_pressure_v", -1),
}


def main():
    df = pd.read_csv(DATA)
    feats = list(READABLE)
    df[feats] = df.groupby("source_file", group_keys=False)[feats].apply(
        lambda g: g.rolling(WINDOW_ROWS, min_periods=30).mean())
    df = df.dropna(subset=[f for f in feats if f != "dev_air_filter_dp_pa"])
    holdout = df.source_file.str.endswith(HOLDOUT_SUFFIX)
    healthy = df.fault_type == "none"
    calib = df[healthy & ~holdout]

    # --- alarm limits from healthy calibration data only ---
    # floor of 3 healthy spreads keeps the general alarm from firing on normal wander
    limits = {f: round(max(3.0, float(np.nanpercentile(calib[f].abs(), 99.9))), 2) for f in feats}

    # --- general alarm: any reading beyond its limit ---
    over = pd.DataFrame({f: df[f].abs() / limits[f] for f in feats})
    df["general_alarm"] = (over > 1).any(axis=1)
    df["general_cause"] = over.idxmax(axis=1).map(READABLE)

    # --- specific fault rules ---
    for fault, (f, sign) in FAULT_RULES.items():
        lim = round(float(np.nanpercentile((sign * calib[f]).clip(lower=0), 99.9)), 2)
        limits[f"{fault}_limit"] = lim
        df[f"alarm_{fault}"] = (sign * df[f]) > lim

    # --- evaluation ---
    report = {}
    h_out = df[healthy & holdout]
    report["false_alarm_rate_heldout_healthy"] = {
        "general": round(float(h_out.general_alarm.mean()), 4),
        **{k: round(float(h_out[f"alarm_{k}"].mean()), 4) for k in FAULT_RULES},
    }
    per_run = []
    for run, g in df[df.fault_type != "none"].groupby("source_file"):
        fault = g.fault_type.iloc[0]
        col = f"alarm_{fault}" if fault in FAULT_RULES else "general_alarm"
        first = g[g[col]]
        delay_min = None if first.empty else round(float((first.t_sec.iloc[0] - g.t_sec.iloc[0]) / 60), 1)
        late = g[g.fault_progress >= 0.5]
        per_run.append({
            "run": run.split("/")[-1], "fault": fault, "rule": "specific" if fault in FAULT_RULES else "general",
            "detected_share": round(float(g[col].mean()), 3),
            "detected_share_developed": round(float(late[col].mean()), 3),
            "general_alarm_share": round(float(g.general_alarm.mean()), 3),
            "minutes_to_first_alarm": delay_min,
            "most_common_cause": g.loc[g.general_alarm, "general_cause"].mode().iloc[0] if g.general_alarm.any() else None,
        })
    report["fault_runs"] = per_run

    print("alarm limits (in healthy spreads):", limits)
    print("\nfalse alarms on held-out healthy rows:", report["false_alarm_rate_heldout_healthy"])
    print("\nfault runs (every run is unseen: limits come from healthy data only)")
    print(pd.DataFrame(per_run).to_string(index=False))

    os.makedirs(OUT, exist_ok=True)
    for old in os.listdir(OUT):
        if old.endswith(".joblib"):
            os.remove(os.path.join(OUT, old))
    rules = {
        "equipment": "Main Generator (GEN-001, Mikano SP-20)",
        "data_source": "Marine Engine Fault Dataset v1.0, Zenodo, doi:10.5281/zenodo.19857425, CC BY 4.0. "
                       "Real test-bench data from a different (larger, marine) diesel engine.",
        "method": "alarm when the 5-minute mean deviation from the machine's own healthy baseline exceeds the limit; "
                  "limits are the 99.9th percentile of healthy calibration data, in units of healthy spread",
        "baseline_note": "on a real generator the healthy mean and spread of each reading are learned from its first days of normal running",
        "window_minutes": 5,
        "limits": limits,
        "fault_rules": {k: {"reading": READABLE[f], "feature": f, "direction": "above" if s > 0 else "below"} for k, (f, s) in FAULT_RULES.items()},
        "readings": READABLE,
        "not_covered": ["injector_clogging (no healthy start in its runs)",
                        "vibration and electrical output (not in the dataset; to be generated)"],
        "evaluation": report,
    }
    with open(os.path.join(OUT, "rules.json"), "w") as fh:
        json.dump(rules, fh, indent=2)
    stale = os.path.join(OUT, "metadata.json")
    if os.path.exists(stale):
        os.remove(stale)
    print("\nsaved ml/models/generator/rules.json")


if __name__ == "__main__":
    main()
