"""Remaining life for GEN-001, version 3: survival range + shutdown headroom.

Run it yourself in the VS Code terminal (from the project folder):
    python ml/train_generator_rul.py

WHY NOT ONE EXACT NUMBER
  Version 1 (a regression on 30-minute / 3-hour features) jumped around: 19.5 days, then
  4.8 days, with about half a day really left. Version 2 added multi-day features: steadier,
  but on unseen generators it still said about 6 days in the last 3 days before shutdown.
  The reason is in how shutdowns happen: a worn part trips the DSE shutdown on the day a
  heavy load or a hot afternoon pushes the reading over its limit. That day cannot be
  predicted, so we show a range and a warning instead of a single precise number.

WHAT IS SHOWN WHILE A FAULT ALERT IS ON
  1. Survival range: from past generators with the same fault, how long they lasted after
     their alert started. Given how long this alert has already been on, we take the
     remaining time of those that were still running:
        cautious = 10th percentile  -> "act within N days"
        typical  = median           -> "typically M days"
  2. Headroom rule: how much of the normal room before the shutdown limit is left
     (for example coolant: normal 82 C, shutdown 98 C, so 16 C of room). When less than
     a quarter is left, the part may trip at the next heavy load: "shutdown possible
     within 3 days, act now".

Training data: alerts on the 32 training generators. Test: the 8 held-out generators
(never used for training), same split as every other GEN-001 model.
Writes ml/models/generator/rul_survival.json (read by the model service).
Needs data/processed/generator_scored.pkl (made by the version 2 run, about 3 hours).
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generator_health as H  # noqa: E402
import generator_split as SPLIT  # noqa: E402
import train_generator_twin as T  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "processed", "generator_scored.pkl")
OUT = os.path.join(ROOT, "ml", "models", "generator", "rul_survival.json")


def step(n, text):
    print(f"\n=== Step {n}: {text} ===", flush=True)


def alert_rows(df):
    """Rows where the correct fault-type alert is on, with the time since that alert started."""
    a = df[(df.fault_type != "none") & df.days_to_failure.notna() & (df.alert_state.astype(str) == df.fault_type)].copy()
    a["episode"] = (a.fault_type.ne(a.fault_type.shift()) | a.unit.ne(a.unit.shift()) |
                    (a.time.diff() > pd.Timedelta(days=20))).cumsum()
    a["elapsed_days"] = (a.time - a.groupby("episode").time.transform("min")).dt.total_seconds() / 86400
    return a


def build_cache():
    """Score every simulated generator once (twin, classifier, health) and keep it in CACHE.
    Slow (about 3 hours on a laptop, mostly the rolling windows); later runs reuse the file."""
    import joblib
    from calibrate_generator_health import score
    model_dir = os.path.join(ROOT, "ml", "models", "generator")
    twin = joblib.load(os.path.join(model_dir, "twin.joblib"))
    cb = joblib.load(os.path.join(model_dir, "fault_classifier.joblib"))
    clf, feats = cb["model"], cb["features"]
    settings = H.load_settings()
    sim = pd.read_csv(os.path.join(ROOT, "data", "processed", "generator_sim.csv.gz"), parse_dates=["time"])
    parts, t0 = [], time.time()
    for k, (u, d) in enumerate(sim.groupby("unit")):
        parts.append(H.add_health(score(d, twin, clf, feats), settings, list(clf.classes_)))
        print(f"  scored {u} ({k + 1}/{sim.unit.nunique()}) {time.time() - t0:.0f}s", flush=True)
    df = pd.concat(parts, ignore_index=True)
    df.to_pickle(CACHE)
    return df


def main():
    t0 = time.time()
    step(1, "load the scored simulated fleet (40 generators, every reading already scored by the twin and classifier)")
    if os.path.exists(CACHE):
        df = pd.read_pickle(CACHE)
    else:
        print("no cache yet: scoring all 40 generators once (slow, about 3 hours; later runs take seconds)")
        df = build_cache()
    print(f"{len(df):,} readings from {df.unit.nunique()} generators")
    # alerts with the current rules in health_settings.json (the cache may hold an older rule)
    classes = sorted(c[2:] for c in df.columns if c.startswith("p_") and c[2:] in H.FAULT_PART or c == "p_none")
    df = H.add_health(df.sort_values(["unit", "time"]).reset_index(drop=True), H.load_settings(), classes)
    print("alerts recomputed with the current rules (confirm_with_part =", H.load_settings().get("confirm_with_part", False), ")")

    step(2, "split: 24 training, 8 calibration, 8 test generators (ml/generator_split.py)")
    split = SPLIT.get_generator_split(df.unit.unique())
    SPLIT.print_split(split, SPLIT.check_split(split, df.unit.unique()))
    train_units, test_units = set(split["train"]), set(split["test"])

    step(3, "find each alert on the training generators and how many days it lasted until shutdown")
    df["headroom"] = H.shutdown_headroom(df, df.fault_type)   # over every reading, as the live service does
    a = alert_rows(df)
    first = a.groupby("episode").agg(unit=("unit", "first"), fault=("fault_type", "first"),
                                     days=("days_to_failure", "first"), shutdown=("failure_event", "max"))
    train_eps = first[first.unit.isin(train_units)]          # survival table from the 24 TRAINING units only
    survival_check = SPLIT.assert_only_training(train_eps.unit, split, "survival-table source episodes")
    table = {f: sorted(round(float(x), 2) for x in g.days) for f, g in train_eps.groupby("fault")}
    print(train_eps.groupby("fault").days.describe()[["count", "min", "50%", "max"]].round(1).to_string())

    step(4, "test on the 8 unseen generators: does the shutdown come after the cautious date?")
    te = a[a.unit.isin(test_units)].copy()
    est = [H.survival_estimate(table, f, e) for f, e in zip(te.fault_type, te.elapsed_days)]
    te["cautious"], te["typical"] = [e["cautious"] for e in est], [e["typical"] for e in est]
    te["imminent"] = te.headroom < H.HEADROOM_IMMINENT
    te["shown_cautious"] = np.where(te.imminent, 0.0, te.cautious)   # "act now" when headroom is used up
    y = te.days_to_failure
    ev = {
        "test_alert_readings": int(len(te)),
        "test_alert_episodes": int(te.episode.nunique()),
        "shutdown_after_cautious_date": round(float((y >= te.shown_cautious).mean()), 3),
        "typical_mean_error_days": round(float((y - te.typical).abs().mean()), 2),
        "headroom_rule": {
            "share_of_last_3_days_flagged": round(float(te.imminent[y < 3].mean()), 3),
            "flags_that_were_within_3_days": round(float((y[te.imminent] < 3).mean()), 3),
            "flags_that_were_within_7_days": round(float((y[te.imminent] < 7).mean()), 3),
        },
        "by_true_days_left": {},
    }
    for lo, hi in ((0, 3), (3, 7), (7, 14), (14, 99)):
        s = te[(y >= lo) & (y < hi)]
        ev["by_true_days_left"][f"{lo}-{hi}"] = {
            "readings": int(len(s)), "cautious_shown_mean": round(float(s.shown_cautious.mean()), 1),
            "typical_mean": round(float(s.typical.mean()), 1),
            "shutdown_after_cautious_date": round(float((s.days_to_failure >= s.shown_cautious).mean()), 2)}
    print(json.dumps(ev, indent=2, default=SPLIT.to_jsonable))

    step(5, "save the survival table and the evaluation")
    out = {
        "method": "survival range from past alerts of the same fault + shutdown headroom rule",
        "data": "SIMULATED fleet (ml/simulate_generator.py); survival table from the 24 training generators; "
                "evaluated on the 8 test generators (calibration generators not used)",
        "split": split, "survival_source_check": survival_check,
        "alert_to_shutdown_days": table,
        "headroom_imminent": H.HEADROOM_IMMINENT,
        "evaluation_unseen_generators": ev,
        "earlier_versions": "v1/v2 regression models were tested and rejected: see docstring",
    }
    with open(OUT, "w") as fh:
        json.dump(out, fh, indent=2, default=SPLIT.to_jsonable)
    print(f"saved {OUT} in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
