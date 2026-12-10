PRD: Predictive Maintenance System with Digital Twin
10 Nov 2026 · @Daniel
This PRD defines a predictive maintenance system with a digital twin for a university generator, covering anomaly detection and remaining useful life (RUL) prediction, to be demoed live on November 18, 2026. The current phase is fixing the DSE pipeline and generator simulation.
Problem and goals
University generators fail without warning, and the team has no early-warning system. The goal is a working demo on November 18, 2026 that detects abnormal generator behaviour and estimates remaining useful life.
• Detect anomalies in generator behaviour from DSE controller signals plus vibration and temperature.
• Estimate remaining useful life (RUL) as hours until maintenance is needed.
• Show a digital twin that compares expected and actual readings and drives alerts.
• Run live on the showcase day, with a fault-injection demo mode as a fallback.
Success at the showcase: the dashboard updates in real time, a injected fault drops the health score, and an alert fires with a clear reason.
Scope
The first release covers one asset, the generator engine, end to end. Other university equipment is a later extension.
In scope
• Generator monitoring from DSE controller signals: coolant, oil, battery, frequency, voltage, current.
• Added vibration and temperature readings from the sensors already found.
• Anomaly detection and RUL prediction.
• A digital twin that models expected behaviour by load.
• One dashboard with live view, alerts, and a fault-injection demo toggle.
Out of scope for now
• Water pumps, fans, and air conditioners.
• Smart maintenance scheduling and automatic technician assignment. Manual work orders already exist and stay in scope.
• Multi-site deployment.
Data strategy
The model is built on DSE controller signals and extended with vibration and temperature. Simulated data stays as a labelled fallback, never mixed in silently.
Source
Signals
Role
DSE controller
Coolant, oil, battery, frequency, voltage, current
Base model inputs and load context
Vibration sensor
RMS, peak, dominant frequency per window
Bearing and imbalance detection
Temperature sensor
Temperature readings
Cooling and combustion health
Simulator
All of the above, with injected faults
Labelled fault examples and demo fallback
Pipeline rules
• Resample every source to one common interval, for example once per second or per minute.
• Turn raw vibration into windowed features before training.
• Use load, from current and frequency, as a context feature.
• Interpolate short gaps only, and drop segments with too much missing data.
• Split train and test by run or time period, never by random row.
• Fit scalers on training data only.
• State clearly in the README and presentation which data is real and which is simulated.
Requirements
Work runs in four phases. Phase 1, the DSE pipeline and generator simulation, is the current focus and gates everything after it.
Phase
Requirement
Done when
1. DSE pipeline
Load DSE signals, clean them, and resample to a common interval
A clean, aligned dataset is produced by one script
1. DSE pipeline
Simulate generator runs with healthy, degrading, and failure periods
Simulated runs carry anomaly labels and RUL, with a fixed random seed
1. DSE pipeline
Split by run, with scalers fit on training data only
No unit appears in both train and test
2. Models
Baseline anomaly model, for example Isolation Forest, on DSE signals
Precision, recall, and F1 reported on the test set
2. Models
RUL model, starting with gradient boosting
RMSE and MAE reported on the test set
2. Models
Add windowed vibration and temperature features
Results compared with and without the new features
3. Digital twin
Expected-value model by load for temperature and vibration
Residual between expected and actual drives alerts
3. Digital twin
Health score per part and overall
Score drops when a fault is injected
4. Dashboard
Health score, RUL, twin diagram, actual versus expected chart, alerts panel
Updates live and works with simulated and real data
4. Dashboard
Fault-injection demo toggle
A fault can be triggered live during the showcase
The dashboard reads data through one data layer, so swapping the simulated source for the real one needs no screen changes.
Evaluation
Both models are scored on a held-out test set made of runs the model never saw during training or tuning. Faults are rare, so accuracy alone is not reported, because a model that never raises an alert would still score high.
Model
Metric
What it tells us
Anomaly detection
Precision
Share of raised alerts that were real faults
Anomaly detection
Recall
Share of real faults the model caught
Anomaly detection
F1 score
Balance of precision and recall, the headline number
Anomaly detection
Confusion matrix
Counts of true and false alerts, shown as a chart
Anomaly detection
Warning lead time
How long before a failure the first alert fires
RUL prediction
RMSE
Typical error in hours, penalising large misses
RUL prediction
MAE
Average error in hours
Evaluation rules
• Report every metric on the test set only, never on training data.
• Compare results with and without the added vibration and temperature features.
• Compare each model against a simple baseline, so the improvement is visible.
• Include the evaluation chart and the confusion matrix in the showcase slides.
Architecture
Readings from the DSE controller and the added sensors enter one data layer. The models and the digital twin both read from it, and their outputs feed the health score, the alerts, and the dashboard. The simulator plugs into the same data layer, so the dashboard never changes.
API and data flow
The existing UI and backend stay. What changes is where the backend gets its data, and one new service is added. The UI only talks to the backend, and the backend talks to the model service. No API keys are needed, because every part is ours and runs locally.
Flow
1. The aligned dataset, the phone vibration, or the simulator feeds the data layer.
2. The backend reads the latest readings from the data layer.
3. The backend sends those readings to a small Python model service (currently missing, expected on port 5000).
4. The model service replies with an anomaly flag, a health score, and remaining useful life.
5. The UI asks the backend about once per second and draws what comes back.
Endpoints
Method
Address
Purpose
Status
GET
/api/equipment
List the generator and its current state
Exists, switch from mock to real data
GET
/api/readings/latest
Latest DSE and vibration readings
Change to read the data layer
GET
/api/readings/trend
Recent history for the live chart
Exists, switch to real data
GET
/api/health
Health score and remaining useful life
New
GET
/api/alerts
Alerts with the reason each fired
Exists, driven by model output
POST
/api/vibration
Phone sends vibration readings in
New
POST
/api/mode
Switch between live, replay, and simulator
New
POST
/api/demo/fault
Inject a fault for the demo
New
POST
/predict (model service)
Backend sends readings, receives anomaly flag, health score, and RUL
New service
The exact existing addresses may differ, so Copilot should match what is already in the backend and only add what is missing.
Request and response
• Readings request: asset, timestamp, load, coolant, oil, battery, frequency, voltage, current, and the vibration features.
• Prediction response: anomaly flag, anomaly reason, health score, and remaining useful life.
• All responses carry a data origin field, real, replay, or simulated, so the UI can show it.
Rules
• GET is for the UI to read. POST is for sending in readings or commands.
• Do not rename existing endpoints the UI already uses.
• If the model service is down, the backend returns a clear error and the UI shows it, instead of crashing.
App flow
A user signs up or logs in, and the token's role sends them to the right page. Admins and students see the dashboard, and technicians see their work orders. The backend reads the data and asks the prediction service for a health score. A serious alert can create a work order, the technician updates it, and it closes with an outcome.
Landing page, accounts, and technician page
The web app already exists. This adds a minimal landing page in front of it, sign-up and login for three roles, and a technician page for work orders. Keep it small, because the generator demo comes first.
Landing page
• One simple page: project name, one line saying what it does, and Log in and Sign up buttons.
• No extra pages, animations, or marketing sections.
Roles
Role
Who
Can do
Admin
Facility managers
See the dashboard, alerts, and reports, manage work orders, change settings, view all users
Technician
Maintenance staff
See assigned and open work orders, update status and add the outcome
Student
Students
report a problem via an embbedded messaging service in the app, not change work orders or settings



Sign-up and login
• Sign-up asks for name, username, password, and role.
• Passwords are stored hashed, as the existing login already does.
• Admin accounts should not be open to everyone: either approve them manually, or require a simple admin invite code, so a random visitor cannot make themselves admin.
• After login, each role lands on its own page: admin and student on the dashboard, technician on the work orders page.
• The login token already carries the role, so the backend checks the role on each protected endpoint.
Technician page
• A list of work orders with asset, detail, priority, due date, and status.
• A technician can change the status and write the outcome, using the existing update endpoint.
• Show alerts from the generator that relate to each work order.
Work orders from alerts (nice to have)
• When the model raises a serious alert, the system can create a work order by calling the existing create endpoint.
• Build this only after the core demo works.
Backend changes
Method
Address
Purpose
Status
POST
/api/signup
Create an account with a role
New
POST
/api/login
Log in and return a token with the role
Exists, remove the duplicate response line
GET
/api/workorders
List work orders, filtered by role
Exists, add role check
PATCH
/api/workorders/:id
Update status and outcome
Exists, restrict to technician and admin
GET
/api/users
List users for admin
New, admin only
Out of scope
• Smart scheduling, technician assignment by skill or location, email verification, and password reset.
Generator teardown view and fault injection
This section covers what happens when someone clicks the generator, and how faults are triggered live on showcase day. Keep the existing look and style of the app.
Fix first: the empty dashboard
The dashboard currently shows zero equipment and the prediction pages do not load, because they still call the old mock data. Before building the teardown, check that the backend is running on port 3000, and make the dashboard list GEN-001 with its health score, status, and remaining life from the generator health endpoint.
Teardown view
When a user clicks GEN-001 in the equipment status table, a generator detail page opens.
1. At the top: the health score and remaining life in large numbers.
2. Below: a simple diagram of the generator split into engine, cooling, oil, alternator, and battery. Each part is coloured green, amber, or red.
3. Clicking a part shows its live reading, the value the model expected, and the gap, as a small actual versus expected chart.
4. Under that: the model's reason, such as the predicted fault, and any alerts it triggered.
5. At the bottom: a Create work order button that opens the existing work order form with the asset and fault already filled in.
6. If the model service on port 5000 is down, show a clear message instead of an empty page.
Part colour rule
Each part's colour comes from how far its reading is from what the model expected. Close is green, a bit off is amber, far off is red.
Part
Readings used
Cooling
Coolant temperature
Oil
Oil pressure
Alternator
Voltage and frequency
Battery
Battery voltage
Engine
Load, plus the overall anomaly flag and health score
The exact limits for amber and red are set by testing on healthy and faulty rows from the aligned dataset, then kept in one settings file so they are easy to change.
Fault injection for the demo
• A short menu of faults the simulator already knows, such as charging alternator, lubrication, and AVR voltage. Each has a button on a demo panel.
• When pressed, the readings drift gradually over about 30 to 60 seconds, not instantly, so the audience watches the health score fall and an alert fire with a reason.
• A clear Demo mode label shows while a fault is running, so nobody mistakes it for a real failure.
• A Reset button returns everything to healthy.
• Injected readings are marked as simulated in the data origin field.
• The demo panel is visible to admins only.
• The full sequence is rehearsed until it takes about two minutes: healthy, inject, alert, work order, reset.
Backend for this section
Method
Address
Purpose
Status
GET
/api/generator/health
Overall health, remaining life, and per-part status
Exists, add the per-part status
POST
/api/demo/fault
Start a chosen fault, or reset to healthy
New
The fault endpoint takes a fault name and a command, start or reset.
How the page looks
This is a sketch, not the final design. The numbers and colours are examples. Here the oil part is red and selected, so the panel on the right shows its live reading, the model's expected value, and the gap. The look of the cards should match the existing app.
Messaging (nice to have)
This is built only after the core generator demo works. It lets students report a problem and talk to a technician about it, and lets technicians talk to each other. Keep it simple: a message thread attached to each report or work order, not a full chat app.
How it works
• A student reports a problem, which opens a thread on that report.
• A technician replies on the same thread. Everyone on the thread sees who wrote each message and when.
• Technicians can also discuss a work order on its own thread.
• The page refreshes every few seconds to show new messages. Real-time delivery is not needed for the showcase.
Who can see what
Role
Can do
Student
Report a problem, and read and write on threads for their own reports only
Technician
Read and write on any report or work order thread
Admin
Read all threads
Backend for messaging
Method
Address
Purpose
Status
GET
/api/messages/:type/:id
List messages for a report or work order
New
POST
/api/messages/:type/:id
Send a message on that thread
New
A new messages table stores the thread type, the thread id, the sender, the text, and the time. The backend checks the role from the login token before showing or saving anything.

*student page should have like a button for "Connect To Technician"
*Check db.js and remove some of the things in catigories and other things that are not meant to be there

• Private one-to-one chat, group chat, file sharing, read receipts, and push notifications.
Timeline and risks
There are eight days from November 10 to the November 18 showcase, so the plan favours a working end-to-end demo over extra features.
Dates
Phase

Log in and authentication finalization 
1. Make the login page more realistic remove Ai slop. 
2. Add create account section just at the buttom of the login page 
3. on the landing page there should be Sign in and sign up button
4. there should be a database for storing user information , the webapp must remember who has signed in before or new sign up
5. Before any signup Admin must give permission so that not just anybody can login, so the signup button when clicked will ask ask questions like signup as Admin,student ,technician : The Admin will need a working email and then a staff id for concurrent signing with password that will be validated, student will need a working Email also and password then matric number and password for concurrent signing in,  just make the login page professional and industry standandard 
   
   THINGS TO STILL WORK ON(1)
1. *Weak spots and poor results:**
- **Lubrication.** The classifier is weakest on lubrication: precision 0.41. It often says "lubrication" when it isn't. Before the "part must agree" rule, 568 of the healthy-time alert readings were lubrication alerts, the largest source `(ml/models/generator/twin_metadata.json; ml/models/generator/health_settings.json, "healthy_alert_sources")`. The rule was added because of this. A count of lubrication alerts after the rule is **not found**.
- **Real data.** On the real marine engine, the classifier called a developed coolant-pump fault "lubrication" 51% of the time, and missed turbocharger and charge-air-cooler faults, which our five faults do not cover `(ml/models/generator/twin_metadata.json, "sim_to_real_check")`.
- **Remaining life near shutdown.** In the last 3 days the cautious estimate held only 80% of the time, and the typical estimate averaged 4.6 days when under 3 remained `(ml/models/generator/rul_survival.json)`.
- **One test generator, SIM-21:** the fuel fault was first flagged only 0.1 days before shutdown under the classifier-only rule, with 206 wrong-type alert readings `(ml/models/generator/twin_metadata.json, "episodes")`.

---?????what will be done about this i do not like that there is a weakspot in this is it because of  the model used

2. remove anything related to live readings from the student dashboard, let it justbe a help desk 

3. Also let it be  that admin can assign a person to the task by seeing who is online and not onliine , and on the student dashboard let there be a section where the student can alert all technicians , if possible let it be that the student can send voice recording and also upload image of the current situation

4. A digital twin is a  direct virtual replica of a system, the digital twin does as the physical object does, and then a 3d model is created which sends live readings of the exact system, so what you will do now is You will create a 3d section of the system on  a particular section you can follow Azure digital twin language or use your own language , a digital twin needs properties , telemetry,components ,relationships  does Our system have that. i got live vibration readding stored as data/live /vibra from gen , you will add live readings for temparature also. i want a 3d model of the generator 
![alt text](image.png) ,https://www.jimenpower.com/what-are-the-main-components-of-a-diesel-generators/ now that image is static i need something that moves according to the data we have now run a physical modelling,  A digital twin is not just for making predictions but also making decision our digital twin model does not do that the model only gives reason but does not give a probable fix and also since it is a simulation a digital twin carries out scenerios for driving decision making, for example we want to change something in the generator or the pump we can easily run it vitually  before implementing it on the physical twin
Exit check
Nov 10 to 11
1. DSE pipeline and generator simulation
Clean, aligned, split dataset from one script
Nov 12 to 13
2. Baseline anomaly and RUL models
Metrics on the held-out test set
Nov 14 to 15
2. Add vibration and temperature features
Compared with and without new features
Nov 15 to 16
3. Digital twin and health score
Score drops when a fault is injected
Nov 16 to 17
4. Connect dashboard to the data layer
Live view works on real and simulated data
Nov 17
Rehearsal
Full demo run, including fault injection


Nov 18
Showcase
Live demo
Risks and fallbacks
• Live sensors fail on the day: switch the dashboard to simulator mode.
• Sensor and DSE timestamps do not line up: resample to one interval early in phase 1.
• Simulated and real data get mixed up: label the source in the data and say so in the presentation.
• Coding tokens run short: keep prompts small and build one script at a time.
when everything is ready align the folders correctly and cleany so that it is ready for deploymemt