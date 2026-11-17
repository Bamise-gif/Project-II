import { useState } from "react"
import { Wrench, AlertTriangle, CheckCircle2, Save, MessageSquare } from "lucide-react"
import MessageThread from "./MessageThread"
import AssignSelect from "./AssignSelect"

// PRD "Technician page": work orders with asset, detail, priority, due date and status; the technician
// changes the status and writes the outcome (existing update endpoint); the machine's own alert is shown.
const STATUSES = ["Pending", "In Progress", "Done"]
const ASSET_IDS = {   // work-order asset name -> monitored machine
  "main generator": "GEN-001", generator: "GEN-001", "water pump": "PUMP-001", pump: "PUMP-001",
  "server ac": "AC-001", "ceiling fans": "FAN-001", "ceiling fan": "FAN-001", elevator: "LIFT-001",
}
const PRIORITY_PILL = { High: "pill pill-critical", Medium: "pill pill-attention", Low: "pill pill-healthy" }
const STATUS_PILL = { Done: "pill pill-healthy", "In Progress": "pill pill-attention", Pending: "pill pill-pending", Overdue: "pill pill-critical" }

function machineFor(order) {
  const text = String(order.asset || "").toLowerCase()
  const fromDetail = String(order.detail || "").match(/\b(GEN|PUMP|AC|FAN|LIFT)-\d{3}\b/)
  return fromDetail ? fromDetail[0] : ASSET_IDS[text] || null
}

function OrderCard({ order, machine, onSave, currentUser, onAssigned }) {
  const [talk, setTalk] = useState(false)
  const [status, setStatus] = useState(order.status || "Pending")
  const [outcome, setOutcome] = useState(order.outcome || "")
  const [saved, setSaved] = useState(false)
  const changed = status !== (order.status || "Pending") || outcome !== (order.outcome || "")
  const needsOutcome = status === "Done" && !outcome.trim()

  function save() {
    onSave(order.id, status, outcome.trim()).then((ok) => { if (ok) { setSaved(true); setTimeout(() => setSaved(false), 2500) } })
  }

  return (
    <div className="card" style={{ marginBottom: 12 }}>
      <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <div style={{ minWidth: 0, flex: 1 }}>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <span style={{ color: "#6B7280", fontSize: 12 }}>#{order.id}</span>
            <span className="card-title">{order.asset || "Equipment"}</span>
            {machine && <span style={{ color: "#6B7280", fontSize: 12 }}>{machine.id}</span>}
            <span className={PRIORITY_PILL[order.priority] || "pill"}>{order.priority || "Medium"} priority</span>
            <span className={STATUS_PILL[order.status] || "pill"}>{order.status}</span>
            <span style={{ marginLeft: 4 }}><AssignSelect type="workorder" id={order.id} value={order.assigned_to} currentUser={currentUser} compact onAssigned={onAssigned} /></span>
          </div>
          <p style={{ fontSize: 13, margin: "8px 0 4px", lineHeight: 1.5 }}>{order.detail}</p>
          <p style={{ fontSize: 12, color: "#6B7280", margin: 0 }}>
            Due: {order.due_date && order.due_date !== "TBD" ? order.due_date : "not set"} · Opened {order.created_at ? order.created_at.slice(0, 16) : "—"}
          </p>
        </div>
      </div>

      {machine && (
        <div style={{ marginTop: 10, padding: "8px 12px", borderRadius: 8, fontSize: 12.5,
          background: machine.alert ? "var(--red-light, #FEE2E2)" : "var(--green-light, #DCFCE7)",
          color: machine.alert ? "var(--red, #DC2626)" : "var(--green, #16A34A)" }}>
          {machine.alert ? <AlertTriangle size={13} style={{ verticalAlign: -2, marginRight: 6 }} /> : <CheckCircle2 size={13} style={{ verticalAlign: -2, marginRight: 6 }} />}
          <b>Machine now:</b> {machine.status}{machine.healthScore != null ? ` · health ${machine.healthScore}%` : ""} · {machine.reason || "no alert"}
        </div>
      )}

      <div style={{ display: "grid", gridTemplateColumns: "180px 1fr auto", gap: 10, marginTop: 12, alignItems: "end" }} className="tech-edit">
        <label style={{ fontSize: 12, color: "#374151" }}>
          Status
          <select value={status} onChange={(e) => setStatus(e.target.value)} style={{ display: "block", width: "100%", marginTop: 4, padding: "7px 8px", borderRadius: 8, border: "1px solid var(--border)" }}>
            {STATUSES.map((s) => <option key={s}>{s}</option>)}
          </select>
        </label>
        <label style={{ fontSize: 12, color: "#374151" }}>
          Outcome {status === "Done" && <span style={{ color: "#DC2626" }}>(required to close)</span>}
          <input value={outcome} onChange={(e) => setOutcome(e.target.value)} placeholder="What was found and done, e.g. replaced AVR, voltage back to 230 V"
            style={{ display: "block", width: "100%", boxSizing: "border-box", marginTop: 4, padding: "7px 10px", borderRadius: 8, border: "1px solid var(--border)" }} />
        </label>
        <button className="btn btn-primary btn-sm" disabled={!changed || needsOutcome} onClick={save} style={{ height: 34 }}>
          {saved ? <><CheckCircle2 size={14} style={{ marginRight: 5 }} />Saved</> : <><Save size={14} style={{ marginRight: 5 }} />Save</>}
        </button>
      </div>
      <button className="btn btn-secondary btn-sm" style={{ marginTop: 10 }} onClick={() => setTalk(!talk)}>
        <MessageSquare size={14} style={{ marginRight: 5 }} />{talk ? "Hide discussion" : "Discuss with other technicians"}
      </button>
      {talk && <div style={{ marginTop: 10 }}><MessageThread type="workorder" id={order.id} currentUser={currentUser} height={260} /></div>}
    </div>
  )
}

function TechnicianScreen({ workOrders, predictions, updateWorkOrder, currentUser, setWorkOrderAssignee, reports = [], onOpenThread }) {
  // student reports the admin assigned to this technician, still open
  // reports assigned to me, plus any report where a student alerted all technicians
  const myReports = reports.filter((x) => x.status !== "Resolved" && (x.assigned_to === currentUser?.username || x.alert_all))
    .sort((a, b) => (b.alert_all ? 1 : 0) - (a.alert_all ? 1 : 0) || b.id - a.id)
  const mineAll = workOrders.filter((w) => w.status !== "Done" && w.assigned_to === currentUser?.username)
  const [show, setShow] = useState(mineAll.length ? "mine" : "open")
  const byId = Object.fromEntries((predictions || []).map((p) => [p.id, p]))
  const open = workOrders.filter((w) => w.status !== "Done")
  const done = workOrders.filter((w) => w.status === "Done")
  const mine = mineAll
  const list = show === "mine" ? mine : show === "open" ? open : done
  const rank = { High: 0, Medium: 1, Low: 2 }
  const sorted = [...list].sort((a, b) => (rank[a.priority] ?? 1) - (rank[b.priority] ?? 1) || b.id - a.id)

  return (
    <div>
      <div className="page-header">
        <h1>Work orders</h1>
        <p>{currentUser?.full_name ? `Hello ${currentUser.full_name.split(" ")[0]}. ` : ""}Update each job's status and record what you found and did.</p>
      </div>
      {myReports.length > 0 && (
        <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid var(--blue, #2563EB)" }}>
          <div className="card-title" style={{ marginBottom: 10 }}>
            <MessageSquare size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Student reports for me ({myReports.length})
          </div>
          {myReports.map((x) => (
            <div key={x.id} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", padding: "10px 0", borderTop: "1px solid var(--border)" }}>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>
                  {x.alert_all ? <span className="alert-all-pill" style={{ marginRight: 6 }}>ALERT TO ALL</span> : null}
                  {x.category || "Report"} · {x.location}
                  <span className={STATUS_PILL[x.status] || "pill"} style={{ marginLeft: 8 }}>{x.status}</span>
                  {x.urgency && <span style={{ marginLeft: 8, fontSize: 11.5, color: x.urgency.startsWith("Urgent") ? "#DC2626" : "#6B7280" }}>{x.urgency}</span>}
                </div>
                <div style={{ fontSize: 12.5, color: "#374151", margin: "3px 0" }}>{x.description}</div>
                <div style={{ fontSize: 11.5, color: "#6B7280" }}>Reported by {x.reporter_name || x.reporter_username} · #{x.id} · {String(x.created_at || "").slice(0, 16)}</div>
              </div>
              <button className="btn btn-primary btn-sm" onClick={() => onOpenThread && onOpenThread("report", x.id)}>
                <MessageSquare size={14} style={{ marginRight: 5 }} />Open conversation
              </button>
            </div>
          ))}
        </div>
      )}

      <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
        <button className={"btn btn-sm " + (show === "mine" ? "btn-primary" : "btn-secondary")} onClick={() => setShow("mine")}>
          Assigned to me ({mine.length})
        </button>
        <button className={"btn btn-sm " + (show === "open" ? "btn-primary" : "btn-secondary")} onClick={() => setShow("open")}>
          <Wrench size={14} style={{ marginRight: 5 }} />All open ({open.length})
        </button>
        <button className={"btn btn-sm " + (show === "done" ? "btn-primary" : "btn-secondary")} onClick={() => setShow("done")}>
          <CheckCircle2 size={14} style={{ marginRight: 5 }} />Done ({done.length})
        </button>
      </div>
      {sorted.length === 0 && <div className="card" style={{ color: "#6B7280", fontSize: 13 }}>{show === "mine" ? "Nothing is assigned to you right now. See All open." : show === "open" ? "No open work orders." : "Nothing closed yet."}</div>}
      {sorted.map((w) => {
        const id = machineFor(w)
        return <OrderCard key={w.id + ":" + w.status + ":" + (w.outcome || "")} order={w} machine={id ? (byId[id] || { id, status: "Not monitored" }) : null} onSave={updateWorkOrder} currentUser={currentUser}
          onAssigned={(t) => setWorkOrderAssignee && setWorkOrderAssignee(w.id, t)} />
      })}
    </div>
  )
}

export default TechnicianScreen
