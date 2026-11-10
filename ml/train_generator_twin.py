"""Train the GEN-001 digital-twin models on the simulated DSE readings.

Layers (all saved to ml/models/generator/):
  1. Twin: one regressor per reading predicts its healthy value from the operating
     conditions (load, ambient temperature, minutes since start, hours since service).
     Ambient temperature comes from a weather service, so no extra sensor is needed.
  2. Fault classifier: names the fault from how far readings drift from the twin
     (rolling 30-minute and 3-hour windows).
  3. Remaining-useful-life regressor: days until the DSE shutdown the fault ends in.

Evaluation uses 8 generators that are never seen in training, and reports what a
technician cares about: was each fault caught before shutdown, how many days early,
and how many false alarms per 1,000 running hours.

A sim-to-real check runs the classifier on the real Marine Engine Fault runs
(coolant temperature and oil pressure only) to see whether real cooling-system
faults are recognised.
"""
import json
import os

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.metrics import classification_report, mean_absolute_error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "data", "processed", "generator_sim.csv.gz")
REAL = os.path.join(ROOT, "data", "processed", "generator.csv")
OUT = os.path.join(ROOT, "ml", "models", "generator")

CONDITIONS = ["load_frac", "ambient_c", "minutes_running", "hours_since_service"]
SIGNALS = ["coolant_c", "oil_bar", "battery_v", "freq_hz", "v_avg"]
SHORT, LONG = 6, 36                 # running rows: 6 x 5 min = 30 min, 36 x 5 min = 3 h
EARLY_SEVERITY = 0.15               # below this a fault is too small to see; not used for training
ALARM_PROB, ALARM_ROWS = 0.6, 6     # alarm = same fault predicted with p >= 0.6 for 30 minutes
RUL_CAP_DAYS = 60
N_TEST_UNITS = 8


def add_basic(df):
    df["v_avg"] = df[["v_l1", "v_l2", "v_l3"]].mean(axis=1)
    i = df[["i_l1", "i_l2", "i_l3"]]
    df["i_imbalance"] = (i.max(axis=1) - i.min(axis=1)) / i.mean(axis=1).clip(lower=0.5)
    return df


def fit_twin(healthy):
    twin, resid_std = {}, {}
    for s in SIGNALS:
        m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42)
        m.fit(healthy[CONDITIONS], healthy[s])
        twin[s] = m
    return twin


def residual_features(df, twin, resid_std):
    for s in SIGNALS:
        df[f"z_{s}"] = (df[s] - twin[s].predict(df[CONDITIONS])) / resid_std[s]
    gaps = df.groupby("unit")["time"].diff().gt(pd.Timedelta(minutes=5))
    df["run_segment"] = gaps.groupby(df["unit"]).cumsum()
    g = df.groupby(["unit", "run_segment"], group_keys=False)
    feats = []
    for s in SIGNALS:
        z = f"z_{s}"
        df[f"{z}_30m"] = g[z].transform(lambda x: x.rolling(SHORT, min_periods=2).mean())
        df[f"{z}_3h"] = g[z].transform(lambda x: x.rolling(LONG, min_periods=6).mean())
        feats += [f"{z}_30m", f"{z}_3h"]
    for s in ("freq_hz", "v_avg"):
        df[f"z_{s}_std30m"] = g[f"z_{s}"].transform(lambda x: x.rolling(SHORT, min_periods=2).std())
        feats.append(f"z_{s}_std30m")
    df["z_v_spread"] = df[["v_l1", "v_l2", "v_l3"]].max(axis=1) - df[["v_l1", "v_l2", "v_l3"]].min(axis=1)
    feats += ["z_v_spread", "i_imbalance", "load_frac", "minutes_running"]
    return df, feats


def sustained_alarm(pred, prob, unit, segment):
    """Row is in alarm when the same non-normal class was predicted with p >= ALARM_PROB for ALARM_ROWS rows."""
    s = pd.Series(np.where((pred != "none") & (prob >= ALARM_PROB), pred, "none"))
    run_id = ((s != s.shift()) | (pd.Series(unit) != pd.Series(unit).shift()) |
              (pd.Series(segment) != pd.Series(segment).shift())).cumsum()
    length = s.groupby(run_id).cumcount() + 1
    return np.where((s != "none") & (length >= ALARM_ROWS), s, "none")


def episodes_report(test, alarm):
    t = test.assign(alarm=alarm)
    rows = []
    t["episode"] = ((t.fault_type != t.fault_type.shift()) | (t.unit != t.unit.shift())).cumsum()
    for _, e in t[t.fault_type != "none"].groupby("episode"):
        hit = e[e.alarm == e.fault_type.iloc[0]]
        wrong = e[(e.alarm != "none") & (e.alarm != e.fault_type.iloc[0])]
        rows.append({
            "unit": e.unit.iloc[0], "fault": e.fault_type.iloc[0],
            "detected": not hit.empty,
            "lead_days": round(float(hit.days_to_failure.iloc[0]), 1) if not hit.empty else None,
            "severity_at_detection": round(float(hit.severity.iloc[0]), 2) if not hit.empty else None,
            "wrong_type_alarm_rows": int(len(wrong)),
        })
    ep = pd.DataFrame(rows)
    healthy = t[t.fault_type == "none"]
    starts = (healthy.alarm != "none") & (
        (healthy.alarm != healthy.alarm.shift()) | (healthy.unit != healthy.unit.shift()) |
        (healthy.run_segment != healthy.run_segment.shift())
    )
    hours = len(healthy) * 5 / 60
    return ep, int(starts.sum()), hours


def main():
    sim = add_basic(pd.read_csv(SIM, parse_dates=["time"]).sort_values(["unit", "time"]).reset_index(drop=True))
    units = sorted(sim.unit.unique())
    rng = np.random.default_rng(0)
    test_units = set(rng.choice(units, N_TEST_UNITS, replace=False))
    is_test = sim.unit.isin(test_units)
    print(f"simulated rows {len(sim):,} | train units {len(units) - len(test_units)} | test units {len(test_units)}")

    # ---------- 1. twin on healthy training rows ----------
    healthy_train = sim[~is_test & (sim.fault_type == "none")]
    fit_part = healthy_train.sample(frac=0.8, random_state=1)
    check_part = healthy_train.drop(fit_part.index)
    twin = fit_twin(fit_part)
    resid_std = {s: float((check_part[s] - twin[s].predict(check_part[CONDITIONS])).std()) for s in SIGNALS}
    twin_err = {s: round(float(np.abs(check_part[s] - twin[s].predict(check_part[CONDITIONS])).mean()), 3) for s in SIGNALS}
    print("\n[1] twin: mean absolute error on unseen healthy rows:", twin_err)

    sim, feats = residual_features(sim, twin, resid_std)
    sim = sim.dropna(subset=feats)
    train, test = sim[~sim.unit.isin(test_units)], sim[sim.unit.isin(test_units)]

    # ---------- 2. fault classifier ----------
    lab = lambda d: np.where(d.severity >= EARLY_SEVERITY, d.fault_type, "none")
    tr = train[(train.fault_type == "none") | (train.severity >= EARLY_SEVERITY)]
    clf = HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=31,
                                         l2_regularization=1.0, class_weight="balanced", random_state=42)
    clf.fit(tr[feats], lab(tr))
    proba = clf.predict_proba(test[feats])
    pred = clf.classes_[proba.argmax(1)]
    pmax = proba.max(1)
    te_mask = (test.fault_type == "none") | (test.severity >= EARLY_SEVERITY)
    print("\n[2] fault classifier, unseen generators, rows (faults past the early stage):")
    report = classification_report(lab(test[te_mask]), pred[te_mask.values], output_dict=True, zero_division=0)
    print(classification_report(lab(test[te_mask]), pred[te_mask.values], zero_division=0))

    alarm = sustained_alarm(pred, pmax, test.unit.values, test.run_segment.values)
    ep, false_alarms, healthy_hours = episodes_report(test.reset_index(drop=True), alarm)
    print("fault episodes on unseen generators (alarm = same fault for 30 minutes):")
    print(ep.to_string(index=False))
    caught = ep.detected.mean() if len(ep) else float("nan")
    print(f"\ncaught before failure: {ep.detected.sum()}/{len(ep)} ({caught:.0%}); median warning {ep.lead_days.median()} days")
    print(f"false alarms: {false_alarms} in {healthy_hours:,.0f} healthy running hours "
          f"= {1000 * false_alarms / healthy_hours:.1f} per 1,000 h")

    # ---------- 3. remaining useful life ----------
    rul_feats = feats + [f"p_{c}" for c in clf.classes_]
    def with_probs(d):
        p = clf.predict_proba(d[feats])
        return d.assign(**{f"p_{c}": p[:, k] for k, c in enumerate(clf.classes_)})
    tr_f = with_probs(train[train.severity >= EARLY_SEVERITY])
    te_f = with_probs(test[test.severity >= EARLY_SEVERITY])
    rul = HistGradientBoostingRegressor(max_iter=400, learning_rate=0.05, max_leaf_nodes=31, random_state=42)
    rul.fit(tr_f[rul_feats], tr_f.days_to_failure.clip(upper=RUL_CAP_DAYS))
    rp = np.clip(rul.predict(te_f[rul_feats]), 0, RUL_CAP_DAYS)
    truth = te_f.days_to_failure.clip(upper=RUL_CAP_DAYS)
    mae = float(mean_absolute_error(truth, rp))
    by_band = pd.DataFrame({"truth": truth, "err": np.abs(truth - rp)}).groupby(
        pd.cut(truth, [0, 3, 7, 14, 30, 60], include_lowest=True), observed=True).err.mean().round(1)
    print(f"\n[3] days-to-failure, unseen generators: mean error {mae:.1f} days")
    print("    mean error by true days remaining:", by_band.to_dict())

    # ---------- 4. sim-to-real check on the Marine Engine Fault runs ----------
    real_check = {}
    if os.path.exists(REAL):
        r = pd.read_csv(REAL)
        r["unit"] = r.source_file
        z = {"coolant_c": "dev_coolant_temp_out_c", "oil_bar": "dev_lube_oil_pressure_v"}
        for s in SIGNALS:
            r[f"z_{s}"] = r[z[s]] if s in z else 0.0
        g = r.groupby("unit", group_keys=False)
        for s in SIGNALS:  # 2 s rows: 30 min = 900 rows, 3 h window shortened to the same 30 min
            r[f"z_{s}_30m"] = g[f"z_{s}"].transform(lambda x: x.rolling(900, min_periods=60).mean())
            r[f"z_{s}_3h"] = r[f"z_{s}_30m"]
        r["z_freq_hz_std30m"] = r["z_v_avg_std30m"] = 0.0
        r["z_v_spread"], r["i_imbalance"], r["load_frac"], r["minutes_running"] = 2.0, 0.05, 0.6, 120
        r = r.dropna(subset=feats)
        rp_ = clf.predict(r[feats])
        r["pred"] = rp_
        for (f, ph), grp in r.assign(ph=np.where(r.fault_type == "none", "healthy", np.where(r.fault_progress >= 0.5, "developed", "early"))).groupby(["fault_type", "ph"]):
            real_check[f"{f} ({ph})"] = grp.pred.value_counts(normalize=True).round(3).to_dict()
        print("\n[4] sim-to-real: classifier output on REAL marine-engine runs (coolant temp + oil pressure only):")
        for k, v in real_check.items():
            print(f"    {k:42s} {v}")

    # ---------- save ----------
    os.makedirs(OUT, exist_ok=True)
    joblib.dump({"models": twin, "resid_std": resid_std, "conditions": CONDITIONS, "signals": SIGNALS},
                os.path.join(OUT, "twin.joblib"))
    joblib.dump({"model": clf, "features": feats}, os.path.join(OUT, "fault_classifier.joblib"))
    joblib.dump({"model": rul, "features": rul_feats, "cap_days": RUL_CAP_DAYS}, os.path.join(OUT, "rul.joblib"))
    meta = {
        "equipment": "Main Generator (GEN-001, Mikano SP-20, 20 kVA / 16 kW)",
        "readings_used": "DSE controller: coolant temperature, oil pressure, battery voltage, frequency, 3-phase voltage and current, kW; "
                         "ambient temperature from a weather service",
        "training_data": "SIMULATED fleet (ml/simulate_generator.py); real data used only for the sim-to-real check",
        "windows": {"short_minutes": SHORT * 5, "long_minutes": LONG * 5},
        "alarm_rule": f"same fault predicted with probability >= {ALARM_PROB} for {ALARM_ROWS * 5} minutes",
        "resid_std": resid_std,
        "evaluation_unseen_generators": {
            "twin_mean_abs_error": twin_err,
            "classifier_report": report,
            "episodes_caught": f"{int(ep.detected.sum())}/{len(ep)}",
            "median_warning_days": None if ep.lead_days.dropna().empty else float(ep.lead_days.median()),
            "false_alarms_per_1000_h": round(1000 * false_alarms / healthy_hours, 2),
            "rul_mae_days": round(mae, 2),
            "rul_mae_by_true_days_remaining": {str(k): v for k, v in by_band.to_dict().items()},
            "episodes": ep.to_dict("records"),
        },
        "sim_to_real_check": real_check,
    }
    with open(os.path.join(OUT, "twin_metadata.json"), "w") as fh:
        json.dump(meta, fh, indent=2, default=str)
    print("\nsaved twin.joblib, fault_classifier.joblib, rul.joblib, twin_metadata.json")


if __name__ == "__main__":
    main()
