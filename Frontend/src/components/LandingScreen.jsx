import { Activity, ArrowRight, BellRing, Building2, CircleGauge, Droplets, Fan, ShieldCheck, Snowflake, Wrench, Zap } from "lucide-react"
import logo from "../assets/images/logo.png"

const HERO_IMAGE = "https://images.unsplash.com/photo-1581092160562-40aa08e78837?auto=format&fit=crop&w=2000&q=85"

// The machines AAUA Keeper watches. Readings, faults and results come from the trained models
// (ml/models/*/metrics.json, ml/reports/generator_evaluation.json): test units never used in training.
const EQUIPMENT = [
  {
    id: "GEN-001", name: "Main Generator", location: "Comp. Sci Annex", model: "Mikano SP-20 · 20 kVA / 16 kW",
    icon: Zap, featured: true,
    watches: ["Coolant temperature", "Oil pressure", "Battery voltage", "Frequency", "Voltage", "Load current"],
    faults: ["Cooling system", "Lubrication", "Charging alternator", "Fuel system", "Voltage regulator (AVR)"],
    result: "13 of 13 test faults caught, about 12 days before shutdown",
    data: "Simulated readings anchored to the SP-20 datasheet, DSE alarm limits and a real marine-engine fault dataset",
  },
  {
    id: "PUMP-001", name: "Water Pump", location: "Glass House", model: "Atlas centrifugal pump · 3-phase, ~7.5 kW",
    icon: Droplets,
    watches: ["Flow", "Discharge pressure", "Motor current", "Motor temperature", "Vibration"],
    faults: ["Bearing wear", "Dry running", "Impeller blockage", "Seal leak"],
    result: "80 of 84 test faults caught, about 17 days ahead",
    data: "Simulated readings anchored to a year of real university water-pump data",
  },
  {
    id: "AC-001", name: "Server AC", location: "Comp. Sci Annex", model: "Haier Thermocool split unit · 2 HP, R410A",
    icon: Snowflake,
    watches: ["Supply air", "Return air", "Compressor current", "Suction pressure", "Discharge pressure", "Fan current"],
    faults: ["Low refrigerant", "Dirty filter", "Compressor wear", "Condenser fan failure"],
    result: "19 of 22 test faults caught, about 15 days ahead",
    data: "Simulated readings; the refrigerant fault is sized on real LBNL field measurements",
  },
  {
    id: "FAN-001", name: "Ceiling Fans", location: "NLT 450(A)", model: "Thermocool 56-inch · ~75 W, 5 speeds",
    icon: Fan,
    watches: ["Motor current", "Speed", "Motor temperature", "Vibration", "High-frequency vibration"],
    faults: ["Bearing wear", "Blade imbalance", "Motor overheating"],
    result: "26 of 26 test faults caught, about 17 days ahead",
    data: "Simulated readings; fault sizes follow a real lab vibration dataset",
  },
  {
    id: "LIFT-001", name: "Elevator", location: "Senate Building", model: "Model to be confirmed",
    icon: Building2, upcoming: true,
    watches: ["Motor current", "Door cycles", "Ride vibration"],
    faults: [],
    result: "Next on the list: no model yet",
    data: "Waiting for the lift's make and model",
  },
]

function EquipmentCard({ item }) {
  const Icon = item.icon
  return (
    <article className={"landing-equip" + (item.featured ? " landing-equip-featured" : "") + (item.upcoming ? " landing-equip-upcoming" : "")}>
      <header className="landing-equip-head">
        <div className="landing-equip-icon"><Icon size={20} /></div>
        <div className="landing-equip-title">
          <span className="landing-equip-id">{item.id} · {item.location}</span>
          <h3>{item.name}</h3>
          <p className="landing-equip-model">{item.model}</p>
        </div>
        <span className={"landing-equip-status" + (item.upcoming ? " is-upcoming" : "")}>
          <i aria-hidden="true" />{item.upcoming ? "Coming next" : "Monitored"}
        </span>
      </header>
      <div className="landing-equip-body">
        <div className="landing-equip-block">
          <span>Watches</span>
          <div className="landing-chips">{item.watches.map((w) => <i key={w}>{w}</i>)}</div>
        </div>
        {item.faults.length > 0 && (
          <div className="landing-equip-block">
            <span>Detects</span>
            <div className="landing-chips landing-chips-fault">{item.faults.map((f) => <i key={f}>{f}</i>)}</div>
          </div>
        )}
      </div>
      <footer className="landing-equip-foot">
        <p className="landing-equip-result"><Activity size={15} /> {item.result}</p>
        <p className="landing-equip-data">{item.data}</p>
      </footer>
    </article>
  )
}

function LandingScreen({ onSignIn, onStudentSignUp }) {
  return (
    <main className="landing-page">
      <div className="landing-ribbon">
        <span>ADEKUNLE AJASIN UNIVERSITY</span>
        <span>SMART PREDICTiVE MAINTENANCE SYSTEM</span>
      </div>

      <header className="landing-nav">
        <a className="landing-brand" href="#home" aria-label="AAUA Keeper home">
          <img src={logo} alt="Adekunle Ajasin University crest" />
          <span><strong>AAUA KEEPER</strong><small>University Predictive Maintenance</small></span>
        </a>
        <nav aria-label="Main navigation">
          <a href="#approach">Our approach</a>
          <a href="#equipment">Equipment</a>
          <a href="#system">The system</a>
          <a href="#community">For campus</a>
        </nav>
        <button className="landing-signin" onClick={onSignIn}>Sign in <ArrowRight size={15} /></button>
      </header>

      <section className="landing-hero" id="home">
        <img className="landing-hero-image" src={HERO_IMAGE} alt="An engineer inspecting industrial power equipment" />
        <div className="landing-hero-shade" />
        <div className="landing-hero-copy">
          <span className="landing-eyebrow"><span /> GENERATOR DIGITAL TWIN · GEN-001</span>
          <h1>Keep campus power ready for what comes next.</h1>
          <p>AAUA Keeper watches generator health, spots developing faults, and gives facilities teams time to act before an outage becomes a disruption.</p>
          <div className="landing-hero-actions">
            <button className="landing-primary" onClick={onSignIn}>Open the monitoring workspace <ArrowRight size={17} /></button>
            <a className="landing-secondary" href="#approach">Explore the approach</a>
          </div>
          <div className="landing-hero-proof">
            <div className="landing-proof-mark"><Activity size={18} /></div>
            <div><strong>Built around the GEN-001</strong><span>Mikano SP-20 · 20 kVA / 16 kW</span></div>
          </div>
        </div>
        <div className="landing-machine-label"><span className="landing-live-dot" /> MODEL REPLAY <b>GEN-001</b></div>
      </section>

      <section className="landing-approach" id="approach">
        <div className="landing-section-heading">
          <span className="landing-kicker">A clearer view of reliability</span>
          <h2>Maintenance starts before the fault.</h2>
          <p>One shared picture for the people who keep the campus running and the people who depend on it.</p>
        </div>
        <div className="landing-feature-grid" id="system">
          <article className="landing-feature">
            <div className="landing-feature-icon"><CircleGauge size={22} /></div>
            <span className="landing-feature-index">01 / EXPECT</span>
            <h3>A digital twin for GEN-001</h3>
            <p>Compare generator readings with expected healthy behavior at the current operating conditions.</p>
            <a href="#community">Explore the system <ArrowRight size={14} /></a>
          </article>
          <article className="landing-feature landing-feature-highlight">
            <div className="landing-feature-icon"><BellRing size={22} /></div>
            <span className="landing-feature-index">02 / NOTICE</span>
            <h3>Warnings with room to respond</h3>
            <p>Surface changes in coolant, oil, battery, frequency, and electrical output for the facilities team.</p>
            <a href="#community">See who gets updates <ArrowRight size={14} /></a>
          </article>
          <article className="landing-feature landing-feature-dark">
            <div className="landing-feature-icon"><Wrench size={22} /></div>
            <span className="landing-feature-index">03 / ACT</span>
            <h3>Turn a signal into a task</h3>
            <p>Give technicians and administrators a shared place to review an alert and coordinate maintenance.</p>
            <a href="#community">Meet the workflow <ArrowRight size={14} /></a>
          </article>
        </div>
      </section>

      <section className="landing-equipment" id="equipment">
        <div className="landing-section-heading">
          <span className="landing-kicker">The equipment we watch</span>
          <h2>One digital twin per machine.</h2>
          <p>Each machine has its own twin that learns its normal behaviour, its own fault list and its own health score. Results below come from test machines the models never saw during training.</p>
        </div>
        <div className="landing-equip-grid">
          {EQUIPMENT.map((item) => <EquipmentCard key={item.id} item={item} />)}
        </div>
        <p className="landing-equip-note">
          None of these machines has sensors yet, so the readings are simulated and anchored to the real datasets named on each card. Every screen in the workspace says which data is real and which is simulated.
        </p>
      </section>

      <section className="landing-community" id="community">
        <div className="landing-community-copy">
          <span className="landing-kicker">One campus, shared awareness</span>
          <h2>Useful to the people on both sides of the switch.</h2>
          <p>Technical detail stays with the facilities team. Campus-wide service updates can be shared with students when they matter.</p>
          <button className="landing-text-link" onClick={onStudentSignUp}>Student access <ArrowRight size={16} /></button>
        </div>
        <div className="landing-audience-list">
          <div><span className="landing-audience-icon"><Wrench size={18} /></span><span><strong>Technicians</strong><small>Actionable equipment alerts and maintenance follow-up</small></span><ShieldCheck size={17} /></div>
          <div><span className="landing-audience-icon"><CircleGauge size={18} /></span><span><strong>Administrators</strong><small>Operational status and a clear view of open work</small></span><ShieldCheck size={17} /></div>
          <div><span className="landing-audience-icon"><BellRing size={18} /></span><span><strong>Students</strong><small>Campus-impact updates without the technical noise</small></span><ShieldCheck size={17} /></div>
        </div>
      </section>

      <footer className="landing-footer">
        <a className="landing-brand" href="#home">
          <img src={logo} alt="" />
          <span><strong>AAUA KEEPER</strong><small>Power that is ready.</small></span>
        </a>
        <span>Predictive maintenance prototype · Adekunle Ajasin University</span>
        <button onClick={onSignIn}>Enter workspace <ArrowRight size={14} /></button>
      </footer>
    </main>
  )
}

export default LandingScreen