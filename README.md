# AAUA Keeper

**Smart University Facility Monitoring and Maintenance Prediction System**

AAUA Keeper is a web application that watches the readings of a campus machine, predicts what those readings should be when the machine is healthy, and raises an alert when they drift in a way that matches a known fault. It names the fault, estimates how many days remain, suggests a fix, and opens a work order for a technician. Students can report problems through a help desk.

This is the final year project (November 2026) of a group of four students in the Department of Computer Science, Adekunle Ajasin University, Akungba-Akoko, Nigeria, supervised by Dr D. A. Akinwumi.

## The problem

Machines at the university (a generator, a water pump, an air conditioner, ceiling fans and a lift) have no sensors and no failure records. They are repaired only after they break, so maintenance staff get no early warning.

## What it does

- Reads machine data, replayed from simulated or recorded data (one 5-minute reading per second) or uploaded as a CSV file.
- Uses a **digital twin** to predict the healthy reading for the current load, outdoor temperature, running time and time since service.
- Measures the **deviation** between the real and predicted readings.
- Scores each part from 100 (fine) to 0, and gives the machine the score of its worst part: 80 or more is Healthy, 50 to 79 is Attention, below 50 is Critical.
- Uses a **fault classifier** to name the fault that fits the pattern of deviations.
- Raises an alert only when the same fault persists for 30 minutes and the faulty part is outside its normal range, which avoids false alarms.
- Gives the remaining life as a range ("act within" and "typically" dates) from a table of past alert-to-shutdown times.
- Turns each alert into a work order for a technician, and lets students report faults through a help desk.

## Screenshots

| Dashboard | Digital twin |
| --- | --- |
| ![Dashboard](docs/screenshots/1920/dashboard.png) | ![Digital twin](docs/screenshots/1920/digital-twin.png) |

| Alerts | Help desk |
| --- | --- |
| ![Alerts](docs/screenshots/1920/alerts.png) | ![Help desk](docs/screenshots/1920/help-desk.png) |

More screenshots, including phone and tablet layouts, are in `docs/screenshots`.

## Machines covered

Generator, water pump, server air conditioner and lecture-hall ceiling fans.

## Architecture

| Part | Technology |
| --- | --- |
| Front end | React and Vite |
| Backend | Node.js and Express (port 3000) |
| Database | SQLite, 9 tables |
| Machine-learning services | Python and scikit-learn: generator service (port 5000) and assets service (port 5001) |

The front end calls the backend, and the backend calls the two Python model services.

**Backend features:** bcrypt password hashing and signed tokens, role-based access (administrator, technician, student), one-time staff codes for technician sign-up, student sign-up with approval, work orders, messages with photo and voice attachments, a staff-only CSV report download, and an automatic work-order check that runs every 15 seconds.

**Front end pages:** Landing, Sign in and Request access, Dashboard, Equipment and machine pages, Live Monitoring, Digital Twin, Predictions, Alerts, Maintenance, Reports, Messages, Users, Settings and the student Help desk. It also includes 3D machine models with part markers, an alarm sound, and CSV upload and fault-simulation controls.

## Data

The university's machines have no sensors, so most of the data are **simulated**: fleets of 40 generators, 40 pumps, 24 air conditioners and 24 fans. The simulations are anchored to real sources:

- the NeWater pump dataset
- the Marine Engine Fault dataset
- the LBNL air-conditioner dataset
- the VBL-VA001 fan dataset
- the generator's datasheet and controller alarm limits
- a 5-minute vibration recording made on the campus generator (peak at 24.9 Hz, about 1,494 rpm)

Every page of the application labels its data as real, sample or simulated. Models are tested on whole machines that were never used in training.

## Results

| Result | Value |
| --- | --- |
| Faults caught, all four machines | 137 of 145 (94.5%) |
| Warning before shutdown (median) | 10.6 to 17.0 days |
| False alerts | 0 to 0.76 per 1,000 running hours |
| Generator faults caught | 12 of 13 (Isolation Forest baseline: 3 of 13) |
| Generator F1 score | 0.976 (baseline: 0.012) |
| Effect of the agreement rule | false alert starts fell from 161 to 3 |
| Remaining-life error | 96.8 hours (baseline: 134.2) |
| Response time | about 9 ms |

## Limitations

These are stated plainly because they matter:

1. The data are simulated, so the same results have not been proved on the real campus machines.
2. No physical sensors were connected; readings are replayed.
3. On the real pump data, the first alert came after the first documented failure day.
4. The lubrication fault has one test episode and low precision (0.127), so it is unreliable.
5. The pump's dry-running fault gives only 0.9 days of warning.
6. No usability test with real users was carried out.
7. Two routes need no sign-in, and offline buffering, drift monitoring and maintenance scheduling were not built.

## Next steps

Install sensors on the generator, keep a failure log, retrain the models on real data, test with users, and close the remaining security gaps.

## Getting started

Requirements: Node.js (LTS), npm, and Python 3.

```bash
# 1. Clone the repository
git clone https://github.com/Bamise-gif/Project-II.git
cd Project-II

# 2. Start the backend (port 3000)
cd backend
npm install
npm start

# 3. In a second terminal, start the front end
cd Frontend
npm install
npm run dev
# Open the local address it prints, usually http://localhost:5173

# 4. In a third terminal, start the Python model services (ports 5000 and 5001)
pip install -r requirements.txt
python ml/serve_generator.py
python ml/serve_assets.py
```

Without the Python services, the pages still load, but live monitoring and predictions have no model to call.

## Project structure

| Folder | Contents |
| --- | --- |
| `Frontend/` | React and Vite application (pages in `src/components`) |
| `backend/` | Express server, SQLite database code and check scripts |
| `ml/` | Training, evaluation and serving scripts, trained models and reports |
| `data/` | Sample and processed datasets |
| `docs/` | Project review, deployment notes and screenshots |
| `tests/` | System evidence script |

## Team

| Member | Role |
| --- | --- |
| Odeniyi Daniel Tofunmi | Group leader, front end |
| Akinrujomu Emmanuel O. | Backend developer |
| Olayinka Raphael | UI/UX designer |
| Enoch Adekitan | Data analyst |

Supervisor: Dr D. A. Akinwumi, Department of Computer Science, Adekunle Ajasin University.

## Related research

- Akinrujomu E. O., Omokhoa E. O., Okunola O. D., Akinwumi D., Ajayi O. O. *Machine Learning-Based Predictive Maintenance Framework for Smart University Facilities.*
