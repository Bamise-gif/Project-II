"""GEN-001 evaluation report (PRD "Evaluation"): our model vs a simple baseline, on the test set only.

Run in the VS Code terminal from the project folder:
    python ml/evaluate_generator.py

Test set: the 8 simulated generators held out from all training, tuning and calibration
(same split as every other GEN-001 script). Nothing here is measured on training data.

Anomaly detection, compared on the same readings:
  - BASELINE: Isolation Forest on the raw DSE readings (coolant, oil, battery, frequency,
    voltage, load, ambient, minutes running). Scaler and forest are fitted on healthy readings
    of the TRAINING generators only; its alarm threshold is set so that 0.63 % of healthy
    training readings are flagged (the same false-flag budget as our model, so the comparison is fair).
  - OUR MODEL: digital twin residuals -> fault classifier -> health score -> alert rules
    (the alert_state the dashboard shows).
  Metrics: precision, recall, F1, confusion matrix (per reading), and per fault episode:
  faults caught, warning lead time, false alerts per 1,000 running hours.
  Readings at the very start of a fault (severity < 0.15, too small to see) are left out of the
  per-reading scores, as in training; healthy readings and developed faults are all kept.

Remaining life (RUL), in HOURS, while a fault alert is on:
  - BASELINE: always say the median alert-to-shutdown time of the training generators
  - OUR MODEL: survival range given the fault type and how long the alert has been on
  Metrics: MAE and RMSE in hours; share of cases where the shutdown came after the cautious date.

Outputs (ml/reports/): generator_evaluation.json, generator_confusion.svg, generator_scores.svg
Needs data/processed/generator_scored.pkl (made by ml/train_generator_rul.py's first run).
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, f1_score, precision_score, recall_score
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generator_health as H  # noqa: E402
import generator_split as SPLIT  # noqa: E402
import train_generator_twin as T  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "data", "processed", "generator_scored.pkl")
OUT = os.path.join(ROOT, "ml", "reports")
RAW_FEATURES = ["coolant_c", "oil_bar", "battery_v", "freq_hz", "v_avg", "load_frac", "ambient_c", "minutes_running"]
CLASSES = ["avr_voltage", "charging_alternator", "cooling_system", "fuel_system", "lubrication", "none"]


def step(n, text):
    print(f"\n=== Step {n}: {text} ===", flush=True)


def episode_report(df, flag, alert_state=None):
    """Per fault episode: caught and warning before shutdown (ONE definition: generator_split.warning_episodes);
    false alert starts. alert_state given = a model that names the fault (correct type required);
    otherwise the flag alone (the unnamed Isolation Forest baseline)."""
    d = df.assign(flag=flag)
    if alert_state is not None:
        eps = SPLIT.warning_episodes(d, alert_state, named=True)
    else:
        eps = SPLIT.warning_episodes(d, np.where(d.flag, "alert", "none"), named=False)
    h = d[d.fault_type == "none"]
    starts = h.flag & ~h.flag.groupby(h.unit).shift(fill_value=False)
    hours = len(h) * 5 / 60
    return {
        "faults_caught": f"{int(eps.caught.sum())}/{len(eps)}",
        "caught_requires_correct_fault_type": alert_state is not None,
        "median_warning_hours": round(float(eps.warning_days.median() * 24), 1),
        "median_warning_days": round(float(eps.warning_days.median()), 1),
        "false_alerts_per_1000_running_hours": round(1000 * float(starts.sum()) / hours, 2),
        "false_alert_starts": int(starts.sum()), "healthy_running_hours": round(hours, 1),
        "episodes": eps.to_dict("records"),
    }


def reading_scores(y, pred):
    cm = confusion_matrix(y, pred, labels=[0, 1])
    return {"precision": round(float(precision_score(y, pred, zero_division=0)), 3),
            "recall": round(float(recall_score(y, pred, zero_division=0)), 3),
            "f1": round(float(f1_score(y, pred, zero_division=0)), 3),
            "confusion": {"healthy_ok": int(cm[0, 0]), "false_alarm": int(cm[0, 1]),
                          "missed_fault": int(cm[1, 0]), "fault_caught": int(cm[1, 1])}}


# ---------------- SVG charts (no plotting library needed) ----------------
def svg_confusion(results, path):
    w, h = 760, 360
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" font-family="Segoe UI, Arial" font-size="13">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="20" y="28" font-size="17" font-weight="600">GEN-001 confusion matrix, 8 unseen test generators (per 5-minute reading)</text>']
    for k, (name, r) in enumerate(results.items()):
        c = r["confusion"]
        x0, y0, s = 90 + k * 360, 90, 110
        cells = [("healthy_ok", 0, 0, "#16A34A"), ("false_alarm", 1, 0, "#DC2626"),
                 ("missed_fault", 0, 1, "#DC2626"), ("fault_caught", 1, 1, "#16A34A")]
        total = sum(c.values())
        parts.append(f'<text x="{x0 + s}" y="{y0 - 30}" text-anchor="middle" font-weight="600">{name}</text>')
        parts.append(f'<text x="{x0 + s / 2}" y="{y0 - 8}" text-anchor="middle" fill="#6B7280">said healthy</text>')
        parts.append(f'<text x="{x0 + 1.5 * s}" y="{y0 - 8}" text-anchor="middle" fill="#6B7280">said fault</text>')
        parts.append(f'<text x="{x0 - 8}" y="{y0 + s / 2}" text-anchor="end" fill="#6B7280">healthy</text>')
        parts.append(f'<text x="{x0 - 8}" y="{y0 + 1.5 * s}" text-anchor="end" fill="#6B7280">fault</text>')
        for key, cx, cy, col in cells:
            v = c[key]
            op = 0.12 + 0.75 * (v / total) ** 0.35
            parts.append(f'<rect x="{x0 + cx * s}" y="{y0 + cy * s}" width="{s - 4}" height="{s - 4}" rx="8" fill="{col}" fill-opacity="{op:.2f}"/>')
            parts.append(f'<text x="{x0 + cx * s + s / 2 - 2}" y="{y0 + cy * s + s / 2 + 2}" text-anchor="middle" font-size="18" font-weight="600">{v:,}</text>')
            parts.append(f'<text x="{x0 + cx * s + s / 2 - 2}" y="{y0 + cy * s + s / 2 + 22}" text-anchor="middle" fill="#374151">{key.replace("_", " ")}</text>')
    parts.append("</svg>")
    open(path, "w", encoding="utf-8").write("\n".join(parts))


def svg_scores(results, path):
    metrics = ["precision", "recall", "f1"]
    colours = ["#9CA3AF", "#2563EB"]
    w, h, x0, y0, ch = 640, 360, 60, 60, 240
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" font-family="Segoe UI, Arial" font-size="13">',
             '<rect width="100%" height="100%" fill="white"/>',
             '<text x="20" y="28" font-size="17" font-weight="600">GEN-001 anomaly detection on unseen generators</text>']
    for t in (0, 0.25, 0.5, 0.75, 1.0):
        y = y0 + ch - t * ch
        parts.append(f'<line x1="{x0}" x2="{w - 20}" y1="{y}" y2="{y}" stroke="#E5E7EB"/>')
        parts.append(f'<text x="{x0 - 8}" y="{y + 4}" text-anchor="end" fill="#6B7280">{t:.2f}</text>')
    group = (w - x0 - 40) / len(metrics)
    for i, m in enumerate(metrics):
        for k, (name, r) in enumerate(results.items()):
            v = r[m]
            bx = x0 + 20 + i * group + k * 70
            parts.append(f'<rect x="{bx}" y="{y0 + ch - v * ch}" width="60" height="{v * ch}" rx="4" fill="{colours[k]}"/>')
            parts.append(f'<text x="{bx + 30}" y="{y0 + ch - v * ch - 6}" text-anchor="middle" font-weight="600">{v:.2f}</text>')
        parts.append(f'<text x="{x0 + 20 + i * group + 65}" y="{y0 + ch + 20}" text-anchor="middle">{m.upper() if m == "f1" else m.capitalize()}</text>')
    for k, name in enumerate(results):
        parts.append(f'<rect x="{x0 + 20 + k * 260}" y="{h - 30}" width="14" height="14" fill="{colours[k]}"/>')
        parts.append(f'<text x="{x0 + 40 + k * 260}" y="{h - 18}">{name}</text>')
    parts.append("</svg>")
    open(path, "w", encoding="utf-8").write("\n".join(parts))


def main():
    t0 = time.time()
    step(1, "load the scored simulated fleet and recompute alerts with the current settings")
    df = pd.read_pickle(CACHE).sort_values(["unit", "time"]).reset_index(drop=True)
    settings = H.load_settings()
    df = H.add_health(df, settings, CLASSES)
    split = SPLIT.get_generator_split(df.unit.unique())
    SPLIT.print_split(split, SPLIT.check_split(split, df.unit.unique()))
    test_units = set(split["test"])
    train, test = df[df.unit.isin(split["train"])], df[df.unit.isin(test_units)].copy()
    print(f"train {len(train):,} readings ({len(split['train'])} generators) | test {len(test):,} readings ({len(test_units)} unseen generators)"
          f" | calibration generators not used here")

    step(2, "baseline: Isolation Forest on raw DSE readings, fitted on healthy TRAINING readings only (24 units)")
    healthy_train = train[train.fault_type == "none"][RAW_FEATURES].dropna()
    SPLIT.assert_only_training(train[train.fault_type == "none"].unit, split, "Isolation Forest training frame")
    fit = healthy_train.sample(min(150_000, len(healthy_train)), random_state=1)
    scaler = StandardScaler().fit(fit)
    forest = IsolationForest(n_estimators=200, random_state=42, n_jobs=-1).fit(scaler.transform(fit))
    train_scores = -forest.score_samples(scaler.transform(healthy_train))
    threshold = float(np.quantile(train_scores, 1 - 0.0063))      # same false-flag budget as our model
    test_scores = -forest.score_samples(scaler.transform(test[RAW_FEATURES].fillna(test[RAW_FEATURES].median())))
    test["iforest_flag"] = test_scores > threshold
    # like our alert rule, a baseline alarm must hold for 30 minutes (6 readings) in the same run
    run = test.groupby(["unit", "run_segment"]).iforest_flag
    test["iforest_alert"] = run.transform(lambda x: x.rolling(6, min_periods=6).sum() >= 6).fillna(False).astype(bool)
    test["our_alert"] = test.alert_state.fillna("none").astype(str) != "none"

    step(3, "per-reading precision, recall, F1 and confusion matrix (developed faults vs healthy)")
    scored = test[(test.fault_type == "none") | (test.severity >= T.EARLY_SEVERITY)]
    y = (scored.fault_type != "none").astype(int).to_numpy()
    results = {
        "Baseline: Isolation Forest": reading_scores(y, scored.iforest_alert.astype(int).to_numpy()),
        "Our model: digital twin + classifier": reading_scores(y, scored.our_alert.astype(int).to_numpy()),
    }
    for name, r in results.items():
        print(f"  {name:38s} precision {r['precision']:.3f}  recall {r['recall']:.3f}  F1 {r['f1']:.3f}  {r['confusion']}")

    step(4, "per fault episode: faults caught, warning lead time, false alerts")
    episodes = {"Baseline: Isolation Forest": episode_report(test, test.iforest_alert.to_numpy()),
                "Our model: digital twin + classifier": episode_report(test, test.our_alert.to_numpy(), test.alert_state.to_numpy())}
    for name, e in episodes.items():
        print(f"  {name:38s} {({k: v for k, v in e.items() if k != 'episodes'})}")

    step(5, "remaining life in hours while a fault alert is on (baseline: always the training median)")
    survival = json.load(open(os.path.join(ROOT, "ml", "models", "generator", "rul_survival.json")))
    table = survival["alert_to_shutdown_days"]
    median_all = float(np.median([d for v in table.values() for d in v]))
    a = test[(test.fault_type != "none") & test.days_to_failure.notna() & (test.alert_state.astype(str) == test.fault_type)].copy()
    a["episode"] = (a.fault_type.ne(a.fault_type.shift()) | a.unit.ne(a.unit.shift())).cumsum()
    a["elapsed"] = (a.time - a.groupby("episode").time.transform("min")).dt.total_seconds() / 86400
    est = [H.survival_estimate(table, f, e) for f, e in zip(a.fault_type, a.elapsed)]
    truth_h = a.days_to_failure.to_numpy() * 24
    ours_h = np.array([e["typical"] for e in est]) * 24
    cautious_h = np.array([e["cautious"] for e in est]) * 24
    base_h = np.full(len(a), median_all * 24)
    rul = {
        "readings_with_alert": int(len(a)),
        "baseline_always_training_median": {"mae_hours": round(float(np.abs(base_h - truth_h).mean()), 1),
                                            "rmse_hours": round(float(np.sqrt(((base_h - truth_h) ** 2).mean())), 1)},
        "our_model_survival_typical": {"mae_hours": round(float(np.abs(ours_h - truth_h).mean()), 1),
                                       "rmse_hours": round(float(np.sqrt(((ours_h - truth_h) ** 2).mean())), 1)},
        "our_cautious_date_held_pct": round(100 * float((truth_h >= cautious_h).mean()), 1),
        "note": "RUL is calendar hours until the controller shutdown; the generator only runs during outages",
    }
    print("  ", json.dumps(rul, indent=2).replace("\n", "\n   "))

    step(6, "save the report and the charts for the slides")
    os.makedirs(OUT, exist_ok=True)
    report = {
        "asset": "GEN-001 (Mikano SP-20 class)",
        "data": "SIMULATED fleet (ml/simulate_generator.py), physics anchored to the SP-20 datasheet, DSE alarm "
                "limits and the real Marine Engine Fault dataset; NOT readings from the university generator",
        "test_set": f"8 held-out generators never used for training, tuning or calibration: {sorted(test_units)}",
        "split": split,
        "warning_definition": "days_to_failure at the first reading with the CORRECT alert (alert_state == fault type; "
                              "for the unnamed Isolation Forest any alert); median over caught test episodes",
        "alert_rule_used": {"confirm_with_part": bool(settings.get("confirm_with_part", False)),
                            "alarm_prob": settings["alarm_prob"], "alarm_rows": settings["alarm_rows"],
                            "red_part_for_alarm_rows": True},
        "anomaly_per_reading": results,
        "anomaly_per_episode": episodes,
        "remaining_life_hours": rul,
        "baseline_details": {"model": "IsolationForest(n_estimators=200)", "features": RAW_FEATURES,
                             "threshold": "flags 0.63 % of healthy training readings", "alarm": "6 readings in a row (30 minutes)"},
        "not_yet_compared": "with vs without vibration and temperature features: the generator has no vibration "
                            "or extra temperature sensor data yet",
    }
    with open(os.path.join(OUT, "generator_evaluation.json"), "w") as fh:
        json.dump(SPLIT.clean_nan(json.loads(json.dumps(report, default=SPLIT.to_jsonable))), fh, indent=2)
    svg_confusion(results, os.path.join(OUT, "generator_confusion.svg"))
    svg_scores(results, os.path.join(OUT, "generator_scores.svg"))
    print(f"saved ml/reports/generator_evaluation.json, generator_confusion.svg, generator_scores.svg in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
