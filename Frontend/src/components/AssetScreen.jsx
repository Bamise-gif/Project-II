import { useEffect, useState } from "react"
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts"
import { ArrowLeft, AlertTriangle, CheckCircle2, Zap, Wrench, Clock } from "lucide-react"
import DemoPanel from "./DemoPanel"
import LiveUpload from "./LiveUpload"
import Model3D from "./Model3D"
import TwinLoop from "./TwinLoop"

// Teardown view for PUMP-001, AC-001 and FAN-001: same layout as the GEN-001 page, driven by the
// asset's own part list from the model service (part_info), so one page serves every asset.

const COLOURS = { green: "var(--status-healthy)", amber: "var(--status-attention)", red: "var(--status-critical)" }
const SOFT = { green: "var(--status-healthy-soft)", amber: "var(--status-attention-soft)", red: "var(--status-critical-soft)" }
const ORIGIN = { real: "Live data", synthetic: "Sample data (simulated)", replay: "Replayed data", hybrid: "Hybrid data", simulated: "Simulated data" }

function fmt(v, digits = 1) {
  return v === null || v === undefined || Number.isNaN(v) ? "—" : Number(v).toFixed(digits)
}
function digitsFor(v) {
  return Math.abs(v ?? 0) < 1 ? 2 : Math.abs(v ?? 0) < 20 ? 1 : 0
}

const LIVE_CAPABLE = ["GEN-001", "PUMP-001"]
// work-order task for a part alert when the asset has no fault list (live readings)
const PART_TASK = { bearings: "Bearing Inspection", motor: "Motor Inspection", vibration: "Engine Mounts & Vibration Check" }

function remainingLife(h) {
  if (h && h.mode === "live") return { value: "—", note: "live readings: no countdown until real failures have been recorded for this machine" }
  if (!h || h.status === "starting") return { value: "—", note: "waiting for the first readings" }
  const life = h.remaining_life
  if (!h.alert) return { value: "No fault", note: "no confirmed fault, nothing to count down" }
  if (!life) return { value: "—", note: "part alert: inspect the part, no fault-type countdown" }
  if (life.shutdown_imminent) return { value: "Act now", note: "trip possible within 3 days: " + life.note }
  const days = (d) => d < 2 ? Math.round(d * 24) + " h" : d.toFixed(1) + " days"
  return { value: "Within " + days(life.act_within_days), note: "typically " + days(life.typical_days) + " before it trips; " + life.note }
}

function PartDiagram({ h, selected, onSelect }) {
  const names = Object.keys(h.part_info)
  const n = names.length
  const w = 620 / n - 20
  return (
    <svg viewBox="0 0 640 230" width="100%" style={{ maxHeight: 260 }}>
      <rect x="10" y="10" width="620" height="210" rx="16" fill="none" stroke="var(--border, #E5E7EB)" strokeDasharray="6 6" />
      <text x="24" y="34" fontSize="12" fill="var(--text-sub, #6B7280)">{h.asset.model} (schematic)</text>
      <line x1="40" y1="130" x2="600" y2="130" stroke="var(--border, #CBD5E1)" strokeWidth="6" />
      {names.map((p, k) => {
        const info = h.part_info[p]
        const st = h.parts && h.parts[p] ? h.parts[p].status : "green"
        const x = 20 + k * (w + 20)
        const sig = info.signals[0]
        const v = h.readings[sig.key]
        return (
          <g key={p} onClick={() => onSelect(p)} style={{ cursor: "pointer" }} role="button" aria-label={info.label}>
            <rect x={x} y="70" width={w} height="120" rx="10" fill={SOFT[st]} stroke={COLOURS[st]} strokeWidth={selected === p ? 4 : 2} />
            <text x={x + w / 2} y="118" textAnchor="middle" fontSize="14" fontWeight="700" fill="var(--text-main, #111827)">{info.label}</text>
            <text x={x + w / 2} y="142" textAnchor="middle" fontSize="12" fontWeight="600" fill={COLOURS[st]}>{fmt(v, digitsFor(v))} {sig.unit}</text>
            {h.parts && h.parts[p] && <text x={x + w / 2} y="164" textAnchor="middle" fontSize="11" fill="var(--text-sub, #6B7280)">score {h.parts[p].score}</text>}
            <circle cx={x + w - 12} cy="82" r="5" fill={COLOURS[st]} />
          </g>
        )
      })}
    </svg>
  )
}

function AssetScreen({ assetId, assetHealth, assetError, onNavigate, onCreateWorkOrder, currentUser, workOrders }) {
  const h = assetHealth
  const [selected, setSelected] = useState(null)
  const [trend, setTrend] = useState([])
  const [trendError, setTrendError] = useState(null)

  useEffect(() => {
    let cancelled = false
    function loadTrend() {
      fetch(`http://localhost:3000/api/assets/${assetId}/trend?n=36`)
        .then((r) => r.json().then((body) => ({ ok: r.ok, body }), () => ({ ok: false, body: { error: "Trend data could not be read" } })))
        .then(({ ok, body }) => {
          if (cancelled) return
          if (!ok) { setTrendError(body.error || "Trend unavailable"); return }
          setTrendError(null)
          setTrend(body.points.map((p) => ({ ...p, label: p.time.slice(5, 16).replace("T", " ") })))
        })
        .catch(() => { if (!cancelled) setTrendError("Backend on port 3000 is not reachable") })
    }
    loadTrend()
    const t = setInterval(loadTrend, 2000)
    return () => { cancelled = true; clearInterval(t) }
  }, [assetId])

  // an incomplete reply (between updates, or while the service restarts) is treated like no reply yet
  if (!h || !h.asset || !h.part_info || !Object.keys(h.part_info).length) {
    return (
      <div>
        <button className="btn btn-secondary btn-sm" onClick={() => onNavigate("dashboard")}><ArrowLeft size={14} style={{ marginRight: 6 }} />Dashboard</button>
        <div className="card" style={{ marginTop: 16, borderLeft: "4px solid #DC2626" }}>
          <div className="card-title" style={{ color: "#DC2626" }}>{assetId} monitoring unavailable</div>
          <p style={{ fontSize: 13, marginTop: 6 }}>{assetError || "Waiting for the first reading"}. The detail view needs the asset model service (port 5001) and the backend (port 3000).</p>
        </div>
      </div>
    )
  }

  const partNames = Object.keys(h.part_info)
  const scoreOf = (n) => (h.parts && h.parts[n] && h.parts[n].score != null ? h.parts[n].score : 101)
  const sel = selected && h.part_info[selected] ? selected : partNames.reduce((a, b) => (scoreOf(b) < scoreOf(a) ? b : a))
  const part = h.part_info[sel]
  const partState = h.parts ? h.parts[sel] || null : null
  const life = remainingLife(h)
  const statusColour = h.status === "critical" ? "red" : h.status === "attention" ? "amber" : "green"
  const alertFault = h.alert && !h.alert.startsWith("part:") ? h.alert : null
  const alertPart = h.alert && h.alert.startsWith("part:") ? h.alert.slice(5) : null
  const faultInfo = h.fault_info || {}
  const faultLabel = (f) => (faultInfo[f] ? faultInfo[f].label : f.replace(/_/g, " "))

  function createWorkOrder() {
    const byPart = Object.values(faultInfo).find((f) => f.part === (alertPart || sel))
    const task = alertFault && faultInfo[alertFault] ? faultInfo[alertFault].task : (byPart ? byPart.task : (PART_TASK[alertPart || sel] || "General Maintenance"))
    onCreateWorkOrder({
      asset: h.asset.name,
      task,
      priority: h.alert || h.status === "critical" ? "High" : "Medium",
      description: `${h.asset.id}: ${h.reason} (health ${h.health_score ?? "—"}, reading of ${h.time.replace("T", " ")}, ${h.data_origin} data)`
    })
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 16, gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
          <button className="btn btn-secondary btn-sm" onClick={() => onNavigate("dashboard")}><ArrowLeft size={14} style={{ marginRight: 6 }} />Dashboard</button>
          <div className="page-header" style={{ marginBottom: 0 }}>
            <h1>{h.asset.id} · {h.asset.name}</h1>
            <p>{h.asset.location} · {h.asset.model}</p>
          </div>
        </div>
        <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
          <span className="pill pill-attention" title={h.origin_note}>{ORIGIN[h.data_origin] || "Simulated data"}</span>
          {h.demo && <span className="pill pill-critical">SIMULATED FAULT</span>}
          <span style={{ fontSize: 12, color: "#6B7280", display: "flex", alignItems: "center", gap: 4 }}><Clock size={12} /> {h.time.replace("T", " ")}</span>
        </div>
      </div>

      {assetError && (
        <div className="card" style={{ borderLeft: "4px solid #DC2626", marginBottom: 16 }}>
          <div className="card-title" style={{ color: "#DC2626" }}>Connection lost</div>
          <p style={{ fontSize: 13, marginTop: 6 }}>{assetError}. Showing the last reading received.</p>
        </div>
      )}

      {LIVE_CAPABLE.includes(assetId) && <LiveUpload assetId={assetId} currentUser={currentUser} />}
      {h.mode !== "live" && assetId !== "GEN-001" && <DemoPanel generatorHealth={h} currentUser={currentUser} apiBase={`/api/assets/${assetId}/demo`} assetLabel={h.asset.id} />}

      {["PUMP-001", "GEN-001", "FAN-001"].includes(assetId) && <Model3D assetId={assetId} parts={h.parts} readings={h.readings} running={!!h.phase && h.phase !== "off"} title="3D twin · part health on the machine" />}
      {["PUMP-001", "FAN-001"].includes(assetId) && <TwinLoop h={h} workOrders={workOrders} assetId={assetId} />}

      {h.phase === "learning" && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid #2563EB", padding: "10px 16px" }}>
          <span style={{ fontWeight: 600 }}>Learning this machine's normal</span>
          <span style={{ fontSize: 12, color: "#6B7280", marginLeft: 8 }}>{h.reason}</span>
        </div>
      )}

      {h.phase === "starting" && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid #6B7280", padding: "10px 16px" }}>
          <span style={{ fontWeight: 600 }}>Starting: last result shown</span>
          <span style={{ fontSize: 12, color: "#6B7280", marginLeft: 8 }}>The deviation windows are refilling after a start, so the numbers below are the last full result.</span>
        </div>
      )}

      <div className="kpi-grid" style={{ marginBottom: 16 }}>
        <div className="kpi-card">
          <div className={"kpi-icon " + statusColour}>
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
              {h.predicted_fault && h.predicted_fault !== "none" && h.predicted_fault !== "warming_up"
                ? (h.alert || h.status !== "healthy"
                  ? `Most likely fault: ${faultLabel(h.predicted_fault)} (${Math.round((h.confidence || 0) * 100)}%)`
                  : `Fault classifier hint: ${faultLabel(h.predicted_fault)} (${Math.round((h.confidence || 0) * 100)}%), not confirmed by the parts`)
                : "No fault pattern in the readings"}
            </div>
          </div>
        </div>
      </div>

      <div className="grid-7-5" style={{ marginBottom: 16 }}>
        <div className="card">
          <div className="card-header">
            <div className="card-title">{h.asset.name} parts</div>
            <span style={{ fontSize: 12, color: "#6B7280" }}>Click a part · colour = distance from the digital twin</span>
          </div>
          <PartDiagram h={h} selected={sel} onSelect={setSelected} />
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
          {part.signals.map((s) => {
            const actual = h.readings[s.key]
            const expected = h.expected[s.key]
            const gap = actual !== null && expected !== null ? actual - expected : null
            const dev = partState && partState.readings ? partState.readings[s.key] : null
            const dg = digitsFor(expected)
            return (
              <div key={s.key} style={{ marginBottom: 12 }}>
                <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>{s.label}</div>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8, textAlign: "center" }}>
                  <div><div style={{ fontSize: 11, color: "#6B7280" }}>Live</div><div style={{ fontSize: 20, fontWeight: 700 }}>{fmt(actual, dg)}</div><div style={{ fontSize: 11 }}>{s.unit}</div></div>
                  <div><div style={{ fontSize: 11, color: "#6B7280" }}>Expected</div><div style={{ fontSize: 20, fontWeight: 700 }}>{fmt(expected, dg)}</div><div style={{ fontSize: 11 }}>{s.unit}</div></div>
                  <div><div style={{ fontSize: 11, color: "#6B7280" }}>Gap</div><div style={{ fontSize: 20, fontWeight: 700, color: partState ? COLOURS[partState.status] : undefined }}>{gap === null ? "—" : (gap > 0 ? "+" : "") + fmt(gap, dg)}</div><div style={{ fontSize: 11 }}>{s.unit}</div></div>
                </div>
                {dev && dev.deviation !== null && (
                  <div style={{ fontSize: 11, color: "#6B7280", marginTop: 4 }}>
                    Deviation {fmt(dev.deviation, 2)} (amber beyond {dev.amber_limit}, red beyond {dev.red_limit}, in this unit's normal spread)
                  </div>
                )}
                <div style={{ height: 130, marginTop: 8 }}>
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
                    <p style={{ fontSize: 12, color: "#6B7280" }}>{trendError || "Loading recent readings..."}</p>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      <div className="card">
        <div className="card-header">
          <div className="card-title">Alerts</div>
          <button className="btn btn-primary" onClick={createWorkOrder}><Wrench size={14} style={{ marginRight: 6 }} />Create work order</button>
        </div>
        {h.alert ? (
          <div className="alert-item">
            <div className="alert-icon red"><AlertTriangle size={16} /></div>
            <div style={{ flex: 1 }}>
              <div className="alert-title">{alertFault ? faultLabel(alertFault) : (h.part_info[alertPart] ? h.part_info[alertPart].label : alertPart) + " far from the digital twin"}</div>
              <div className="alert-sub">{h.reason}</div>
            </div>
            <div className="alert-time">{h.time.replace("T", " ").slice(0, 16)}</div>
          </div>
        ) : (
          <p style={{ color: "#6B7280", fontSize: 13 }}>No active alerts. An alert fires when a fault pattern with its part, or a red part, holds for several readings.</p>
        )}
      </div>
    </div>
  )
}

export default AssetScreen
