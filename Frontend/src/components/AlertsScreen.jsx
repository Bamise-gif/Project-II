import { useEffect, useMemo, useState } from "react"
import { AlertTriangle, Zap, Info, CheckCircle2, Wrench, ExternalLink, Boxes, MessageSquare, History } from "lucide-react"

// Alerts from the live system only:
//   machine alerts  = what the model services report now (status critical / attention, or a confirmed alert)
//   help desk       = urgent or "alert all technicians" reports that are not resolved yet
//   system          = machines without a model, model services that cannot be reached
// "First seen" times are real: this page keeps a small log in the browser of when each alert appeared
// and when it cleared (it cannot know about alerts from before the page was first opened).

const LOG_KEY = "aaua_alert_log_v1"
const PART_WORD = { engine: "Engine", oil: "Oil / lubrication", cooling: "Cooling", battery: "Battery", alternator: "Alternator",
  bearings: "Bearings", motor: "Motor", impeller: "Impeller", seal: "Seal", vibration: "Engine vibration" }
const nice = (s) => (s || "").replace(/^part:/, "").replace(/_/g, " ")
const clock = (ms) => new Date(ms).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
const ago = (ms) => {
  const m = Math.round((Date.now() - ms) / 60000)
  return m < 1 ? "just now" : m < 60 ? `${m} min ago` : `${Math.floor(m / 60)} h ${m % 60} min ago`
}

function readLog() {
  try { return JSON.parse(localStorage.getItem(LOG_KEY)) || {} } catch { return {} }
}
function writeLog(log) {
  try { localStorage.setItem(LOG_KEY, JSON.stringify(log)) } catch { /* private window: keep in memory only */ }
}

function machineAlerts(predictions) {
  return predictions
    .filter((p) => p.monitored !== false && (p.status === "Critical" || p.status === "Attention" || p.alert))
    .map((p) => {
      const level = p.status === "Critical" || p.alert ? "high" : "attention"
      const badParts = Object.entries(p.parts || {}).filter(([, s]) => s && s.status !== "green")
        .sort((a, b) => a[1].score - b[1].score)
      let title
      if (p.alert && p.alert.startsWith("part:")) title = `${PART_WORD[nice(p.alert)] || nice(p.alert)} far from the digital twin`
      else if (p.alert) title = `${nice(p.alert)} fault confirmed`
      else if (p.classification && p.classification !== "none") title = `Possible ${nice(p.classification)} fault`
      else title = level === "high" ? "Health critical" : "Health dropping"
      return { key: `${p.id}:${p.alert || p.status}`, kind: "machine", level, title, p, badParts }
    })
}

function AlertsScreen({ predictions, equipmentStatus, workOrders, reports, generatorError, onOpenAsset, onNavigate, onOpenThread, onCreateWorkOrder, currentUser }) {
  const [filter, setFilter] = useState("All")
  const [log, setLog] = useState(readLog)
  const staff = currentUser && ["admin", "manager", "technician"].includes(currentUser.role)

  const machine = useMemo(() => machineAlerts(predictions || []), [predictions])
  const desk = useMemo(() => (reports || [])
    .filter((r) => r.status !== "Resolved" && (r.alert_all || r.urgency === "Urgent / safety"))
    .map((r) => ({ key: `report:${r.id}`, kind: "desk", level: r.urgency === "Urgent / safety" ? "high" : "attention", r })), [reports])
  const system = useMemo(() => {
    const out = (equipmentStatus || predictions || []).filter((p) => p.monitored === false && p.status === "Not monitored")
      .map((p) => ({ key: `nomodel:${p.id}`, kind: "system", level: "info", title: "Not monitored yet", sub: `${p.name} (${p.id}) · ${p.location}`, detail: p.reason || "No model for this equipment yet" }))
    if (generatorError) out.unshift({ key: "svc:gen", kind: "system", level: "high", title: "Generator model service not answering", sub: "GEN-001 readings are not updating", detail: generatorError })
    return out
  }, [equipmentStatus, predictions, generatorError])

  // keep the first-seen / cleared log up to date
  useEffect(() => {
    const now = Date.now(), next = { ...log }, active = new Set([...machine, ...desk].map((a) => a.key))
    let changed = false
    for (const a of [...machine, ...desk]) {
      if (!next[a.key] || next[a.key].cleared) {
        next[a.key] = { first: now, cleared: null, title: a.kind === "machine" ? a.title : "Urgent help desk report",
          asset: a.kind === "machine" ? `${a.p.name} (${a.p.id})` : `${a.r.location} · ${a.r.category}`, level: a.level, simulated: !!(a.p && a.p.demo) }
        changed = true
      }
    }
    for (const [k, v] of Object.entries(next)) {
      if (!v.cleared && !active.has(k)) { next[k] = { ...v, cleared: now }; changed = true }
    }
    if (changed) {
      const kept = Object.fromEntries(Object.entries(next).sort((a, b) => b[1].first - a[1].first).slice(0, 60))
      setLog(kept); writeLog(kept)
    }
  }, [machine, desk])   // eslint-disable-line react-hooks/exhaustive-deps

  const openOrder = (p) => (workOrders || []).find((w) => w.status !== "Done" && ((w.asset || "") === p.name || (w.detail || "").includes(p.id)))
  const all = [...machine, ...desk, ...system]
  const shown = filter === "All" ? all : all.filter((a) => (filter === "High risk" ? a.level === "high" : filter === "Attention" ? a.level === "attention" : a.level === "info"))
  const count = (lvl) => all.filter((a) => a.level === lvl).length
  const history = Object.entries(log).filter(([, v]) => v.cleared).slice(0, 12)

  function workOrderFor(a) {
    const p = a.p
    onCreateWorkOrder && onCreateWorkOrder({
      asset: p.name,
      task: a.badParts.length ? `${PART_WORD[a.badParts[0][0]] || a.badParts[0][0]} check` : "Inspection",
      priority: a.level === "high" ? "High" : "Medium",
      description: `${p.id}: ${a.title}. ${p.reason || ""} (health ${p.healthScore ?? "—"}, reading of ${(p.time || "").replace("T", " ")}${p.demo ? ", simulated fault" : ""})`,
    })
  }

  const Icon = ({ level }) => (
    <div className={"alert-icon " + (level === "high" ? "red" : level === "attention" ? "amber" : "blue")}>
      {level === "high" ? <AlertTriangle size={16} /> : level === "attention" ? <Zap size={16} /> : <Info size={16} />}
    </div>
  )
  const Pill = ({ level }) => <span className={level === "high" ? "pill pill-critical" : level === "attention" ? "pill pill-attention" : "pill pill-info"} style={{ fontSize: 10, padding: "2px 8px" }}>{level === "high" ? "High risk" : level === "attention" ? "Attention" : "Info"}</span>

  return (
    <div>
      <div className="page-header">
        <h1>Alerts</h1>
        <p>What needs attention right now, from the machine models and the help desk.</p>
      </div>

      <div className="kpi-grid" style={{ marginBottom: 20 }}>
        <div className="kpi-card"><div className="kpi-icon blue"><Info size={18} /></div><div>
          <div className="kpi-label">Information</div><div className="kpi-value">{count("info")}</div><div className="kpi-sub blue">system notices</div></div></div>
        <div className="kpi-card"><div className="kpi-icon green"><CheckCircle2 size={18} /></div><div>
          <div className="kpi-label">Cleared</div><div className="kpi-value">{history.length}</div><div className="kpi-sub green">resolved since this page was first opened</div></div></div>
        <div className="kpi-card"><div className="kpi-icon amber"><Zap size={18} /></div><div>
          <div className="kpi-label">Attention</div><div className="kpi-value">{count("attention")}</div><div className="kpi-sub amber">plan a check</div></div></div>
        <div className="kpi-card"><div className="kpi-icon red"><AlertTriangle size={18} /></div><div>
          <div className="kpi-label">High risk</div><div className="kpi-value">{count("high")}</div><div className="kpi-sub red">act now</div></div></div>
      </div>

      <div className="card">
        <div className="card-header">
          <div className="card-title">Active alerts</div>
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {["All", "High risk", "Attention", "Info"].map((f) => (
              <button key={f} onClick={() => setFilter(f)} className={"btn btn-sm " + (filter === f ? "btn-primary" : "btn-secondary")}>{f}</button>
            ))}
          </div>
        </div>

        {shown.length === 0 && (
          <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "18px 4px", color: "#16A34A", fontWeight: 600, fontSize: 14 }}>
            <CheckCircle2 size={20} />{filter === "All" ? "No active alerts. Every monitored machine matches its digital twin." : "Nothing in this category."}
          </div>
        )}

        {shown.map((a) => {
          const seen = log[a.key]
          if (a.kind === "machine") {
            const p = a.p, wo = openOrder(p)
            return (
              <div key={a.key} className="alert-item" style={{ alignItems: "flex-start" }}>
                <Icon level={a.level} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <div className="alert-title" style={{ textTransform: "capitalize" }}>{a.title}</div>
                    <Pill level={a.level} />
                    {p.demo && <span className="pill pill-attention" style={{ fontSize: 10 }}>SIMULATED</span>}
                  </div>
                  <div className="alert-sub">{p.name} · <span className="equipment-code">{p.id}</span> · {p.location}</div>
                  <div style={{ fontSize: 12.5, color: "var(--text-sub, #374151)", marginTop: 4 }}>{p.reason}</div>
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginTop: 6 }}>
                    <span className="pill pill-pending" style={{ fontSize: 11 }}>Health {p.healthScore ?? "—"}</span>
                    {a.badParts.map(([k, s]) => (
                      <span key={k} className={"pill " + (s.status === "red" ? "pill-critical" : "pill-attention")} style={{ fontSize: 11 }}>{PART_WORD[k] || k} {s.score}</span>
                    ))}
                    {p.predictedDays != null && <span className="pill pill-pending" style={{ fontSize: 11 }}>about {Math.round(p.predictedDays * 10) / 10} days left</span>}
                  </div>
                  {staff && (
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}>
                      {wo ? <span className="pill pill-healthy" style={{ fontSize: 11 }}><Wrench size={11} style={{ marginRight: 4 }} />Work order #{wo.id}: {wo.status}</span>
                        : <button className="btn btn-primary btn-sm" onClick={() => workOrderFor(a)}><Wrench size={13} style={{ marginRight: 6 }} />Create work order</button>}
                      <button className="btn btn-secondary btn-sm" onClick={() => onOpenAsset && onOpenAsset(p.id)}><ExternalLink size={13} style={{ marginRight: 6 }} />Open machine</button>
                      {p.id === "GEN-001" && <button className="btn btn-secondary btn-sm" onClick={() => onNavigate && onNavigate("twin")}><Boxes size={13} style={{ marginRight: 6 }} />Digital twin and fix</button>}
                    </div>
                  )}
                </div>
                <div className="alert-time" style={{ textAlign: "right" }}>{seen ? <>since {clock(seen.first)}<br />{ago(seen.first)}</> : "now"}</div>
              </div>
            )
          }
          if (a.kind === "desk") {
            const r = a.r
            return (
              <div key={a.key} className="alert-item" style={{ alignItems: "flex-start" }}>
                <Icon level={a.level} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                    <div className="alert-title">{r.alert_all ? "All technicians alerted" : "Urgent report"}: {r.category}</div>
                    <Pill level={a.level} />
                    <span className="pill pill-info" style={{ fontSize: 10 }}>Help desk</span>
                  </div>
                  <div className="alert-sub">{r.location} · {r.status}</div>
                  <div style={{ fontSize: 12.5, color: "var(--text-sub, #374151)", marginTop: 4 }}>{r.description}</div>
                  {staff && <div style={{ marginTop: 10 }}><button className="btn btn-secondary btn-sm" onClick={() => onOpenThread && onOpenThread("report", r.id)}><MessageSquare size={13} style={{ marginRight: 6 }} />Open conversation</button></div>}
                </div>
                <div className="alert-time" style={{ textAlign: "right" }}>{r.created_at ? r.created_at.slice(0, 16).replace("T", " ") : ""}</div>
              </div>
            )
          }
          return (
            <div key={a.key} className="alert-item">
              <Icon level={a.level} />
              <div style={{ flex: 1, minWidth: 0 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}><div className="alert-title">{a.title}</div><Pill level={a.level} /></div>
                <div className="alert-sub">{a.sub}</div>
                <div style={{ fontSize: 12, color: "#6B7280", marginTop: 2 }}>{a.detail}</div>
              </div>
            </div>
          )
        })}
      </div>

      <div className="card">
        <div className="card-header" style={{ marginBottom: 8 }}>
          <div className="card-title"><History size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Recently cleared</div>
          <span style={{ fontSize: 12, color: "#6B7280" }}>Kept in this browser since the page was first opened</span>
        </div>
        {history.length === 0 ? <p style={{ fontSize: 13, color: "#6B7280", margin: 0 }}>Nothing cleared yet.</p> : (
          <table>
            <thead><tr><th>Alert</th><th>Where</th><th>Started</th><th>Cleared</th><th>Lasted</th></tr></thead>
            <tbody>
              {history.map(([k, v]) => (
                <tr key={k}>
                  <td style={{ fontWeight: 600, textTransform: "capitalize" }}>{v.title}{v.simulated ? <span className="pill pill-attention" style={{ fontSize: 10, marginLeft: 6 }}>SIMULATED</span> : null}</td>
                  <td style={{ color: "#6B7280" }}>{v.asset}</td>
                  <td>{clock(v.first)}</td>
                  <td>{clock(v.cleared)}</td>
                  <td>{Math.max(1, Math.round((v.cleared - v.first) / 60000))} min</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}

export default AlertsScreen
