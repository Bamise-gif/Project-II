import { useEffect, useState } from "react"
import { PlayCircle, StopCircle, FlaskConical } from "lucide-react"

const API = "http://localhost:3000"

// Running-state line under the GEN-001 status: off between outages, starting, or running.
export function phaseText(h) {
  if (!h) return null
  if (h.phase === "off") return "Off: grid power is back"
  if (h.phase === "starting") return "Starting: last result shown"
  return null
}

// Fault-injection demo (PRD): pick a fault, Start demo, watch health fall and the alert fire, Stop demo.
// Shown to admins only. Every injected reading is labelled simulated by the model service.
function DemoPanel({ generatorHealth: h, currentUser, compact, apiBase = "/api/demo", assetLabel = "GEN-001" }) {
  const [faults, setFaults] = useState([])
  const [fault, setFault] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const demo = h && h.demo
  const runningFault = demo ? demo.fault : null

  // keep the menu on the fault that is running (also after moving between pages)
  useEffect(() => { if (runningFault) setFault(runningFault) }, [runningFault])

  useEffect(() => {
    fetch(API + apiBase)
      .then((r) => r.json())
      .then((d) => {
        if (!d.faults) throw new Error(d.error || "demo list unavailable")
        setFaults(d.faults)
        setFault((f) => f || (d.faults[0] && d.faults[0].fault) || "")
      })
      .catch((e) => setError("Fault list unavailable: " + e.message))
  }, [apiBase])

  if (!currentUser || currentUser.role !== "admin") return null

  function send(body) {
    setBusy(true)
    setError(null)
    fetch(API + apiBase + "/fault", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then((r) => r.json().then((d) => ({ ok: r.ok, d })))
      .then(({ ok, d }) => { if (!ok) setError(d.details || d.error || "Simulation request failed") })
      .catch(() => setError("Backend on port 3000 is not reachable"))
      .finally(() => setBusy(false))
  }

  const chosen = faults.find((f) => f.fault === fault)
  return (
    <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid " + (demo ? "#D97706" : "#2563EB") }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <FlaskConical size={18} color={demo ? "#D97706" : "#2563EB"} />
          <div>
            <div className="card-title">
              Fault simulation{" "}
              {demo
                ? <span className="pill pill-attention" style={{ marginLeft: 6 }}>SIMULATED: injected {demo.label.toLowerCase()} fault</span>
                : <span className="pill pill-pending" style={{ marginLeft: 6 }}>Off</span>}
            </div>
            {!compact && (
              <div style={{ fontSize: 12, color: "#6B7280", marginTop: 4 }}>
                {demo
                  ? `${demo.seconds} s since start, fault size ${Math.round(demo.severity * 100)}% of ${Math.round(demo.severity_max * 100)}%. ${demo.note}.`
                  : `Injects a chosen fault into a healthy stretch of ${assetLabel}: a few seconds healthy, then health falls step by step. Health and alerts come from the real models. Admins only.`}
              </div>
            )}
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <select value={fault} onChange={(e) => setFault(e.target.value)} disabled={busy || faults.length === 0}
            style={{ padding: "6px 8px", borderRadius: 8, border: "1px solid var(--border)", fontSize: 13 }}
            title={chosen ? chosen.what : ""}>
            {faults.map((f) => <option key={f.fault} value={f.fault}>{f.label}</option>)}
          </select>
          <button className="btn btn-primary btn-sm" disabled={busy || !fault} onClick={() => send({ fault, command: "start" })}>
            <PlayCircle size={14} style={{ marginRight: 6 }} />{demo ? "Restart simulation" : "Start simulation"}
          </button>
          <button className="btn btn-secondary btn-sm" disabled={busy || !demo} onClick={() => send({ command: "reset" })}>
            <StopCircle size={14} style={{ marginRight: 6 }} />Stop simulation
          </button>
        </div>
      </div>
      {error && <div style={{ color: "#DC2626", fontSize: 12, marginTop: 8 }}>{error}</div>}
    </div>
  )
}

export default DemoPanel
