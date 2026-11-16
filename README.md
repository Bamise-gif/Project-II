# AAUA Keeper: predictive maintenance with a digital twin

AAUA Keeper watches university equipment, warns before a machine breaks down, and estimates how long it has left. The first and main asset is **GEN-001**, the Mikano SP-20 standby generator at the Computer Science Annex.

For each machine a **digital twin** predicts what every reading *should* be, given the load, the weather and how long the machine has been running. The gap between the expected and the actual reading drives:

- a health score for each part and for the machine overall
- an alert with a plain-language reason
- a remaining-life range

## Which data is real and which is simulated

None of the university machines have sensors yet, so **no reading on the dashboard comes from the university's own equipment**. Every screen shows where its data comes from, and every API response carries a `data_origin` field.

| Asset | What the dashboard shows | Real data used | Simulated |
|---|---|---|---|
| **GEN-001** generator | Replay of one simulated generator (SIM-11) that the models never saw during training | **Marine Engine Fault dataset** (Zenodo 19857425, CC BY 4.0): sizes how strong cooling and lubrication faults are relative to each other, and a sim-to-real check. **Mikano SP-20 datasheet** (20 kVA / 16 kW, 1500 rpm, 50 Hz). **DSE controller alarm limits** (98 °C, 1.5 bar, 12.0 V, 47.5 Hz, ±10 % voltage) | All readings: a fleet of 40 SP-20-class generators over one year of grid outages, 5 fault types, fixed seed (`ml/simulate_generator.py`) |
| **PUMP-001** water pump | Replay of a simulated pump | **Water Pump Dataset** (Zenodo 13808085, CC BY-SA 4.0): real university pumps, one reading per minute, Jul 2023 to Jun 2024. Sets run lengths, start times, motor current, vibration and temperature levels, and the documented failure days | All readings (`ml/asset_pipeline.py pump`) |
| **AC-001** server AC | Replay of a simulated split AC | **LBNL Fault Detection data** (DOI 10.25984/1881324, CC BY 4.0): sizes the low-refrigerant fault | All readings. The other fault sizes are engineering estimates |
| **FC-001** ceiling fans | Replay of a simulated fan | **VBL-VA001 vibration dataset** (Zenodo 7006575, CC BY 4.0): how much vibration grows with unbalance and bearing faults | All readings |
| **LIFT-001** elevator | "Not monitored": no model yet | none | none |

The data is labelled **"Hybrid data"** on the dashboard: simulated readings anchored to the real datasets and specifications listed above.

**Fault-injection demo:** the "Start demo" button adds a chosen fault to a healthy run of the replayed generator, using the simulator's own fault physics. The real models score every reading. A **DEMO MODE** label shows the whole time.

**Live uploads:** the PUMP-001 and GEN-001 pages accept a CSV of real vibration and temperature readings (`ml/live_readings.py`). These are labelled **real**. A machine is then scored against its own normal, which it learns from its first hours of running.

## Results (test set only)

Every number below comes from units held out of all training, tuning and calibration.

**GEN-001**: 8 unseen simulated generators (`python ml/evaluate_generator.py`, charts in `ml/reports/`):

| | Baseline: Isolation Forest on raw readings | Our model: digital twin + fault classifier |
|---|---|---|
| Precision | 0.45 | **0.97** |
| Recall | 0.02 | **0.98** |
| **F1** | 0.03 | **0.98** |
| Faults caught before shutdown | 5 / 13 | **13 / 13** |
| Median warning before shutdown | 193 h | **297 h (12.4 days)** |
| False alerts per 1,000 running hours | 1.15 | **0.86** |
| Remaining life, MAE / RMSE | 124 h / 144 h (always guessing the training average) | **89 h / 111 h** |

**Why the baseline fails:** a hot afternoon or a heavy load looks just as unusual as a fault in the raw readings. The twin removes what load and weather explain first.

**Remaining life is shown as a range**, not as one exact time. A worn part trips its shutdown on the day a heavy load or hot afternoon pushes it over the limit, and that day can't be predicted. The dashboard therefore shows:
- **"Act within N"**: on unseen generators, the real shutdown came after this date in 76–85 % of cases.
- **"Typically M"**: the middle estimate.

**PUMP-001 / AC-001 / FC-001** (`ml/models/<asset>/metrics.json`):

| Asset | Faults caught (right type) | False alerts per 1,000 h | Classifier F1 |
|---|---|---|---|
| Pump | 80 / 84 | 0.0 | 0.85 |
| AC | 19 / 22 | 0.52 | 0.91 |
| Fan | 26 / 26 | 0.0 | 0.995 |

**Not done yet:** the PRD asks for results with and without vibration and temperature features for the generator. That comparison needs vibration and temperature data from the generator, which doesn't exist yet.

## How it fits together

```
React UI (Frontend, port 5173)
   │  every 1 s
Express backend (backend, port 3000) ── SQLite: users, work orders, reports
   │                         │
GEN-001 model service        PUMP / AC / FAN model service
(ml/serve_generator.py,      (ml/serve_assets.py, port 5001)
 port 5000)
```

The UI talks only to the backend. The backend asks the model services, which are the only place health is calculated. If a model service is down, the backend returns a clear error and the UI shows it.

## Project structure

```
Project-II/
├── Frontend/               React web app (Vite), port 5173
│   └── src/
│       ├── App.jsx         sign-in, roles, data polling, page switching
│       ├── auth.js         remembered login + token on every backend request
│       ├── styles.css      all styles
│       └── components/     one file per page (Dashboard, GeneratorScreen, LiveMonitoring, HelpDesk, …)
├── backend/                Express API + SQLite (campuspulse.db), port 3000
│   ├── server.js           routes, role checks, messaging, automatic work orders
│   ├── db.js               tables, migrations, seed accounts, the five real machines
│   └── check_*.js          rule checks for accounts and messaging
├── ml/                     models, model services and the scripts that build them
│   ├── serve_generator.py  GEN-001 model service (port 5000)
│   ├── serve_assets.py     pump / AC / fan model service (port 5001)
│   ├── simulate_generator.py, train_generator_twin.py, calibrate_generator_health.py,
│   │   train_generator_rul.py, evaluate_generator.py      build and test GEN-001
│   ├── asset_pipeline.py, asset_specs.py                  build and test pump / AC / fan
│   ├── generator_health.py, generator_demo.py, live_readings.py   shared code used by the services
│   ├── prepare_*.py, download_pump_data.py, build_generator_dse_dataset.py   real-data preparation
│   ├── check_*.py, evaluate_alert_rule.py                 diagnostics you can run
│   ├── models/<asset>/     trained models, limits and test results
│   └── reports/            evaluation report and charts for the slides
├── data/
│   ├── external/           downloaded public datasets (not in git)
│   ├── processed/          prepared data; large files not in git, rebuilt by the ml/ scripts
│   └── live_samples/       example CSV files for the "Real readings" upload
├── docs/prd.md             product requirements
└── requirements.txt        Python packages
```

## Run it

You need Python 3 and Node.js. Install the packages once:

```
pip install -r requirements.txt
cd backend;  npm install
cd Frontend; npm install
```

Then open four terminals in the project folder:

```
python ml/serve_generator.py        # GEN-001 model service, port 5000
python ml/serve_assets.py           # pump / AC / fan model service, port 5001
cd backend;  node server.js         # backend, port 3000
cd Frontend; npm run dev            # web app, http://localhost:5173
```

Useful settings for the generator service:
- `GEN_TICK_SECONDS`: seconds per 5-minute reading (default 1).
- `GEN_REPLAY_START`: start the replay at a date, for example `2025-05-01T07:00`.
- `GEN_OFF_TICKS`: how long the generator shows as off between outages.

**Normal replay is healthy runs only.** Both model services replay only runs that stay healthy from start to finish, so a machine turns Attention or Critical **only when a fault is injected with Start demo**. To replay the whole simulated period, including its built-in fault episodes, start the services with `REPLAY_FAULTS=1`, for example in PowerShell:

```
$env:REPLAY_FAULTS = "1"; python ml/serve_generator.py
```

## Accounts and roles

- **Request access** on the sign-in page. Choose Student, Technician or Admin. Everyone gives a full name, an email and a password.
- **Students** give their matric number and are **signed in at once**, so they can report a problem straight away.
- **Technicians** need a **staff ID generated by an admin** on the Users page, in the form `AAUA/TECH/2026/001` (university, role, year, running number). They sign up with it and are active at once. Each staff ID works once, and the admin can cancel an unused one.
- **Admins** give a staff ID and **wait for an existing admin to approve them** on the Users page, so nobody can make themselves admin.
- **Assigning work:** an admin or manager picks the technician for each student report (in Messages) and each work order (in Maintenance). Technicians see their jobs under **Assigned to me** on the Work orders page.
- **Sign in** with your email, staff ID or matric number. The browser remembers you until you log out (the login token lasts 24 hours).
- **Where each role lands:** admins and students on the dashboard, technicians on **Work orders**, where they set the status and record the outcome.
- **Checked by the backend, not just hidden in the screens:**
  - managing users: admin only
  - the fault-injection demo: admin only
  - changing work orders: technicians, managers and admins
  - changing settings: managers and admins

**Help desk and messages:**
- Students press **Connect To Technician**, either on the dashboard or under Help desk. This files a report and opens a conversation on it.
- Technicians reply under **Messages** and move the report from Pending to In Progress to Resolved. They can also discuss any work order on its own thread.
- Admins can read every conversation.
- A student only ever sees their own reports.
- Conversations refresh every few seconds.
- Check the rules: `cd backend; node check_messaging.js` (17 checks).

**Automatic work orders:** switch on "Auto work order" in Settings. Any monitored machine that turns critical with an alert then gets one High-priority work order. Faults injected by the demo are labelled as demo faults.

**Staff IDs and matric numbers are not checked against a university register.** The admin's approval is the check. Admins should approve only people they can confirm.

**Admin preview:** an admin can use **View as** (top bar) to see the Technician or Student screens and menu with the same login. A yellow banner shows while previewing. Only the screens change: the backend still treats the login as admin.

Demo admin login: `admin` / `admin123`. **Change it after the showcase.** If a database has no admin at all, the backend creates this one when it starts.

Check the account rules against the running backend: `cd backend; node check_accounts.js` and `node check_signup_rules.js` (staff IDs and assignment). Both disable the test accounts they create.

## Rebuild the GEN-001 models

Run these in order. Each script prints its steps and results.

```
python ml/simulate_generator.py            # simulated fleet -> data/processed/generator_sim.csv.gz
python ml/train_generator_twin.py          # digital twin, fault classifier
python ml/calibrate_generator_health.py    # amber / red limits per part -> health_settings.json
python ml/evaluate_alert_rule.py --save    # "the fault's own part must agree" alert rule
python ml/train_generator_rul.py           # remaining-life survival table (first run about 3 h, then seconds)
python ml/evaluate_generator.py            # test-set report and charts -> ml/reports/
python ml/check_demo.py                    # plays every fault-injection demo second by second
```

Pump, AC and fan: `python ml/asset_pipeline.py pump` (or `ac`, `fan`).

Pump source data: `python ml/download_pump_data.py` downloads only the files needed, about 250 MB. It resumes if interrupted and checks each file against Zenodo's checksum.

## Data handling rules (from the PRD)

- Train and test are split **by unit (generator), never by random reading**. No unit appears in both.
- Scalers, limits and models are fitted on training units only. Part limits come from separate calibration units.
- Readings are on one common 5-minute interval. Rolling windows restart at each generator start.
- Simulated data has a fixed random seed (7) and is always labelled as simulated.
