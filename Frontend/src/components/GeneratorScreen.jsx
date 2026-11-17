import { useEffect, useState } from "react"
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts"
import { ArrowLeft, AlertTriangle, CheckCircle2, Zap, Wrench, Clock } from "lucide-react"
import DemoPanel, { phaseText } from "./DemoPanel"
import LiveUpload from "./LiveUpload"

// GEN-001 teardown view: health and remaining life, a part diagram coloured by the model,
// and for the selected part its live reading, the digital twin's expected value and the gap.

const COLOURS = { green: "var(--status-healthy)", amber: "var(--status-attention)", red: "var(--status-critical)" }
const SOFT = { green: "var(--status-healthy-soft)", amber: "var(--status-attention-soft)", red: "var(--status-critical-soft)" }

// part -> readings shown when the part is selected (PRD "Part colour rule")
const PART_INFO = {
  cooling: { label: "Cooling", signals: [{ key: "coolant_c", reading: "coolant_c", name: "Coolant temperature", unit: "°C" }] },
  oil: { label: "Oil", signals: [{ key: "oil_bar", reading: "oil_bar", name: "Oil pressure", unit: "bar" }] },
  alternator: {
    label: "Alternator",
    signals: [
      { key: "v_avg", reading: "voltage_v", name: "Voltage (average of 3 phases)", unit: "V" },
      { key: "freq_hz", reading: "freq_hz", name: "Frequency", unit: "Hz" }
    ]
  },
  battery: { label: "Battery", signals: [{ key: "battery_v", reading: "battery_v", name: "Battery voltage", unit: "V" }] },
  engine: { label: "Engine", signals: [] }
}
const FAULT_TASK = {
  cooling_system: "Cooling System Inspection",
  lubrication: "Oil Change",
  avr_voltage: "Voltage Regulator (AVR) Check",
  charging_alternator: "Charging Alternator and Battery Check",
  fuel_system: "Fuel and Air Filter Service"
}
const PART_TASK = {
  cooling: "Cooling System Inspection", oil: "Oil Change", alternator: "Voltage Regulator (AVR) Check",
  battery: "Charging Alternator and Battery Check", engine: "General Maintenance"
}

function fmt(v, digits = 1) {
  return v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toFixed(digits)
}

function remainingLife(h) {
  if (!h || h.status === "starting") return { value: "—", note: "waiting for 30 minutes of readings" }
  if (!h.alert) return { value: "No fault", note: "no confirmed fault, nothing to count down" }
  if (h.remaining_life_days === null || h.remaining_life_days === undefined) return { value: "—", note: "part alert: inspect the part, no fault-type countdown yet" }
  const life = h.remaining_life
  if (!life) return { value: "—", note: "no remaining-life estimate for this alert" }
  if (life.shutdown_imminent) return { value: "Act now", note: "shutdown possible within 3 days: " + life.note }
  const days = (d) => d < 2 ? Math.round(d * 24) + " h" : d.toFixed(1) + " days"
  return { value: "Within " + days(life.act_within_days), note: "typically " + days(life.typical_days) + " before shutdown; " + life.note }
}

function GeneratorDiagram({ parts, selected, onSelect, readings }) {
  const box = (part, x, y, w, h, extra) => {
    const status = parts ? parts[part].status : "green"
    const isSel = selected === part
    return (
      <g key={part} onClick={() => onSelect(part)} style={{ cursor: "pointer" }} role="button" aria-label={PART_INFO[part].label}>
        <rect x={x} y={y} width={w} height={h} rx="10"
          fill={SOFT[status]} stroke={COLOURS[status]} strokeWidth={isSel ? 4 : 2} />
        <text x={x + w / 2} y={y + h / 2 - 6} textAnchor="middle" fontSize="14" fontWeight="700" fill="var(--text-main, #111827)">{PART_INFO[part].label}</text>
        <text x={x + w / 2} y={y + h / 2 + 14} textAnchor="middle" fontSize="12" fill={COLOURS[status]} fontWeight="600">{extra}</text>
        {/* sensor marker: where the DSE reading for this part comes from */}
        <circle cx={x + w - 12} cy={y + 12} r="5" fill={COLOURS[status]} />
      </g>
    )
  }
  const r = readings || {}
  return (
    <svg viewBox="0 0 640 330" width="100%" style={{ maxHeight: 330 }}>
      {/* base frame and canopy outline */}
      <rect x="10" y="20" width="620" height="290" rx="16" fill="none" stroke="var(--border, #E5E7EB)" strokeDasharray="6 6" />
      <text x="24" y="44" fontSize="12" fill="var(--text-sub, #6B7280)">Mikano SP-20 generating set (schematic)</text>
      <rect x="30" y="285" width="580" height="12" rx="4" fill="var(--border, #E5E7EB)" />
      {/* connections */}
      <line x1="170" y1="130" x2="230" y2="130" stroke="var(--border, #CBD5E1)" strokeWidth="6" />
      <line x1="410" y1="130" x2="460" y2="130" stroke="var(--border, #CBD5E1)" strokeWidth="10" />
      <line x1="320" y1="200" x2="320" y2="220" stroke="var(--border, #CBD5E1)" strokeWidth="6" />
      <line x1="170" y1="245" x2="230" y2="245" stroke="var(--border, #CBD5E1)" strokeWidth="3" strokeDasharray="4 4" />
      {box("cooling", 30, 70, 140, 120, fmt(r.coolant_c, 0) + " °C")}
      {box("engine", 230, 60, 180, 140, fmt(r.load_kw, 1) + " kW load")}
      {box("alternator", 460, 70, 150, 120, fmt(r.voltage_v, 0) + " V · " + fmt(r.freq_hz, 1) + " Hz")}
      {box("oil", 230, 220, 180, 55, fmt(r.oil_bar, 1) + " bar")}
      {box("battery", 30, 215, 140, 60, fmt(r.battery_v, 2) + " V")}
    </svg>
  )
}

function GeneratorScreen({ generatorHealth: h, generatorError, onNavigate, onCreateWorkOrder, currentUser }) {
  const [selected, setSelected] = useState("oil")
  const [trend, setTrend] = useState([])
  const [trendError, setTrendError] = useState(null)

  useEffect(() => {
    let cancelled = false
    function loadTrend() {
      fetch("http://localhost:3000/api/generator/trend?n=36")
        .then((r) => r.json().then((body) => ({ ok: r.ok, body }), () => ({ ok: false, body: { error: "Trend data could not be read" } })))
        .then(({ ok, body }) => {
          if (cancelled) return
          if (!ok) { setTrendError(body.error || "Trend unavailable"); return }
          setTrendError(null)
          setTrend(body.points.map((p) => ({ ...p, label: p.time.slice(11, 16) })))
        })
        .catch(() => { if (!cancelled) setTrendError("Backend on port 3000 is not reachable") })
    }
    loadTrend()
    const t = setInterval(loadTrend, 2000)
    return () => { cancelled = true; clearInterval(t) }
  }, [])

  if (!h) {
    return (
      <div>
        <button className="btn btn-secondary btn-sm" onClick={() => onNavigate("dashboard")}><ArrowLeft size={14} style={{ marginRight: 6 }} />Dashboard</button>
        <div className="card" style={{ marginTop: 16, borderLeft: "4px solid #DC2626" }}>
          <div className="card-title" style={{ color: "#DC2626" }}>Generator monitoring unavailable</div>
          <p style={{ fontSize: 13, marginTop: 6 }}>
            {generatorError || "Waiting for the first reading"}. The detail view needs the model service on port 5000 and the backend on port 3000.
          </p>
        </div>
      </div>
    )
  }

  const parts = h.parts
  const life = remainingLife(h)
  const statusColour = h.status === "critical" ? "red" : h.status === "attention" ? "amber" : "green"
  const part = PART_INFO[selected]
  const partState = parts ? parts[selected] : null
  const alertFault = h.alert && !h.alert.startsWith("part:") ? h.alert : null
  const alertPart = h.alert && h.alert.startsWith("part:") ? h.alert.slice(5) : null

  function createWorkOrder() {
    const task = alertFault ? FAULT_TASK[alertFault] : PART_TASK[alertPart || selected]
    onCreateWorkOrder({
      asset: "Main Generator",
      task,
      priority: h.alert || h.status === "critical" ? "High" : "Medium",
      description: `GEN-001: ${h.reason} (health ${h.health_score ?? "—"}, reading of ${h.time.replace("T", " ")}, ${h.data_origin} data)`
        + (h.suggested_fix ? `
Suggested fix: ${h.suggested_fix.steps.map((x, k) => `${k + 1}. ${x}`).join(" ")} Have ready: ${h.suggested_fix.parts.join(", ")}.` : "")
    })
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16, gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <button className="btn btn-secondary btn-sm" onClick={() => onNavigate("dashboard")}><ArrowLeft size={14} style={{ marginRight: 6 }} />Dashboard</button>
          <div className="page-header" style={{ marginBottom: 0 }}>
            <h1>GEN-001 · {h.asset.name}</h1>
            <p>{h.asset.location} · {h.asset.model}</p>
          </div>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className="pill pill-attention" title="Hybrid: readings are simulated (no sensors on GEN-001), anchored to the real Mikano SP-20 datasheet, DSE alarm limits and the real Marine Engine Fault dataset">
            {h.data_origin === "real" ? "Live data" : h.data_origin === "replay" ? "Replayed data" : "Hybrid data"}
          </span>
          {h.demo && <span className="pill pill-critical">SIMULATED FAULT</span>}
          <span style={{ fontSize: 12, color: "#6B7280", display: "flex", alignItems: "center", gap: 4 }}>
            <Clock size={12} /> {h.time.replace("T", " ")}
          </span>
        </div>
      </div>

      {generatorError && (
        <div className="card" style={{ borderLeft: "4px solid #DC2626", marginBottom: 16 }}>
          <div className="card-title" style={{ color: "#DC2626" }}>Connection lost</div>
          <p style={{ fontSize: 13, marginTop: 6 }}>{generatorError}. Showing the last reading received.</p>
        </div>
      )}

      <LiveUpload assetId="GEN-001" currentUser={currentUser} />
      <DemoPanel generatorHealth={h} currentUser={currentUser} />

      {h.phase && h.phase !== "running" && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid #6B7280", padding: "10px 16px" }}>
          <span style={{ fontWeight: 600 }}>{phaseText(h)}</span>
          <span style={{ fontSize: 12, color: "#6B7280", marginLeft: 8 }}>
            {h.phase === "off"
              ? "The generator only runs during outages. The numbers below are its last result."
              : `Minute ${h.readings.minutes_running} of 30: the 30-minute windows are refilling after the start, so the numbers below are the last full result${h.result_time ? " (" + h.result_time.replace("T", " ").slice(0, 16) + ")" : ""}.`}
          </span>
        </div>
      )}

      {/* 1. health and remaining life in large numbers */}
      <div className="kpi-grid" style={{ marginBottom: 16 }}>
        <div className="kpi-card">
          <div className={"kpi-icon " + (statusColour === "green" ? "green" : statusColour === "amber" ? "amber" : "red")}>
            {statusColour === "green" ? <CheckCircle2 size={18} /> : statusColour === "amber" ? <Zap size={18} /> : <AlertTriangle size={18} />}
          </div>
          <div>
            <div className="kpi-label">Health score</div>
            <div className="kpi-value" style={{ fontSize: 34, color: COLOURS[statusColour] }}>{h.health_score ?? "—"}</div>
            <div className="kpi-sub">{h.status === "starting" ? "Starting up" : h.status.charAt(0).toUpperCase() + h.status.slice(1)}</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon blue"><Clock size={18} /></div>
          <div>
            <div className="kpi-label">Remaining life</div>
            <div className="kpi-value" style={{ fontSize: 34 }}>{life.value}</div>
            <div className="kpi-sub">{life.note}</div>
          </div>
        </div>
        <div className="kpi-card" style={{ gridColumn: "span 2" }}>
          <div className={"kpi-icon " + (h.alert ? "red" : "green")}>{h.alert ? <AlertTriangle size={18} /> : <CheckCircle2 size={18} />}</div>
          <div>
            <div className="kpi-label">Model's reason</div>
            <div style={{ fontWeight: 600, fontSize: 15, marginTop: 4 }}>{h.reason}</div>
            <div className="kpi-sub">
              {h.predicted_fault && h.predicted_fault !== "none"
                ? `Most likely fault: ${h.predicted_fault.replace(/_/g, " ")} (${Math.round((h.confidence || 0) * 100)}%)`
                : "No fault pattern in the readings"}
            </div>
            {h.suggested_fix && (
              <div style={{ marginTop: 8, fontSize: 12.5 }}>
                <b>Suggested fix:</b> {h.suggested_fix.steps.slice(0, 3).join("; ")}{h.suggested_fix.steps.length > 3 ? "; …" : ""}
                <div style={{ color: "#B45309", fontWeight: 600, marginTop: 2 }}>{h.suggested_fix.urgency}</div>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* 2-3. part diagram and the selected part */}
      <div className="grid-7-5" style={{ marginBottom: 16 }}>
        <div className="card">
          <div className="card-header">
            <div className="card-title">Generator parts</div>
            <span style={{ fontSize: 12, color: "#6B7280" }}>Click a part · colour = distance from the digital twin</span>
          </div>
          {parts ? (
            <GeneratorDiagram parts={parts} selected={selected} onSelect={setSelected} readings={h.readings} />
          ) : (
            <p style={{ fontSize: 13, color: "#6B7280" }}>The generator has just started. Part colours appear after 30 minutes of readings.</p>
          )}
          <div style={{ display: "flex", gap: 16, fontSize: 12, color: "#6B7280", marginTop: 8 }}>
            <span><span style={{ color: COLOURS.green }}>●</span> close to expected</span>
            <span><span style={{ color: COLOURS.amber }}>●</span> a bit off</span>
            <span><span style={{ color: COLOURS.red }}>●</span> far off</span>
          </div>
        </div>

        <div className="card" style={{ borderLeft: partState ? "4px solid " + COLOURS[partState.status] : undefined }}>
          <div className="card-header">
            <div className="card-title">{part.label}</div>
            {partState && <span className={"pill " + (partState.status === "green" ? "pill-healthy" : partState.status === "red" ? "pill-critical" : "pill-attention")}>
              {partState.status === "green" ? "Normal" : partState.status === "red" ? "Far off" : "A bit off"} · {partState.score}
            </span>}
          </div>

          {selected === "engine" ? (
            <div style={{ fontSize: 13 }}>
              <div className="detail-row" style={{ display: "flex", justifyContent: "space-between", padding: "6px 0" }}><span>Load</span><b>{fmt(h.readings.load_kw)} kW of 16 kW</b></div>
              <div style={{ display: "flex", justifyContent: "space-between", padding: "6px 0" }}><span>Engine speed</span><b>{fmt(h.readings.engine_rpm, 0)} rpm</b></div>
              <div style={{ display: "flex", justifyContent: "space-between", padding: "6px 0" }}><span>Fault probability (30 min)</span><b>{partState ? Math.round(partState.fault_probability_30m * 100) + "%" : "—"}</b></div>
              <div style={{ display: "flex", justifyContent: "space-between", padding: "6px 0" }}><span>Running for</span><b>{h.readings.minutes_running} min</b></div>
              <div style={{ display: "flex", justifyContent: "space-between", padding: "6px 0" }}><span>Ambient temperature</span><b>{fmt(h.readings.ambient_c)} °C</b></div>
            </div>
          ) : (
            part.signals.map((s) => {
              const actual = h.readings[s.reading]
              const expected = h.expected[s.key]
              const gap = actual !== null && expected !== null ? actual - expected : null
              const dev = partState && partState.readings ? partState.readings[s.key] : null
              return (
                <div key={s.key} style={{ marginBottom: 12 }}>
                  <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>{s.name}</div>
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8, textAlign: "center" }}>
                    <div><div style={{ fontSize: 11, color: "#6B7280" }}>Live</div><div style={{ fontSize: 20, fontWeight: 700 }}>{fmt(actual, s.unit === "V" && s.key === "battery_v" ? 2 : 1)}</div><div style={{ fontSize: 11 }}>{s.unit}</div></div>
                    <div><div style={{ fontSize: 11, color: "#6B7280" }}>Expected</div><div style={{ fontSize: 20, fontWeight: 700 }}>{fmt(expected, s.key === "battery_v" ? 2 : 1)}</div><div style={{ fontSize: 11 }}>{s.unit}</div></div>
                    <div><div style={{ fontSize: 11, color: "#6B7280" }}>Gap</div><div style={{ fontSize: 20, fontWeight: 700, color: partState ? COLOURS[partState.status] : undefined }}>{gap === null ? "—" : (gap > 0 ? "+" : "") + fmt(gap, s.key === "battery_v" ? 2 : 1)}</div><div style={{ fontSize: 11 }}>{s.unit}</div></div>
                  </div>
                  {dev && dev.deviation !== null && (
                    <div style={{ fontSize: 11, color: "#6B7280", marginTop: 4 }}>
                      30-minute deviation {fmt(dev.deviation, 2)} (amber beyond {dev.amber_limit}, red beyond {dev.red_limit}, in this generator's normal spread)
                    </div>
                  )}
                  <div style={{ height: 140, marginTop: 8 }}>
                    {trend.length > 1 ? (
                      <ResponsiveContainer width="100%" height="100%">
                        <LineChart data={trend}>
                          <XAxis dataKey="label" tick={{ fontSize: 10 }} minTickGap={24} />
                          <YAxis tick={{ fontSize: 10 }} domain={["auto", "auto"]} width={42} />
                          <Tooltip />
                          <Legend wrapperStyle={{ fontSize: 11 }} />
                          <Line type="monotone" dataKey={s.key} name="Live" stroke="#2563EB" dot={false} strokeWidth={2} isAnimationActive={false} />
                          <Line type="monotone" dataKey={"exp_" + s.key} name="Expected" stroke="#9CA3AF" strokeDasharray="5 4" dot={false} strokeWidth={2} isAnimationActive={false} />
                        </LineChart>
                      </ResponsiveContainer>
                    ) : (
                      <p style={{ fontSize: 12, color: "#6B7280" }}>{trendError || "Loading the last 3 hours..."}</p>
                    )}
                  </div>
                </div>
              )
            })
          )}
        </div>
      </div>

      {/* 4. alerts with reasons, 5. work order */}
      <div className="card">
        <div className="card-header">
          <div className="card-title">Alerts</div>
          <button className="btn btn-primary" onClick={createWorkOrder}><Wrench size={14} style={{ marginRight: 6 }} />Create work order</button>
        </div>
        {h.alert ? (
          <div className="alert-item">
            <div className="alert-icon red"><AlertTriangle size={16} /></div>
            <div style={{ flex: 1 }}>
              <div className="alert-title">{alertFault ? alertFault.replace(/_/g, " ") : (alertPart || "") + " part far from the digital twin"}</div>
              <div className="alert-sub">{h.reason}</div>
            </div>
            <div className="alert-time">{h.time.replace("T", " ").slice(0, 16)}</div>
          </div>
        ) : (
          <p style={{ color: "#6B7280", fontSize: 13 }}>No active alerts. An alert fires when a fault pattern or a red part holds for 30 minutes.</p>
        )}
      </div>
    </div>
  )
}

export default GeneratorScreen
