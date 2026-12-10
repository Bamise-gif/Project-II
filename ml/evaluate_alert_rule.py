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
import generator_split as SPLIT  # noqa: E402
import train_generator_twin as T  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLASSES = ["avr_voltage", "charging_alternator", "cooling_system", "fuel_system", "lubrication", "none"]


def evaluate(df):
    st = df.alert_state.astype(str)
    healthy = df[df.fault_type == "none"]
    hs = st[healthy.index]
    started = (hs != "none") & (hs.ne(hs.groupby(healthy.unit).shift()))
    hours = len(healthy) * 5 / 60
    eps = SPLIT.warning_episodes(df, st, named=True)     # the one warning-time definition
    return {
        "false_alerts_per_1000_h": round(1000 * started.sum() / hours, 2),
        "false_alert_starts": int(started.sum()), "healthy_running_hours": round(hours, 1),
        "healthy_readings_with_alert": f"{(hs != 'none').mean():.2%}",
        "faults_caught_right_type": f"{int(eps.caught.sum())}/{len(eps)}",
        "median_warning_days": round(float(eps.warning_days.median()), 1),
    }


def main():
    print("Step 1: load the scored fleet and keep the 8 unseen test generators", flush=True)
    df = pd.read_pickle(os.path.join(ROOT, "data", "processed", "generator_scored.pkl"))
    split = SPLIT.get_generator_split(df.unit.unique())
    SPLIT.print_split(split, SPLIT.check_split(split, df.unit.unique()))
    test_units = set(split["test"])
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
    out = os.path.join(ROOT, "ml", "reports", "generator_alert_rule.json")
    with open(out, "w") as fh:
        json.dump({"test_units": split["test"], "settings_confirm_with_part": bool(settings.get("confirm_with_part", False)),
                   "results": results, "warning_definition": "first CORRECT alert to shutdown, median over caught test episodes"},
                  fh, indent=2, default=SPLIT.to_jsonable)
    print("saved", out)
    if "--save" in sys.argv and better:
        settings["confirm_with_part"] = True
        settings.setdefault("evaluation_confirm_with_part", {}).update(results)
        with open(H.SETTINGS_PATH, "w") as fh:
            json.dump(settings, fh, indent=2)
        print("switched on in", H.SETTINGS_PATH)


if __name__ == "__main__":
    main()
