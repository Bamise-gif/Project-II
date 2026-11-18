import { useState, useEffect } from "react"
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts"
import { Activity, AlertTriangle, Clock, Database, RefreshCcw } from "lucide-react"

// Live Monitoring: the readings the model services are scoring right now, with the digital twin's
// expected value for each one. Replaces the old page, which drew random numbers from sensor_readings.
const API = "http://localhost:3000"

// GEN-001 comes from its own service; its readings are described here (the other machines describe theirs)
const GEN_SIGNALS = [
  { key: "coolant_c", label: "Coolant temperature", unit: "°C", reading: "coolant_c" },
  { key: "oil_bar", label: "Oil pressure", unit: "bar", reading: "oil_bar" },
  { key: "battery_v", label: "Battery voltage", unit: "V", reading: "battery_v" },
  { key: "freq_hz", label: "Frequency", unit: "Hz", reading: "freq_hz" },
  { key: "v_avg", label: "Voltage", unit: "V", reading: "voltage_v" },
]
const MACHINES = [
  { id: "GEN-001", name: "Main Generator", location: "Comp. Sci Annex" },
  { id: "PUMP-001", name: "Water Pump", location: "Glass House" },
  { id: "AC-001", name: "Server AC", location: "Comp. Sci Annex" },
  { id: "FAN-001", name: "Ceiling Fans", location: "NLT 450(A)" },
]
const RANGES = { "1": { label: "Last 1 hour", n: 12 }, "3": { label: "Last 3 hours", n: 36 }, "12": { label: "Last 12 hours", n: 144 } }
const STATUS_PILL = { healthy: "pill pill-healthy", attention: "pill pill-attention", critical: "pill pill-critical" }
const ORIGIN = { real: "Live sensors", synthetic: "Sample data (simulated)", replay: "Replayed", simulated: "Hybrid", hybrid: "Hybrid" }

const cleanUnit = (u) => String(u || "").replace(/Â/g, "")   // the asset service sends "Â°C"
const fmt = (v, nd = 1) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(nd))
const replayTime = (t) => (t ? String(t).replace("T", " ").slice(0, 16) : "—")

// readings shown for a machine: generator list above, or the machine's own parts and signals
function signalsOf(id, state) {
  if (id === "GEN-001") return GEN_SIGNALS
  const parts = state?.part_info || {}
  return Object.values(parts).flatMap((p) => p.signals.map((s) => ({ key: s.key, label: s.label, unit: cleanUnit(s.unit), reading: s.key })))
}

function LiveMonitoringScreen() {
  const [states, setStates] = useState({})       // machine id -> latest state from its model service
  const [errors, setErrors] = useState({})
  const [selected, setSelected] = useState("GEN-001")
  const [range, setRange] = useState("3")
  const [trend, setTrend] = useState([])
  const [trendError, setTrendError] = useState(null)

  // latest state of every machine, every 2 seconds
  useEffect(() => {
    let cancelled = false
    function load() {
      MACHINES.forEach(({ id }) => {
        const url = id === "GEN-001" ? `${API}/api/generator/health` : `${API}/api/assets/${id}/health`
        fetch(url)
          .then((r) => r.json().then((body) => ({ ok: r.ok, body })))
          .then(({ ok, body }) => {
            if (cancelled) return
            setErrors((e) => ({ ...e, [id]: ok ? null : body.error || "Model service unavailable" }))
            if (ok) setStates((s) => ({ ...s, [id]: body }))
          })
          .catch(() => { if (!cancelled) setErrors((e) => ({ ...e, [id]: "Backend on port 3000 is not reachable" })) })
      })
    }
    load()
    const t = setInterval(load, 2000)
    return () => { cancelled = true; clearInterval(t) }
  }, [])

  // actual vs expected history of the selected machine
  useEffect(() => {
    let cancelled = false
    const n = RANGES[range].n
    function load() {
      const url = selected === "GEN-001" ? `${API}/api/generator/trend?n=${n}` : `${API}/api/assets/${selected}/trend?n=${n}`
      fetch(url)
        .then((r) => r.json().then((body) => ({ ok: r.ok, body })))
        .then(({ ok, body }) => {
          if (cancelled) return
          if (!ok) { setTrendError(body.error || "Trend unavailable"); return }
          setTrendError(null)
          setTrend((body.points || []).map((p) => ({ ...p, label: String(p.time).slice(11, 16) })))
        })
        .catch(() => { if (!cancelled) setTrendError("Backend on port 3000 is not reachable") })
    }
    load()
    const t = setInterval(load, 3000)
    return () => { cancelled = true; clearInterval(t) }
  }, [selected, range])

  const reporting = MACHINES.filter((m) => states[m.id] && !errors[m.id])
  const alerts = reporting.filter((m) => states[m.id].alert)
  const latest = states["GEN-001"]?.time   // each machine replays its own year; the generator is the main clock
  const origins = [...new Set(reporting.map((m) => ORIGIN[states[m.id].data_origin] || states[m.id].data_origin).filter(Boolean))]
  const sel = states[selected]
  const signals = signalsOf(selected, sel)

  return (
    <div>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginBottom: 20 }}>
        <div className="page-header" style={{ marginBottom: 0 }}>
          <h1>Live Monitoring</h1>
          <p>What each machine's model is reading right now, next to what its digital twin expects.</p>
        </div>
        <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
          <select style={{ width: "auto", padding: "7px 12px" }} value={range} onChange={(e) => setRange(e.target.value)}>
            {Object.entries(RANGES).map(([k, v]) => <option key={k} value={k}>{v.label}</option>)}
          </select>
          <span style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12, color: "#6B7280" }}><RefreshCcw size={13} /> updates every 2 s</span>
        </div>
      </div>

      <div className="kpi-grid" style={{ marginBottom: 20 }}>
        <div className="kpi-card">
          <div className="kpi-icon blue"><Activity size={18} /></div>
          <div>
            <div className="kpi-label">Machines reporting</div>
            <div className="kpi-value">{reporting.length} / {MACHINES.length + 1}</div>
            <div className="kpi-sub blue">Lift has no model yet</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon green"><Database size={18} /></div>
          <div>
            <div className="kpi-label">Data source</div>
            <div className="kpi-value" style={{ fontSize: 18 }}>{origins.join(", ") || "—"}</div>
            <div className="kpi-sub green">Simulated, anchored to real datasets</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon amber"><AlertTriangle size={18} /></div>
          <div>
            <div className="kpi-label">Active alerts</div>
            <div className="kpi-value">{alerts.length}</div>
            <div className="kpi-sub amber">{alerts.length ? alerts.map((m) => m.id).join(", ") : "none right now"}</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon red"><Clock size={18} /></div>
          <div>
            <div className="kpi-label">GEN-001 replay clock</div>
            <div className="kpi-value" style={{ fontSize: 18 }}>{replayTime(latest)}</div>
            <div className="kpi-sub red">one 5-minute reading per second</div>
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-title" style={{ marginBottom: 14 }}>Live readings</div>
        <div style={{ overflowX: "auto" }}>
          <table>
            <thead>
              <tr><th>Equipment</th><th>Readings now (expected by the twin)</th><th>Health</th><th>Status</th><th>Reading time</th></tr>
            </thead>
            <tbody>
              {MACHINES.map((m) => {
                const s = states[m.id]
                const err = errors[m.id]
                return (
                  <tr key={m.id} onClick={() => setSelected(m.id)} style={{ cursor: "pointer", background: selected === m.id ? "var(--gray-light)" : undefined }}>
                    <td><div style={{ fontWeight: 600, whiteSpace: "nowrap" }}>{m.name}</div><div style={{ color: "#6B7280", fontSize: 11.5, whiteSpace: "nowrap" }}><span className="equipment-code">{m.id}</span> · {m.location}</div></td>
                    <td style={{ fontSize: 12.5 }}>
                      {err && <span style={{ color: "var(--status-critical, #DC2626)" }}>{err}</span>}
                      {!err && !s && <span style={{ color: "#6B7280" }}>Loading…</span>}
                      {!err && s && (s.phase === "off"
                        ? <span style={{ color: "#6B7280" }}>Off: grid power is back</span>
                        : signalsOf(m.id, s).map((g) => {
                            const now = s.readings?.[g.reading]
                            const exp = s.expected?.[g.key]
                            return (
                              <span key={g.key} style={{ display: "inline-block", marginRight: 14, whiteSpace: "nowrap" }}>
                                <span style={{ color: "#6B7280" }}>{g.label}</span>{" "}
                                <b>{fmt(now)}</b> {g.unit}
                                {exp !== undefined && exp !== null && <span style={{ color: "#6B7280" }}> ({fmt(exp)})</span>}
                              </span>
                            )
                          }))}
                    </td>
                    <td style={{ fontWeight: 600 }}>{s && s.health_score !== null && s.health_score !== undefined ? s.health_score : "—"}</td>
                    <td>
                      {s ? <span className={STATUS_PILL[s.status] || "pill pill-pending"}>{s.phase === "starting" ? "Starting" : s.status || "—"}</span> : "—"}
                      {s?.demo && <span className="pill pill-attention" style={{ marginLeft: 4 }}>SIMULATED</span>}
                    </td>
                    <td style={{ color: "#6B7280", fontSize: 12, whiteSpace: "nowrap" }}>{replayTime(s?.time)}</td>
                  </tr>
                )
              })}
              <tr>
                <td><div style={{ fontWeight: 600 }}>Elevator</div><div style={{ color: "#6B7280", fontSize: 11.5, whiteSpace: "nowrap" }}><span className="equipment-code">LIFT-001</span> · Senate Building</div></td>
                <td colSpan={4} style={{ color: "#6B7280", fontSize: 12.5 }}>No model yet: no readings to show</td>
              </tr>
            </tbody>
          </table>
        </div>
        <p style={{ color: "#6B7280", fontSize: 12, margin: "10px 0 0" }}>Click a machine to see its charts below. Numbers in brackets are what the digital twin expects at the current load and weather.</p>
      </div>

      <div className="card">
        <div className="card-header" style={{ flexWrap: "wrap", gap: 8 }}>
          <div className="card-title">{MACHINES.find((m) => m.id === selected)?.name} ({selected}): actual vs expected</div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {MACHINES.map((m) => (
              <button key={m.id} className={"btn btn-sm " + (selected === m.id ? "btn-primary" : "btn-secondary")} onClick={() => setSelected(m.id)}>{m.id}</button>
            ))}
          </div>
        </div>
        {trendError && <p style={{ color: "var(--status-critical, #DC2626)", fontSize: 13 }}>{trendError}</p>}
        {!trendError && trend.length === 0 && <p style={{ color: "#6B7280", fontSize: 13 }}>Loading the machine's recent readings…</p>}
        {!trendError && trend.length > 0 && (
          <div className="grid-3">
            {signals.map((g) => (
              <div key={g.key} style={{ minWidth: 0 }}>
                <div style={{ fontSize: 13, fontWeight: 600, margin: "4px 0 6px" }}>{g.label} ({g.unit})</div>
                <ResponsiveContainer width="100%" height={170}>
                  <LineChart data={trend}>
                    <XAxis dataKey="label" tick={{ fontSize: 10 }} minTickGap={24} />
                    <YAxis tick={{ fontSize: 10 }} width={38} domain={["auto", "auto"]} />
                    <Tooltip formatter={(v) => fmt(v, 2)} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey={"exp_" + g.key} name="Expected" stroke="#9CA3AF" strokeDasharray="4 3" dot={false} strokeWidth={1.5} isAnimationActive={false} />
                    <Line type="monotone" dataKey={g.key} name="Actual" stroke="#2563EB" dot={false} strokeWidth={1.8} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ))}
          </div>
        )}
        <p style={{ color: "#6B7280", fontSize: 12, margin: "10px 0 0" }}>
          Gaps are times the machine was not running. Readings come from the model replay (simulated, anchored to real datasets), not from sensors on the campus machines.
        </p>
      </div>
    </div>
  )
}

export default LiveMonitoringScreen
