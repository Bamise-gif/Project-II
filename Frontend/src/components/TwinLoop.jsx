import { RefreshCw } from "lucide-react"

// The digital twin loop (after Kapteyn, Knezevic & Willcox's probabilistic graphical model of a digital twin):
// physical state S -> observations O -> digital state D -> quantities of interest Q -> control U -> reward R.
// Every value is live from the model services, except the "tested" figures in R, which come from the
// models' own evaluation on machines they never saw in training:
//   GEN-001: ml/models/generator/health_settings.json + twin_metadata.json
//   PUMP-001: ml/models/pump/metrics.json (evaluation_test_units)

const ASSETS = {
  "GEN-001": {
    machine: "Mikano SP-20, 16 kW",
    obs: ["coolant_c", "oil_bar", "battery_v", "freq_hz", "voltage_v"],
    cond: [["load_kw", "Load", "kW", 1], ["ambient_c", "outdoor", "°C", 1], ["minutes_running", "running", "min", 0]],
    gaps: [["coolant_c", "coolant", "°C", 1], ["oil_bar", "oil", "bar", 2]],
    tested: "12 / 13 faults caught, ~10.6 days' warning, 0.76 false alerts per 1,000 h, coolant error 1.05 °C",   // ml/reports/generator_evaluation.json + dissertation_generator.json (24/8/8 split)
  },
  "PUMP-001": {
    machine: "Atlas centrifugal pump, about 7.5 kW",
    obs: null,   // whatever the pump reports (5 signals in the replay, vibration + temperature when uploaded)
    cond: [["tank_level", "tank", "", 2], ["ambient_c", "outdoor", "°C", 1], ["minutes_running", "running", "min", 0]],
    gaps: [["vibration_mms", "vibration", "mm/s", 2], ["motor_temp_c", "motor", "°C", 1], ["temperature_c", "surface", "°C", 1], ["flow_m3h", "flow", "m³/h", 1]],
    tested: "80 / 84 faults caught, ~17 days' warning, 0 false alerts per 1,000 h, vibration error 0.06 mm/s",
  },
  "FAN-001": {
    machine: "Thermocool 56-inch ceiling fan, about 75 W, 5 speeds",
    obs: null,
    cond: [["speed_setting", "speed setting", "", 0], ["ambient_c", "room", "°C", 1], ["minutes_running", "running", "min", 0]],
    gaps: [["speed_rpm", "speed", "rpm", 0], ["motor_temp_c", "motor", "°C", 1], ["vib_1x_mms", "vibration", "mm/s", 2]],
    tested: "26 / 26 faults caught, ~17 days' warning, 0 false alerts per 1,000 h",   // ml/models/fan/metrics.json
  },
}
const LABEL = { coolant_c: "Coolant", oil_bar: "oil", battery_v: "battery", freq_hz: "", voltage_v: "" }
const UNIT = { coolant_c: "°C", oil_bar: "bar", battery_v: "V", freq_hz: "Hz", voltage_v: "V" }

const f = (v, d = 1) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d))
const cleanUnit = (u) => (u || "").replace(/Â/g, "").replace(/m�/g, "m³")
const nice = (s) => (s || "").replace(/^part:/, "").replace(/_/g, " ")

function Box({ letter, title, colour, children }) {
  return (
    <div className="twinloop-box" style={{ "--loop": colour }}>
      <div className="twinloop-head"><span className="twinloop-letter">{letter}</span>{title}</div>
      <div className="twinloop-body">{children}</div>
    </div>
  )
}

function TwinLoop({ h, workOrders, assetId = "GEN-001" }) {
  const cfg = ASSETS[assetId]
  if (!cfg || !h || !h.readings) return null
  const r = h.readings, e = h.expected || {}, parts = h.parts || {}
  const live = h.mode === "live"
  const off = h.phase === "off"
  const worst = Object.entries(parts).sort((a, b) => a[1].score - b[1].score)[0]

  // O: observations
  const obsKeys = cfg.obs || Object.keys(h.signal_info || {})
  const obs = obsKeys.filter((k) => r[k] !== undefined && r[k] !== null).map((k) => {
    const info = (h.signal_info || {})[k]
    return { k, label: info ? info.label : LABEL[k] ?? k, unit: cleanUnit(info ? info.unit : UNIT[k]), v: r[k] }
  })
  // D: model inputs (replay) or the learned normal (uploaded readings)
  const cond = cfg.cond.filter(([k]) => r[k] !== undefined && r[k] !== null)
  const learned = live && h.learning && h.learning.normal ? Object.entries(h.learning.normal) : []
  // R: real vs twin gaps, judged against each part's own limit (part colour)
  const gaps = cfg.gaps.filter(([k]) => r[k] != null && e[k] != null).slice(0, 2).map(([k, label, unit, d]) => ({ label, unit, d, gap: Math.abs(r[k] - e[k]) }))
  const inLimits = Object.values(parts).every((p) => !p || p.status === "green")
  // U: decision
  const fix = h.suggested_fix
  const faultKey = h.alert && !h.alert.startsWith("part:") ? h.alert : null
  const task = faultKey && h.fault_info && h.fault_info[faultKey] ? h.fault_info[faultKey].task : null
  const name = { "GEN-001": /GEN-001|Generator/i, "PUMP-001": /PUMP-001|Water Pump/i, "FAN-001": /FAN-001|Ceiling Fan/i }[assetId]
  const openOrders = (workOrders || []).filter((w) => w.status !== "Done" && name.test((w.asset || "") + " " + (w.detail || ""))).length

  return (
    <div className="card twinloop-card">
      <div className="card-header">
        <div className="card-title"><RefreshCw size={15} style={{ verticalAlign: -2, marginRight: 6 }} />The twin loop, live</div>
        <span style={{ fontSize: 11.5, color: "#6B7280" }}>Observe → update → predict → decide → act, every reading</span>
      </div>
      <div className="twinloop-grid">
        <Box letter="S" title="Physical state" colour="#475569">
          The real {{ "GEN-001": "generator", "PUMP-001": "pump", "FAN-001": "fan" }[assetId]}'s condition: which fault, how far along. Not measured directly; the twin infers it from the readings.
          {h.truth && <div className="twinloop-meta">Replay ground truth: {h.truth.fault_type === "none" ? "no fault" : `${nice(h.truth.fault_type)}, ${Math.round(h.truth.severity * 100)} %`} (used to check the twin)</div>}
          {live && <div className="twinloop-meta">Uploaded {h.data_origin === "real" ? "real" : "sample"} readings: no ground truth, the twin's judgement stands alone</div>}
        </Box>
        <Box letter="O" title="Observations" colour="#2563EB">
          {off ? "Machine off." : obs.map((o, i) => <span key={o.k}>{i ? " · " : ""}{o.label} <b>{f(o.v, o.v < 10 ? 2 : 1)}</b> {o.unit}</span>)}
          <div className="twinloop-meta">{live ? `Uploaded ${h.data_origin === "real" ? "real" : "sample"} readings, 5-minute rows` : "Sensor readings, one per 5 minutes"}</div>
        </Box>
        <Box letter="D" title="Digital state" colour="#7C3AED">
          {cond.length ? cond.map(([k, label, unit, d], i) => <span key={k}>{i ? " · " : ""}{label} <b>{f(r[k], d)}</b> {unit}</span>)
            : learned.length ? <>Learned normal: {learned.map(([k, n], i) => <span key={k}>{i ? ", " : ""}{((h.signal_info || {})[k] || {}).label || k} <b>{f(n.normal, 2)}</b> {cleanUnit(((h.signal_info || {})[k] || {}).unit)}</span>)}</>
            : "Model inputs not reported"}
          <div className="twinloop-meta">{live ? "Learned from this machine's first 4 running hours" : "Model inputs"}, plus the machine description ({cfg.machine})</div>
        </Box>
        <Box letter="Q" title="Quantities of interest" colour="#0891B2">
          Health <b>{f(h.health_score, 0)}</b>{Object.keys(e).slice(0, 2).map((k) => <span key={k}> · expected {((h.signal_info || {})[k] || {}).label?.toLowerCase() || LABEL[k] || k} <b>{f(e[k], e[k] < 10 ? 2 : 1)}</b></span>)}
          <div className="twinloop-meta">{h.predicted_fault && h.predicted_fault !== "none" ? `Predicted fault: ${nice(h.predicted_fault)}` : "No fault predicted"}{worst ? ` · weakest part: ${worst[0]} (${worst[1].score})` : ""}{h.remaining_life_days != null ? ` · ${f(h.remaining_life_days)} days left` : ""}</div>
        </Box>
        <Box letter="U" title="Control / decision" colour={fix || h.alert ? "#D97706" : "#16A34A"}>
          {fix ? <><b>{fix.title}</b><div style={{ color: "#B45309", fontWeight: 600, marginTop: 2 }}>{fix.urgency}</div></>
            : h.alert ? <><b>{task || `Check the ${nice(h.alert)}`}</b><div style={{ color: "#B45309", fontWeight: 600, marginTop: 2 }}>{h.reason}</div></>
            : "No action needed. Next routine service as planned."}
          <div className="twinloop-meta">{openOrders} open work order{openOrders === 1 ? "" : "s"} for this machine{assetId === "GEN-001" ? " · what-if below tests other decisions" : ""}</div>
        </Box>
        <Box letter="R" title="Reward: how well the twin is doing" colour="#DB2777">
          {off || !gaps.length ? (off ? "Machine off: the twin compares again when it runs." : "Waiting for readings.")
            : <>Real vs twin now: {gaps.map((g, i) => <span key={g.label}>{i ? ", " : ""}{g.label} <b>{f(g.gap, g.d)}</b> {g.unit}</span>)} apart <span style={{ color: inLimits ? "#16A34A" : "#D97706", fontWeight: 600 }}>{inLimits ? "inside the alert limits" : "outside the limits: see the decision"}</span></>}
          <div className="twinloop-meta">Tested on unseen machines: {cfg.tested}</div>
        </Box>
      </div>
    </div>
  )
}

export default TwinLoop
