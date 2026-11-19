# AAUA Keeper: project review

A plain-language review of the data, models and results, written to learn from and defend at the showcase.

**How to read this:**
- Every number comes from a file in the project. The file is named after the number in brackets, like this: `(ml/models/pump/metrics.json)`.
- If a number was not in the files, it says **not found**.
- No code was changed, no model was retrained, and no long job was rerun to write this review.

**Words used throughout:**
- **Real data:** measured on a real machine (not ours).
- **Simulated data:** made by our own simulator program.
- **Hybrid data:** simulated, but with sizes and levels taken from real data or real specifications.
- **Unit:** one machine in a simulated fleet. For example, SIM-11 is one simulated generator.
- **Twin / digital twin:** a model that predicts what a healthy machine *should* read right now, given its load and the weather.
- **Deviation:** how far a reading is from the twin's expected value. It is measured in "healthy spreads": 1.0 means as far off as normal day-to-day noise; 3.0 means three times that.

---

## Part A. The generator (GEN-001, Mikano SP-20)

### A1. Data collection

| Dataset | Real, simulated or hybrid | Where it came from | Size | Signals | Period |
|---|---|---|---|---|---|
| Marine Engine Fault Dataset v1.0 | **Real** (a different, larger marine diesel engine on a test bench) | Zenodo, doi 10.5281/zenodo.19857425, CC BY 4.0 `(ml/prepare_generator.py)` | 76,185 rows from 13 test runs, one reading every 2 seconds `(data/processed/generator.csv; ml/prepare_generator.py)` | load, coolant temperatures in/out, lube oil temperature and pressure, coolant pump and circuit pressure, air filter pressure drop, fuel flow, exhaust temperature `(data/processed/generator.csv)` | each run is a single test session; calendar dates **not found** |
| Simulated SP-20 fleet | **Hybrid**: simulated, anchored to the SP-20 datasheet, DSE alarm limits and the marine dataset `(ml/simulate_generator.py)` | our simulator `ml/simulate_generator.py`, fixed seed 7 | 775,474 rows (one per 5 minutes **while running**), 40 generators, 62 fault episodes `(data/processed/generator_sim.csv.gz; data/processed/generator_sim_episodes.csv)` | coolant, oil pressure, battery voltage, frequency, 3-phase voltage and current, kW, power factor, fuel level, run hours, ambient temperature `(data/processed/generator_sim.csv.gz)` | 2025-01-01 to 2025-12-31 (simulated year) `(data/processed/generator_sim.csv.gz)` |
| Combined DSE dataset (built by a teammate) | Mixed: 411 real rows, 4,194,034 simulated rows `(data/processed/generator_dse_aligned.csv.gz)` | `ml/build_generator_dse_dataset.py` | 4,194,445 rows, 53 runs | load, coolant, oil, battery, frequency, voltage, current, anomaly label, remaining life | not used by the models the app runs |

**What was missing:**
- The university generator has **no sensors** and no history of readings.
- No public dataset follows a small standby generator from healthy all the way to failure `(ml/simulate_generator.py)`.

**How we filled the gap:**
- We wrote a simulator of a 20 kVA generator, as a DSE controller would see it.
- Its rules come from the SP-20 datasheet (20 kVA, 16 kW, 1500 rpm, 50 Hz), typical small-diesel behaviour, the DSE shutdown limits, and the relative size of faults seen in the real marine data `(ml/simulate_generator.py)`.
- It simulates a year of Nigerian grid outages for 40 generators, each with five gradual faults that end in the controller's own shutdown.
- All 62 fault episodes end in a shutdown `(data/processed/generator_sim_episodes.csv)`.

**Why this is honest:**
- Every simulated row carries `data_origin = simulated` `(data/processed/generator_sim.csv.gz)`.
- The app labels the data "Hybrid" on every screen.
- The real marine data is used only to set fault sizes and to run a check of how the model does on real data; it is not mixed into the training data `(ml/models/generator/twin_metadata.json, "training_data")`.

### A2. Cleaning

**Real marine data** `(ml/prepare_generator.py)`
- **Change from the run's own normal.** Each reading becomes "how far from the healthy start of this run". *Why:* the marine engine is much bigger than an SP-20, so raw values do not transfer, but changes do.
- **Smoothing.** A 30-second rolling median (15 rows × 2 s). *Why:* single-reading spikes would cause false alarms.
- **Dropped:** `Reference_Data.csv`. *Why:* its load keeps changing, so it has no single healthy baseline.
- **Dropped:** the injector-nozzle files. *Why:* they are faulty from the first row, so there is no healthy start to compare against.

**Simulated fleet** `(ml/simulate_generator.py; ml/train_generator_twin.py; ml/generator_health.py)`
- **One interval.** One reading every 5 minutes, only while the generator runs. *Why:* that is how a DSE controller logs, and it keeps every source on one interval.
- **Restart windows at each start.** The 30-minute and 3-hour averages restart whenever the generator starts. *Why:* a cold engine reads differently. The first 30 minutes of each run show the last result instead.3
- **Each generator's own normal.** The median deviation over its first 288 running readings (24 running hours) is subtracted `(ml/models/generator/health_settings.json, "baseline_rows": 288)`. *Why:* two healthy machines never read exactly the same; one may simply run with lower oil pressure.
- **Labels.** A fault smaller than severity 0.15 is too small to see, so it is not used as a training example `(ml/train_generator_twin.py, EARLY_SEVERITY = 0.15)`. *Why:* teaching the model to find invisible faults would teach it noise.
- **Gaps.** Times when the generator is off have no rows. Charts show them as gaps; nothing is filled in.

### A3. Training

**Split by generator, never by random reading** `(ml/models/generator/health_settings.json, "evaluation")`:
- **8 test generators:** SIM-00, 01, 02, 09, 11, 17, 21, 28. Never used for training, tuning or setting limits.
- **32 training generators.** 8 of them (SIM-04, 07, 16, 19, 27, 33, 34, 38) were also used to set the amber and red limits.
- So no generator, and no run, is in both training and testing.?????????????????

**Models** (all HistGradientBoosting, a fast decision-tree method from scikit-learn) `(ml/train_generator_twin.py)`:
1. **Digital twin.** Five regressors, one per reading (coolant, oil pressure, battery, frequency, voltage).
   - *Learns:* the healthy value of that reading.
   - *Input:* load, ambient temperature, minutes since start, hours since service.
   - *Trained on:* healthy rows of the training generators only.
2. **Fault classifier.**
   - *Learns:* which of five faults (or none) best explains the pattern of deviations.
   - *Input:* 30-minute and 3-hour average deviations of each reading, voltage spread, current imbalance, load and minutes running.
3. **Health score and alerts.** Not trained; set by rules.
   - *Limits:* amber = the 99.5th percentile of healthy deviation on the 8 calibration generators; red = twice amber `(ml/models/generator/health_settings.json, "method")`.
4. **Remaining life.** A table of how long past alerts of each fault lasted until shutdown (survival table), not a trained model `(ml/models/generator/rul_survival.json)`.

### A4. Model comparison (generator)

Anomaly detection, all tested on the same 8 test generators unless stated:

| Model | What it does | Score | Chosen? | Why |
|---|---|---|---|---|
| First prototype: Isolation Forest, XGBoost, Random Forest, autoencoder | Trained on randomly generated "sensor_data.csv", split by random rows `(git history: ml/train_models.py, commit 9ec5aa5)` | **not found** (scores were not saved) | No, removed | The data was random, and a random-row split breaks the PRD rule "split by run". |
| Rule detector on real marine data | Alarm when a reading moves more than its limit away from the run's own healthy start | False alarms on held-out healthy rows: 1.53%. Developed faults detected fully in 11 of 13 runs; turbocharger only 59% and 79% at 40% and 60% load (100% at 85%) `(ml/models/generator/rules.json)` | Used only as evidence | Proves the deviation idea works on real data, but the marine engine has different sensors from a DSE controller. |
| Old health score: 100 − 18 × worst deviation | Simple formula | 73.8% of healthy readings flagged; 129.8 alerts per 1,000 healthy running hours `(ml/models/generator/health_settings.json, "old")` | No | Far too many false alarms. |
| **Baseline: Isolation Forest** on raw readings | Flags readings that look unusual, with no twin | Precision 0.453, recall 0.015, F1 0.029; caught 5 of 13 faults; 1.15 false alerts per 1,000 h `(ml/reports/generator_evaluation.json)` | No | A hot afternoon or heavy load looks as "unusual" as a fault. |
| **Digital twin + classifier + calibrated limits** | Compares each reading with what a healthy generator should read now, then names the fault | Precision 0.974, recall 0.978, F1 0.976; caught 13 of 13; 0.86 false alerts per 1,000 h; median warning 297.2 h (12.4 days) `(ml/reports/generator_evaluation.json)` | **Yes** | Best on every measure. |
| Alert rule A: classifier alone | Alert when the same fault is predicted with probability ≥ 0.6 for 30 min | 3.44 false alerts per 1,000 h, 13/13 caught, median warning 11.1 days `(ml/models/generator/health_settings.json, "evaluation_confirm_with_part")` | No | More false alarms. |
| Alert rule B: "the part must agree" | Same, but the fault's own part must also be outside its normal range | 0.86 false alerts per 1,000 h, 13/13 caught, median warning 10.7 days `(same file)` | **Yes** | Four times fewer false alerts, same faults caught. |

Remaining life, on the test generators:

| Model | What it does | Score | Chosen? | Why |
|---|---|---|---|---|
| v1 regression | Predicts days to shutdown from 30-min and 3-h features | Mean error 4.9 days (RMSE 7.23); jumps 7.99 days per running hour `(git history: ml/models/generator/rul_metadata.json, commit 979a87b)` | No | Jumped around too much. |
| v2 regression | Adds 24-hour and 7-day features | Mean error 4.17 days (RMSE 5.48), steady. But in the last 3 days before shutdown it said "under 3 days" only 17.8% of the time `(same file)` | No | Too optimistic just before failure, the worst moment to be wrong. |
| Baseline: always the training median | One fixed number | Mean error 123.8 h, RMSE 144.0 h `(ml/reports/generator_evaluation.json)` | No | Comparison only. |
| **v3 survival range + headroom rule** | "Act within" (10th percentile) and "Typically" (median) of past alerts of the same fault; "Act now" when a reading has used 75% of its room to the shutdown limit | Typical estimate: mean error 89.0 h, RMSE 110.9 h. The shutdown came after the "act within" date in 75.8% `(ml/reports/generator_evaluation.json)` or 85% `(ml/models/generator/rul_survival.json)` of readings | **Yes** | Honest range; better than the baseline; safer near failure. |

The two "act within" figures (75.8% and 85%) come from two scripts that count the alert readings slightly differently. **Quote 75.8% as the safe number.**

### A5. Testing and results (generator)

**Test setup:**
- 8 unseen simulated generators.
- 138,526 test readings, or 132,068 once readings in the first, too-small stage of a fault are left out of the per-reading scores `(ml/reports/generator_evaluation.json; ml/models/generator/twin_metadata.json)`.
- 13 fault episodes `(ml/reports/generator_evaluation.json)`.
- 10,479 healthy running hours `(ml/models/generator/health_settings.json)`.

| Metric | What it means | Result | Source |
|---|---|---|---|
| Precision | Of the alerts raised, how many were real faults | 0.974 | `ml/reports/generator_evaluation.json` |
| Recall | Of the real fault readings, how many we flagged | 0.978 | same |
| F1 | One number balancing precision and recall | 0.976 | same |
| Confusion matrix | Counts of right and wrong answers | 125,579 healthy OK; 166 false alarms; 141 missed; 6,182 caught | same |
| Faults caught | Fault episodes with an alert before shutdown | 13 of 13 | same |
| Warning time | How long before shutdown the first alert came (median) | 297.2 h = 12.4 days (other scripts: 10.7 and 12.6 days) | same; `ml/models/generator/health_settings.json` |
| False alerts | New alerts on healthy machines per 1,000 running hours | 0.86 | `ml/reports/generator_evaluation.json` |
| Healthy readings with any alert | Share of healthy time that showed an alert | 0.13% | `ml/models/generator/health_settings.json` |
| Twin error | Average gap between twin and real healthy reading | coolant 1.285 °C, oil 0.153 bar, battery 0.129 V, frequency 0.112 Hz, voltage 0.435 V | `ml/models/generator/twin_metadata.json` |
| Remaining life | Error of the "typically" estimate | MAE 89.0 h, RMSE 110.9 h | `ml/reports/generator_evaluation.json` |
| "Act within" held | Share of readings where shutdown came after the cautious date | 75.8% (85% in the training script) | same; `ml/models/generator/rul_survival.json` |
| "Act now" rule | When it fires, how often shutdown really was within 3 / 7 days | 81.3% / 99.9%. It fires on 42.4% of last-3-day readings | `ml/models/generator/rul_survival.json` |

**Weak spots and poor results:**
- **Lubrication.** The classifier is weakest on lubrication: precision 0.41. It often says "lubrication" when it isn't. Before the "part must agree" rule, 568 of the healthy-time alert readings were lubrication alerts, the largest source `(ml/models/generator/twin_metadata.json; ml/models/generator/health_settings.json, "healthy_alert_sources")`. The rule was added because of this. A count of lubrication alerts after the rule is **not found**.
- **Real data.** On the real marine engine, the classifier called a developed coolant-pump fault "lubrication" 51% of the time, and missed turbocharger and charge-air-cooler faults, which our five faults do not cover `(ml/models/generator/twin_metadata.json, "sim_to_real_check")`.
- **Remaining life near shutdown.** In the last 3 days the cautious estimate held only 80% of the time, and the typical estimate averaged 4.6 days when under 3 remained `(ml/models/generator/rul_survival.json)`.
- **One test generator, SIM-21:** the fuel fault was first flagged only 0.1 days before shutdown under the classifier-only rule, with 206 wrong-type alert readings `(ml/models/generator/twin_metadata.json, "episodes")`.

---

## Part B. The water pump (PUMP-001, Atlas, Glass House)

### B1. Data collection

| Dataset | Type | Source | Size | Signals | Period |
|---|---|---|---|---|---|
| Water Pump Dataset (NeWater pumps) | **Real** (a university water system, not ours) | Zenodo 13808085, CC BY-SA 4.0 `(ml/prepare_pump.py)` | 384,357 minute rows; 696 pump runs; 239 days with running; 39 documented pump-failure days `(data/processed/pump_minutes.csv, pump_runs.csv, pump_days.csv)` | 3-phase current, power, vibration X/Y/Z, sensor temperature, inlet pressure, tank level `(ml/prepare_pump.py; ml/download_pump_data.py)` | 2023-07-01 to 2024-06-30, with a 97-day recording gap from 2023-12-07 to 2024-03-13 `(data/processed/pump_minutes.csv; ml/prepare_pump.py)` |
| Simulated pump fleet | **Hybrid**: run lengths, start times, current, vibration and temperature levels from the real data `(ml/models/pump/metrics.json, "origin_note")` | `ml/asset_pipeline.py` + `ml/asset_specs.py`, seed 11 | 99,002 rows, 40 pumps, 540 days `(data/processed/pump_aligned.csv.gz; ml/asset_specs.py)` | flow, discharge pressure, motor current, motor temperature, vibration | 2025-01-01 to 2026-06-25 (simulated) |

**What was missing:**
- Our Atlas pump has no sensors.
- The real dataset has no flow or discharge-pressure readings for the pump we used.
- The failure log is day-level and does not say which NeWater pump failed `(ml/prepare_pump.py)`.

**How we filled it:**
- We simulated a fleet of pumps.
- Their normal levels were set from the real data: motor current about 14.76 A, healthy vibration median 0.6 mm/s, and failure-day vibration about 8.67× higher `(ml/asset_specs.py; data/processed/pump_anchors.json)`.

**Why honest:** every simulated row says `simulated`, and the app labels the pump "hybrid data".

### B2. Cleaning

All from `(ml/prepare_pump.py)`:
- **Remove units in the text.** The files hold values like "0.29 A", so the units were stripped. *Why:* numbers must be numbers.
- **Running flag.** The pump counts as running when current is above 5 A (idle about 0.3 A, running about 14.7 A). *Why:* a stopped pump says nothing about its health.
- **Power not used.** Its numbers only make sense as kW, although they are labelled W. *Why:* current is the reliable signal.
- **Recording gap.** The 97-day gap is kept as a gap, and any run cut by it is marked `cut_by_gap`. *Why:* never invent missing readings.
- **June 2024 left out of "normal".** It is flagged and not used to define normal behaviour. *Why:* far more running time than any other month, with no documented reason.
- **Simulated fleet:** one row per 5 minutes while running, the same common interval as the generator `(ml/asset_specs.py, STEP_MIN = 5)`.

### B3. Training

- **Split by pump** `(ml/models/pump/metrics.json, "split")`:
  - 20 pumps train the twin and the classifier.
  - 10 calibration pumps set the amber and red limits.
  - 10 test pumps are used only for the final numbers.
- **Models** `(ml/asset_pipeline.py)`, the same design as the generator:
  - **Twin:** HistGradientBoosting regressors. Input: tank level, ambient temperature, minutes running `(ml/models/pump/metrics.json, "conditions")`.
  - **Fault classifier:** HistGradientBoosting.
  - **Alerts:** confirmed over 3 readings, because pump runs are short.
  - **Each pump's own normal:** its first 60 running readings `(ml/asset_specs.py)`.

### B4. Model comparison (pump)

**We only tried one model for the pump.**

| Model | What it does | Score | Chosen? | Why |
|---|---|---|---|---|
| Twin + classifier (same design as the generator) | Expected value per reading, then names the fault | Classifier macro F1 0.848; 80 of 84 faults caught `(ml/models/pump/metrics.json)` | Yes | It is the design proven on the generator. **No baseline comparison was found for the pump.** |

### B5. Testing and results (pump)

All from `(ml/models/pump/metrics.json, "evaluation_test_units")`:
- **Test set:** 10 unseen pumps, 24,393 readings (14,619 healthy), 84 fault episodes.
- **Faults caught, right type:** 80 of 84.
- **Median warning:** 16.8 days.
- **False alerts:** 0.0 per 1,000 h. Healthy readings wrongly flagged: 0.0%.
- **Healthy readings with any part not green:** 2.73%.
- **"Act within" held:** 84.8%.
- **Twin error:** flow 0.491 m³/h, pressure 0.084 bar, current 0.195 A, temperature 0.468 °C, vibration 0.056 mm/s.
- **By fault:**
  - bearing wear: 17/17, median warning 32.6 days
  - impeller blockage: 29/30, 17.3 days
  - seal leak: 13/14, 24.0 days
  - **dry running: 21/23, median warning only 0.9 days**

**Weak spots:**
- **4 faults missed:** seal leak on PUMP-SIM-04, impeller blockage on PUMP-SIM-27, dry running on PUMP-SIM-18 and PUMP-SIM-34.
- **Dry running** develops in 1 to 4 days `(ml/asset_specs.py)`, so the warning is short by nature.
- **Anchor files were incomplete.** Three of the real files (vibration Z, sensor temperature, inlet pressure) were only partly downloaded when the levels were measured, covering July to December 2023 only. They are marked `"complete": false` `(data/processed/pump_anchors.json)`.
- **Remaining-life error** (hours) for the pump: **not found**.

---

## Part C. The ceiling fan (FAN-001, Thermocool 56-inch, NLT 450(A))

### C1. Data collection

| Dataset | Type | Source | Size | Signals | Period |
|---|---|---|---|---|---|
| VBL-VA001 lab vibration dataset | **Real** (a lab rig, not a ceiling fan) | Zenodo 7006575, CC BY 4.0 `(ml/asset_specs.py)` | feature file: 3,451 lines; label file: 3,999 labels in 4 classes of about 1,000 each `(data/external/vbl_va001/)` | vibration features | **not found** |
| Simulated fan fleet | **Simulated**; fault sizes follow VBL-VA001 `(ml/models/fan/metrics.json)` | `ml/asset_pipeline.py`, seed 31 | 571,170 rows, 24 fans, 300 days `(data/processed/fan_aligned.csv.gz; ml/asset_specs.py)` | motor current, speed, motor temperature, vibration at running speed, high-frequency vibration | 2025-01-01 to 2025-10-27 (simulated) |

**What the real data gave us:** vibration grows about 3–4× with unbalance and 2–3× with a bearing fault, and bearing faults are spikier `(ml/asset_specs.py)`. The names of the 4 label classes are **not found** in the files.

### C2. Cleaning

- **One interval.** One row per 5 minutes while running. *Why:* the same interval for every machine.
- **Each fan's own normal.** The first 240 running readings `(ml/asset_specs.py)`.
- **Real VBL data:** no cleaning step was found; it was only used to size the faults.

### C3. Training

- **Split by fan:** 12 train, 6 calibration, 6 test `(ml/models/fan/metrics.json, "split")`.
- **Models:** the same twin + classifier design. Input: speed setting, ambient temperature, minutes running. Alerts confirmed over 6 readings `(ml/models/fan/metrics.json; ml/asset_specs.py)`.

### C4. Model comparison (fan)

**We only tried one model for the fan.** Twin + classifier: macro F1 0.995, 26 of 26 caught `(ml/models/fan/metrics.json)`. No baseline comparison was found.

### C5. Testing and results (fan)

All from `(ml/models/fan/metrics.json)`:
- **Test set:** 6 unseen fans, 134,793 readings (80,611 healthy), 26 fault episodes.
- **Caught:** 26 of 26.
- **Median warning:** 17.0 days.
- **False alerts:** 0.0 per 1,000 h.
- **Healthy readings with any part not green:** 2.15%.
- **"Act within" held:** 88.9%.
- **By fault:** bearing wear 8/8 (17.5 days); imbalance 7/7 (26.2 days); motor overheating 11/11 (13.2 days).

**Weak spots:**
- **The F1 of 0.995 is suspiciously high.** The simulated faults are clean and the test fans come from the same simulator.
- **The real data is not from a ceiling fan.**
- **Speed twin error is 5.074 rpm.** That is the largest twin error relative to its reading.

---

## Part D. The server air conditioner (AC-001, Haier Thermocool split unit, 2 HP)

### D1. Data collection

| Dataset | Type | Source | Size | Signals | Period |
|---|---|---|---|---|---|
| LBNL Fault Detection data, Field RTU Site 2 | **Real** (a rooftop unit, measured normal and 40% undercharged) `(ml/prepare_lbnl_rtu.py; data/processed/ac_lbnl_anchors.json)` | DOI 10.25984/1881324, CC BY 4.0 | summarised into outdoor-temperature bins; raw row count **not found** | suction and discharge pressure, compressor power, supply and return air, suction line temperature | **not found** |
| Simulated AC fleet | **Simulated**. Only the low-refrigerant fault is sized on real data; the other fault sizes are engineering estimates `(ml/models/ac/metrics.json)` | `ml/asset_pipeline.py`, seed 21 | 1,607,057 rows, 24 units, 240 days `(data/processed/ac_aligned.csv.gz; ml/asset_specs.py)` | supply air, return air, compressor current, suction pressure, discharge pressure, condenser fan current | start and end dates **not found** |

### D2. Cleaning

- **Real LBNL data:** compared only while the compressor runs, inside the same outdoor-temperature bins `(ml/prepare_lbnl_rtu.py)`. *Why:* a fair before-and-after comparison.
- **Simulated fleet:** one row per 5 minutes; each unit's own normal from its first 288 readings; alerts over 6 readings `(ml/asset_specs.py)`.

### D3. Training

- **Split by unit:** 12 train, 6 calibration, 6 test `(ml/models/ac/metrics.json)`.
- **Twin inputs:** outdoor temperature, IT load, minutes running `(ml/models/ac/metrics.json, "conditions")`.

### D4. Model comparison (AC)

**We only tried one model for the AC.** Twin + classifier: macro F1 0.908, 19 of 22 caught `(ml/models/ac/metrics.json)`. No baseline comparison was found.

### D5. Testing and results (AC)

All from `(ml/models/ac/metrics.json)`:
- **Test set:** 6 unseen units, 402,643 readings (207,546 healthy), 22 fault episodes.
- **Caught:** 19 of 22.
- **Median warning:** 15.3 days.
- **False alerts:** 0.52 per 1,000 h. Healthy readings wrongly flagged: 0.08%.
- **"Act within" held:** 78.9%, the weakest of the four machines.
- **By fault:** compressor wear 4/5; condenser fan failure 4/4; dirty filter 4/4; **low refrigerant 7/9**.

**Weak spots:**
- **Low refrigerant is missed most.** 2 of the 3 missed faults are low refrigerant (AC-SIM-11, AC-SIM-21), and that is the one fault sized on real data. The third miss is compressor wear on AC-SIM-10.
- **Most fault sizes are estimates,** not measurements.

---

## Part E. Understanding the readings

### E1. Glossary of signals

"Normal" values are the levels the simulators use, and "shutdown or trip" is the limit at which a fault ends `(ml/simulate_generator.py; ml/asset_specs.py)`.

**Generator** `(ml/simulate_generator.py)`

| Signal | Unit | Normal | Too high means | Too low means | Points to |
|---|---|---|---|---|---|
| Coolant temperature | °C | about 82 (thermostat 80–84), plus 5–9 at full load | poor cooling; shutdown at 98 | (cold engine just after start) | cooling system; slightly up with lubrication |
| Oil pressure | bar | 3.4–4.2 when warm, higher when cold | (cold engine) | worn pump or leak; shutdown at 1.5 | lubrication |
| Battery voltage | V | 13.7–14.2 while running | – | not charging; shutdown at 12.0 | charging alternator |
| Frequency | Hz | 51.3–51.7 with no load, drops 1.3–1.7 at full load | – | engine can't hold the load; shutdown below 47.5 | fuel system |
| Voltage | V | 230 | regulator drifting; shutdown at ±23 V (10%) | regulator drifting; same limit | voltage regulator (AVR) |
| Current, kW | A, kW | follows the load | – | – | used as context, not as fault signs |

**Water pump** `(ml/asset_specs.py)`

| Signal | Unit | Normal | Fault and trip |
|---|---|---|---|
| Flow | m³/h | about 18.0 | too low: impeller blockage, trips below 7.0 |
| Discharge pressure | bar | about 3.2 | too low: seal leak, trips below 1.9 |
| Motor current | A | about 14.76 (from real data) | rises and falls with load and faults |
| Motor temperature | °C | about 31 | too high: dry running, trips above 60 |
| Vibration | mm/s | about 0.75 | too high: bearing wear, trips above 4.5 |

**Ceiling fan** `(ml/asset_specs.py)`

| Signal | Unit | Normal | Fault and trip |
|---|---|---|---|
| Motor current | A | about 0.33 | – |
| Speed | rpm | about 300 at full speed | – |
| Motor temperature | °C | about 50 | too high: motor overheating, trips above 85 |
| Vibration at running speed | mm/s | about 1.0 | too high: blade imbalance, trips above 3.5 |
| High-frequency vibration | g | about 0.06 | too high: bearing wear, trips above 0.24 |

**Server AC** `(ml/asset_specs.py)`

| Signal | Unit | Normal | Fault and trip |
|---|---|---|---|
| Suction pressure | bar | about 8.6 | too low: low refrigerant, trips below 4.5 |
| Discharge pressure | bar | about 27.5 | too high: condenser fan failure, trips above 38 |
| Compressor current | A | about 7.6 | too high: compressor wear, trips above 11 |
| Condenser fan current | A | about 0.62 | – |
| Supply air temperature | °C | about 13.0 | too low: dirty filter (the coil ices up), trips below 5.5 |
| Return air temperature | °C | about 23.5 (room) | – |

### E2. How the screens turn readings into decisions

All rules below are from `(ml/generator_health.py)` and `(ml/models/generator/health_settings.json)`.

- **Expected value (the twin).** What a healthy machine should read right now, at this load and temperature.
  - Example: coolant 86.0 °C with expected 85.6 °C is fine. 96 °C with expected 86 °C is not.
- **Deviation.** Actual minus expected, averaged over 30 minutes, in healthy spreads, after subtracting the machine's own normal offset.
- **Part colours:**
  - **green:** every reading of the part is within its amber limit
  - **amber:** beyond amber, up to the red limit
  - **red:** beyond red (red = 2 × amber)
  - For the engine part: green while the fault probability is below 10%.
- **Part score:** 100 at the amber limit, 50 at the red limit, 0 at twice the red limit.
- **Health score:** the **lowest** part score, so the worst part always shows.
  - **Healthy:** 80 and above.
  - **Attention:** 50 to 79.
  - **Critical:** below 50.
- **Alert:** the same fault predicted with probability ≥ 0.6 for 30 minutes, **and** its own part outside its normal range. Or any part red for 30 minutes.
  - It stays on (latched) until the machine is healthy again: fault probability of "none" ≥ 0.9 and health ≥ 80.
- **"Act within N days":** past alerts of the same fault that had lasted at least as long as this one; only 1 in 10 shut down sooner. The cautious date.
- **"Typically M days":** the middle of those past alerts.
- **"Act now":** a reading has used 75% of its room before the shutdown limit `(ml/models/generator/rul_survival.json, "headroom_imminent": 0.25)`.

---

## Part F. Honest limits

| Limit | What to say |
|---|---|
| No campus machine has sensors; all dashboard readings are simulated. | "Correct. The readings are hybrid: simulated, but sized from real datasets and the makers' specifications, and labelled on every screen. The upload page already accepts real readings when sensors arrive." |
| Every test result is on simulated test machines. | "Yes. They are machines the model never saw, split by machine, but from the same simulator. The real-data checks are the marine-engine rules and the sim-to-real test." |
| On real marine data, the generator classifier mislabels some faults. | "Yes: 51% 'lubrication' on a real coolant-pump fault. The marine engine has different sensors and faults outside our five. That's why the alert also needs the part itself to agree." |
| Remaining life is a range, not a date. | "On purpose. Shutdowns are triggered by a load spike on an unknown day. Two regression models failed near shutdown, so we show a cautious and a typical estimate, which holds 75.8–85% of the time." |
| Pump, fan and AC have no baseline comparison. | "True. The baseline comparison was done on the generator, the main asset, where the twin beat Isolation Forest, F1 0.976 against 0.029." |
| The fan's F1 0.995 looks too good. | "It is simulated data with clean faults. It shows the method works; it does not prove field accuracy." |
| The PRD's vibration and temperature comparison for the generator is not done. | "The generator has no vibration or extra temperature sensor yet, so there was nothing to compare `(ml/reports/generator_evaluation.json, 'not_yet_compared')`." |
| The dashboard never shows a fault unless you inject one. | "Normal mode replays only healthy runs of the test machines, so nobody mistakes a replayed fault for a real one. The faults are shown with Start demo, scored by the same models, and the full replay with its built-in faults is one setting away (`REPLAY_FAULTS=1`). The test results above use all test readings, faults included." |
| The elevator has no model. | "Its make and model are still unknown, so it shows 'Not monitored'." |
| The pump's real anchor levels used partly downloaded files. | "Three files covered July to December 2023 only at that time. The full files are now downloaded and the levels can be refreshed." |
| Login: no change-password screen; admin password is a demo one. | "Admin approval controls who gets in. The demo password will be changed after the showcase." |

---

## Part G. Twelve likely judge questions

1. **Is any of this real data?** Real datasets were used to size the faults and to test the idea: a marine engine (76,185 rows), a university water pump (384,357 minutes), LBNL rooftop-AC data and a lab vibration set. The dashboard readings are simulated from those, labelled "Hybrid", because our machines have no sensors yet.

2. **How do you know the model isn't just memorising?** We split by machine: 8 of the 40 simulated generators were never used for training or tuning, and all results are on them. On those unseen generators it caught 13 of 13 faults `(ml/reports/generator_evaluation.json)`.

3. **Why not a standard anomaly detector?** We tried Isolation Forest as a baseline on the same test data, and it caught 5 of 13 faults with F1 0.029. Our twin first removes what load and weather explain, then judges what's left, which gave F1 0.976 `(ml/reports/generator_evaluation.json)`.

4. **What is a digital twin here?** A model that predicts each reading's healthy value from load, ambient temperature and running time. The gap between actual and expected is what drives health and alerts.

5. **How many false alarms?** 0.86 new alerts per 1,000 running hours on healthy generators `(ml/reports/generator_evaluation.json)`, down from 129.8 with our first health formula `(ml/models/generator/health_settings.json)`. For the pump and fan it was 0.0, and for the AC 0.52 `(ml/models/*/metrics.json)`.

6. **How early do you warn?** A median of 12.4 days before shutdown on the generator `(ml/reports/generator_evaluation.json)`. Pump 16.8, fan 17.0 and AC 15.3 days `(ml/models/*/metrics.json)`.

7. **How accurate is remaining life?** The typical estimate is off by 89 hours on average (RMSE 110.9 h), against 123.8 h for always guessing the average `(ml/reports/generator_evaluation.json)`. That's why we show a range: the cautious date held in 75.8% of cases.

8. **Why didn't you predict an exact time of failure?** We tried two regression models; the second was steady, but in the last three days it said "under 3 days" only 17.8% of the time `(git history: rul_metadata.json)`. Shutdowns happen when a heavy load hits, and nobody can predict the day of that load.

9. **What is your weakest result?** The generator classifier's lubrication precision of 0.41, and on real marine data it mislabelled a coolant-pump fault as lubrication `(ml/models/generator/twin_metadata.json)`. We added the "part must agree" rule, which cut false alerts four times with all faults still caught.

10. **How did you choose the amber and red limits?** Amber is the 99.5th percentile of healthy deviation on 8 separate calibration generators, and red is twice that `(ml/models/generator/health_settings.json)`. They were never set on the test generators.

11. **What happens when real sensors are installed?** The upload page accepts CSV readings and labels them "real", and each machine first learns its own normal from its first hours of running. The models are not retrained for that; they compare the machine with itself.

12. **Which machine is least proven?** The AC: 19 of 22 caught, and its cautious date held only 78.9% of the time `(ml/models/ac/metrics.json)`. Most of its fault sizes are estimates; only low refrigerant comes from real LBNL measurements.
