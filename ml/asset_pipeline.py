"""One pipeline for PUMP-001, AC-001 and FAN-001, following the GEN-001 design.

Run it in the VS Code terminal from the project folder, one asset at a time:
    python ml/asset_pipeline.py pump
    python ml/asset_pipeline.py ac
    python ml/asset_pipeline.py fan

Steps (printed as they run):
  1. simulate a fleet of units (fixed seed): healthy running, gradual faults, trips
  2. write the aligned 5-minute dataset: asset, unit, run_id, time, data_origin, conditions,
     signals, fault_type, severity, anomaly_label, days_to_failure
  3. split units: 50 % train (twin + fault classifier), 25 % calibration (part limits),
     25 % test (never used for anything but the final numbers)
  4. digital twin: one model per reading that learns the normal value from the operating
     conditions (load, ambient, minutes running); deviation = (actual - expected) / normal spread
  5. each unit learns its own normal over its first readings; part limits: amber = 99.5th
     percentile of healthy deviation on calibration units, red = 2 x amber
  6. fault classifier on the deviation windows; health = lowest part score; alert = same fault
     for N readings AND its part agrees, or a part red for N readings; latched until healthy
  7. remaining-life range from alert to trip (same method as GEN-001)
  8. evaluation on the test units, the replay unit for the dashboard and the demo scenarios

Generator files are not touched. Outputs: data/processed/<asset>_aligned.csv.gz,
ml/models/<asset>/model.joblib, ml/models/<asset>/metrics.json, ml/models/<asset>/replay.pkl
"""
from __future__ import annotations

import json
import os
import sys
import time

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.metrics import f1_score

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from asset_specs import SPECS  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EARLY_SEVERITY = 0.15
ALARM_PROB, CLEAR_P_NONE = 0.6, 0.9
STATUS = {"healthy": 80, "attention": 50}
START = pd.Timestamp("2025-01-01")
DEMO_LEAD, DEMO_RAMP, DEMO_SEV = 12, 45, 0.55


def step(n, text):
    print(f"\n=== Step {n}: {text} ===", flush=True)


# ------------------------------------------------------------------ simulation ----
def load_anchors(spec):
    """Real-data anchors (only the pump has its own real field data)."""
    anchors, real_runs = {}, None
    if spec["key"] == "pump":
        p = os.path.join(ROOT, "data", "processed", "pump_runs.csv")
        if os.path.exists(p):
            r = pd.read_csv(p, parse_dates=["start", "end"])
            real_runs = r[~r.pump_failure_day & ~r.late_start_day & ~r.unexplained_june_2024]
            anchors["current_a"] = float(real_runs.current_a.median())
        a = os.path.join(ROOT, "data", "processed", "pump_anchors.json")
        if os.path.exists(a):
            anchors.update(json.load(open(a)))
    return anchors, real_runs


def simulate_unit(spec, uid, rng, anchors, real_runs):
    df = spec["schedule"](rng, START, spec["days"], real_runs)
    df = spec["conditions_fn"](df, rng)
    p = spec["params"](rng, anchors)
    sig = list(spec["signals"])
    noise = rng.standard_normal((len(sig), len(df)))
    t = df.time
    # fault episodes: first one after the baseline period, then a healthy gap after each repair
    eps, cur = [], t.iloc[0] + pd.Timedelta(days=float(rng.uniform(25, 60)))
    while cur < t.iloc[-1]:
        f = str(rng.choice(list(spec["faults"])))
        info = spec["faults"][f]
        d = float(rng.uniform(*info["days"]))
        eps.append({"fault": f, "onset": cur, "days": d, "shape": float(rng.uniform(*info["shape"]))})
        cur = cur + pd.Timedelta(days=d + float(rng.uniform(*spec.get("gap_days", (15, 60)))))
    fault = np.array(["none"] * len(df), dtype=object)
    sev = np.zeros(len(df))
    for e in eps:
        frac = ((t - e["onset"]) / pd.Timedelta(days=e["days"])).to_numpy()
        m = (frac >= 0) & (frac < 1)
        fault[m], sev[m] = e["fault"], frac[m] ** e["shape"]
    r1 = spec["readings"](df, sev, fault, noise, p)
    keep = np.ones(len(df), bool)
    dtf = np.full(len(df), np.nan)
    failed = np.zeros(len(df), bool)
    for e in eps:
        m = np.where((fault == e["fault"]) & (t >= e["onset"]).to_numpy() & (t < e["onset"] + pd.Timedelta(days=e["days"])).to_numpy())[0]
        if len(m) == 0:
            continue
        signame, op, lim, _ = spec["faults"][e["fault"]]["trip"]
        v = r1[signame][m]
        hit = m[((v > lim) if op == ">" else (v < lim)) & (sev[m] > 0.3)]
        end = hit[0] if len(hit) else m[-1]                       # tripped, or failed at the end of the episode
        fail_t = t.iloc[end]
        failed[end] = True
        after = m[m > end]
        fault[after], sev[after] = "none", 0.0
        repair = pd.Timedelta(days=float(rng.uniform(1, 3)))
        keep &= ~((t > fail_t) & (t <= fail_t + repair)).to_numpy()
        dtf[m[m <= end]] = ((fail_t - t.iloc[m[m <= end]]).dt.total_seconds() / 86400).to_numpy()
    r = spec["readings"](df, sev, fault, noise, p)
    for s in sig:
        df[s] = r[s]
    df["fault_type"], df["severity"], df["days_to_failure"], df["failure_event"] = fault, sev, dtf, failed
    df = df[keep].reset_index(drop=True)
    df.insert(0, "unit", uid)
    return df, p, noise[:, keep]


def simulate(spec):
    anchors, real_runs = load_anchors(spec)
    rng = np.random.default_rng(spec["seed"])
    frames, params, noises = [], {}, {}
    for k in range(spec["units"]):
        uid = f"{spec['key'].upper()}-SIM-{k:02d}"
        d, p, n = simulate_unit(spec, uid, rng, anchors, real_runs)
        frames.append(d); params[uid] = p; noises[uid] = n
    df = pd.concat(frames, ignore_index=True)
    gap = df.groupby("unit").time.diff().gt(pd.Timedelta(minutes=5)) | df.unit.ne(df.unit.shift())
    df["run_id"] = gap.groupby(df.unit).cumsum()
    # service_id goes up after every repair (work order closed): windows and alerts restart there
    df["service_id"] = df.groupby("unit").failure_event.transform(lambda x: x.shift(fill_value=False).cumsum())
    df["data_origin"] = "simulated"
    df["anomaly_label"] = (df.severity >= EARLY_SEVERITY).astype(int)
    return df, params, noises, anchors


# ------------------------------------------------------------------ features ----
def keys(df, spec):
    k = [df.unit, df.service_id] if "service_id" in df else [df.unit]
    return k + [df.run_id] if spec["window_per_run"] else k


def roll(df, col, spec, n, how="mean", minp=1):
    g = df[col].groupby(keys(df, spec))
    r = getattr(g.rolling(n, min_periods=minp), how)()
    return r.reset_index(level=list(range(r.index.nlevels - 1)), drop=True).reindex(df.index)


def add_features(df, spec, twin, resid_std):
    sig, cond = list(spec["signals"]), spec["conditions"]
    feats = []
    for s in sig:
        df[f"exp_{s}"] = twin[s].predict(df[cond])
        df[f"z_{s}"] = (df[s] - df[f"exp_{s}"]) / resid_std[s]
        df[f"z_{s}_30m"] = roll(df, f"z_{s}", spec, spec["short_rows"], minp=2)
        df[f"z_{s}_3h"] = roll(df, f"z_{s}", spec, spec["long_rows"], minp=spec["short_rows"])
        feats += [f"z_{s}_30m", f"z_{s}_3h"]
    return feats + cond


def add_baseline(df, spec, base=None):
    """d_<signal>: deviation from this unit's own normal (median of its first baseline_rows ready readings)."""
    ready = df[[f"z_{s}_3h" for s in spec["signals"]]].notna().all(axis=1)
    order = ready.groupby(df.unit).cumsum()
    for s in spec["signals"]:
        if base is None:
            b = df[f"z_{s}_30m"].where(ready & (order <= spec["baseline_rows"])).groupby(df.unit).transform("median")
        else:
            b = pd.Series(base[s], index=df.index)
        df[f"base_{s}"] = b
        df[f"d_{s}"] = df[f"z_{s}_30m"] - b
    return ready


def reading_score(absz, amber, red):
    absz = np.asarray(absz, float)
    s = np.where(absz <= amber, 100.0, np.where(absz <= red, 100 - 50 * (absz - amber) / (red - amber), 50 - 50 * (absz - red) / red))
    return np.clip(s, 0, 100)


def add_health(df, spec, art):
    """Part scores, health, sustained + latched alerts and status (same rules as GEN-001)."""
    lim, parts, n = art["limits"], spec["parts"], spec["alarm_rows"]
    k = keys(df, spec)
    for part, info in parts.items():
        sc = [reading_score(df[f"d_{s}"].abs(), lim[s]["amber"], lim[s]["red"]) for s in info["signals"]]
        df[f"score_{part}"] = np.minimum.reduce(sc)
        df[f"red_{part}"] = np.maximum.reduce([df[f"d_{s}"].abs() / lim[s]["red"] for s in info["signals"]]) > 1
    df["health"] = df[[f"score_{p}" for p in parts]].min(axis=1).round()
    classes = art["classes"]
    probs = np.nan_to_num(df[[f"p_{c}" for c in classes]].to_numpy())
    top = np.array(classes)[probs.argmax(1)]
    strong = (top != "none") & (probs.max(1) >= ALARM_PROB)
    agree = np.zeros(len(df), bool)
    for f, info in spec["faults"].items():
        m = top == f
        agree[m] = df[f"score_{info['part']}"].to_numpy()[m] < 100
    cand = pd.Series(np.where(strong & agree, top, "none"), index=df.index)
    run = cand.ne(cand.groupby(k).shift()).cumsum()
    df["fault_alert"] = np.where((cand != "none") & (cand.groupby(run).cumcount() + 1 >= n), cand, "none")
    df["part_alert"] = "none"
    for part in parts:
        red = df[f"red_{part}"]
        rk = red.ne(red.groupby(k).shift()).cumsum()
        df.loc[red & (red.groupby(rk).cumcount() + 1 >= n) & (df.part_alert == "none"), "part_alert"] = part
    confirmed = np.where(df.fault_alert != "none", df.fault_alert, np.where(df.part_alert != "none", "part:" + df.part_alert, None))
    # clears when the classifier is sure it is healthy, or when every part has been green for n readings
    # (alerts need their part to agree before they fire, so a green unit is not kept in alarm by the classifier alone)
    green = pd.Series((df[[f"score_{p}" for p in parts]] >= 100).all(axis=1), index=df.index)
    gk = green.ne(green.groupby(k).shift()).cumsum()
    green_n = green & (green.groupby(gk).cumcount() + 1 >= n)
    cleared = (df.health >= STATUS["healthy"]) & ((df["p_none"] >= CLEAR_P_NONE) | green_n)
    ev = pd.Series(np.where(pd.notna(confirmed), confirmed, np.where(cleared, "none", None)), index=df.index)
    df["alert_state"] = ev.groupby(keys(df, dict(spec, window_per_run=False))).ffill().fillna("none")
    df["status"] = np.select([df.health >= STATUS["healthy"], df.health >= STATUS["attention"]], ["healthy", "attention"], "critical")
    return df


def score(df, spec, art, base=None):
    """Twin, windows, own-normal deviation, classifier, health and alerts for every reading."""
    df = df.sort_values(["unit", "time"]).reset_index(drop=True)
    feats = add_features(df, spec, art["twin"], art["resid_std"])
    ready = add_baseline(df, spec, base) & df[feats].notna().all(axis=1)
    proba = np.full((len(df), len(art["classes"])), np.nan)
    if ready.any():
        proba[ready.to_numpy()] = art["clf"].predict_proba(df.loc[ready, feats])
    for i, c in enumerate(art["classes"]):
        df[f"p_{c}"] = proba[:, i]
    df["ready"] = ready
    out = add_health(df[ready].copy(), spec, art)
    for c in out.columns.difference(df.columns):
        df[c] = out[c]
    df["pred"] = np.where(ready, np.array(art["classes"])[np.nan_to_num(proba).argmax(1)], "warming_up")
    df["confidence"] = np.nanmax(np.where(np.isnan(proba), -1, proba), axis=1)
    return df


# ------------------------------------------------------------------ remaining life ----
def headroom(df, spec, fault_col):
    out = np.full(len(df), np.nan)
    fault = df[fault_col].astype(str).to_numpy()
    for f, info in spec["faults"].items():
        s, op, lim, normal = info["trip"]
        worst = roll(df, s, spec, spec["long_rows"], "max" if op == ">" else "min")
        m = fault == f
        out[m] = np.clip((worst[m] - lim) / (normal - lim), 0, None)
    return out


def survival(table, fault, elapsed):
    def left(days):
        return np.array([d - elapsed for d in days if d > elapsed])
    r = left(table.get(fault, []))
    if len(r) < 4:
        r = left([d for v in table.values() for d in v])
    if len(r) == 0:
        return {"cautious": 0.0, "typical": 0.0, "based_on": 0}
    return {"cautious": round(float(np.quantile(r, 0.1)), 2), "typical": round(float(np.median(r)), 2), "based_on": int(len(r))}


def alert_episodes(df):
    st = df.alert_state.astype(str)
    a = df[(df.fault_type != "none") & df.days_to_failure.notna() & (st == df.fault_type)].copy()
    a["episode"] = (a.fault_type.ne(a.fault_type.shift()) | a.unit.ne(a.unit.shift()) | (a.time.diff() > pd.Timedelta(days=10))).cumsum()
    a["elapsed_days"] = (a.time - a.groupby("episode").time.transform("min")).dt.total_seconds() / 86400
    return a


# ------------------------------------------------------------------ evaluation ----
def evaluate(df, spec):
    st = df.alert_state.astype(str)
    healthy = df[(df.fault_type == "none") & df.ready]
    hs = st[healthy.index]
    started = (hs != "none") & hs.ne(hs.groupby(healthy.unit).shift())
    hours = len(healthy) * 5 / 60
    part_cols = [f"score_{p}" for p in spec["parts"]]
    ep = (df.fault_type.ne(df.fault_type.shift()) | df.unit.ne(df.unit.shift())).cumsum()
    rows = []
    for _, e in df[df.fault_type != "none"].groupby(ep[df.fault_type != "none"]):
        hit = e[st[e.index] == e.fault_type.iloc[0]]
        anyalert = e[st[e.index] != "none"]
        rows.append({"unit": e.unit.iloc[0], "fault": e.fault_type.iloc[0], "caught_right_type": not hit.empty,
                     "caught_any_alert": not anyalert.empty,
                     "warning_days": round(float(hit.days_to_failure.iloc[0]), 2) if not hit.empty else None})
    eps = pd.DataFrame(rows)
    lab = np.where(df.severity >= EARLY_SEVERITY, df.fault_type, "none")
    m = df.ready & ((df.fault_type == "none") | (df.severity >= EARLY_SEVERITY))
    return {
        "test_readings": int(df.ready.sum()), "healthy_readings": int(len(healthy)),
        "healthy_wrongly_flagged_pct": round(100 * float((hs != "none").mean()), 2),
        "healthy_any_part_not_green_pct": round(100 * float((healthy[part_cols] < 100).any(axis=1).mean()), 2),
        "false_alerts_per_1000_h": round(1000 * float(started.sum()) / max(hours, 1e-9), 2),
        "fault_episodes": int(len(eps)),
        "caught_right_type": f"{int(eps.caught_right_type.sum())}/{len(eps)}" if len(eps) else "0/0",
        "caught_any_alert": f"{int(eps.caught_any_alert.sum())}/{len(eps)}" if len(eps) else "0/0",
        "median_warning_days": None if eps.empty or eps.warning_days.dropna().empty else round(float(eps.warning_days.median()), 1),
        "classifier_macro_f1": round(float(f1_score(lab[m], df.pred[m], average="macro")), 3),
        "episodes": eps.to_dict("records"),
    }


def alerting(d):
    return d.alert_state.fillna("none").astype(str) != "none"


def show_row(label, r, spec):
    parts = ", ".join(f"{p} {r[f'score_{p}']:.0f}" for p in spec["parts"])
    vals = ", ".join(f"{s} {r[s]:.2f} (expected {r[f'exp_{s}']:.2f})" for s in spec["signals"])
    print(f"  {label}: {r['unit']} {r['time']} | truth {r['fault_type']} severity {r['severity']:.2f}"
          f"{'' if pd.isna(r['days_to_failure']) else f', {r.days_to_failure:.1f} days before trip'}")
    print(f"     health {r['health']:.0f} ({r['status']}) | alert {r['alert_state']} | model says {r['pred']} ({r['confidence']:.0%})")
    print(f"     parts: {parts}")
    print(f"     readings: {vals}")


# ------------------------------------------------------------------ main ----
def main(asset):
    spec = SPECS[asset]
    t0 = time.time()
    out_dir = os.path.join(ROOT, "ml", "models", asset)
    os.makedirs(out_dir, exist_ok=True)
    sig, cond = list(spec["signals"]), spec["conditions"]

    step(1, f"simulate {spec['units']} {asset} units for {spec['days']} days (seed {spec['seed']})")
    df, params, noises, anchors = simulate(spec)
    print(f"{len(df):,} running readings; real-data anchors used: {anchors or 'none'}")
    print("fault episodes:", df[df.failure_event].fault_type.value_counts().to_dict())

    step(2, "write the aligned 5-minute dataset")
    df.insert(0, "asset", spec["asset"]["id"])
    aligned = os.path.join(ROOT, "data", "processed", f"{asset}_aligned.csv.gz")
    cols = ["asset", "unit", "run_id", "service_id", "time", "data_origin"] + cond + sig + ["fault_type", "severity", "anomaly_label", "days_to_failure", "failure_event"]
    df[cols].to_csv(aligned, index=False)
    print("saved", aligned, "columns:", cols)

    step(3, "split units: train / calibration / test")
    units = sorted(df.unit.unique())
    rng = np.random.default_rng(0)
    perm = list(rng.permutation(units))
    n_test = max(2, len(units) // 4)
    test_u, calib_u, train_u = perm[:n_test], perm[n_test:2 * n_test], perm[2 * n_test:]
    print(f"train {len(train_u)} | calibration {len(calib_u)} | test {len(test_u)}: {sorted(test_u)}")

    step(4, "digital twin: normal value of each reading from the operating conditions")
    healthy_tr = df[df.unit.isin(train_u) & (df.fault_type == "none")]
    fit = healthy_tr.sample(frac=0.8, random_state=1)
    check = healthy_tr.drop(fit.index)
    twin, resid_std, twin_err = {}, {}, {}
    for s in sig:
        m = HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42).fit(fit[cond], fit[s])
        res = check[s] - m.predict(check[cond])
        twin[s], resid_std[s] = m, float(res.std())
        twin_err[s] = round(float(res.abs().mean()), 3)
        print(f"  {s:16s} mean error on unseen healthy readings {twin_err[s]} {spec['signals'][s]['unit']} (spread {resid_std[s]:.3f})")

    step(5, "fault classifier on the train units")
    tmp = {"twin": twin, "resid_std": resid_std}
    trd = df[df.unit.isin(train_u)].sort_values(["unit", "time"]).reset_index(drop=True)
    feats = add_features(trd, spec, twin, resid_std)
    trd = trd[trd[feats].notna().all(axis=1) & ((trd.fault_type == "none") | (trd.severity >= EARLY_SEVERITY))]
    clf = HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0,
                                         class_weight="balanced", random_state=42)
    clf.fit(trd[feats], np.where(trd.severity >= EARLY_SEVERITY, trd.fault_type, "none"))
    art = {**tmp, "clf": clf, "classes": list(clf.classes_), "feats": feats}

    step(6, "part limits from healthy readings of the calibration units")
    cal = df[df.unit.isin(calib_u)].sort_values(["unit", "time"]).reset_index(drop=True)
    add_features(cal, spec, twin, resid_std)
    ready = add_baseline(cal, spec)
    h = cal[ready & (cal.fault_type == "none")]
    art["limits"] = {}
    for s in sig:
        amber = float(np.nanpercentile(h[f"d_{s}"].abs(), 99.5))
        art["limits"][s] = {"amber": round(amber, 3), "red": round(2 * amber, 3)}
    print("limits (deviation in normal spreads):", art["limits"])

    step(7, "score calibration + test units, remaining-life table from calibration alerts")
    cal_s = score(df[df.unit.isin(calib_u + train_u)], spec, art)
    a = alert_episodes(cal_s)
    first = a.groupby("episode").agg(fault=("fault_type", "first"), days=("days_to_failure", "first"))
    art["survival"] = {f: sorted(round(float(x), 2) for x in g.days) for f, g in first.groupby("fault")}
    print("alert -> trip days (train + calibration units):", {f: (len(v), float(np.median(v))) for f, v in art["survival"].items()})
    test = score(df[df.unit.isin(test_u)], spec, art)

    step(8, "evaluation on the test units (never used for training or calibration)")
    ev = evaluate(test, spec)
    ev["twin_mean_error"] = twin_err
    at = alert_episodes(test)
    if len(at):
        est = [survival(art["survival"], f, e) for f, e in zip(at.fault_type, at.elapsed_days)]
        at["cautious"] = [e["cautious"] for e in est]
        ev["remaining_life_shutdown_after_cautious_pct"] = round(100 * float((at.days_to_failure >= at.cautious).mean()), 1)
    print(json.dumps({k: v for k, v in ev.items() if k != "episodes"}, indent=2))
    hr = test[(test.fault_type == "none") & test.ready & (test.days_to_failure.isna())]
    show_row("healthy row", hr.iloc[len(hr) // 2], spec)
    late = test[(test.fault_type != "none") & test.ready & (test.days_to_failure < 2)]
    if len(late):
        show_row("late-fault row", late.iloc[len(late) // 2], spec)

    step(9, "replay unit for the dashboard and demo scenarios")
    counts = test[test.failure_event].groupby("unit").fault_type.nunique()
    replay_unit = counts.idxmax()
    rep = test[test.unit == replay_unit].reset_index(drop=True)
    rep["headroom"] = headroom(rep, spec, "alert_state")
    base = {s: float(rep[f"base_{s}"].dropna().iloc[0]) for s in sig}
    # demo: a healthy stretch of the replay unit; the chosen fault grows on top of it
    raw = df[df.unit == replay_unit].sort_values("time").reset_index(drop=True)
    noise = noises[replay_unit]
    ok = (rep.fault_type == "none") & (rep.alert_state.astype(str) == "none") & rep.ready
    start = int(np.argmax(ok.rolling(150).sum().fillna(0).to_numpy() >= 150)) - 149
    start = max(start, spec["baseline_rows"])
    seg = raw.iloc[start:start + 150].copy()
    nseg = noise[:, start:start + 150]
    demos = {}
    for f in spec["faults"]:
        sev = np.clip((np.arange(len(seg)) - DEMO_LEAD) / DEMO_RAMP, 0, 1) * spec["faults"][f].get("demo_severity", DEMO_SEV)
        fault = np.where(sev > 0, f, "none").astype(object)
        r = spec["readings"](seg.reset_index(drop=True), sev, fault, nseg, params[replay_unit])
        d = seg.reset_index(drop=True).copy()
        for s in sig:
            d[s] = r[s]
        d["fault_type"], d["severity"], d["days_to_failure"] = fault, sev, np.nan
        d = score(d, spec, art, base)
        d["headroom"] = headroom(d, spec, "alert_state")
        demos[f] = d
        first_alert = d.index[alerting(d)]
        print(f"  demo {f:22s} first alert after {int(first_alert[0]) if len(first_alert) else 'never'} readings; "
              f"lowest health {d.health.min():.0f}")
    ev["replay_unit"] = replay_unit
    ev["demo_first_alert_reading"] = {f: (int(d.index[alerting(d)][0]) if alerting(d).any() else None) for f, d in demos.items()}

    joblib.dump({"twin": twin, "resid_std": resid_std, "clf": clf, "classes": art["classes"], "feats": feats,
                 "limits": art["limits"], "survival": art["survival"]}, os.path.join(out_dir, "model.joblib"))
    pd.to_pickle({"replay": rep, "demos": demos, "replay_unit": replay_unit}, os.path.join(out_dir, "replay.pkl"))
    meta = {"asset": spec["asset"], "data_origin": spec["data_origin"], "origin_note": spec["origin_note"],
            "signals": spec["signals"], "parts": spec["parts"], "conditions": cond,
            "split": {"train": sorted(train_u), "calibration": sorted(calib_u), "test": sorted(test_u)},
            "limits": art["limits"], "evaluation_test_units": ev, "seconds": round(time.time() - t0)}
    with open(os.path.join(out_dir, "metrics.json"), "w") as fh:
        json.dump(meta, fh, indent=2, default=str)
    print(f"\nsaved ml/models/{asset}/model.joblib, replay.pkl, metrics.json in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "pump")
