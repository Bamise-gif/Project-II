import { useEffect, useState } from "react"
import { Upload, Radio, RotateCcw, Trash2 } from "lucide-react"

const API = "http://localhost:3000"

// Real readings for GEN-001 (vibration) and PUMP-001 (vibration + temperature), uploaded as CSV.
// The asset model service learns the machine's own normal from them and scores every reading.
function LiveUpload({ assetId, currentUser, onChanged }) {
  const [status, setStatus] = useState(null)
  const [file, setFile] = useState(null)
  const [replace, setReplace] = useState(true)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState(null)
  const [error, setError] = useState(null)

  function loadStatus() {
    fetch(`${API}/api/assets/${assetId}/live`)
      .then((r) => r.json())
      .then((d) => { if (d.error) throw new Error(d.error); setStatus(d) })
      .catch((e) => setError("Live readings unavailable: " + e.message))
  }
  useEffect(loadStatus, [assetId])

  if (!currentUser || !["admin", "manager", "technician"].includes(currentUser.role)) return null

  function done(promise, ok) {
    setBusy(true); setError(null); setMessage(null)
    promise
      .then((r) => r.json().then((d) => ({ ok: r.ok, d })))
      .then(({ ok: good, d }) => {
        if (!good) throw new Error(d.error || "request failed")
        setMessage(ok(d)); loadStatus(); onChanged && onChanged()
      })
      .catch((e) => setError(e.message === "Failed to fetch" ? "Backend on port 3000 is not reachable" : e.message))
      .finally(() => setBusy(false))
  }

  function upload() {
    if (!file) return
    file.text().then((text) => done(
      fetch(`${API}/api/assets/${assetId}/live/upload?filename=${encodeURIComponent(file.name)}&replace=${replace ? 1 : 0}`,
        { method: "POST", headers: { "Content-Type": "text/csv" }, body: text }),
      (d) => `${d.rows_accepted.toLocaleString()} readings accepted (${d.rows_rejected} rejected), ${d.from} to ${d.to}. `
        + `${d.running_5min_rows} running 5-minute rows; normal learned from ${d.learning_rows}.`
        + (d.ready ? "" : " More running time is needed before colours appear.")))
  }
  const setMode = (mode) => done(fetch(`${API}/api/assets/${assetId}/live/mode`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode }) }),
    () => (mode === "live" ? "Showing the real readings." : "Back to the replay. The real readings are kept."))
  const clear = () => done(fetch(`${API}/api/assets/${assetId}/live`, { method: "DELETE" }), () => "Real readings deleted. Back to the replay.")

  const live = status && status.live
  return (
    <div className="card" style={{ marginBottom: 16, borderLeft: "4px solid " + (live ? "#16A34A" : "#6B7280") }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
          <Radio size={18} color={live ? "#16A34A" : "#6B7280"} />
          <div style={{ minWidth: 0 }}>
            <div className="card-title">
              Real readings{" "}
              {live ? <span className={status.data_origin === "synthetic" ? "pill pill-attention" : "pill pill-healthy"} style={{ marginLeft: 6 }}>
                  {status.data_origin === "synthetic" ? "SAMPLE DATA (simulated)" : "LIVE"}: {status.readings_stored.toLocaleString()} readings</span>
                : <span className="pill pill-pending" style={{ marginLeft: 6 }}>{status && status.readings_stored ? "Saved, not shown" : "None yet"}</span>}
            </div>
            <div style={{ fontSize: 12, color: "#6B7280", marginTop: 4 }}>
              Upload a CSV with the columns <code>{status ? status.template : "time,vibration_mms"}</code>. Vibration is velocity RMS in mm/s{assetId === "GEN-001" ? "; temperature is the engine (coolant) temperature in °C" : ""}. Add a column <code>data_origin</code> = <code>synthetic</code> for sample files: they are then labelled as sample data, not as live sensors.
              The first 4 running hours teach the system this machine's normal{assetId === "PUMP-001" ? "; vibration above 1.8 / 4.5 mm/s (ISO 10816 class I) is amber / red" : ""}.
            </div>
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <input id={`live-file-${assetId}`} type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0] || null)} disabled={busy} style={{ fontSize: 12, maxWidth: 220 }} />
          <label style={{ fontSize: 12, display: "flex", alignItems: "center", gap: 4 }}>
            <input id={`live-replace-${assetId}`} type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} /> replace earlier
          </label>
          <button className="btn btn-primary btn-sm" disabled={busy || !file} onClick={upload}><Upload size={14} style={{ marginRight: 6 }} />{busy ? "Working..." : "Upload"}</button>
          {status && status.readings_stored > 0 && (live
            ? <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => setMode("replay")}><RotateCcw size={14} style={{ marginRight: 6 }} />Show replay</button>
            : <button className="btn btn-secondary btn-sm" disabled={busy} onClick={() => setMode("live")}><Radio size={14} style={{ marginRight: 6 }} />Show live</button>)}
          {status && status.readings_stored > 0 && <button className="btn btn-secondary btn-sm" disabled={busy} onClick={clear}><Trash2 size={14} style={{ marginRight: 6 }} />Delete</button>}
        </div>
      </div>
      {message && <div style={{ color: "#16A34A", fontSize: 12, marginTop: 8 }}>{message}</div>}
      {error && <div style={{ color: "#DC2626", fontSize: 12, marginTop: 8 }}>{error}</div>}
    </div>
  )
}

export default LiveUpload
