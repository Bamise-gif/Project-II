"""Dissertation Part 3: real-data checks. READ-ONLY (uses saved models and the existing scoring code).

3.1 NeWater university pump (Zenodo 13808085, data/live_samples/pump_real_newater_pump2.csv): score the
    documented failure period (Aug-Oct 2023) and the healthy reference (Nov-Dec 2023) with the SAME code as
    the live CSV upload (ml/live_readings.py: to_rows + score), each period uploaded on its own.
3.2 Marine Engine Fault runs (data/processed/generator.csv): the GEN-001 classifier on coolant temperature and
    oil pressure only, built exactly as section [4] of train_generator_twin.py, reported per run.
3.3 GEN-001 phone vibration (data/live/vibra from gen.csv): dominant frequency of the raw acceleration.
    No committed script computed this peak before; this is that computation, shown in full below.

Run in the VS Code terminal from the project folder:
    python ml/dissertation_realdata.py     (writes ml/reports/dissertation_realdata.json)
"""
import json
import os
import sys

import joblib
import numpy as np
import pandas as pd
from scipy import signal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_readings as L  # noqa: E402
import train_generator_twin as T  # noqa: E402
from generator_split import clean_nan, to_jsonable  # noqa: E402
from prepare_pump import PUMP_FAILURE_DAYS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pump_period(df, start, end, spec):
    w = df[(df.time >= start) & (df.time < end)][["time", "vibration_mms", "temperature_c"]]
    rows = L.to_rows(w, spec)
    s, meta = L.score(rows, spec)
    r = s[s.ready]
    alert = r.alert_state.astype(str) != "none"
    first = r[alert].time.min()
    return {"from": str(start.date()), "to_exclusive": str(end.date()), "raw_readings": int(len(w)),
            "running_5min_rows": int(len(s)), "scored_rows_after_learning": int(len(r)),
            "data_ends": str(w.time.max()) if len(w) else None,
            "learned_normal": meta["normal"],
            "health": {"min": float(r.health.min()), "p10": float(r.health.quantile(0.1)), "median": float(r.health.median()),
                       "mean": round(float(r.health.mean()), 1), "max": float(r.health.max())} if len(r) else None,
            "status_share_pct": {k: round(100 * v, 1) for k, v in r.status.value_counts(normalize=True).items()},
            "alert_rows": int(alert.sum()), "first_alert": None if pd.isna(first) else str(first),
            "alert_states": r.alert_state.astype(str).value_counts().to_dict(),
            "vibration_median_mms": round(float(r.vibration_mms.median()), 3),
            "rows_over_iso_amber_1_8_pct": round(100 * float((r.vibration_mms_30m >= 1.8).mean()), 1),
            "rows_over_iso_red_4_5_pct": round(100 * float((r.vibration_mms_30m >= 4.5).mean()), 1)}


def part31():
    spec = L.LIVE_SPECS["PUMP-001"]
    df = pd.read_csv(os.path.join(ROOT, "data", "live_samples", "pump_real_newater_pump2.csv"), parse_dates=["time"])
    fail_days = sorted(pd.to_datetime(PUMP_FAILURE_DAYS))
    failure = pump_period(df, pd.Timestamp("2023-08-01"), pd.Timestamp("2023-11-01"), spec)
    healthy = pump_period(df, pd.Timestamp("2023-11-01"), pd.Timestamp("2024-01-01"), spec)
    fa = failure["first_alert"]
    return {"source": "data/live_samples/pump_real_newater_pump2.csv (NeWater Pump 2, Zenodo 13808085)",
            "pre_processing": "ml/live_readings.py to_rows (running filter vibration >= 0.3 mm/s, first 2 min of each run dropped, "
                              "5-minute means) + score (own normal = first 48 running rows, min 12; ISO 10816 amber 1.8 / red 4.5 mm/s; "
                              "80 C surface red) - the same code as the live CSV upload",
            "documented_failure_days": [str(d.date()) for d in fail_days], "first_documented_failure_day": str(fail_days[0].date()),
            "failure_period_aug_oct_2023": failure, "healthy_reference_nov_dec_2023": healthy,
            "first_alert_before_first_documented_failure": bool(fa and pd.Timestamp(fa) < fail_days[0]),
            "note": "Each period is uploaded on its own, so each learns its own normal from its first running rows: "
                    "the failure period's 'normal' is learned from already-rough running. The 97-day recording gap starts 2023-12-07."}


def part32():
    real = os.path.join(ROOT, "data", "processed", "generator.csv")
    if not os.path.exists(real):
        return {"missing": real}
    cb = joblib.load(os.path.join(ROOT, "ml", "models", "generator", "fault_classifier.joblib"))
    clf, feats = cb["model"], cb["features"]
    r = pd.read_csv(real)
    r["unit"] = r.source_file
    z = {"coolant_c": "dev_coolant_temp_out_c", "oil_bar": "dev_lube_oil_pressure_v"}
    for s in T.SIGNALS:                                     # exactly as train_generator_twin.py section [4]
        r[f"z_{s}"] = r[z[s]] if s in z else 0.0
    g = r.groupby("unit", group_keys=False)
    for s in T.SIGNALS:
        r[f"z_{s}_30m"] = g[f"z_{s}"].transform(lambda x: x.rolling(900, min_periods=60).mean())
        r[f"z_{s}_3h"] = r[f"z_{s}_30m"]
    r["z_freq_hz_std30m"] = r["z_v_avg_std30m"] = 0.0
    r["z_v_spread"], r["i_imbalance"], r["load_frac"], r["minutes_running"] = 2.0, 0.05, 0.6, 120
    r = r.dropna(subset=feats).reset_index(drop=True)
    p = clf.predict_proba(r[feats])
    r["pred"], r["pmax"] = clf.classes_[p.argmax(1)], p.max(1)
    runs = []
    for u, d in r.groupby("unit", sort=True):
        cand = pd.Series(np.where((d.pred != "none") & (d.pmax >= T.ALARM_PROB), d.pred, "none"), index=d.index)
        run_len = cand.groupby((cand != cand.shift()).cumsum()).cumcount() + 1
        alarm = cand[(cand != "none") & (run_len >= 900)]      # same class, p >= 0.6, for 30 min (900 x 2 s rows)
        fault_rows = d[d.fault_type != "none"]
        runs.append({"run": u, "true_fault": str(d.fault_type[d.fault_type != "none"].iloc[0]) if len(fault_rows) else "none",
                     "rows": int(len(d)), "predicted_class_most_common": str(d.pred.mode().iloc[0]),
                     "predicted_class_most_common_in_fault_rows": str(fault_rows.pred.mode().iloc[0]) if len(fault_rows) else None,
                     "share_rows_not_none_pct": round(100 * float((d.pred != "none").mean()), 1),
                     "alert": bool(len(alarm)), "alert_class": str(alarm.iloc[0]) if len(alarm) else None})
    return {"source": "data/processed/generator.csv (Marine Engine Fault dataset, Zenodo 19857425)",
            "method": "GEN-001 classifier; only coolant temperature and oil pressure deviations are available, all other "
                      "features set as in train_generator_twin.py section [4]; alert = same non-normal class with p >= 0.6 for 30 min "
                      "(classifier-only: the part and red rules need readings this dataset does not have)",
            "runs": runs}


def part33():
    path = os.path.join(ROOT, "data", "live", "vibra from gen.csv")
    if not os.path.exists(path):
        return {"missing": path}
    raw = pd.read_csv(path)
    t = raw.iloc[:, 0].to_numpy()
    fs = 1.0 / np.median(np.diff(t))
    out = {"source": path.replace(ROOT + os.sep, ""), "samples": int(len(raw)), "seconds": round(float(t[-1] - t[0]), 1),
           "sample_rate_hz": round(float(fs), 1),
           "method": "per axis: remove the mean (gravity), Welch power spectrum (nperseg 4096), sum over x, y, z; peak in 10 Hz - Nyquist"}
    psd_sum = None
    for c in raw.columns[1:4]:
        f, pxx = signal.welch(raw[c].to_numpy() - raw[c].mean(), fs=fs, nperseg=4096)
        psd_sum = pxx if psd_sum is None else psd_sum + pxx
    band = f >= 10
    peak = float(f[band][np.argmax(psd_sum[band])])
    out.update({"frequency_resolution_hz": round(float(f[1] - f[0]), 3), "peak_hz": round(peak, 2),
                "equivalent_rpm_if_rotation": round(peak * 60), "equivalent_rpm_if_4cyl_4stroke_firing": round(peak * 60 / 2),
                "top5_peaks_hz": [round(float(x), 2) for x in f[band][np.argsort(psd_sum[band])[::-1][:5]]]})
    return out


def main():
    out = {"3.1_newater_pump": part31()}
    print(json.dumps(out["3.1_newater_pump"], indent=1, default=to_jsonable)[:3000], flush=True)
    out["3.2_marine_engine_sim_to_real"] = part32()
    print(json.dumps(out["3.2_marine_engine_sim_to_real"], indent=1, default=to_jsonable)[:4000], flush=True)
    out["3.3_generator_vibration"] = part33()
    print(json.dumps(out["3.3_generator_vibration"], indent=1, default=to_jsonable), flush=True)
    path = os.path.join(ROOT, "ml", "reports", "dissertation_realdata.json")
    with open(path, "w") as fh:
        json.dump(clean_nan(json.loads(json.dumps(out, default=to_jsonable))), fh, indent=2)
    print("saved", path)


if __name__ == "__main__":
    main()
