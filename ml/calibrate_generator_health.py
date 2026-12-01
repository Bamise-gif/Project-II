"""Calibrate the GEN-001 part limits and test the health score and alerts.

Calibration uses 8 TRAINING generators (healthy rows only): the amber limit of each
reading is the 99.5th percentile of its healthy 30-minute deviation, the red limit is
twice that. Evaluation uses the 8 held-out TEST generators, never used for training or
calibration, and compares the new rules with the old score (100 - 18 x worst deviation,
anomaly below 80).

Writes ml/models/generator/health_settings.json (limits + evaluation).
"""
import json
import os
import sys
import time

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generator_health as H  # noqa: E402
import generator_split as SPLIT  # noqa: E402
import train_generator_twin as T  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL_DIR = os.path.join(ROOT, "ml", "models", "generator")
SIM = os.path.join(ROOT, "data", "processed", "generator_sim.csv.gz")
PCT, RED_FACTOR = 99.5, 2.0
BASELINE_ROWS = 288   # first 24 running hours of each generator = its own normal
ALARM_PROB, ALARM_ROWS = 0.6, 6


def score(df, twin, clf, feats):
    df = T.add_basic(df.sort_values(["unit", "time"]).reset_index(drop=True))
    df, f = T.residual_features(df, twin["models"], twin["resid_std"])
    assert f == feats
    df = df[df[feats].notna().all(axis=1)].copy()   # warm-up rows have no windows yet
    p = clf.predict_proba(df[feats])
    for k, c in enumerate(clf.classes_):
        df[f"p_{c}"] = p[:, k]
    return df


def episodes(df, flag):
    """Per fault episode: caught (flag fired after onset), days of warning before failure."""
    d = df.assign(flag=flag)
    d["ep"] = (d.fault_type.ne(d.fault_type.shift()) | d.unit.ne(d.unit.shift())).cumsum()
    out = []
    for _, e in d[d.fault_type != "none"].groupby("ep"):
        hit = e[e.flag]
        out.append({"unit": e.unit.iloc[0], "fault": e.fault_type.iloc[0], "caught": not hit.empty,
                    "warning_days": round(float(hit.days_to_failure.iloc[0]), 1) if not hit.empty else None})
    return pd.DataFrame(out)


def alert_starts_per_1000h(df, flag):
    h = df.assign(flag=flag)[df.fault_type == "none"]
    starts = h.flag & ~h.flag.groupby(h.unit).shift(fill_value=False)   # a latched alert carried into the next run is not new
    return round(1000 * starts.sum() / (len(h) * 5 / 60), 2)


def main():
    t0 = time.time()
    twin = joblib.load(os.path.join(MODEL_DIR, "twin.joblib"))
    cb = joblib.load(os.path.join(MODEL_DIR, "fault_classifier.joblib"))
    clf, feats = cb["model"], cb["features"]
    classes = list(clf.classes_)
    sim = pd.read_csv(SIM, parse_dates=["time"])
    split = SPLIT.get_generator_split(sim.unit.unique())
    SPLIT.print_split(split, SPLIT.check_split(split, sim.unit.unique()))
    test_units, calib_units = split["test"], split["calibration"]
    # the alert rule is NOT changed here: keep the deployed confirm_with_part setting from the existing file
    prev = H.load_settings() if os.path.exists(H.SETTINGS_PATH) else {}
    keep_rule = {"confirm_with_part": bool(prev.get("confirm_with_part", False))}
    print("alert rule kept from the existing health_settings.json:", keep_rule, flush=True)

    calib = score(sim[sim.unit.isin(calib_units)], twin, clf, feats)
    test = score(sim[sim.unit.isin(test_units)], twin, clf, feats)
    assert set(calib.unit.unique()) <= set(calib_units) and set(test.unit.unique()) <= set(test_units)
    print(f"scored calibration ({len(calib_units)} calibration units, not used for training) and test "
          f"({len(test_units)} unseen units) in {time.time() - t0:.0f}s")

    H.add_baseline_deviation(calib, BASELINE_ROWS)
    healthy = calib[calib.fault_type == "none"]
    limits = {}
    for s in T.SIGNALS:
        amber = float(np.percentile(healthy[f"d_{s}"].abs(), PCT))
        limits[s] = {"amber": round(amber, 2), "red": round(RED_FACTOR * amber, 2)}
    settings = {"limits": limits, "alarm_prob": ALARM_PROB, "alarm_rows": ALARM_ROWS, "clear_p_none": 0.9,
                "baseline_rows": BASELINE_ROWS, **keep_rule}
    print("limits (healthy spreads):", limits)

    test = H.add_health(test, settings, classes)
    old_health = 100 - (test[[f"z_{s}_30m" for s in T.SIGNALS]].abs().max(axis=1) * 18).clip(upper=100)
    old_anomaly = (old_health < 80) | (np.array(classes)[test[[f"p_{c}" for c in classes]].values.argmax(1)] != "none")

    h = test[test.fault_type == "none"]
    dev = test[(test.fault_type != "none") & (test.severity >= 0.5)]
    hours = len(h) * 5 / 60
    ev = {
        "test_units": list(map(str, test_units)), "calibration_units": list(map(str, calib_units)),
        "healthy_running_hours": round(hours),
        "old": {
            "healthy_rows_flagged": round(float(old_anomaly[test.fault_type == "none"].mean()), 4),
            "healthy_rows_health_below_80": round(float((old_health[test.fault_type == "none"] < 80).mean()), 4),
            "alerts_per_1000h_healthy": alert_starts_per_1000h(test, pd.Series(old_anomaly, index=test.index)),
        },
        "new": {
            "healthy_rows_flagged": round(float(h.alert.mean()), 4),
            "healthy_rows_health_below_80": round(float((h.health < 80).mean()), 4),
            "healthy_rows_health_below_50": round(float((h.health < 50).mean()), 4),
            "healthy_median_health": float(h.health.median()),
            "healthy_rows_all_green": round(float((h[[f"score_{p}" for p in H.PARTS]].min(axis=1) >= 99.5).mean() * (h.score_engine >= 90).mean()), 4),
            "alerts_per_1000h_healthy": alert_starts_per_1000h(test, test.alert),
            "developed_fault_rows_flagged": round(float(dev.alert.mean()), 3),
            "developed_fault_median_health": dev.groupby("fault_type").health.median().to_dict(),
        },
    }
    ep_new = SPLIT.warning_episodes(test, test.alert_state, named=True)     # the one warning-time definition
    ep_old = episodes(test, pd.Series(old_anomaly, index=test.index))
    ev["new"]["episodes_caught"] = f"{int(ep_new.caught.sum())}/{len(ep_new)}"
    ev["new"]["median_warning_days"] = float(ep_new.warning_days.median())
    ev["new"]["warning_definition"] = "days_to_failure at the first reading with the CORRECT alert (alert_state == fault type); median over caught test episodes"
    ev["new"]["episodes"] = ep_new.to_dict("records")
    ev["old"]["episodes_caught"] = f"{int(ep_old.caught.sum())}/{len(ep_old)}"
    # where the remaining healthy alerts come from
    ha = h[h.alert]
    ev["new"]["healthy_alert_sources"] = ha.alert_state.value_counts().to_dict()

    print(json.dumps(ev, indent=1, default=SPLIT.to_jsonable))
    settings["evaluation"] = ev
    settings["method"] = (f"deviation = 30-minute twin deviation minus the generator's own median over its first "
                          f"{BASELINE_ROWS} running readings; amber = {PCT}th percentile of healthy deviation on calibration units, red = "
                          f"{RED_FACTOR} x amber; alert = same fault p >= {ALARM_PROB} for {ALARM_ROWS * 5} min, "
                          f"or a part red for {ALARM_ROWS * 5} min")
    with open(H.SETTINGS_PATH, "w") as fh:
        json.dump(settings, fh, indent=2, default=SPLIT.to_jsonable)
    print(f"\nwrote {H.SETTINGS_PATH} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
