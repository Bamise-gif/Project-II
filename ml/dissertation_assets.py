"""Dissertation Part 2.7: PUMP-001, AC-001 and FAN-001 results on their own test units, READ-ONLY.

Uses asset_pipeline.py's own functions and the SAVED models (ml/models/<asset>/model.joblib); nothing is
re-trained or changed. Re-scores the test units of data/processed/<asset>_aligned.csv.gz to get the
per-fault table, the per-reading confusion matrix and the twin error on healthy test readings.

Run in the VS Code terminal from the project folder:
    python ml/dissertation_assets.py      (writes ml/reports/dissertation_assets.json)
"""
import json
import os
import sys
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asset_pipeline as P  # noqa: E402
from asset_specs import SPECS  # noqa: E402
from generator_split import clean_nan, to_jsonable  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def split_as_pipeline(units):
    """The exact split code of asset_pipeline.main (step 3), repeated here to check the saved split."""
    units = sorted(units)
    perm = list(np.random.default_rng(0).permutation(units))
    n_test = max(2, len(units) // 4)
    return {"test": sorted(perm[:n_test]), "calibration": sorted(perm[n_test:2 * n_test]), "train": sorted(perm[2 * n_test:])}


def one(asset):
    t0 = time.time()
    spec = SPECS[asset]
    meta = json.load(open(os.path.join(ROOT, "ml", "models", asset, "metrics.json")))
    art = joblib.load(os.path.join(ROOT, "ml", "models", asset, "model.joblib"))
    df = pd.read_csv(os.path.join(ROOT, "data", "processed", f"{asset}_aligned.csv.gz"), parse_dates=["time"])
    sp = split_as_pipeline(df.unit.unique())
    saved = meta["split"]
    same = {k: sorted(map(str, sp[k])) == sorted(map(str, saved[k])) for k in ("train", "calibration", "test")}
    print(f"[{asset}] units {df.unit.nunique()} | split train {len(sp['train'])} / calibration {len(sp['calibration'])} / test {len(sp['test'])}"
          f" | matches saved metrics.json split: {same}", flush=True)
    assert all(same.values()), (asset, same)
    test = P.score(df[df.unit.isin(sp["test"])], spec, art)
    ev = P.evaluate(test, spec)
    saved_ev = meta["evaluation_test_units"]
    reproduced = {k: (ev[k], saved_ev.get(k)) for k in ("caught_right_type", "false_alerts_per_1000_h", "median_warning_days")}
    print(f"[{asset}] re-scored test units in {time.time() - t0:.0f}s | (now, saved): {reproduced}", flush=True)

    # per fault type
    eps = pd.DataFrame(ev["episodes"])
    per_fault = []
    for f, g in eps.groupby("fault"):
        per_fault.append({"fault": f, "episodes": int(len(g)), "caught_right_type": int(g.caught_right_type.sum()),
                          "caught_any_alert": int(g.caught_any_alert.sum()),
                          "median_warning_days": None if g.warning_days.dropna().empty else round(float(g.warning_days.median()), 1),
                          "missed_units": sorted(map(str, g[~g.caught_right_type].unit))})
    # per-reading confusion matrix (classifier argmax), same rows as the pipeline's macro F1
    lab = np.where(test.severity >= P.EARLY_SEVERITY, test.fault_type, "none")
    m = (test.ready & ((test.fault_type == "none") | (test.severity >= P.EARLY_SEVERITY))).to_numpy()
    classes = sorted(set(art["classes"]))
    cm = confusion_matrix(lab[m], test.pred.to_numpy()[m], labels=classes)
    pr, rc, f1, sup = precision_recall_fscore_support(lab[m], test.pred.to_numpy()[m], labels=classes, zero_division=0)
    per_class = {c: {"precision": round(float(pr[i]), 3), "recall": round(float(rc[i]), 3), "f1": round(float(f1[i]), 3), "support": int(sup[i])}
                 for i, c in enumerate(classes)}
    # twin error on healthy, ready test readings
    h = test[(test.fault_type == "none") & test.ready]
    twin = {}
    for s in spec["signals"]:
        err = (h[s] - h[f"exp_{s}"]).abs()
        twin[s] = {"mae": round(float(err.mean()), 4), "unit": spec["signals"][s]["unit"],
                   "healthy_spread_resid_std": round(float(art["resid_std"][s]), 4),
                   "mae_pct_of_healthy_spread": round(100 * float(err.mean()) / float(art["resid_std"][s]), 1),
                   "signal_std_on_healthy_test": round(float(h[s].std()), 4)}
    # healthy burden
    st = test.alert_state.astype(str)
    hs = st[h.index]
    starts = int(((hs != "none") & hs.ne(hs.groupby(h.unit).shift())).sum())
    part_cols = [f"score_{p}" for p in spec["parts"]]
    return {
        "split_method": "asset_pipeline.main step 3: np.random.default_rng(0).permutation(sorted units); first 25 % test, next 25 % calibration, rest train",
        "split": sp, "split_matches_saved": same,
        "fitted_on": {"twin": "healthy readings of TRAIN units only (80 % fit, 20 % residual spread)",
                      "classifier": "TRAIN units only", "part_limits": "healthy readings of CALIBRATION units",
                      "survival_table": "alerts on TRAIN + CALIBRATION units (score(df[unit in calib_u + train_u]))"},
        "hyperparameters": {"twin": "HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42)",
                            "classifier": "HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0, class_weight='balanced', random_state=42)",
                            "baseline_rows": spec["baseline_rows"], "alarm_rows": spec["alarm_rows"]},
        "reproduced_vs_saved": reproduced,
        "summary": {k: v for k, v in ev.items() if k != "episodes"},
        "per_fault": per_fault, "confusion_matrix": {"labels": classes, "rows_true_cols_predicted": cm.tolist()},
        "per_class": per_class, "twin_error_healthy_test": twin,
        "healthy_burden": {"healthy_test_readings": int(len(h)), "share_with_any_alert_pct": round(100 * float((hs != "none").mean()), 3),
                           "share_any_part_not_green_pct": round(100 * float((h[part_cols] < 100).any(axis=1).mean()), 3),
                           "false_alert_starts": starts, "healthy_running_hours": round(len(h) * 5 / 60, 1)},
        "episodes": ev["episodes"],
    }


def main():
    out = {}
    for asset in ("pump", "ac", "fan"):
        out[asset] = one(asset)
    path = os.path.join(ROOT, "ml", "reports", "dissertation_assets.json")
    with open(path, "w") as fh:
        json.dump(clean_nan(json.loads(json.dumps(out, default=to_jsonable))), fh, indent=2)
    print("saved", path)


if __name__ == "__main__":
    main()
