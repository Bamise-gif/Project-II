import { useState, useEffect } from "react"
import { CheckCircle2, XCircle, KeyRound, User, Workflow, ShieldCheck, Server } from "lucide-react"

const API = "http://localhost:3000"
const ROLE = { admin: "Administrator", manager: "Facilities manager", technician: "Technician", student: "Student" }

function Toggle({ value, onChange, disabled, label }) {
  return (
    <button type="button" role="switch" aria-checked={value} aria-label={label} disabled={disabled} onClick={() => onChange(!value)}
      style={{ width: 44, height: 24, borderRadius: 12, border: 0, padding: 0, flexShrink: 0, position: "relative",
        background: value ? "var(--brand-emerald, #16A34A)" : "#CBD5E1", cursor: disabled ? "not-allowed" : "pointer", transition: "background .2s" }}>
      <span style={{ position: "absolute", top: 3, left: value ? 23 : 3, width: 18, height: 18, borderRadius: "50%", background: "#fff",
        boxShadow: "0 1px 3px rgba(0,0,0,.25)", transition: "left .2s" }} />
    </button>
  )
}

function Row({ label, children }) {
  return (
    <div style={{ display: "flex", justifyContent: "space-between", gap: 16, padding: "10px 0", borderBottom: "1px solid var(--gray-light, #F3F4F6)", fontSize: 13 }}>
      <span style={{ color: "#6B7280", flexShrink: 0 }}>{label}</span>
      <span style={{ fontWeight: 500, textAlign: "right", minWidth: 0, overflowWrap: "anywhere" }}>{children}</span>
    </div>
  )
}

function Note({ ok, text }) {
  if (!text) return null
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 10, fontSize: 13, fontWeight: 600, color: ok ? "#16A34A" : "#DC2626" }}>
      {ok ? <CheckCircle2 size={16} /> : <XCircle size={16} />}{text}
    </div>
  )
}

function SettingsScreen({ currentUser }) {
  const canAutomate = currentUser && ["admin", "manager"].includes(currentUser.role)

  // account: change own password
  const [pw, setPw] = useState({ current: "", next: "", again: "" })
  const [pwNote, setPwNote] = useState(null)
  const [pwBusy, setPwBusy] = useState(false)
  function changePassword(e) {
    e.preventDefault()
    if (pw.next.length < 8) return setPwNote({ ok: false, text: "The new password must have at least 8 characters" })
    if (pw.next !== pw.again) return setPwNote({ ok: false, text: "The two new passwords do not match" })
    setPwBusy(true); setPwNote(null)
    fetch(API + "/api/me/password", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ current_password: pw.current, new_password: pw.next }) })
      .then((r) => r.json().then((d) => ({ ok: r.ok, d })))
      .then(({ ok, d }) => {
        if (!ok) throw new Error(d.error || "Could not change the password")
        setPw({ current: "", next: "", again: "" }); setPwNote({ ok: true, text: "Password changed. Use the new one next time you sign in." })
      })
      .catch((err) => setPwNote({ ok: false, text: err.message === "Failed to fetch" ? "Backend on port 3000 is not reachable" : err.message }))
      .finally(() => setPwBusy(false))
  }

  // automation: the one stored setting the system acts on
  const [settings, setSettings] = useState(null)
  const [autoNote, setAutoNote] = useState(null)
  useEffect(() => {
    fetch(API + "/api/settings").then((r) => r.json()).then(setSettings).catch(() => setSettings(null))
  }, [])
  function setAuto(on) {
    if (!settings) return
    const next = { ...settings, auto_work_order: on ? 1 : 0 }
    setSettings(next); setAutoNote(null)
    fetch(API + "/api/settings", { method: "PATCH", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ ...next, email_notifs: !!next.email_notifs, push_notifs: !!next.push_notifs, auto_work_order: on }) })
      .then((r) => { if (!r.ok) throw new Error(); setAutoNote({ ok: true, text: on ? "On: critical alerts now open a work order automatically" : "Off: work orders are created by people only" }) })
      .catch(() => { setSettings(settings); setAutoNote({ ok: false, text: "Could not save. Try again." }) })
  }

  // live status of the three services
  const [services, setServices] = useState({})
  useEffect(() => {
    const check = (key, url) => fetch(API + url).then((r) => setServices((s) => ({ ...s, [key]: r.ok }))).catch(() => setServices((s) => ({ ...s, [key]: false })))
    const run = () => { check("backend", "/api/settings"); check("generator", "/api/generator/health"); check("assets", "/api/assets/PUMP-001/health") }
    run()
    const t = setInterval(run, 15000)
    return () => clearInterval(t)
  }, [])
  const svc = (k) => (services[k] === undefined ? <span style={{ color: "#6B7280" }}>checking…</span>
    : services[k] ? <span style={{ color: "#16A34A" }}>● running</span> : <span style={{ color: "#DC2626" }}>● not reachable</span>)

  return (
    <div>
      <div className="page-header">
        <h1>Settings</h1>
        <p>Your account, automation, and how the system decides when to raise an alert.</p>
      </div>

      <div className="grid-2">
        <div>
          <div className="card">
            <div className="card-title" style={{ marginBottom: 8 }}><User size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Your account</div>
            {currentUser?.full_name && <Row label="Name">{currentUser.full_name}</Row>}
            <Row label="Username">{currentUser?.username || "—"}</Row>
            <Row label="Role">{ROLE[currentUser?.role] || currentUser?.role || "—"}</Row>
            {currentUser?.email && <Row label="Email">{currentUser.email}</Row>}
          </div>

          <form className="card" onSubmit={changePassword}>
            <div className="card-title" style={{ marginBottom: 14 }}><KeyRound size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Change password</div>
            <div className="field">
              <label htmlFor="pw-current">Current password</label>
              <input id="pw-current" type="password" autoComplete="current-password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} required />
            </div>
            <div className="field">
              <label htmlFor="pw-next">New password (at least 8 characters)</label>
              <input id="pw-next" type="password" autoComplete="new-password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} required />
            </div>
            <div className="field">
              <label htmlFor="pw-again">New password again</label>
              <input id="pw-again" type="password" autoComplete="new-password" value={pw.again} onChange={(e) => setPw({ ...pw, again: e.target.value })} required />
            </div>
            <button className="btn btn-primary" type="submit" disabled={pwBusy}>{pwBusy ? "Changing…" : "Change password"}</button>
            <Note {...(pwNote || {})} />
          </form>
        </div>

        <div>
          {canAutomate && (
            <div className="card">
              <div className="card-title" style={{ marginBottom: 8 }}><Workflow size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Automation</div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16, padding: "8px 0" }}>
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontWeight: 600, fontSize: 13.5 }}>Create work orders automatically</div>
                  <div style={{ fontSize: 12, color: "#6B7280", marginTop: 2 }}>When a machine turns critical with an alert, open a work order for it (once per alert) so it appears in Maintenance straight away.</div>
                </div>
                <Toggle label="Create work orders automatically" value={!!settings?.auto_work_order} onChange={setAuto} disabled={!settings} />
              </div>
              <Note {...(autoNote || {})} />
            </div>
          )}

          <div className="card">
            <div className="card-title" style={{ marginBottom: 8 }}><ShieldCheck size={15} style={{ verticalAlign: -2, marginRight: 6 }} />How alerts are decided</div>
            <div style={{ fontSize: 13, lineHeight: 1.55, color: "var(--text-sub, #374151)" }}>
              <p style={{ margin: "0 0 8px" }}>There is no single fixed limit to set here. Each machine is compared with <strong>its own normal</strong>: the digital twin predicts what every reading should be under the current load and weather, and a part turns amber or red when the real reading drifts too far from that.</p>
              <p style={{ margin: "0 0 8px" }}>Hard safety limits are added on top where a standard exists:</p>
              <ul style={{ margin: "0 0 8px", paddingLeft: 18 }}>
                <li>Water pump vibration (uploaded readings): amber above 1.8 mm/s, red above 4.5 mm/s (ISO 10816, small machines)</li>
                <li>Generator coolant (uploaded readings): alarm at 95 °C, shutdown at 98 °C (the generator controller's own limits)</li>
              </ul>
              <p style={{ margin: 0 }}>An alert fires only when a part stays red for several readings in a row (15 minutes for uploaded readings), so a single spike does not raise a false alarm.</p>
            </div>
          </div>

          <div className="card">
            <div className="card-title" style={{ marginBottom: 8 }}><Server size={15} style={{ verticalAlign: -2, marginRight: 6 }} />System</div>
            <Row label="Backend (accounts, work orders, help desk)">{svc("backend")}</Row>
            <Row label="Generator model service">{svc("generator")}</Row>
            <Row label="Pump, AC and fan model service">{svc("assets")}</Row>
            <Row label="Models">Digital twin (gradient-boosted trees) · fault classifier · remaining-life estimate</Row>
            <Row label="Data store">SQLite database on this server</Row>
          </div>
        </div>
      </div>
    </div>
  )
}

export default SettingsScreen
