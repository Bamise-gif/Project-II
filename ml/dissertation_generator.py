"""Dissertation Part 2.1-2.6: GEN-001 results on the 8 TEST generators of the strict 24/8/8 split. READ-ONLY.

Reads what the retrain wrote (models, health_settings.json, rul_survival.json, generator_evaluation.json) and
data/processed/generator_scored.pkl (every reading scored by the new twin + classifier). Nothing is fitted
or tuned here; the alert-rule ablation only switches parts of the existing rule on or off.

Run in the VS Code terminal from the project folder, AFTER the five generator scripts:
    python ml/dissertation_generator.py      (writes ml/reports/dissertation_generator.json)
"""
import json
import os
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_fscore_support

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generator_health as H  # noqa: E402
import generator_split as SPLIT  # noqa: E402
import train_generator_twin as T  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, "ml", "models", "generator")
CLASSES = ["avr_voltage", "charging_alternator", "cooling_system", "fuel_system", "lubrication", "none"]


def latch(df, confirmed, settings):
    """The deployed latch (generator_health.add_health): a confirmed alert stays on until p_none >= clear and health >= 80."""
    cleared = (df["p_none"] >= settings.get("clear_p_none", 0.9)) & (df["health"] >= H.STATUS_LIMITS["healthy"])
    c = pd.Series(confirmed, index=df.index).replace("none", None)
    event = pd.Series(np.where(c.notna(), c, np.where(cleared, "none", None)), index=df.index)
    return event.groupby(df["unit"]).ffill().fillna("none").astype(str)


def rule_result(df, state):
    """faults caught (correct type), median warning (the one definition), false alert starts per 1,000 h."""
    healthy = df[df.fault_type == "none"]
    hs = state[healthy.index]
    starts = (hs != "none") & hs.ne(hs.groupby(healthy.unit).shift())
    hours = len(healthy) * 5 / 60
    eps = SPLIT.warning_episodes(df, state, named=True)
    return {"faults_caught": f"{int(eps.caught.sum())}/{len(eps)}",
            "median_warning_days": None if eps.warning_days.dropna().empty else round(float(eps.warning_days.median()), 2),
            "false_alerts_per_1000_h": round(1000 * float(starts.sum()) / hours, 3),
            "false_alert_starts": int(starts.sum()), "healthy_running_hours": round(hours, 1)}, eps


def main():
    settings = H.load_settings()
    twin = joblib.load(os.path.join(MODEL_DIR, "twin.joblib"))
    df = pd.read_pickle(os.path.join(ROOT, "data", "processed", "generator_scored.pkl")).sort_values(["unit", "time"]).reset_index(drop=True)
    split = SPLIT.get_generator_split(df.unit.unique())
    SPLIT.print_split(split, SPLIT.check_split(split, df.unit.unique()))
    test = df[df.unit.isin(split["test"])].reset_index(drop=True)
    out = {"split": split, "settings_used": {k: v for k, v in settings.items() if k != "evaluation"}}

    # 2.1 twin error on healthy test rows (actual - expected = z * resid_std)
    h = test[test.fault_type == "none"]
    out["twin_error_healthy_test"] = {}
    for s in T.SIGNALS:
        err = (h[f"z_{s}"] * twin["resid_std"][s]).abs()
        out["twin_error_healthy_test"][s] = {
            "mae": round(float(err.mean()), 4), "healthy_spread_resid_std": round(float(twin["resid_std"][s]), 4),
            "mae_pct_of_healthy_spread": round(100 * float(err.mean()) / float(twin["resid_std"][s]), 1),
            "signal_std_on_healthy_test": round(float(h[s].std()), 4), "healthy_test_readings": int(err.notna().sum())}

    # recompute health and alerts with the current (deployed) settings, as every evaluation script does
    test = H.add_health(test, settings, CLASSES)
    h = test[test.fault_type == "none"]

    # 2.2 healthy-reading false-alert burden
    st = test.alert_state.astype(str)
    hs = st[h.index]
    not_green = pd.concat([(h[f"score_{p}"] < 99.5) for p in H.PARTS] + [(h["score_engine"] < 90)], axis=1).any(axis=1)
    starts = (hs != "none") & hs.ne(hs.groupby(h.unit).shift())
    out["healthy_burden"] = {"healthy_test_readings": int(len(h)), "share_with_any_alert_pct": round(100 * float((hs != "none").mean()), 3),
                             "share_any_part_not_green_pct": round(100 * float(not_green.mean()), 3),
                             "not_green_definition": "part score < 99.5 (cooling, oil, alternator, battery) or engine score < 90 (generator_health.part_colour)",
                             "false_alert_starts": int(starts.sum()), "healthy_running_hours": round(len(h) * 5 / 60, 1)}

    # 2.3 alert-rule ablation (same classifier, same scored readings)
    ab = {}
    s_a = H.add_health(test.copy(), dict(settings, confirm_with_part=False), CLASSES)           # classifier only
    ab["A_classifier_only (p>=0.6 for 6 rows)"] = rule_result(s_a, latch(s_a, s_a.fault_alert, settings))[0]
    s_b = H.add_health(test.copy(), dict(settings, confirm_with_part=True), CLASSES)            # + own part agrees
    ab["B_classifier + 6 rows + own part outside range"] = rule_result(s_b, latch(s_b, s_b.fault_alert, settings))[0]
    ab["C_B + part red for 30 min (deployed if confirm_with_part=True)"] = rule_result(s_b, s_b.alert_state.astype(str))[0]
    out["alert_rule_ablation"] = ab
    out["deployed_rule"] = "C" if settings.get("confirm_with_part") else "classifier-only + part red for 30 min"

    # 2.4 per fault type (deployed rule) + per-class precision / recall (classifier argmax, readings)
    res, eps = rule_result(test, st)
    out["deployed_rule_result"] = res
    per_fault = []
    for f, g in eps.groupby("fault"):
        per_fault.append({"fault": f, "episodes": int(len(g)), "caught": int(g.caught.sum()),
                          "median_warning_days": None if g.warning_days.dropna().empty else round(float(g.warning_days.median()), 2),
                          "missed_units": sorted(g[~g.caught].unit)})
    out["per_fault"] = per_fault
    out["episodes"] = eps.to_dict("records")
    m = (test.fault_type == "none") | (test.severity >= T.EARLY_SEVERITY)
    lab = np.where(test.severity >= T.EARLY_SEVERITY, test.fault_type, "none")[m.to_numpy()]
    pred = np.array(CLASSES)[np.nan_to_num(test[[f"p_{c}" for c in CLASSES]].to_numpy()).argmax(1)][m.to_numpy()]
    pr, rc, f1, sup = precision_recall_fscore_support(lab, pred, labels=CLASSES, zero_division=0)
    out["per_class_readings"] = {c: {"precision": round(float(pr[i]), 3), "recall": round(float(rc[i]), 3),
                                     "f1": round(float(f1[i]), 3), "support": int(sup[i])} for i, c in enumerate(CLASSES)}

    # 2.5 "act within" coverage per fault type (survival table from rul_survival.json, headroom rule as deployed)
    table = json.load(open(os.path.join(MODEL_DIR, "rul_survival.json")))["alert_to_shutdown_days"]
    full = H.add_health(df.copy(), settings, CLASSES)                     # headroom over every reading, as the RUL script does
    full["headroom"] = H.shutdown_headroom(full, full.fault_type)
    import train_generator_rul as R
    a = R.alert_rows(full)
    te = a[a.unit.isin(split["test"])].copy()
    est = [H.survival_estimate(table, f, e) for f, e in zip(te.fault_type, te.elapsed_days)]
    te["cautious"] = [e["cautious"] for e in est]
    te["shown"] = np.where(te.headroom < H.HEADROOM_IMMINENT, 0.0, te.cautious)
    te["held"] = te.days_to_failure >= te.shown
    out["act_within_coverage"] = {"overall_pct": round(100 * float(te.held.mean()), 1), "alert_readings": int(len(te)),
                                  "per_fault_pct": {f: round(100 * float(g.held.mean()), 1) for f, g in te.groupby("fault_type")},
                                  "per_fault_readings": {f: int(len(g)) for f, g in te.groupby("fault_type")}}

    # 2.6 Isolation Forest baseline: as written by evaluate_generator.py (fitted on the 24 training units)
    ev = json.load(open(os.path.join(ROOT, "ml", "reports", "generator_evaluation.json")))
    out["isolation_forest_and_ours_from_generator_evaluation_json"] = {k: ev[k] for k in ("anomaly_per_reading", "anomaly_per_episode", "remaining_life_hours")}
    for k in out["isolation_forest_and_ours_from_generator_evaluation_json"]["anomaly_per_episode"].values():
        k.pop("episodes", None)

    path = os.path.join(ROOT, "ml", "reports", "dissertation_generator.json")
    with open(path, "w") as fh:
        json.dump(SPLIT.clean_nan(json.loads(json.dumps(out, default=SPLIT.to_jsonable))), fh, indent=2)
    print(json.dumps({k: v for k, v in out.items() if k not in ("episodes", "split")}, indent=1, default=SPLIT.to_jsonable)[:6000])
    print("saved", path)


if __name__ == "__main__":
    main()
