"""Combine the dissertation results into ml/reports/dissertation_results.json and dissertation_results.md.

Reads: ml/reports/dissertation_generator.json, dissertation_assets.json, dissertation_realdata.json,
dissertation_system.json (if Part 4 ran), generator_evaluation.json, generator_alert_rule.json,
ml/models/generator/{health_settings,rul_survival,twin_metadata}.json and the OLD copies in
ml/_backup_before_claude_code/. Part 0 and Part 5 facts are written below with their file:line evidence.
    python ml/dissertation_report.py
"""
import json
import os
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
R = lambda *p: os.path.join(ROOT, *p)
load = lambda *p: json.load(open(R(*p))) if os.path.exists(R(*p)) else None


def mtime(*p):
    return datetime.fromtimestamp(os.path.getmtime(R(*p))).strftime("%Y-%m-%d %H:%M") if os.path.exists(R(*p)) else "missing"


gen = load("ml", "reports", "dissertation_generator.json")
assets = load("ml", "reports", "dissertation_assets.json")
real = load("ml", "reports", "dissertation_realdata.json")
system = load("ml", "reports", "dissertation_system.json")
ev_new = load("ml", "reports", "generator_evaluation.json")
ev_old = load("ml", "_backup_before_claude_code", "reports", "generator_evaluation.json")
hs_new = load("ml", "models", "generator", "health_settings.json")
hs_old = load("ml", "_backup_before_claude_code", "models", "generator", "health_settings.json")
rul_new = load("ml", "models", "generator", "rul_survival.json")
rul_old = load("ml", "_backup_before_claude_code", "models", "generator", "rul_survival.json")
meta_new = load("ml", "models", "generator", "twin_metadata.json")
rule_new = load("ml", "reports", "generator_alert_rule.json")

PART0 = {
    "services_stopped": "ports 5000, 5001, 3000, 5173 had no listeners after the stop",
    "git": {"branch": "phase-2-models-accounts-messaging", "head": "6bd5bb3",
            "modified": ["ml/models/generator/fault_classifier.joblib", "ml/models/generator/twin.joblib", "ml/models/generator/twin_metadata.json"],
            "untracked": ["ml/models/generator/rul.joblib"],
            "scripts_changed_vs_commit": "none (Copilot's script edits were already undone; git diff on ml/*.py was empty)"},
    "copilot_changes": "Copilot's four script edits are no longer in the working tree. Its run of train_generator_twin.py overwrote "
                       "twin.joblib, fault_classifier.joblib and twin_metadata.json (git shows them modified) and wrote rul.joblib "
                       "(untracked; the committed script also writes it). Its twin_metadata.json recorded a 24/8/8 split and "
                       "classifier-only legacy results.",
    "committed_split_before_this_run": "32 train / 8 test (default_rng(0)); calibration = default_rng(1).choice of the 32 training "
                                       "units, i.e. calibration units were ALSO twin/classifier/survival training units",
    "backup": "ml/_backup_before_claude_code/ (copy of ml/models and ml/reports, 179 MB); also campuspulse_before_part4.db",
    "restore_original_models_not_done": "git checkout -- ml/models/generator/twin.joblib ml/models/generator/fault_classifier.joblib "
                                        "ml/models/generator/twin_metadata.json   (the pre-Copilot versions are in commit 6bd5bb3)",
}

PART5 = {
    "FR": [
        ["FR1 readings from replayed controller feed or CSV upload", "Built", "ml/serve_generator.py:105 (replay); backend/server.js:305 (CSV upload)"],
        ["FR2 twin expected value", "Built", "ml/serve_generator.py:68; ml/train_generator_twin.py fit_twin"],
        ["FR3 health score", "Built", "ml/generator_health.py:88"],
        ["FR4 fault named before shutdown", "Built", "ml/generator_health.py:106 (12/13 test faults named before shutdown)"],
        ["FR5 remaining-life range", "Built", "ml/generator_health.py:217; ml/serve_generator.py:205"],
        ["FR6 alert only after persistence", "Built", "ml/generator_health.py:90-106 (alarm_rows = 6)"],
        ["FR7 suggested fix with causes, steps, parts", "Built", "ml/twin_decisions.py:28 (FIXES), :98 (suggest)"],
        ["FR8 work orders create/assign/close; technicians online", "Built", "backend/server.js:451, :164, :543; online flag :147-150"],
        ["FR9 student report with photo/voice and alert-all", "Built", "backend/server.js:358-362; Frontend/src/components/Attachments.jsx:34"],
        ["FR10 role-based access", "Built (2 open routes remain)", "backend/server.js:33 requireRole; Part 4.1: all 5 roles match the intended access on the tested routes except POST /api/predict and GET /api/settings, which need no sign-in"],
        ["FR11 what-if scenarios", "Built", "ml/twin_decisions.py:176"],
        ["FR12 3D twin with sound and alarm", "Built", "Frontend/src/components/Model3D.jsx:3, :136; Frontend/src/machineSound.js"],
        ["FR13 CSV report download", "Built", "backend/server.js:577; Frontend/src/components/ReportsScreen.jsx:25"],
        ["FR14 fault simulation", "Built", "backend/server.js:273 (assets), :509 (generator)"],
    ],
    "NFR": [
        ["NFR1 <= 1 false alert / 1,000 h", "Met on test units", "generator 0.76, pump 0, AC 0.52, fan 0 (Part 2)"],
        ["NFR3 every page labels data origin", "Partly",
         "label shown: Dashboard (DashboardScreen.jsx:193), Live Monitoring (:25), Digital Twin (TwinScreen.jsx:56, TwinLoop.jsx:20, Model3D.jsx:208), "
         "machine pages (AssetScreen.jsx:14, GeneratorScreen.jsx:141), Predictions upload card (LiveUpload.jsx:48), Landing (LandingScreen.jsx:93), Reports CSV column (ReportsScreen.jsx:29). "
         "NOT shown: Equipment (only a SIMULATED tag during a fault simulation), Alerts (only a SIMULATED tag), Predictions table, Reports page body. "
         "No machine data, so not applicable: Help desk, Maintenance, Settings, Users, Sign in"],
        ["NFR4 explainable alerts", "Built", "ml/generator_health.py:239 describe() names the fault or part and reading"],
        ["NFR5 hashed passwords, signed tokens, role checks on every API", "Partly",
         "bcrypt backend/server.js:3, jwt backend/server.js:6. Routes with NO role check: POST /api/signup :167, GET /api/assets :256, "
         "GET /api/assets/:id/health :260, /trend :264, /demo :269, /live :283, GET /api/buildings :439, POST /api/predict :459, "
         "GET /api/generator/latest :469, /health :477, /trend :483, GET /api/twin :490, GET /api/demo :502, GET /api/settings :519, "
         "POST /api/students/register :550, POST /api/login :553, GET /api/reports/download/:type :577 (exports help-desk and work-order data), "
         "GET /api/sensors/latest :609, /trend/:id :621, /trend-all :645. FIXED 2026-11-29: GET /api/reports/download/:type now requires a staff role (backend/server.js:577; the Reports page downloads with the token, ReportsScreen.jsx downloadFromBackend)"],
        ["NFR6 responsive 360-1920 px", "Met", "Part 4.3: 14 pages x 360/768/1920 px (docs/screenshots/); no horizontal scrolling at 360 px"],
        ["NFR7 refresh / timing", "Met", "Frontend/src/App.jsx:201 (1 s generator), :226 (1 s assets), :161/:174 (15 s); Part 4.2: health via backend median 9.3 ms, p95 19.2 ms; model service median 7.0 ms, p95 16.3 ms (100 calls each)"],
        ["NFR8 new source without screen changes", "Built", "backend/server.js:305 (CSV upload into the same /health shape); ml/live_readings.py"],
    ],
    "5.2": {"offline_buffering": "not built (no buffer/queue/retry of readings anywhere in ml/, backend/, Frontend/src)",
            "drift_detection": "not built (no concept-drift or model-performance monitoring; 'drift' appears only as an AVR fault description)",
            "scheduling": "not built for maintenance scheduling. Exists only: a 15-second auto work-order check (backend/server.js:705) and simulator run schedules (ml/asset_specs.py:76, :171, :255)"},
    "5.3": {
        "vbl_va001": "Multipliers are typed constants in ml/asset_specs.py:290-291 ((1 + 3.5 * im) for 1x vibration, (1 + 3.5 * bw) for high-frequency "
                     "vibration), justified by the docstring ml/asset_specs.py:16-17 ('vibration grows about 3-4x with unbalance and 2-3x with a bearing fault'), "
                     "source VBL-VA001 (Zenodo 7006575). The files data/external/vbl_va001/feature_VBL-VA001.csv (3,451 rows, no header) and "
                     "label_VBL-VA001.csv (3,999 rows) are in the repo but NO script reads them, and their row counts do not match, so the "
                     "multipliers cannot be re-derived from repo data.",
        "engineering_estimates": {
            "GEN-001 (ml/simulate_generator.py)": [
                "cooling_system: coolant target + sev*(15 + 6*load) + sev*0.4*(ambient-27) (:179)",
                "lubrication: oil * (1 - 0.82*sev) (:189), coolant + 2.5*sev (:181)",
                "charging_alternator: battery falls to rest voltage, extra -1.8 V after sev 0.7 (:194)",
                "fuel_system: capacity 1 - 0.55*sev (:173), frequency - 4.0*sev (:199), noise + 0.25*sev (:200), fuel + 35 % (:215)",
                "avr_voltage: voltage +/- 21*sev, noise + 7*sev (:205-206)",
                "fault durations FAULTS (:33-38); ambient model 27 C +/- 1.8 seasonal, 4.0 diurnal (:45-51)",
                "(docstring: relative size of cooling and lubrication effects informed by the real Marine Engine Fault data; values themselves are set in code)"],
            "PUMP-001 (ml/asset_specs.py:108-119)": [
                "impeller_blockage: flow *(1-0.6 sev), pressure *(1-0.15 sev), current *(1-0.15 sev)",
                "seal_leak: pressure *(1-0.45 sev), flow *(1-0.15 sev)",
                "dry_running: flow *(1-0.9 sev), pressure *(1-0.7 sev), current *(1-0.35 sev), temperature +55 sev",
                "bearing_wear: vibration *(1+6.0 sev) (comment: real pump failure days about 7x healthy - anchored), temperature *(1+0.5 sev)",
                "unit params flow 18.0, pressure 3.2, rise 8.0 (:104-105); current and vibration anchored to NeWater (anchors)"],
            "AC-001 (ml/asset_specs.py:189-210)": [
                "low_refrigerant: anchored to LBNL field unit (:195-198); the large late terms (-0.75 lr^4, 6.0 lr^3) are estimates",
                "dirty_filter, compressor_wear, condenser_fan_failure: all multipliers estimates (origin note :131-132 says so)",
                "unit params suction 8.6, discharge 27.5, current 7.6, fan 0.62, supply 13.0, room 23.5 (:190-191)"],
            "FAN-001 (ml/asset_specs.py:280-291)": [
                "imbalance 1x vibration *(1+3.5 im) and bearing HF vibration *(1+3.5 bw): from the VBL-VA001 statement above (not re-derived)",
                "motor_overheating: speed *(1-0.30 mo), current *(1+0.35 mo), temperature +55 mo",
                "bearing_wear: speed *(1-0.04 bw), current *(1+0.06 bw), temperature *(1+0.25 bw)"]}},
    "5.4": {
        "generator_twin": ["HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42)", "matches", "ml/train_generator_twin.py fit_twin"],
        "generator_classifier": ["HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0, class_weight='balanced', random_state=42)", "matches", "ml/train_generator_twin.py main [2]"],
        "pump_ac_fan_twin": ["max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42", "matches", "ml/asset_pipeline.py:350"],
        "pump_ac_fan_classifier": ["max_iter=300 (NOT 400), learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0, class_weight='balanced', random_state=42", "DIFFERS: max_iter 300", "ml/asset_pipeline.py:361-362"],
        "own_normal_window": ["generator 288 (calibrate_generator_health.py:28, health_settings baseline_rows), pump 60 (asset_specs.py:70), AC 288 (:165), fan 240 (:249)", "matches", ""],
        "alert_confirmation_rows": ["generator 6, pump 3 (asset_specs.py:71), AC 6 (:166), fan 6 (:250)", "matches", ""],
        "alert_threshold": ["p >= 0.6: generator health_settings alarm_prob; assets ml/asset_pipeline.py:44", "matches", ""],
        "limits": ["amber = 99.5th percentile of healthy deviation on calibration machines, red = 2 x amber", "matches",
                   "ml/calibrate_generator_health.py:27; ml/asset_pipeline.py:373-374"],
        "other_differences": ["the deployed generator alert rule also includes 'a part red for 30 min' (generator_health.py:108-114) and the "
                              "'part must agree' setting (confirm_with_part=True); pump/AC/fan always require part agreement (asset_pipeline.py:194-198)",
                              "pump/AC/fan survival table uses TRAIN + CALIBRATION units (asset_pipeline.py:378); the generator now uses TRAIN only"]},
}


def fmt(v):
    return "—" if v is None else v


def main():
    gen_ev = ev_new["anomaly_per_reading"]; gen_ep = ev_new["anomaly_per_episode"]
    old_r = ev_old["anomaly_per_reading"]; old_ep = ev_old["anomaly_per_episode"]
    IF, OUR = "Baseline: Isolation Forest", "Our model: digital twin + classifier"
    old_vs_new = [
        ["Isolation Forest per-reading P / R / F1", f"{old_r[IF]['precision']} / {old_r[IF]['recall']} / {old_r[IF]['f1']}", f"{gen_ev[IF]['precision']} / {gen_ev[IF]['recall']} / {gen_ev[IF]['f1']}"],
        ["Our model per-reading P / R / F1", f"{old_r[OUR]['precision']} / {old_r[OUR]['recall']} / {old_r[OUR]['f1']}", f"{gen_ev[OUR]['precision']} / {gen_ev[OUR]['recall']} / {gen_ev[OUR]['f1']}"],
        ["Isolation Forest faults caught", old_ep[IF]["faults_caught"], gen_ep[IF]["faults_caught"]],
        ["Our faults caught", f"{old_ep[OUR]['faults_caught']} (any alert)", f"{gen_ep[OUR]['faults_caught']} (correct type)"],
        ["Our faults caught, correct type (deployed rule)", hs_old["evaluation_confirm_with_part"]["part must agree"]["faults_caught_right_type"], rule_new["results"]["part must agree"]["faults_caught_right_type"]],
        ["Isolation Forest median warning (days)", old_ep[IF]["median_warning_days"], gen_ep[IF]["median_warning_days"]],
        ["Our median warning (days)", f"{old_ep[OUR]['median_warning_days']} (first alert of any type)", f"{gen_ep[OUR]['median_warning_days']} (first correct alert)"],
        ["Isolation Forest false alerts / 1,000 h", old_ep[IF]["false_alerts_per_1000_running_hours"], gen_ep[IF]["false_alerts_per_1000_running_hours"]],
        ["Our false alerts / 1,000 h", old_ep[OUR]["false_alerts_per_1000_running_hours"], gen_ep[OUR]["false_alerts_per_1000_running_hours"]],
        ["RUL baseline MAE / RMSE (h)", f"{ev_old['remaining_life_hours']['baseline_always_training_median']['mae_hours']} / {ev_old['remaining_life_hours']['baseline_always_training_median']['rmse_hours']}",
         f"{ev_new['remaining_life_hours']['baseline_always_training_median']['mae_hours']} / {ev_new['remaining_life_hours']['baseline_always_training_median']['rmse_hours']}"],
        ["RUL ours MAE / RMSE (h)", f"{ev_old['remaining_life_hours']['our_model_survival_typical']['mae_hours']} / {ev_old['remaining_life_hours']['our_model_survival_typical']['rmse_hours']}",
         f"{ev_new['remaining_life_hours']['our_model_survival_typical']['mae_hours']} / {ev_new['remaining_life_hours']['our_model_survival_typical']['rmse_hours']}"],
        ["Cautious date held, survival only (%)", ev_old["remaining_life_hours"]["our_cautious_date_held_pct"], ev_new["remaining_life_hours"]["our_cautious_date_held_pct"]],
        ["Cautious date held, with headroom rule as deployed (%)", round(100 * rul_old["evaluation_unseen_generators"]["shutdown_after_cautious_date"], 1), round(100 * rul_new["evaluation_unseen_generators"]["shutdown_after_cautious_date"], 1)],
        ["Split", "32 train (calibration inside train) / 8 test", "24 train / 8 calibration / 8 test"],
    ]
    out = {
        "generated": datetime.now().isoformat(timespec="seconds"),
        "file_timestamps": {p: mtime(*p.split("/")) for p in [
            "ml/models/generator/twin.joblib", "ml/models/generator/fault_classifier.joblib", "ml/models/generator/twin_metadata.json",
            "ml/models/generator/health_settings.json", "ml/models/generator/rul_survival.json", "ml/reports/generator_evaluation.json",
            "ml/reports/generator_alert_rule.json", "data/processed/generator_scored.pkl"]},
        "part0": PART0,
        "part1": {"split": meta_new["split"], "warning_definition": ev_new["warning_definition"], "alert_rule_used": ev_new["alert_rule_used"],
                  "evaluation_files_now_contain": {"generator_evaluation.json our median_warning_days": gen_ep[OUR]["median_warning_days"],
                                                   "health_settings.json evaluation.new.median_warning_days": hs_new["evaluation"]["new"]["median_warning_days"],
                                                   "generator_alert_rule.json (deployed rule) median_warning_days": rule_new["results"]["part must agree"]["median_warning_days"]},
                  "legacy_classifier_only_in_train_generator_twin": {k: meta_new["evaluation_unseen_generators"][k] for k in ("legacy_episodes_caught", "legacy_median_warning_days", "legacy_false_alarms_per_1000_h")},
                  "evaluate_alert_rule_label_note": "in generator_alert_rule.json 'current rule' = confirm_with_part forced OFF; 'part must agree' = the deployed rule",
                  "old_vs_new": old_vs_new},
        "part2_generator": gen, "part2_7_assets": assets, "part3_realdata": real,
        "part4_system": system or {"status": "NOT RUN", "reason": "port 3000 is held by another program (pid 2812, 'node src/server.js', started 2026-11-29 00:27, "
                                   "running with 'npm test' and 'scripts/dev-db.js'); it answers /api/settings with {\"error\":{\"code\":\"not_found\"}}. "
                                   "The AAUA Keeper backend could not take the port. Not stopped (not part of this project); the frontend has "
                                   "http://localhost:3000 hard-coded, so moving the backend would be an unrequested change.",
                                   "prepared_script": "tests/system_evidence.mjs (role x route table on a DB copy, 100-call timing, Playwright screenshots 360/768/1920)"},
        "part5": PART5,
    }
    with open(R("ml", "reports", "dissertation_results.json"), "w") as fh:
        json.dump(out, fh, indent=2)

    L = []
    w = L.append
    w("# AAUA Keeper: dissertation results\n")
    w(f"Generated {out['generated']}. All model results are on held-out test units. Generator training data, AC and fan data are SIMULATED; the pump replay is simulated anchored to the real NeWater pump; Part 3 uses real data.\n")
    w("## Part 0: inspection and backup\n")
    for k, v in PART0.items():
        w(f"- **{k}**: {v if not isinstance(v, dict) else json.dumps(v)}")
    w("\n## Part 1: strict 24/8/8 generator retrain\n")
    sp = meta_new["split"]
    w(f"- Train (24): {', '.join(sp['train_units'])}\n- Calibration (8): {', '.join(sp['calibration_units'])}\n- Test (8): {', '.join(sp['test_units'])}")
    w(f"- Split checks: {json.dumps(sp['checks'])}")
    w(f"- Fit-frame checks: {json.dumps({k: (v['units_present'], v['calibration_or_test_units_present']) for k, v in sp['fit_frame_checks'].items()})}; survival table: {rul_new['survival_source_check']['units_present']} training units, calibration/test present: {rul_new['survival_source_check']['calibration_or_test_units_present'] or 'none'}")
    w(f"- Warning definition (everywhere): {ev_new['warning_definition']}")
    w(f"- Evaluation files now contain median warning: {json.dumps(out['part1']['evaluation_files_now_contain'])}")
    w(f"- Alert rule used (unchanged, kept from the old health_settings.json): {json.dumps(ev_new['alert_rule_used'])}")
    w(f"- New amber/red limits: {json.dumps(hs_new['limits'])} (old: {json.dumps(hs_old['limits'])})")
    w(f"- File timestamps: {json.dumps(out['file_timestamps'])}\n")
    w("### Generator: old vs new\n\n| Measure | Old (32/8, backup) | New (24/8/8) |\n|---|---|---|")
    for a, b, c in old_vs_new:
        w(f"| {a} | {b} | {c} |")
    w("\nThe old 13/13 and 12.4 days counted any alert; with the deployed rule the old models also caught 13/13 of the right type (10.7 days). The one new miss is a fuel_system episode on SIM-11.\n")
    w("## Part 2: generator results (8 test generators)\n")
    w("### 2.1 Twin error on healthy test readings\n\n| Signal | MAE | Healthy spread (residual std) | MAE % of spread | Signal std (healthy test) |\n|---|---|---|---|---|")
    for s, t in gen["twin_error_healthy_test"].items():
        w(f"| {s} | {t['mae']} | {t['healthy_spread_resid_std']} | {t['mae_pct_of_healthy_spread']} | {t['signal_std_on_healthy_test']} |")
    b = gen["healthy_burden"]
    w(f"\n### 2.2 Healthy-reading burden\n\n| Healthy test readings | With any alert | Any part not green | False-alert starts | Healthy running hours |\n|---|---|---|---|---|\n| {b['healthy_test_readings']:,} | {b['share_with_any_alert_pct']} % | {b['share_any_part_not_green_pct']} % | {b['false_alert_starts']} | {b['healthy_running_hours']} |\n\nNot green = {b['not_green_definition']}.\n")
    w("### 2.3 Alert-rule ablation (same classifier)\n\n| Rule | Faults caught | Median warning (days) | False alerts / 1,000 h | Alert starts |\n|---|---|---|---|---|")
    for k, v in gen["alert_rule_ablation"].items():
        w(f"| {k} | {v['faults_caught']} | {v['median_warning_days']} | {v['false_alerts_per_1000_h']} | {v['false_alert_starts']} |")
    w(f"\nDeployed rule: {gen['deployed_rule']}.\n")
    w("### 2.4 Per fault type (deployed rule) and per-class readings\n\n| Fault | Episodes | Caught | Median warning (days) | Missed units | Reading precision | Reading recall |\n|---|---|---|---|---|---|---|")
    pc = gen["per_class_readings"]
    for r in gen["per_fault"]:
        w(f"| {r['fault']} | {r['episodes']} | {r['caught']} | {fmt(r['median_warning_days'])} | {', '.join(r['missed_units']) or '—'} | {pc[r['fault']]['precision']} | {pc[r['fault']]['recall']} |")
    w(f"| none | — | — | — | — | {pc['none']['precision']} | {pc['none']['recall']} |")
    a = gen["act_within_coverage"]
    w(f"\n### 2.5 'Act within' coverage (shutdown on or after the shown date, headroom rule as deployed)\n\n| Fault | Alert readings | Held % |\n|---|---|---|")
    for f, p in a["per_fault_pct"].items():
        w(f"| {f} | {a['per_fault_readings'][f]} | {p} |")
    w(f"| **overall** | {a['alert_readings']} | {a['overall_pct']} |\n")
    w("### 2.6 Isolation Forest baseline vs our model (same test units; forest fitted on the 24 training units)\n\n| Model | Precision | Recall | F1 | Healthy OK | False alarm | Missed | Caught | Faults caught | Median warning (days) | False alerts / 1,000 h |\n|---|---|---|---|---|---|---|---|---|---|---|")
    for k in (IF, OUR):
        r, e = gen_ev[k], gen_ep[k]
        c = r["confusion"]
        w(f"| {k} | {r['precision']} | {r['recall']} | {r['f1']} | {c['healthy_ok']:,} | {c['false_alarm']:,} | {c['missed_fault']:,} | {c['fault_caught']:,} | {e['faults_caught']} | {e['median_warning_days']} | {e['false_alerts_per_1000_running_hours']} |")
    w("\n### 2.5b Cautious-date figures for pump, AC and fan\n\nPump 84.8 %, AC 78.9 %, fan 88.9 % (metrics.json remaining_life_shutdown_after_cautious_pct) "
      "use the SURVIVAL RANGE ONLY, no headroom rule (ml/asset_pipeline.py:390-392). Compare them with the generator's survival-only 75.8 %, "
      "not with its 85.3 % (which includes the headroom rule).\n")
    w("\n### 2.7 Pump, AC, fan (saved models, own test units; re-scoring reproduced the saved metrics exactly)\n")
    for asset, v in assets.items():
        s = v["summary"]
        w(f"#### {asset.upper()}\n\n- Split: {v['split_method']}; train {len(v['split']['train'])} / calibration {len(v['split']['calibration'])} / test {len(v['split']['test'])}; matches saved: {v['split_matches_saved']}")
        w(f"- Fitted on: {json.dumps(v['fitted_on'])}")
        w(f"- Faults caught {s['caught_right_type']}, median warning {s['median_warning_days']} days, false alerts {s['false_alerts_per_1000_h']} / 1,000 h, classifier macro F1 {s['classifier_macro_f1']}\n")
        w("| Fault | Episodes | Caught (right type) | Median warning (days) | Missed units |\n|---|---|---|---|---|")
        for r in v["per_fault"]:
            w(f"| {r['fault']} | {r['episodes']} | {r['caught_right_type']} | {fmt(r['median_warning_days'])} | {', '.join(r['missed_units']) or '—'} |")
        cm = v["confusion_matrix"]
        w("\nConfusion matrix (rows true, columns predicted, readings):\n\n| true \\ predicted | " + " | ".join(cm["labels"]) + " |\n|---" * (len(cm["labels"]) + 1) + "|")
        for lab, row in zip(cm["labels"], cm["rows_true_cols_predicted"]):
            w(f"| {lab} | " + " | ".join(f"{x:,}" for x in row) + " |")
        w("\n| Signal | MAE | Healthy spread | MAE % of spread |\n|---|---|---|---|")
        for sname, t in v["twin_error_healthy_test"].items():
            w(f"| {sname} | {t['mae']} {t['unit'].replace('Â', '')} | {t['healthy_spread_resid_std']} | {t['mae_pct_of_healthy_spread']} |")
        hb = v["healthy_burden"]
        w(f"\nHealthy burden: {hb['healthy_test_readings']:,} healthy readings; any alert {hb['share_with_any_alert_pct']} %; any part not green {hb['share_any_part_not_green_pct']} %; {hb['false_alert_starts']} false-alert starts in {hb['healthy_running_hours']} h.\n")
    w("## Part 3: real-data checks\n")
    p = real["3.1_newater_pump"]
    w(f"### 3.1 NeWater pump (real)\n\nPre-processing: {p['pre_processing']}. First documented failure day: {p['first_documented_failure_day']}.\n\n| Period | 5-min running rows | Health min / p10 / median / mean / max | Status share | Alert rows | First alert | Median vibration (mm/s) | Rows over ISO 1.8 / 4.5 |\n|---|---|---|---|---|---|---|---|")
    for name, k in (("Aug-Oct 2023 (failure)", "failure_period_aug_oct_2023"), ("Nov-Dec 2023 (healthy ref.)", "healthy_reference_nov_dec_2023")):
        q = p[k]; h = q["health"]
        w(f"| {name} | {q['running_5min_rows']} | {h['min']} / {h['p10']} / {h['median']} / {h['mean']} / {h['max']} | {json.dumps(q['status_share_pct'])} | {q['alert_rows']} | {fmt(q['first_alert'])} | {q['vibration_median_mms']} | {q['rows_over_iso_amber_1_8_pct']} % / {q['rows_over_iso_red_4_5_pct']} % |")
    w(f"\nFirst alert before the first documented failure: **{p['first_alert_before_first_documented_failure']}**. {p['note']}\n")
    w("### 3.2 Marine Engine Fault, sim-to-real (generator classifier, coolant + oil only)\n\n| Run | True fault | Most common prediction in fault rows | Rows not 'none' % | Alert | Alert class |\n|---|---|---|---|---|---|")
    for r in real["3.2_marine_engine_sim_to_real"]["runs"]:
        w(f"| {r['run']} | {r['true_fault']} | {r['predicted_class_most_common_in_fault_rows']} | {r['share_rows_not_none_pct']} | {r['alert']} | {fmt(r['alert_class'])} |")
    w(f"\nMethod: {real['3.2_marine_engine_sim_to_real']['method']}. The marine faults are not among the generator's five classes.\n")
    v3 = real["3.3_generator_vibration"]
    w(f"### 3.3 Generator vibration recording\n\nPeak **{v3['peak_hz']} Hz** (resolution {v3['frequency_resolution_hz']} Hz, {v3['seconds']} s at {v3['sample_rate_hz']} Hz) = **{v3['equivalent_rpm_if_rotation']} rpm** as shaft rotation. Top peaks: {v3['top5_peaks_hz']}. No committed script computed this before; ml/dissertation_realdata.py part33 does.\n")
    w("## Part 4: system testing\n")
    if system:
        r4 = system["4.1_roles"]
        w(f"### 4.1 Role x route (HTTP status; allowed = anything but 401/403)\n\n{r4.get('note', '')}\n")
        roles = ["admin", "manager", "technician", "executive", "student", "unauthenticated"]
        w("| Route | Intended | " + " | ".join(roles) + " | Mismatch |\n|---|---|" + "---|" * len(roles) + "---|")
        for row in r4["rows"]:
            w(f"| {row['route']} | {row['intended']} | " + " | ".join(str(row[r]) for r in roles) + f" | {'; '.join(row['mismatches']) or 'none'} |")
        t = system["4.2_timing"]
        w("\n### 4.2 Timing (100 sequential calls)\n\n| Path | Median (ms) | 95th percentile (ms) | Max (ms) |\n|---|---|---|---|")
        for k, v in t.items():
            w(f"| {k} ({v['url']}) | {v['median_ms']} | {v['p95_ms']} | {v['max_ms']} |")
        sh = system["4.3_screenshots"]
        w(f"\n### 4.3 Screenshots\n\n{len(sh['shots'])} screenshots in docs/screenshots/<width>/<page>.png (360, 768, 1920 px). "
          f"Horizontal scrolling at 360 px: {', '.join(sh['horizontal_scroll_at_360']) or 'none'}.\n")
        w("### 4.4 How things were started\n\nOne copy each, from the project folder: python ml/serve_generator.py (5000), python ml/serve_assets.py (5001), "
          "node backend/server.js (3000), npx vite --port 5173 (Frontend). Playwright: playwright-core 1.48.2 driving the installed Chrome "
          "(channel chrome, headless). The database was copied before the route tests and restored afterwards (identical MD5); the screenshots "
          "were taken on the restored database.\n")
    else:
        w(f"**NOT RUN.** {out['part4_system']['reason']} Prepared: {out['part4_system']['prepared_script']}.\n")
    w("## Part 5: features and configuration\n\n| Requirement | Status | Evidence |\n|---|---|---|")
    for r in PART5["FR"] + PART5["NFR"]:
        w(f"| {r[0]} | {r[1]} | {r[2]} |")
    w(f"\n### 5.2\n\n" + "\n".join(f"- **{k}**: {v}" for k, v in PART5["5.2"].items()))
    w(f"\n### 5.3\n\n{PART5['5.3']['vbl_va001']}\n\nEngineering estimates:\n")
    for m, items in PART5["5.3"]["engineering_estimates"].items():
        w(f"- **{m}**\n" + "\n".join(f"  - {i}" for i in items))
    w("\n### 5.4 Hyperparameters and settings\n\n| Item | Value in code | vs Chapter 3 | Where |\n|---|---|---|---|")
    for k, v in PART5["5.4"].items():
        if k == "other_differences":
            continue
        w(f"| {k} | {v[0]} | {v[1]} | {v[2]} |")
    w("\nOther differences:\n" + "\n".join(f"- {x}" for x in PART5["5.4"]["other_differences"]))
    open(R("ml", "reports", "dissertation_results.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
    print("saved ml/reports/dissertation_results.json and dissertation_results.md")


if __name__ == "__main__":
    main()
