import { useEffect, useState } from "react"
import { CheckCircle2, XCircle, RefreshCw, UserCheck, KeyRound, Copy } from "lucide-react"

const API = "http://localhost:3000"
const ROLE_LABEL = { student: "Student", technician: "Technician", admin: "Admin", manager: "Manager", executive: "Executive", reporter: "Reporter" }
const STATUS_PILL = { active: "pill pill-healthy", pending: "pill pill-attention", rejected: "pill pill-critical" }


// Technician staff IDs: the admin generates one per new technician (AAUA/TECH/2026/001) and gives it to
// them; the technician signs up with it and is active at once. Each ID works once.
function StaffCodesCard() {
  const [codes, setCodes] = useState([])
  const [note, setNote] = useState("")
  const [error, setError] = useState(null)
  const [copied, setCopied] = useState(null)

  function load() {
    fetch(API + "/api/staff-codes")
      .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error); return d }))
      .then(setCodes)
      .catch((e) => setError(e.message))
  }
  useEffect(load, [])

  function generate(e) {
    e.preventDefault()
    fetch(API + "/api/staff-codes", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note }) })
      .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error); return d }))
      .then((c) => { setCodes((list) => [c, ...list]); setNote(""); setError(null) })
      .catch((err) => setError(err.message))
  }

  function revoke(code) {
    fetch(`${API}/api/staff-codes/${encodeURIComponent(code)}`, { method: "DELETE" })
      .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error); return d }))
      .then(load)
      .catch((err) => setError(err.message))
  }

  function copy(code) {
    navigator.clipboard?.writeText(code).then(() => { setCopied(code); setTimeout(() => setCopied(null), 1500) }).catch(() => {})
  }

  const state = (c) => (c.revoked ? ["Cancelled", "pill pill-critical"] : c.used_by ? ["Used", "pill pill-healthy"] : ["Not used yet", "pill pill-attention"])

  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <div className="card-header" style={{ flexWrap: "wrap", gap: 10 }}>
        <div>
          <div className="card-title"><KeyRound size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Technician staff IDs</div>
          <p style={{ fontSize: 12.5, color: "#6B7280", margin: "4px 0 0" }}>Generate a staff ID for each new technician and give it to them. They sign up with it and can work at once. Each ID works once.</p>
        </div>
        <form onSubmit={generate} style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Who is it for? (optional)" maxLength={80}
            style={{ padding: "7px 10px", borderRadius: 8, border: "1px solid var(--border)", fontSize: 13, minWidth: 200 }} />
          <button className="btn btn-primary btn-sm">Generate staff ID</button>
        </form>
      </div>
      {error && <p style={{ color: "#DC2626", fontSize: 12.5 }}>{error}</p>}
      {codes.length === 0 && <p style={{ color: "#6B7280", fontSize: 13 }}>No staff IDs generated yet.</p>}
      {codes.length > 0 && (
        <div style={{ overflowX: "auto" }}>
          <table>
            <thead><tr><th>Staff ID</th><th>For</th><th>Status</th><th>Used by</th><th>Generated</th><th></th></tr></thead>
            <tbody>
              {codes.map((c) => {
                const [label, pill] = state(c)
                return (
                  <tr key={c.code}>
                    <td style={{ fontFamily: "var(--font-mono)", fontWeight: 600 }}>{c.code}</td>
                    <td>{c.note || "—"}</td>
                    <td><span className={pill}>{label}</span></td>
                    <td style={{ color: "#6B7280", fontSize: 12 }}>{c.used_by ? `${c.used_by} · ${String(c.used_at).slice(0, 16)}` : "—"}</td>
                    <td style={{ color: "#6B7280", fontSize: 12 }}>{String(c.created_at).slice(0, 16)} by {c.created_by}</td>
                    <td style={{ whiteSpace: "nowrap" }}>
                      {!c.used_by && !c.revoked && (
                        <>
                          <button className="btn btn-secondary btn-sm" onClick={() => copy(c.code)}><Copy size={13} style={{ marginRight: 4 }} />{copied === c.code ? "Copied" : "Copy"}</button>{" "}
                          <button className="btn btn-secondary btn-sm" onClick={() => revoke(c.code)}>Cancel</button>
                        </>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

// Admin only (PRD "view all users" + "approve admin accounts"): approve or reject account requests.
function UsersScreen({ currentUser }) {
  const [users, setUsers] = useState([])
  const [error, setError] = useState(null)
  const [busyId, setBusyId] = useState(null)

  function load() {
    fetch(API + "/api/users")
      .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error); return d }))
      .then((d) => { setUsers(d); setError(null) })
      .catch((e) => setError(e.message || "Could not load users"))
  }
  useEffect(load, [])

  function update(id, change) {
    setBusyId(id)
    fetch(`${API}/api/users/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(change) })
      .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error); return d }))
      .then((u) => setUsers((list) => list.map((x) => (x.id === u.id ? u : x))))
      .catch((e) => setError(e.message))
      .finally(() => setBusyId(null))
  }

  const pending = users.filter((u) => u.status === "pending")
  const others = users.filter((u) => u.status !== "pending")
  const signInId = (u) => u.matric_no || u.staff_id || u.username

  return (
    <div>
      <div className="page-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
        <div>
          <h1>Users</h1>
          <p>Approve admin requests, give technicians their staff IDs, and see everyone who can sign in. Students join without approval.</p>
        </div>
        <button className="btn btn-secondary btn-sm" onClick={load}><RefreshCw size={14} style={{ marginRight: 6 }} />Refresh</button>
      </div>

      {error && <div className="card" style={{ borderLeft: "4px solid #DC2626", marginBottom: 16, color: "#DC2626", fontSize: 13 }}>{error}</div>}

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-header">
          <div className="card-title">Waiting for approval {pending.length > 0 && <span className="pill pill-attention" style={{ marginLeft: 6 }}>{pending.length}</span>}</div>
        </div>
        {pending.length === 0 && <p style={{ color: "#6B7280", fontSize: 13 }}><UserCheck size={14} style={{ verticalAlign: -2, marginRight: 6 }} />No requests waiting.</p>}
        {pending.length > 0 && (
          <div style={{ overflowX: "auto" }}>
            <table>
              <thead><tr><th>Name</th><th>Role asked for</th><th>Email</th><th>Signs in with</th><th>Requested</th><th></th></tr></thead>
              <tbody>
                {pending.map((u) => (
                  <tr key={u.id}>
                    <td style={{ fontWeight: 600 }}>{u.full_name || u.username}</td>
                    <td>{ROLE_LABEL[u.role] || u.role}</td>
                    <td>{u.email}</td>
                    <td style={{ fontFamily: "monospace", fontSize: 12 }}>{signInId(u)}</td>
                    <td style={{ color: "#6B7280", fontSize: 12 }}>{u.created_at ? u.created_at.slice(0, 16) : "—"}</td>
                    <td style={{ whiteSpace: "nowrap" }}>
                      <button className="btn btn-primary btn-sm" disabled={busyId === u.id} onClick={() => update(u.id, { status: "active" })}>
                        <CheckCircle2 size={14} style={{ marginRight: 5 }} />Approve
                      </button>{" "}
                      <button className="btn btn-secondary btn-sm" disabled={busyId === u.id} onClick={() => update(u.id, { status: "rejected" })}>
                        <XCircle size={14} style={{ marginRight: 5 }} />Reject
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <StaffCodesCard />

      <div className="card">
        <div className="card-header"><div className="card-title">All accounts</div></div>
        <div style={{ overflowX: "auto" }}>
          <table>
            <thead><tr><th>Name</th><th>Role</th><th>Signs in with</th><th>Email</th><th>Status</th><th>Approved by</th><th></th></tr></thead>
            <tbody>
              {others.map((u) => (
                <tr key={u.id}>
                  <td style={{ fontWeight: 500 }}>{u.full_name || u.username}{u.id === currentUser?.id && <span style={{ color: "#6B7280", fontSize: 11 }}> (you)</span>}</td>
                  <td>{ROLE_LABEL[u.role] || u.role}</td>
                  <td style={{ fontFamily: "monospace", fontSize: 12 }}>{signInId(u)}</td>
                  <td style={{ color: "#6B7280" }}>{u.email || "—"}</td>
                  <td><span className={STATUS_PILL[u.status] || "pill"}>{u.status}</span></td>
                  <td style={{ color: "#6B7280", fontSize: 12 }}>{u.approved_by || "—"}</td>
                  <td>
                    {u.id !== currentUser?.id && u.status === "active" && (
                      <button className="btn btn-secondary btn-sm" disabled={busyId === u.id} onClick={() => update(u.id, { status: "rejected" })}>Disable</button>
                    )}
                    {u.status === "rejected" && (
                      <button className="btn btn-secondary btn-sm" disabled={busyId === u.id} onClick={() => update(u.id, { status: "active" })}>Enable</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}

export default UsersScreen
