import { useEffect, useState } from "react"
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts"
import { XCircle, Wrench } from "lucide-react"
import { signalsOf, partLabel, lifeText, fmt } from "../machineSignals"

const API = "http://localhost:3000"
const COLOUR = { green: "#16A34A", amber: "#D97706", red: "#DC2626" }
const WORD = { green: "Normal", amber: "A bit off", red: "Far off" }
const STATUS_PILL = { Healthy: "pill pill-healthy", Attention: "pill pill-attention", Critical: "pill pill-critical" }

// Detail panel for one monitored machine, built only from its model service's answer:
// readings next to the twin's expected values, each part's colour and score (the contributing
// factors), remaining life, and the real recent history of one reading (actual vs expected).
function MachineDetail({ machine: p, onClose, onCreateWorkOrder }) {
  const signals = signalsOf(p.id, p.partInfo)
  // the reading shown in the chart; falls back to the first reading when another machine is opened
  const [pick, setPick] = useState({ id: p.id, key: signals[0]?.key })
  const chartKey = pick.id === p.id ? pick.key : signals[0]?.key
  const setChartKey = (key) => setPick({ id: p.id, key })
  const [trend, setTrend] = useState([])
  const [trendError, setTrendError] = useState(null)

  useEffect(() => {
    let cancelled = false
    function load() {
      const url = p.id === "GEN-001" ? `${API}/api/generator/trend?n=36` : `${API}/api/assets/${p.id}/trend?n=36`
      fetch(url)
        .then((r) => r.json().then((body) => ({ ok: r.ok, body })))
        .then(({ ok, body }) => {
          if (cancelled) return
          if (!ok) { setTrendError(body.error || "History unavailable"); return }
          setTrendError(null)
          setTrend((body.points || []).map((x) => ({ ...x, label: String(x.time).slice(11, 16) })))
        })
        .catch(() => { if (!cancelled) setTrendError("Backend on port 3000 is not reachable") })
    }
    load()
    const t = setInterval(load, 3000)
    return () => { cancelled = true; clearInterval(t) }
  }, [p.id])

  const parts = Object.entries(p.parts || {}).sort((a, b) => (a[1].score ?? 100) - (b[1].score ?? 100))
  const sig = signals.find((s) => s.key === chartKey) || signals[0]
  const life = lifeText(p)

  return (
    <div className="card" style={{ borderLeft: "4px solid " + (p.status === "Critical" ? "#DC2626" : p.status === "Attention" ? "#D97706" : "#16A34A") }}>
      <div className="card-header" style={{ gap: 10, flexWrap: "wrap" }}>
        <div>
          <div className="card-title">{p.name}</div>
          <div className="card-sub">{p.id} · {p.location}{p.demo ? " · SIMULATED: injected fault" : ""}</div>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className={STATUS_PILL[p.status] || "pill pill-pending"}>{p.status}{p.healthScore != null ? ` · ${p.healthScore}%` : ""}</span>
          {onClose && <button className="btn btn-secondary btn-sm" onClick={onClose}><XCircle size={14} style={{ marginRight: 6 }} />Close</button>}
        </div>
      </div>

      <p style={{ fontSize: 13, margin: "0 0 12px" }}><b>Model's reason:</b> {p.reason || "—"}</p>

      <div className="grid-2" style={{ gap: 16 }}>
        <div>
          <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 8 }}>Contributing factors (each part, from the model)</div>
          {parts.length === 0 && <p style={{ fontSize: 12.5, color: "#6B7280" }}>Waiting for the first full result…</p>}
          {parts.map(([key, part]) => {
            const worst = Object.entries(part.readings || {}).sort((a, b) => Math.abs(b[1].deviation) - Math.abs(a[1].deviation))[0]
            return (
              <div key={key} style={{ display: "flex", justifyContent: "space-between", gap: 8, fontSize: 12.5, padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
                <span>
                  {partLabel(key, p.partInfo)}
                  <span style={{ color: "#6B7280" }}>
                    {key === "engine" && part.fault_probability_30m != null ? ` · fault probability ${Math.round(part.fault_probability_30m * 100)}%` : ""}
                    {worst ? ` · deviation ${fmt(worst[1].deviation, 2)} (amber at ${fmt(worst[1].amber_limit, 2)})` : ""}
                  </span>
                </span>
                <span style={{ fontWeight: 600, color: COLOUR[part.status] || "#6B7280", whiteSpace: "nowrap" }}>{WORD[part.status] || part.status} · {part.score}</span>
              </div>
            )
          })}
          <div style={{ marginTop: 12, padding: 12, borderRadius: 8, background: "var(--gray-light)" }}>
            <div style={{ fontSize: 12, color: "#6B7280" }}>Remaining life</div>
            <div style={{ fontSize: 17, fontWeight: 700, margin: "2px 0" }}>{life.short}</div>
            <div style={{ fontSize: 12, color: "#6B7280" }}>{life.long}</div>
          </div>
        </div>

        <div style={{ minWidth: 0 }}>
          <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 8 }}>Readings now (expected by the twin)</div>
          {signals.map((s) => (
            <button key={s.key} onClick={() => setChartKey(s.key)}
              style={{ display: "flex", width: "100%", justifyContent: "space-between", padding: "5px 8px", border: 0, borderRadius: 6, cursor: "pointer",
                background: s.key === sig?.key ? "var(--gray-light)" : "transparent", color: "inherit", font: "inherit", fontSize: 12.5 }}>
              <span>{s.label}</span>
              <span><b>{fmt(p.readings?.[s.reading])}</b> {s.unit} <span style={{ color: "#6B7280" }}>({fmt(p.expected?.[s.key])})</span></span>
            </button>
          ))}
          <div style={{ fontSize: 12, color: "#6B7280", margin: "10px 0 4px" }}>{sig?.label}: last 3 hours, actual vs expected (click a reading to change)</div>
          {trendError ? <p style={{ fontSize: 12.5, color: "#DC2626" }}>{trendError}</p> : (
            <ResponsiveContainer width="100%" height={150}>
              <LineChart data={trend}>
                <XAxis dataKey="label" tick={{ fontSize: 10 }} minTickGap={24} />
                <YAxis tick={{ fontSize: 10 }} width={38} domain={["auto", "auto"]} />
                <Tooltip formatter={(v) => fmt(v, 2)} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey={"exp_" + sig?.key} name="Expected" stroke="#9CA3AF" strokeDasharray="4 3" dot={false} isAnimationActive={false} />
                <Line type="monotone" dataKey={sig?.key} name="Actual" stroke="#2563EB" dot={false} strokeWidth={1.8} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {onCreateWorkOrder && (
        <button className="btn btn-primary" style={{ marginTop: 14 }} onClick={() => onCreateWorkOrder(p)}>
          <Wrench size={14} style={{ marginRight: 6 }} />Create work order
        </button>
      )}
    </div>
  )
}

export default MachineDetail
