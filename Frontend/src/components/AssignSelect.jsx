import { useEffect, useState } from "react"

const API = "http://localhost:3000"
let cache = null   // the technician list, shared by every menu on the page

function loadTechnicians() {
  if (!cache) {
    cache = fetch(API + "/api/technicians")
      .then((r) => (r.ok ? r.json() : []))
      .catch(() => [])
    setTimeout(() => { cache = null }, 15000)   // refresh the list (and who is online) every 15 s
  }
  return cache
}

function technicianName(username, list) {
  const t = (list || []).find((x) => x.username === username)
  return t ? (t.full_name || t.username) : username
}

// "Assigned to" for a report or a work order. Admins and managers get a menu; everyone else sees the name.
function AssignSelect({ type, id, value, currentUser, onAssigned, compact }) {
  const [techs, setTechs] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const canAssign = ["admin", "manager"].includes(currentUser?.role)

  useEffect(() => { if (currentUser?.role !== "student") loadTechnicians().then(setTechs) }, [currentUser?.role])

  if (!canAssign) {
    if (!value) return <span style={{ color: "#6B7280", fontSize: 12 }}>Not assigned yet</span>
    if (currentUser?.role === "student") return <span style={{ fontSize: 12, fontWeight: 600 }}>A technician has been assigned</span>
    const mine = value === currentUser?.username
    return <span style={{ fontSize: 12, fontWeight: 600, color: mine ? "var(--green, #16A34A)" : undefined }}>{mine ? "Assigned to you" : technicianName(value, techs)}</span>
  }

  function change(e) {
    const technician = e.target.value || null
    setBusy(true)
    setError(null)
    const path = type === "report" ? `/api/reports/${id}/assign` : `/api/workorders/${id}/assign`
    fetch(API + path, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ technician }) })
      .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error || "Could not assign"); return d }))
      .then((d) => onAssigned && onAssigned(d.assigned_to))
      .catch((err) => setError(err.message))
      .finally(() => setBusy(false))
  }

  return (
    <span style={{ display: "inline-flex", flexDirection: "column", gap: 2 }}>
      <select value={value || ""} onChange={change} disabled={busy} onClick={(e) => e.stopPropagation()}
        title="Assign a technician" style={{ padding: compact ? "4px 6px" : "6px 8px", borderRadius: 8, border: "1px solid var(--border)", fontSize: 12.5, maxWidth: 190 }}>
        <option value="">Not assigned</option>
        {[...techs].sort((a, b) => (b.online ? 1 : 0) - (a.online ? 1 : 0)).map((t) => (
          <option key={t.username} value={t.username}>{t.online ? "● Online · " : "○ Offline · "}{t.full_name || t.username}{t.staff_id ? ` (${t.staff_id})` : ""}</option>
        ))}
      </select>
      {techs.length === 0 && <small style={{ color: "#6B7280" }}>No active technicians yet</small>}
      {techs.length > 0 && <small style={{ color: "#6B7280" }}>{techs.filter((t) => t.online).length} of {techs.length} technicians online</small>}
      {error && <small style={{ color: "#DC2626" }}>{error}</small>}
    </span>
  )
}

export default AssignSelect
