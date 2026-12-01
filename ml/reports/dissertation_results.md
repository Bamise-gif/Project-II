# AAUA Keeper: dissertation results

Generated 2026-11-29T23:19:31. All model results are on held-out test units. Generator training data, AC and fan data are SIMULATED; the pump replay is simulated anchored to the real NeWater pump; Part 3 uses real data.

## Part 0: inspection and backup

- **services_stopped**: ports 5000, 5001, 3000, 5173 had no listeners after the stop
- **git**: {"branch": "phase-2-models-accounts-messaging", "head": "6bd5bb3", "modified": ["ml/models/generator/fault_classifier.joblib", "ml/models/generator/twin.joblib", "ml/models/generator/twin_metadata.json"], "untracked": ["ml/models/generator/rul.joblib"], "scripts_changed_vs_commit": "none (Copilot's script edits were already undone; git diff on ml/*.py was empty)"}
- **copilot_changes**: Copilot's four script edits are no longer in the working tree. Its run of train_generator_twin.py overwrote twin.joblib, fault_classifier.joblib and twin_metadata.json (git shows them modified) and wrote rul.joblib (untracked; the committed script also writes it). Its twin_metadata.json recorded a 24/8/8 split and classifier-only legacy results.
- **committed_split_before_this_run**: 32 train / 8 test (default_rng(0)); calibration = default_rng(1).choice of the 32 training units, i.e. calibration units were ALSO twin/classifier/survival training units
- **backup**: ml/_backup_before_claude_code/ (copy of ml/models and ml/reports, 179 MB); also campuspulse_before_part4.db
- **restore_original_models_not_done**: git checkout -- ml/models/generator/twin.joblib ml/models/generator/fault_classifier.joblib ml/models/generator/twin_metadata.json   (the pre-Copilot versions are in commit 6bd5bb3)

## Part 1: strict 24/8/8 generator retrain

- Train (24): SIM-03, SIM-05, SIM-06, SIM-08, SIM-10, SIM-12, SIM-13, SIM-14, SIM-15, SIM-18, SIM-20, SIM-22, SIM-23, SIM-24, SIM-25, SIM-26, SIM-29, SIM-30, SIM-31, SIM-32, SIM-35, SIM-36, SIM-37, SIM-39
- Calibration (8): SIM-04, SIM-07, SIM-16, SIM-19, SIM-27, SIM-33, SIM-34, SIM-38
- Test (8): SIM-00, SIM-01, SIM-02, SIM-09, SIM-11, SIM-17, SIM-21, SIM-28
- Split checks: {"n_units": 40, "n_train": 24, "n_calibration": 8, "n_test": 8, "train_calibration_disjoint": true, "train_test_disjoint": true, "calibration_test_disjoint": true, "union_is_all_units": true, "test_equals_expected": true, "calibration_equals_expected": true}
- Fit-frame checks: {"twin_fit_frame": [24, []], "twin_resid_frame": [24, []], "classifier_fit_frame": [24, []], "legacy_rul_fit_frame": [19, []]}; survival table: 19 training units, calibration/test present: none
- Warning definition (everywhere): days_to_failure at the first reading with the CORRECT alert (alert_state == fault type; for the unnamed Isolation Forest any alert); median over caught test episodes
- Evaluation files now contain median warning: {"generator_evaluation.json our median_warning_days": 10.6, "health_settings.json evaluation.new.median_warning_days": 10.552083333333329, "generator_alert_rule.json (deployed rule) median_warning_days": 10.6}
- Alert rule used (unchanged, kept from the old health_settings.json): {"confirm_with_part": true, "alarm_prob": 0.6, "alarm_rows": 6, "red_part_for_alarm_rows": true}
- New amber/red limits: {"coolant_c": {"amber": 1.47, "red": 2.94}, "oil_bar": {"amber": 0.64, "red": 1.28}, "battery_v": {"amber": 0.62, "red": 1.24}, "freq_hz": {"amber": 0.98, "red": 1.96}, "v_avg": {"amber": 1.15, "red": 2.29}} (old: {"coolant_c": {"amber": 1.39, "red": 2.77}, "oil_bar": {"amber": 0.53, "red": 1.06}, "battery_v": {"amber": 0.61, "red": 1.22}, "freq_hz": {"amber": 0.81, "red": 1.62}, "v_avg": {"amber": 1.14, "red": 2.29}})
- File timestamps: {"ml/models/generator/twin.joblib": "2026-11-29 00:15", "ml/models/generator/fault_classifier.joblib": "2026-11-29 00:15", "ml/models/generator/twin_metadata.json": "2026-11-29 00:15", "ml/models/generator/health_settings.json": "2026-11-29 00:18", "ml/models/generator/rul_survival.json": "2026-11-29 00:28", "ml/reports/generator_evaluation.json": "2026-11-29 21:43", "ml/reports/generator_alert_rule.json": "2026-11-29 00:30", "data/processed/generator_scored.pkl": "2026-11-29 00:27"}

### Generator: old vs new

| Measure | Old (32/8, backup) | New (24/8/8) |
|---|---|---|
| Isolation Forest per-reading P / R / F1 | 0.453 / 0.015 / 0.029 | 0.267 / 0.006 / 0.012 |
| Our model per-reading P / R / F1 | 0.974 / 0.978 / 0.976 | 0.978 / 0.974 / 0.976 |
| Isolation Forest faults caught | 5/13 | 3/13 |
| Our faults caught | 13/13 (any alert) | 12/13 (correct type) |
| Our faults caught, correct type (deployed rule) | 13/13 | 12/13 |
| Isolation Forest median warning (days) | 8.1 | 5.8 |
| Our median warning (days) | 12.4 (first alert of any type) | 10.6 (first correct alert) |
| Isolation Forest false alerts / 1,000 h | 1.15 | 0.86 |
| Our false alerts / 1,000 h | 0.86 | 0.76 |
| RUL baseline MAE / RMSE (h) | 123.8 / 144.0 | 134.2 / 154.1 |
| RUL ours MAE / RMSE (h) | 89.0 / 110.9 | 96.8 / 130.3 |
| Cautious date held, survival only (%) | 75.8 | 75.8 |
| Cautious date held, with headroom rule as deployed (%) | 85.0 | 85.3 |
| Split | 32 train (calibration inside train) / 8 test | 24 train / 8 calibration / 8 test |

The old 13/13 and 12.4 days counted any alert; with the deployed rule the old models also caught 13/13 of the right type (10.7 days). The one new miss is a fuel_system episode on SIM-11.

## Part 2: generator results (8 test generators)

### 2.1 Twin error on healthy test readings

| Signal | MAE | Healthy spread (residual std) | MAE % of spread | Signal std (healthy test) |
|---|---|---|---|---|
| coolant_c | 1.0547 | 1.6898 | 62.4 | 1.9872 |
| oil_bar | 0.1893 | 0.1903 | 99.5 | 0.2316 |
| battery_v | 0.139 | 0.1437 | 96.7 | 0.1634 |
| freq_hz | 0.0981 | 0.1283 | 76.4 | 0.3105 |
| v_avg | 0.4335 | 0.544 | 79.7 | 0.8276 |

### 2.2 Healthy-reading burden

| Healthy test readings | With any alert | Any part not green | False-alert starts | Healthy running hours |
|---|---|---|---|---|
| 125,745 | 0.108 % | 7.634 % | 8 | 10478.8 |

Not green = part score < 99.5 (cooling, oil, alternator, battery) or engine score < 90 (generator_health.part_colour).

### 2.3 Alert-rule ablation (same classifier)

| Rule | Faults caught | Median warning (days) | False alerts / 1,000 h | Alert starts |
|---|---|---|---|---|
| A_classifier_only (p>=0.6 for 6 rows) | 12/13 | 10.55 | 15.364 | 161 |
| B_classifier + 6 rows + own part outside range | 12/13 | 10.55 | 0.286 | 3 |
| C_B + part red for 30 min (deployed if confirm_with_part=True) | 12/13 | 10.55 | 0.763 | 8 |

Deployed rule: C.

### 2.4 Per fault type (deployed rule) and per-class readings

| Fault | Episodes | Caught | Median warning (days) | Missed units | Reading precision | Reading recall |
|---|---|---|---|---|---|---|
| avr_voltage | 2 | 2 | 13.46 | — | 0.987 | 0.936 |
| charging_alternator | 3 | 3 | 8.96 | — | 0.855 | 0.98 |
| cooling_system | 2 | 2 | 8.74 | — | 0.925 | 0.835 |
| fuel_system | 5 | 4 | 11.6 | SIM-11 | 1.0 | 0.647 |
| lubrication | 1 | 1 | 9.86 | — | 0.127 | 1.0 |
| none | — | — | — | — | 0.998 | 0.96 |

### 2.5 'Act within' coverage (shutdown on or after the shown date, headroom rule as deployed)

| Fault | Alert readings | Held % |
|---|---|---|
| avr_voltage | 937 | 100.0 |
| charging_alternator | 1366 | 96.2 |
| cooling_system | 778 | 86.9 |
| fuel_system | 1731 | 98.0 |
| lubrication | 803 | 21.0 |
| **overall** | 5615 | 85.3 |

### 2.6 Isolation Forest baseline vs our model (same test units; forest fitted on the 24 training units)

| Model | Precision | Recall | F1 | Healthy OK | False alarm | Missed | Caught | Faults caught | Median warning (days) | False alerts / 1,000 h |
|---|---|---|---|---|---|---|---|---|---|---|
| Baseline: Isolation Forest | 0.267 | 0.006 | 0.012 | 125,638 | 107 | 6,284 | 39 | 3/13 | 5.8 | 0.86 |
| Our model: digital twin + classifier | 0.978 | 0.974 | 0.976 | 125,609 | 136 | 166 | 6,157 | 12/13 | 10.6 | 0.76 |

### 2.5b Cautious-date figures for pump, AC and fan

Pump 84.8 %, AC 78.9 %, fan 88.9 % (metrics.json remaining_life_shutdown_after_cautious_pct) use the SURVIVAL RANGE ONLY, no headroom rule (ml/asset_pipeline.py:390-392). Compare them with the generator's survival-only 75.8 %, not with its 85.3 % (which includes the headroom rule).


### 2.7 Pump, AC, fan (saved models, own test units; re-scoring reproduced the saved metrics exactly)

#### PUMP

- Split: asset_pipeline.main step 3: np.random.default_rng(0).permutation(sorted units); first 25 % test, next 25 % calibration, rest train; train 20 / calibration 10 / test 10; matches saved: {'train': True, 'calibration': True, 'test': True}
- Fitted on: {"twin": "healthy readings of TRAIN units only (80 % fit, 20 % residual spread)", "classifier": "TRAIN units only", "part_limits": "healthy readings of CALIBRATION units", "survival_table": "alerts on TRAIN + CALIBRATION units (score(df[unit in calib_u + train_u]))"}
- Faults caught 80/84, median warning 16.8 days, false alerts 0.0 / 1,000 h, classifier macro F1 0.848

| Fault | Episodes | Caught (right type) | Median warning (days) | Missed units |
|---|---|---|---|---|
| bearing_wear | 17 | 17 | 32.6 | — |
| dry_running | 23 | 21 | 0.9 | PUMP-SIM-18, PUMP-SIM-34 |
| impeller_blockage | 30 | 29 | 17.3 | PUMP-SIM-27 |
| seal_leak | 14 | 13 | 24.0 | PUMP-SIM-04 |

Confusion matrix (rows true, columns predicted, readings):

| true \ predicted | bearing_wear | dry_running | impeller_blockage | none | seal_leak |
|--- |
|--- |
|--- |
|--- |
|--- |
|---|
| bearing_wear | 2,470 | 0 | 0 | 0 | 1 |
| dry_running | 0 | 162 | 0 | 0 | 0 |
| impeller_blockage | 0 | 0 | 2,162 | 71 | 15 |
| none | 0 | 0 | 1,362 | 11,818 | 1,439 |
| seal_leak | 0 | 0 | 10 | 41 | 1,129 |

| Signal | MAE | Healthy spread | MAE % of spread |
|---|---|---|---|
| flow_m3h | 0.8139 m³/h | 0.6077 | 133.9 |
| discharge_bar | 0.0638 bar | 0.1097 | 58.2 |
| current_a | 0.2465 A | 0.2315 | 106.5 |
| motor_temp_c | 0.4816 °C | 0.5856 | 82.2 |
| vibration_mms | 0.0634 mm/s | 0.0702 | 90.3 |

Healthy burden: 14,619 healthy readings; any alert 0.0 %; any part not green 2.729 %; 0 false-alert starts in 1218.2 h.

#### AC

- Split: asset_pipeline.main step 3: np.random.default_rng(0).permutation(sorted units); first 25 % test, next 25 % calibration, rest train; train 12 / calibration 6 / test 6; matches saved: {'train': True, 'calibration': True, 'test': True}
- Fitted on: {"twin": "healthy readings of TRAIN units only (80 % fit, 20 % residual spread)", "classifier": "TRAIN units only", "part_limits": "healthy readings of CALIBRATION units", "survival_table": "alerts on TRAIN + CALIBRATION units (score(df[unit in calib_u + train_u]))"}
- Faults caught 19/22, median warning 15.3 days, false alerts 0.52 / 1,000 h, classifier macro F1 0.908

| Fault | Episodes | Caught (right type) | Median warning (days) | Missed units |
|---|---|---|---|---|
| compressor_wear | 5 | 4 | 16.4 | AC-SIM-10 |
| condenser_fan_failure | 4 | 4 | 7.5 | — |
| dirty_filter | 4 | 4 | 24.4 | — |
| low_refrigerant | 9 | 7 | 15.3 | AC-SIM-11, AC-SIM-21 |

Confusion matrix (rows true, columns predicted, readings):

| true \ predicted | compressor_wear | condenser_fan_failure | dirty_filter | low_refrigerant | none |
|--- |
|--- |
|--- |
|--- |
|--- |
|---|
| compressor_wear | 17,722 | 0 | 0 | 0 | 239 |
| condenser_fan_failure | 0 | 6,275 | 0 | 0 | 0 |
| dirty_filter | 0 | 0 | 24,143 | 0 | 0 |
| low_refrigerant | 0 | 0 | 0 | 37,916 | 16,709 |
| none | 76 | 0 | 3 | 24,047 | 183,420 |

| Signal | MAE | Healthy spread | MAE % of spread |
|---|---|---|---|
| supply_c | 0.4849 °C | 0.4265 | 113.7 |
| return_c | 0.751 °C | 0.4735 | 158.6 |
| comp_current_a | 0.1902 A | 0.1879 | 101.2 |
| suction_bar | 0.1908 bar | 0.2496 | 76.5 |
| discharge_bar | 0.4914 bar | 0.8364 | 58.8 |
| fan_current_a | 0.0152 A | 0.024 | 63.5 |

Healthy burden: 207,546 healthy readings; any alert 0.082 %; any part not green 2.318 %; 9 false-alert starts in 17295.5 h.

#### FAN

- Split: asset_pipeline.main step 3: np.random.default_rng(0).permutation(sorted units); first 25 % test, next 25 % calibration, rest train; train 12 / calibration 6 / test 6; matches saved: {'train': True, 'calibration': True, 'test': True}
- Fitted on: {"twin": "healthy readings of TRAIN units only (80 % fit, 20 % residual spread)", "classifier": "TRAIN units only", "part_limits": "healthy readings of CALIBRATION units", "survival_table": "alerts on TRAIN + CALIBRATION units (score(df[unit in calib_u + train_u]))"}
- Faults caught 26/26, median warning 17.0 days, false alerts 0.0 / 1,000 h, classifier macro F1 0.995

| Fault | Episodes | Caught (right type) | Median warning (days) | Missed units |
|---|---|---|---|---|
| bearing_wear | 8 | 8 | 17.5 | — |
| imbalance | 7 | 7 | 26.2 | — |
| motor_overheating | 11 | 11 | 13.2 | — |

Confusion matrix (rows true, columns predicted, readings):

| true \ predicted | bearing_wear | imbalance | motor_overheating | none |
|--- |
|--- |
|--- |
|--- |
|---|
| bearing_wear | 7,793 | 0 | 0 | 0 |
| imbalance | 0 | 12,354 | 0 | 416 |
| motor_overheating | 0 | 0 | 9,212 | 0 |
| none | 0 | 0 | 0 | 80,611 |

| Signal | MAE | Healthy spread | MAE % of spread |
|---|---|---|---|
| current_a | 0.0086 A | 0.0149 | 57.2 |
| speed_rpm | 4.8712 rpm | 6.4257 | 75.8 |
| motor_temp_c | 0.9102 °C | 1.024 | 88.9 |
| vib_1x_mms | 0.0431 mm/s | 0.0605 | 71.2 |
| vib_hf_g | 0.0032 g | 0.0047 | 67.4 |

Healthy burden: 80,611 healthy readings; any alert 0.0 %; any part not green 2.149 %; 0 false-alert starts in 6717.6 h.

## Part 3: real-data checks

### 3.1 NeWater pump (real)

Pre-processing: ml/live_readings.py to_rows (running filter vibration >= 0.3 mm/s, first 2 min of each run dropped, 5-minute means) + score (own normal = first 48 running rows, min 12; ISO 10816 amber 1.8 / red 4.5 mm/s; 80 C surface red) - the same code as the live CSV upload. First documented failure day: 2023-09-08.

| Period | 5-min running rows | Health min / p10 / median / mean / max | Status share | Alert rows | First alert | Median vibration (mm/s) | Rows over ISO 1.8 / 4.5 |
|---|---|---|---|---|---|---|---|
| Aug-Oct 2023 (failure) | 239 | 40.0 / 40.0 / 75.0 / 69.6 / 100.0 | {"attention": 76.1, "critical": 18.9, "healthy": 5.0} | 48 | 2023-10-10 07:40:00 | 4.35 | 95.0 % / 18.9 % |
| Nov-Dec 2023 (healthy ref.) | 148 | 68.0 / 71.0 / 83.0 / 86.4 / 100.0 | {"healthy": 54.4, "attention": 45.6} | 0 | — | 0.7 | 0.0 % / 0.0 % |

First alert before the first documented failure: **False**. Each period is uploaded on its own, so each learns its own normal from its first running rows: the failure period's 'normal' is learned from already-rough running. The 97-day recording gap starts 2023-12-07.

### 3.2 Marine Engine Fault, sim-to-real (generator classifier, coolant + oil only)

| Run | True fault | Most common prediction in fault rows | Rows not 'none' % | Alert | Alert class |
|---|---|---|---|---|---|
| AC_Fouling/AC_Fouling_40_Load.csv | charge_air_cooler_fouling | none | 0.0 | False | — |
| AC_Fouling/AC_Fouling_60_Load.csv | charge_air_cooler_fouling | none | 0.0 | False | — |
| AC_Fouling/AC_Fouling_75_Load.csv | charge_air_cooler_fouling | none | 0.0 | False | — |
| AC_Fouling/AC_Fouling_85_Load.csv | charge_air_cooler_fouling | none | 0.9 | False | — |
| AF_Clogging/AF_Clogging_40_Load.csv | air_filter_clogging | none | 29.4 | True | lubrication |
| AF_Clogging/AF_Clogging_60_Load.csv | air_filter_clogging | none | 2.0 | False | — |
| AF_Clogging/AF_Clogging_75_Load.csv | air_filter_clogging | none | 0.0 | False | — |
| AF_Clogging/AF_Clogging_85_Load.csv | air_filter_clogging | none | 0.0 | False | — |
| Pump_Cavitation/CW_Pump_Cavitation_60_Load.csv | coolant_pump_cavitation | none | 18.3 | True | cooling_system |
| Pump_Cavitation/CW_Pump_Cavitation_85_Load.csv | coolant_pump_cavitation | lubrication | 66.5 | True | lubrication |
| Turbine_Degradation/Turbine_Degradation_40_Load.csv | turbocharger_degradation | none | 2.8 | False | — |
| Turbine_Degradation/Turbine_Degradation_60_Load.csv | turbocharger_degradation | none | 0.0 | False | — |
| Turbine_Degradation/Turbine_Degradation_85_Load.csv | turbocharger_degradation | none | 0.0 | False | — |

Method: GEN-001 classifier; only coolant temperature and oil pressure deviations are available, all other features set as in train_generator_twin.py section [4]; alert = same non-normal class with p >= 0.6 for 30 min (classifier-only: the part and red rules need readings this dataset does not have). The marine faults are not among the generator's five classes.

### 3.3 Generator vibration recording

Peak **24.9 Hz** (resolution 0.048 Hz, 291.6 s at 195.0 Hz) = **1494 rpm** as shaft rotation. Top peaks: [24.9, 24.86, 37.33, 24.95, 37.38]. No committed script computed this before; ml/dissertation_realdata.py part33 does.

## Part 4: system testing

### 4.1 Role x route (HTTP status; allowed = anything but 401/403)

exec1 is 'rejected' in the live database; for this test it was set to 'active' on the database, which was then restored from ml/_backup_before_claude_code/campuspulse_before_part4.db

| Route | Intended | admin | manager | technician | executive | student | unauthenticated | Mismatch |
|---|---|---|---|---|---|---|---|---|
| GET /api/reports | admin, manager, technician, executive, student | 200 | 200 | 200 | 200 | 200 | 401 | none |
| POST /api/reports | admin, manager, technician, executive, student | 400 | 400 | 400 | 400 | 400 | 401 | none |
| PATCH /api/reports/999999 | admin, manager, technician | 200 | 200 | 200 | 403 | 403 | 401 | none |
| GET /api/workorders | admin, manager, technician, executive | 200 | 200 | 200 | 200 | 403 | 401 | none |
| POST /api/workorders | admin, manager, technician | 200 | 200 | 200 | 403 | 403 | 401 | none |
| PATCH /api/workorders/999999 | admin, manager, technician | 200 | 200 | 200 | 403 | 403 | 401 | none |
| POST /api/messages/report/999999 | admin, manager, technician, executive, student | 404 | 404 | 404 | 404 | 404 | 401 | none |
| GET /api/users | admin | 200 | 403 | 403 | 403 | 403 | 401 | none |
| PATCH /api/users/999999 | admin | 404 | 403 | 403 | 403 | 403 | 401 | none |
| GET /api/staff-codes | admin | 200 | 403 | 403 | 403 | 403 | 401 | none |
| PATCH /api/settings | admin, manager | 200 | 200 | 403 | 403 | 403 | 401 | none |
| POST /api/demo/fault | admin | 200 | 403 | 403 | 403 | 403 | 401 | none |
| POST /api/assets/PUMP-001/live/upload | admin, manager, technician | 400 | 400 | 400 | 403 | 403 | 401 | none |
| GET /api/reports/download/maintenance | admin, manager, technician, executive | 200 | 200 | 200 | 200 | 403 | 401 | none |
| POST /api/predict | admin, manager, technician, executive, student | 502 | 502 | 502 | 502 | 502 | 502 | unauthenticated ALLOWED (502) |
| GET /api/settings | admin, manager, technician, executive, student | 200 | 200 | 200 | 200 | 200 | 200 | unauthenticated ALLOWED (200) |

### 4.2 Timing (100 sequential calls)

| Path | Median (ms) | 95th percentile (ms) | Max (ms) |
|---|---|---|---|
| backend_generator_health (http://127.0.0.1:3000/api/generator/health) | 9.3 | 19.2 | 33.3 |
| model_service_direct (http://127.0.0.1:5000/generator/state) | 7 | 16.3 | 22 |

### 4.3 Screenshots

42 screenshots in docs/screenshots/<width>/<page>.png (360, 768, 1920 px). Horizontal scrolling at 360 px: none.

### 4.4 How things were started

One copy each, from the project folder: python ml/serve_generator.py (5000), python ml/serve_assets.py (5001), node backend/server.js (3000), npx vite --port 5173 (Frontend). Playwright: playwright-core 1.48.2 driving the installed Chrome (channel chrome, headless). The database was copied before the route tests and restored afterwards (identical MD5); the screenshots were taken on the restored database.

## Part 5: features and configuration

| Requirement | Status | Evidence |
|---|---|---|
| FR1 readings from replayed controller feed or CSV upload | Built | ml/serve_generator.py:105 (replay); backend/server.js:305 (CSV upload) |
| FR2 twin expected value | Built | ml/serve_generator.py:68; ml/train_generator_twin.py fit_twin |
| FR3 health score | Built | ml/generator_health.py:88 |
| FR4 fault named before shutdown | Built | ml/generator_health.py:106 (12/13 test faults named before shutdown) |
| FR5 remaining-life range | Built | ml/generator_health.py:217; ml/serve_generator.py:205 |
| FR6 alert only after persistence | Built | ml/generator_health.py:90-106 (alarm_rows = 6) |
| FR7 suggested fix with causes, steps, parts | Built | ml/twin_decisions.py:28 (FIXES), :98 (suggest) |
| FR8 work orders create/assign/close; technicians online | Built | backend/server.js:451, :164, :543; online flag :147-150 |
| FR9 student report with photo/voice and alert-all | Built | backend/server.js:358-362; Frontend/src/components/Attachments.jsx:34 |
| FR10 role-based access | Built (2 open routes remain) | backend/server.js:33 requireRole; Part 4.1: all 5 roles match the intended access on the tested routes except POST /api/predict and GET /api/settings, which need no sign-in |
| FR11 what-if scenarios | Built | ml/twin_decisions.py:176 |
| FR12 3D twin with sound and alarm | Built | Frontend/src/components/Model3D.jsx:3, :136; Frontend/src/machineSound.js |
| FR13 CSV report download | Built | backend/server.js:577; Frontend/src/components/ReportsScreen.jsx:25 |
| FR14 fault simulation | Built | backend/server.js:273 (assets), :509 (generator) |
| NFR1 <= 1 false alert / 1,000 h | Met on test units | generator 0.76, pump 0, AC 0.52, fan 0 (Part 2) |
| NFR3 every page labels data origin | Partly | label shown: Dashboard (DashboardScreen.jsx:193), Live Monitoring (:25), Digital Twin (TwinScreen.jsx:56, TwinLoop.jsx:20, Model3D.jsx:208), machine pages (AssetScreen.jsx:14, GeneratorScreen.jsx:141), Predictions upload card (LiveUpload.jsx:48), Landing (LandingScreen.jsx:93), Reports CSV column (ReportsScreen.jsx:29). NOT shown: Equipment (only a SIMULATED tag during a fault simulation), Alerts (only a SIMULATED tag), Predictions table, Reports page body. No machine data, so not applicable: Help desk, Maintenance, Settings, Users, Sign in |
| NFR4 explainable alerts | Built | ml/generator_health.py:239 describe() names the fault or part and reading |
| NFR5 hashed passwords, signed tokens, role checks on every API | Partly | bcrypt backend/server.js:3, jwt backend/server.js:6. Routes with NO role check: POST /api/signup :167, GET /api/assets :256, GET /api/assets/:id/health :260, /trend :264, /demo :269, /live :283, GET /api/buildings :439, POST /api/predict :459, GET /api/generator/latest :469, /health :477, /trend :483, GET /api/twin :490, GET /api/demo :502, GET /api/settings :519, POST /api/students/register :550, POST /api/login :553, GET /api/reports/download/:type :577 (exports help-desk and work-order data), GET /api/sensors/latest :609, /trend/:id :621, /trend-all :645. FIXED 2026-11-29: GET /api/reports/download/:type now requires a staff role (backend/server.js:577; the Reports page downloads with the token, ReportsScreen.jsx downloadFromBackend) |
| NFR6 responsive 360-1920 px | Met | Part 4.3: 14 pages x 360/768/1920 px (docs/screenshots/); no horizontal scrolling at 360 px |
| NFR7 refresh / timing | Met | Frontend/src/App.jsx:201 (1 s generator), :226 (1 s assets), :161/:174 (15 s); Part 4.2: health via backend median 9.3 ms, p95 19.2 ms; model service median 7.0 ms, p95 16.3 ms (100 calls each) |
| NFR8 new source without screen changes | Built | backend/server.js:305 (CSV upload into the same /health shape); ml/live_readings.py |

### 5.2

- **offline_buffering**: not built (no buffer/queue/retry of readings anywhere in ml/, backend/, Frontend/src)
- **drift_detection**: not built (no concept-drift or model-performance monitoring; 'drift' appears only as an AVR fault description)
- **scheduling**: not built for maintenance scheduling. Exists only: a 15-second auto work-order check (backend/server.js:705) and simulator run schedules (ml/asset_specs.py:76, :171, :255)

### 5.3

Multipliers are typed constants in ml/asset_specs.py:290-291 ((1 + 3.5 * im) for 1x vibration, (1 + 3.5 * bw) for high-frequency vibration), justified by the docstring ml/asset_specs.py:16-17 ('vibration grows about 3-4x with unbalance and 2-3x with a bearing fault'), source VBL-VA001 (Zenodo 7006575). The files data/external/vbl_va001/feature_VBL-VA001.csv (3,451 rows, no header) and label_VBL-VA001.csv (3,999 rows) are in the repo but NO script reads them, and their row counts do not match, so the multipliers cannot be re-derived from repo data.

Engineering estimates:

- **GEN-001 (ml/simulate_generator.py)**
  - cooling_system: coolant target + sev*(15 + 6*load) + sev*0.4*(ambient-27) (:179)
  - lubrication: oil * (1 - 0.82*sev) (:189), coolant + 2.5*sev (:181)
  - charging_alternator: battery falls to rest voltage, extra -1.8 V after sev 0.7 (:194)
  - fuel_system: capacity 1 - 0.55*sev (:173), frequency - 4.0*sev (:199), noise + 0.25*sev (:200), fuel + 35 % (:215)
  - avr_voltage: voltage +/- 21*sev, noise + 7*sev (:205-206)
  - fault durations FAULTS (:33-38); ambient model 27 C +/- 1.8 seasonal, 4.0 diurnal (:45-51)
  - (docstring: relative size of cooling and lubrication effects informed by the real Marine Engine Fault data; values themselves are set in code)
- **PUMP-001 (ml/asset_specs.py:108-119)**
  - impeller_blockage: flow *(1-0.6 sev), pressure *(1-0.15 sev), current *(1-0.15 sev)
  - seal_leak: pressure *(1-0.45 sev), flow *(1-0.15 sev)
  - dry_running: flow *(1-0.9 sev), pressure *(1-0.7 sev), current *(1-0.35 sev), temperature +55 sev
  - bearing_wear: vibration *(1+6.0 sev) (comment: real pump failure days about 7x healthy - anchored), temperature *(1+0.5 sev)
  - unit params flow 18.0, pressure 3.2, rise 8.0 (:104-105); current and vibration anchored to NeWater (anchors)
- **AC-001 (ml/asset_specs.py:189-210)**
  - low_refrigerant: anchored to LBNL field unit (:195-198); the large late terms (-0.75 lr^4, 6.0 lr^3) are estimates
  - dirty_filter, compressor_wear, condenser_fan_failure: all multipliers estimates (origin note :131-132 says so)
  - unit params suction 8.6, discharge 27.5, current 7.6, fan 0.62, supply 13.0, room 23.5 (:190-191)
- **FAN-001 (ml/asset_specs.py:280-291)**
  - imbalance 1x vibration *(1+3.5 im) and bearing HF vibration *(1+3.5 bw): from the VBL-VA001 statement above (not re-derived)
  - motor_overheating: speed *(1-0.30 mo), current *(1+0.35 mo), temperature +55 mo
  - bearing_wear: speed *(1-0.04 bw), current *(1+0.06 bw), temperature *(1+0.25 bw)

### 5.4 Hyperparameters and settings

| Item | Value in code | vs Chapter 3 | Where |
|---|---|---|---|
| generator_twin | HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42) | matches | ml/train_generator_twin.py fit_twin |
| generator_classifier | HistGradientBoostingClassifier(max_iter=400, learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0, class_weight='balanced', random_state=42) | matches | ml/train_generator_twin.py main [2] |
| pump_ac_fan_twin | max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42 | matches | ml/asset_pipeline.py:350 |
| pump_ac_fan_classifier | max_iter=300 (NOT 400), learning_rate=0.05, max_leaf_nodes=31, l2_regularization=1.0, class_weight='balanced', random_state=42 | DIFFERS: max_iter 300 | ml/asset_pipeline.py:361-362 |
| own_normal_window | generator 288 (calibrate_generator_health.py:28, health_settings baseline_rows), pump 60 (asset_specs.py:70), AC 288 (:165), fan 240 (:249) | matches |  |
| alert_confirmation_rows | generator 6, pump 3 (asset_specs.py:71), AC 6 (:166), fan 6 (:250) | matches |  |
| alert_threshold | p >= 0.6: generator health_settings alarm_prob; assets ml/asset_pipeline.py:44 | matches |  |
| limits | amber = 99.5th percentile of healthy deviation on calibration machines, red = 2 x amber | matches | ml/calibrate_generator_health.py:27; ml/asset_pipeline.py:373-374 |

Other differences:
- the deployed generator alert rule also includes 'a part red for 30 min' (generator_health.py:108-114) and the 'part must agree' setting (confirm_with_part=True); pump/AC/fan always require part agreement (asset_pipeline.py:194-198)
- pump/AC/fan survival table uses TRAIN + CALIBRATION units (asset_pipeline.py:378); the generator now uses TRAIN only
