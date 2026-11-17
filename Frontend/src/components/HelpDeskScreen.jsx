import { useEffect, useState } from "react"
import { Headset, MessageSquare, Plus, X } from "lucide-react"
import MessageThread from "./MessageThread"
import AssignSelect from "./AssignSelect"
import { AttachmentPicker } from "./Attachments"

const API = "http://localhost:3000"
const CATEGORIES = ["Electrical", "Generator / power", "Water / plumbing", "Air conditioning", "Ceiling fan", "Lift", "Other"]
const URGENCY = ["Can wait", "Soon", "Urgent / safety"]
const STATUS_PILL = { Pending: "pill pill-pending", "In Progress": "pill pill-attention", Resolved: "pill pill-healthy", Done: "pill pill-healthy" }

// PRD "Messaging": students report a problem ("Connect To Technician"), which opens a thread on that report;
// technicians reply there and discuss work orders on their own threads; admins read all threads.
function HelpDeskScreen({ currentUser, openThread }) {
  const isStudent = currentUser?.role === "student"
  const canSetStatus = ["technician", "admin", "manager"].includes(currentUser?.role)
  const [threads, setThreads] = useState([])
  const [selected, setSelected] = useState(openThread ? { type: openThread.type, id: openThread.id } : null)   // {type, id}
  const [showForm, setShowForm] = useState(false)
  const [form, setForm] = useState({ location: "", category: CATEGORIES[0], urgency: "Soon", description: "", alert_all: false })
  const [attachment, setAttachment] = useState(null)   // optional photo or voice note sent with the report
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  function load() {
    return fetch(API + "/api/threads")
      .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error); return d }))
      .then((d) => { setThreads(d); setError(null); return d })
      .catch((e) => setError(e.message || "Could not load conversations"))
  }
  useEffect(() => {
    load()
    const t = setInterval(load, 6000)
    return () => clearInterval(t)
  }, [])

  function submit(e) {
    e.preventDefault()
    setBusy(true)
    fetch(API + "/api/reports", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...form, attachment: attachment?.dataUrl || null }) })
      .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error); return d }))
      .then((d) => {
        setShowForm(false)
        setForm({ location: "", category: CATEGORIES[0], urgency: "Soon", description: "", alert_all: false })
        setAttachment(null)
        load().then(() => setSelected({ type: "report", id: d.id }))
      })
      .catch((e) => setError(e.message))
      .finally(() => setBusy(false))
  }

  function setStatus(id, status) {
    fetch(`${API}/api/reports/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status }) })
      .then((r) => { if (!r.ok) throw new Error("Could not change the status"); return load() })
      .catch((e) => setError(e.message))
  }

  const current = selected && threads.find((t) => t.type === selected.type && t.id === selected.id)

  return (
    <div>
      <div className="page-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
        <div>
          <h1>{isStudent ? "Help desk" : "Messages"}</h1>
          <p>{isStudent ? "Report a problem on campus and talk to a technician about it." : "Student reports and work-order conversations, newest first."}</p>
        </div>
        {isStudent && !showForm && (
          <button className="btn btn-primary helpdesk-connect" onClick={() => setShowForm(true)}>
            <Headset size={18} style={{ marginRight: 8 }} />Connect To Technician
          </button>
        )}
      </div>

      {error && <div className="card" style={{ borderLeft: "4px solid #DC2626", marginBottom: 16, color: "#DC2626", fontSize: 13 }}>{error}</div>}

      {isStudent && showForm && (
        <form className="card helpdesk-form" onSubmit={submit} style={{ marginBottom: 16 }}>
          <div className="card-header">
            <div className="card-title">Tell the technicians what is wrong</div>
            <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowForm(false)}><X size={14} /></button>
          </div>
          <div className="helpdesk-grid">
            <label>Where is it?<input value={form.location} onChange={(e) => setForm({ ...form, location: e.target.value })} placeholder="e.g. NLT 450(A), Senate Building lift" required /></label>
            <label>What kind of problem?<select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{CATEGORIES.map((c) => <option key={c}>{c}</option>)}</select></label>
            <label>How urgent?<select value={form.urgency} onChange={(e) => setForm({ ...form, urgency: e.target.value })}>{URGENCY.map((u) => <option key={u}>{u}</option>)}</select></label>
          </div>
          <label className="helpdesk-desc">What is happening?
            <textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={3} minLength={5} required
              placeholder="e.g. Two ceiling fans in the front row wobble and make a loud knocking noise" />
          </label>
          <div style={{ marginBottom: 12 }}>
            <div style={{ fontSize: 12, fontWeight: 600 }}>Add a photo or a voice note (optional)</div>
            <AttachmentPicker value={attachment} onChange={setAttachment} disabled={busy} />
          </div>
          <label className="alert-all-box">
            <input type="checkbox" checked={form.alert_all} onChange={(e) => setForm({ ...form, alert_all: e.target.checked })} />
            <span><b>Alert all technicians now.</b> Use this for danger or an emergency (sparks, smoke, flooding, someone stuck in the lift). Every technician gets the alert at once, before an admin assigns one.</span>
          </label>
          <button className="btn btn-primary" disabled={busy}><MessageSquare size={15} style={{ marginRight: 6 }} />{busy ? "Sending…" : form.alert_all ? "Send and alert all technicians" : "Send to technicians"}</button>
        </form>
      )}

      <div className="helpdesk-layout">
        <div className="card helpdesk-list">
          <div className="card-title" style={{ marginBottom: 10 }}>{isStudent ? "My reports" : "Conversations"}</div>
          {threads.length === 0 && <p style={{ color: "#6B7280", fontSize: 13 }}>{isStudent ? "Nothing reported yet. Use Connect To Technician above." : "No conversations yet."}</p>}
          {threads.map((t) => (
            <button key={t.type + t.id} className={"helpdesk-item" + (selected && selected.type === t.type && selected.id === t.id ? " is-active" : "")}
              onClick={() => setSelected({ type: t.type, id: t.id })}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: 8 }}>
                <b>{t.title} {t.alert_all && <span className="alert-all-pill">ALL TECHNICIANS ALERTED</span>}</b>
                {t.status && <span className={STATUS_PILL[t.status] || "pill"}>{t.status}</span>}
              </div>
              <small>{t.type === "report" ? (isStudent ? "Your report" : `Reported by ${t.from || "—"}`) : "Work-order discussion"}{t.last ? ` · ${t.last.count} message${t.last.count === 1 ? "" : "s"}` : ""}
                {t.type === "report" && (t.assigned_to
                  ? (t.assigned_to === currentUser?.username ? " · assigned to you" : " · technician assigned")
                  : " · not assigned yet")}</small>
              {t.last && <span className="helpdesk-preview">{t.last.sender_name}: {t.last.body}</span>}
            </button>
          ))}
        </div>

        <div className="card helpdesk-thread">
          {!current && <p style={{ color: "#6B7280", fontSize: 13 }}>Choose a report to open its conversation.</p>}
          {current && (
            <>
              <div className="card-header" style={{ flexWrap: "wrap", gap: 8 }}>
                <div>
                  <div className="card-title">{current.title}</div>
                  <small style={{ color: "#6B7280" }}>{current.type === "report" ? `Report #${current.id}` : "Work order"} · {current.status}</small>
                  <div style={{ marginTop: 6, fontSize: 12, display: "flex", alignItems: "center", gap: 6 }}>
                    <span style={{ color: "#6B7280" }}>Technician:</span>
                    <AssignSelect type={current.type} id={current.id} value={current.assigned_to} currentUser={currentUser} compact onAssigned={() => load()} />
                  </div>
                </div>
                {current.type === "report" && canSetStatus && (
                  <select value={current.status} onChange={(e) => setStatus(current.id, e.target.value)}
                    style={{ padding: "6px 8px", borderRadius: 8, border: "1px solid var(--border)" }}>
                    {["Pending", "In Progress", "Resolved"].map((s) => <option key={s}>{s}</option>)}
                  </select>
                )}
              </div>
              <MessageThread key={current.type + current.id} type={current.type} id={current.id} currentUser={currentUser} />
            </>
          )}
        </div>
      </div>
      {isStudent && <p style={{ color: "#6B7280", fontSize: 12, marginTop: 10 }}><Plus size={12} style={{ verticalAlign: -2 }} /> Technicians see your report and reply here. Only you, the technicians and the facilities admins can read it.</p>}
    </div>
  )
}

export default HelpDeskScreen
