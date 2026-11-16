"""Compare the alert rule with and without "the fault's own part must agree" on the 8 unseen generators.

Run in the VS Code terminal from the project folder:
    python ml/evaluate_alert_rule.py
Optional: python ml/evaluate_alert_rule.py --save   (switches the new rule on in health_settings.json if it is better)

Needs data/processed/generator_scored.pkl (made by the remaining-life training).
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generator_health as H  # noqa: E402
import train_generator_twin as T  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLASSES = ["avr_voltage", "charging_alternator", "cooling_system", "fuel_system", "lubrication", "none"]


def evaluate(df):
    st = df.alert_state.astype(str)
    healthy = df[df.fault_type == "none"]
    hs = st[healthy.index]
    started = (hs != "none") & (hs.ne(hs.groupby(healthy.unit).shift()))
    hours = len(healthy) * 5 / 60
    ep = (df.fault_type.ne(df.fault_type.shift()) | df.unit.ne(df.unit.shift())).cumsum()
    eps = []
    for _, e in df[df.fault_type != "none"].groupby(ep[df.fault_type != "none"]):
        hit = e[st[e.index] == e.fault_type.iloc[0]]
        eps.append({"caught": not hit.empty, "warning_days": float(hit.days_to_failure.iloc[0]) if not hit.empty else np.nan})
    eps = pd.DataFrame(eps)
    return {
        "false_alerts_per_1000_h": round(1000 * started.sum() / hours, 2),
        "healthy_readings_with_alert": f"{(hs != 'none').mean():.2%}",
        "faults_caught_right_type": f"{int(eps.caught.sum())}/{len(eps)}",
        "median_warning_days": round(float(eps.warning_days.median()), 1),
    }


def main():
    print("Step 1: load the scored fleet and keep the 8 unseen test generators", flush=True)
    df = pd.read_pickle(os.path.join(ROOT, "data", "processed", "generator_scored.pkl"))
    units = sorted(df.unit.unique())
    test_units = set(np.random.default_rng(0).choice(units, T.N_TEST_UNITS, replace=False))
    base = df[df.unit.isin(test_units)].sort_values(["unit", "time"]).reset_index(drop=True)
    settings = H.load_settings()
    results = {}
    for name, flag in (("current rule", False), ("part must agree", True)):
        print(f"Step 2: recompute health and alerts with the {name!r}...", flush=True)
        s = dict(settings, confirm_with_part=flag)
        out = H.add_health(base.copy(), s, CLASSES)
        results[name] = evaluate(out)
        print("  ", results[name])
    print("\nResult on the 8 unseen generators:")
    print(pd.DataFrame(results).to_string())
    old, new = results["current rule"], results["part must agree"]
    better = (new["faults_caught_right_type"] == old["faults_caught_right_type"]
              and new["false_alerts_per_1000_h"] < old["false_alerts_per_1000_h"])
    print("\nnew rule is better (fewer false alerts, same faults caught):", better)
    if "--save" in sys.argv and better:
        settings["confirm_with_part"] = True
        settings.setdefault("evaluation_confirm_with_part", {}).update(results)
        with open(H.SETTINGS_PATH, "w") as fh:
            json.dump(settings, fh, indent=2)
        print("switched on in", H.SETTINGS_PATH)


if __name__ == "__main__":
    main()
