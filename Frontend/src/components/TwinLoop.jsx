import { RefreshCw } from "lucide-react"

// The digital twin loop (after Kapteyn, Knezevic & Willcox's probabilistic graphical model of a digital twin):
// physical state S -> observations O -> digital state D -> quantities of interest Q -> control U -> reward R.
// Every value shown is live from the generator model service, except the "tested" figures in R.

// Tested on simulated generators the models never saw during training
// (ml/models/generator/health_settings.json "evaluation_confirm_with_part.current rule",
//  ml/models/generator/twin_metadata.json "evaluation_unseen_generators").
const TESTED = { caught: "13 / 13", warningDays: 11, falsePer1000h: 3.4, coolantErr: 1.3, oilErr: 0.15 }

const f = (v, d = 1) => (v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toFixed(d))

function Box({ letter, title, colour, children }) {
  return (
    <div className="twinloop-box" style={{ "--loop": colour }}>
      <div className="twinloop-head"><span className="twinloop-letter">{letter}</span>{title}</div>
      <div className="twinloop-body">{children}</div>
    </div>
  )
}

function TwinLoop({ h, workOrders }) {
  if (!h || !h.readings) return null
  const r = h.readings, e = h.expected || {}
  const parts = h.parts || {}
  const worst = Object.entries(parts).sort((a, b) => a[1].score - b[1].score)[0]
  const coolErr = r.coolant_c != null && e.coolant_c != null ? Math.abs(r.coolant_c - e.coolant_c) : null
  const oilErr = r.oil_bar != null && e.oil_bar != null ? Math.abs(r.oil_bar - e.oil_bar) : null
  // reward now: are the gaps between the real readings and the twin inside each part's amber limit?
  const inLimits = ["cooling", "oil"].every((k) => !parts[k] || parts[k].status === "green")
  const openOrders = (workOrders || []).filter((w) => w.status !== "Done" && /GEN-001|Generator/i.test((w.asset || "") + " " + (w.detail || ""))).length
  const off = h.phase === "off"
  const fix = h.suggested_fix

  return (
    <div className="card twinloop-card">
      <div className="card-header">
        <div className="card-title"><RefreshCw size={15} style={{ verticalAlign: -2, marginRight: 6 }} />The twin loop, live</div>
        <span style={{ fontSize: 11.5, color: "#6B7280" }}>Observe → update → predict → decide → act, every reading</span>
      </div>
      <div className="twinloop-grid">
        <Box letter="S" title="Physical state" colour="#475569">
          The real generator's condition: which fault, how far along. Not measured directly; the twin infers it from the readings.
          {h.truth && <div className="twinloop-meta">Replay ground truth: {h.truth.fault_type === "none" ? "no fault" : `${h.truth.fault_type.replace(/_/g, " ")}, ${Math.round(h.truth.severity * 100)} %`} (used to check the twin)</div>}
        </Box>
        <Box letter="O" title="Observations" colour="#2563EB">
          {off ? "Generator off: grid power is back." : <>Coolant <b>{f(r.coolant_c)}</b> °C · oil <b>{f(r.oil_bar)}</b> bar · battery <b>{f(r.battery_v)}</b> V · <b>{f(r.freq_hz)}</b> Hz · <b>{f(r.voltage_v, 0)}</b> V</>}
          <div className="twinloop-meta">Sensor readings, one per 5 minutes</div>
        </Box>
        <Box letter="D" title="Digital state" colour="#7C3AED">
          Load <b>{f(r.load_kw)}</b> kW · outdoor <b>{f(r.ambient_c)}</b> °C · running <b>{f(r.minutes_running, 0)}</b> min
          <div className="twinloop-meta">Model inputs, plus the machine description (Mikano SP-20, 16 kW) and its learned normal</div>
        </Box>
        <Box letter="Q" title="Quantities of interest" colour="#0891B2">
          Health <b>{f(h.health_score, 0)}</b> · expected coolant <b>{f(e.coolant_c)}</b> °C, oil <b>{f(e.oil_bar)}</b> bar
          <div className="twinloop-meta">{h.predicted_fault && h.predicted_fault !== "none" ? `Predicted fault: ${h.predicted_fault.replace(/_/g, " ")}` : "No fault predicted"}{worst ? ` · weakest part: ${worst[0]} (${worst[1].score})` : ""}{h.remaining_life_days != null ? ` · ${f(h.remaining_life_days)} days left` : ""}</div>
        </Box>
        <Box letter="U" title="Control / decision" colour={fix ? "#D97706" : "#16A34A"}>
          {fix ? <><b>{fix.title}</b><div style={{ color: "#B45309", fontWeight: 600, marginTop: 2 }}>{fix.urgency}</div></> : "No action needed. Next routine service as planned."}
          <div className="twinloop-meta">{openOrders} open work order{openOrders === 1 ? "" : "s"} for the generator · what-if below tests other decisions</div>
        </Box>
        <Box letter="R" title="Reward: how well the twin is doing" colour="#DB2777">
          {off || coolErr === null ? "Generator off: the twin compares again when it runs." : <>Real vs twin now: coolant <b>{f(coolErr)}</b> °C apart{oilErr !== null && <>, oil <b>{f(oilErr, 2)}</b> bar</>} <span style={{ color: inLimits ? "#16A34A" : "#D97706", fontWeight: 600 }}>{inLimits ? "inside the alert limits" : "outside the limits: see Decision"}</span></>}
          <div className="twinloop-meta">Tested on unseen generators: {TESTED.caught} faults caught, ~{TESTED.warningDays} days' warning, {TESTED.falsePer1000h} false alerts per 1,000 h, coolant error {TESTED.coolantErr} °C</div>
        </Box>
      </div>
    </div>
  )
}

export default TwinLoop
