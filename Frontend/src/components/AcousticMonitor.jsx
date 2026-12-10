import { useEffect, useRef, useState } from "react"
import { Mic, MicOff, Upload, Ear, Save, Trash2, Wrench } from "lucide-react"

// Acoustic monitoring of GEN-001. The browser turns any recording (wav, mp3, m4a, ogg, webm, a phone voice
// note) or the live microphone into 16 kHz mono samples and sends them to the generator model service
// (ml/acoustic.py), which reads the engine speed from the firing rhythm and checks for misfire, knocking,
// speed hunting, bearing whine, belt squeal and leaks, against this generator's own saved normal sound.

const API = "http://localhost:3000"
const SR = 16000
const LIVE_SECONDS = 8
const COLOUR = { green: "#16A34A", amber: "#D97706", red: "#DC2626", "not running": "#6B7280" }
const WORD = { green: "Sounds normal", amber: "Check soon", red: "Act now", "not running": "No engine heard" }

async function decodeFile(file) {
  const buf = await file.arrayBuffer()
  const ctx = new (window.AudioContext || window.webkitAudioContext)()
  const audio = await ctx.decodeAudioData(buf)
  ctx.close()
  const secs = Math.min(audio.duration, 120)
  const off = new OfflineAudioContext(1, Math.ceil(secs * SR), SR)
  const src = off.createBufferSource()
  src.buffer = audio
  src.connect(off.destination)
  src.start()
  const out = await off.startRendering()
  return out.getChannelData(0)
}

function send(path, samples, params) {
  const qs = new URLSearchParams(params || {})
  return fetch(`${API}/api/acoustic/GEN-001/${path}?${qs}`, { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: samples.buffer.slice(samples.byteOffset, samples.byteOffset + samples.byteLength) })
    .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error || "Sound analysis failed"); return d }))
}

function Spectrum({ feat, base }) {
  if (!feat) return null
  const db = feat.spectrum.db, edges = feat.spectrum.edges_hz
  const all = [...db, ...(base ? base.spectrum.db : [])]
  const lo = Math.min(...all), hi = Math.max(...all)
  const W = 520, H = 120, bw = W / db.length
  const y = (v) => H - 6 - ((v - lo) / (hi - lo + 1e-9)) * (H - 16)
  const label = (hz) => (hz >= 1000 ? `${(hz / 1000).toFixed(hz >= 2000 ? 0 : 1)}k` : hz)
  return (
    <svg viewBox={`0 0 ${W} ${H + 18}`} style={{ width: "100%", maxWidth: 560 }} role="img" aria-label="Sound spectrum">
      {db.map((v, i) => <rect key={i} x={i * bw + 1} y={y(v)} width={bw - 2} height={H - y(v)} fill="var(--brand-emerald, #16A34A)" opacity="0.75"><title>{`${edges[i]}-${edges[i + 1]} Hz: ${v} dB`}</title></rect>)}
      {base && <polyline fill="none" stroke="#6B7280" strokeDasharray="4 3" strokeWidth="1.5" points={base.spectrum.db.map((v, i) => `${i * bw + bw / 2},${y(v)}`).join(" ")} />}
      {[0, 6, 12, 18, 23].map((i) => <text key={i} x={i * bw + 2} y={H + 14} fontSize="10" fill="#6B7280">{label(edges[i])} Hz</text>)}
    </svg>
  )
}

function AcousticMonitor() {
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [note, setNote] = useState(null)
  const [live, setLive] = useState(false)
  const [level, setLevel] = useState(0)
  const [audioUrl, setAudioUrl] = useState(null)
  const [history, setHistory] = useState([])
  const last = useRef(null)            // last samples analysed, for "save as normal"
  const mic = useRef(null)

  function show(d, samples, label) {
    last.current = samples
    setResult(d)
    setHistory((h) => [{ t: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }), label, status: d.status, rpm: d.features.rpm, summary: d.summary }, ...h].slice(0, 6))
  }

  async function onFile(e) {
    const file = e.target.files[0]
    if (!file) return
    setBusy(true); setError(null); setNote(null)
    if (audioUrl) URL.revokeObjectURL(audioUrl)
    setAudioUrl(URL.createObjectURL(file))
    try {
      const samples = await decodeFile(file)
      const d = await send("analyze", samples, { source: "upload", filename: file.name })
      show(d, samples, file.name)
    } catch (err) {
      setError(err.message === "Failed to fetch" ? "Backend on port 3000 is not reachable" : err.name === "EncodingError" ? "This file could not be read as sound" : err.message)
    }
    setBusy(false)
    e.target.value = ""
  }

  async function startLive() {
    setError(null); setNote(null)
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } })
      const ctx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: SR })
      const srcNode = ctx.createMediaStreamSource(stream)
      const proc = ctx.createScriptProcessor(4096, 1, 1)
      let chunks = [], count = 0, sending = false
      proc.onaudioprocess = (ev) => {
        const x = new Float32Array(ev.inputBuffer.getChannelData(0))
        chunks.push(x); count += x.length
        let s = 0; for (let i = 0; i < x.length; i += 8) s += x[i] * x[i]
        setLevel(Math.min(1, Math.sqrt(s / (x.length / 8)) * 6))
        if (count >= LIVE_SECONDS * ctx.sampleRate && !sending) {
          const all = new Float32Array(count); let o = 0
          for (const c of chunks) { all.set(c, o); o += c.length }
          chunks = []; count = 0; sending = true
          const samples = ctx.sampleRate === SR ? all : all.filter((_, i) => i % Math.round(ctx.sampleRate / SR) === 0)
          send("analyze", samples, { source: "live" })
            .then((d) => show(d, samples, "live microphone"))
            .catch((err) => setError(err.message))
            .finally(() => { sending = false })
        }
      }
      srcNode.connect(proc); proc.connect(ctx.destination)
      mic.current = { stream, ctx, proc }
      setLive(true)
      setNote(`Listening: a result every ${LIVE_SECONDS} seconds. Hold the laptop or phone about 1 m from the engine.`)
    } catch (err) {
      setError(err.name === "NotAllowedError" ? "Microphone not allowed: allow it in the browser's address bar" : "Microphone could not start: " + err.message)
    }
  }

  function stopLive() {
    const m = mic.current
    if (m) { m.proc.disconnect(); m.stream.getTracks().forEach((t) => t.stop()); m.ctx.close(); mic.current = null }
    setLive(false); setLevel(0); setNote(null)
  }
  useEffect(() => () => stopLive(), [])   // eslint-disable-line react-hooks/exhaustive-deps

  function saveNormal() {
    if (!last.current) return
    setBusy(true); setError(null)
    send("baseline", last.current, { note: history[0] ? history[0].label : "saved normal" })
      .then((d) => setNote(`Saved as this generator's normal sound (${d.rpm} rpm, ${d.level_db} dB). New recordings are now compared with it.`))
      .catch((err) => setError(err.message))
      .finally(() => setBusy(false))
  }
  function clearNormal() {
    fetch(`${API}/api/acoustic/GEN-001/baseline`, { method: "DELETE" }).then(() => setNote("Saved normal sound removed."))
  }

  const f = result && result.features
  return (
    <div className="card" style={{ marginBottom: 16 }}>
      <div className="card-header">
        <div className="card-title"><Ear size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Acoustic monitoring: how the generator sounds</div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
          <label className="btn btn-secondary btn-sm" style={{ cursor: busy ? "wait" : "pointer" }}>
            <Upload size={14} style={{ marginRight: 6 }} />{busy ? "Analysing…" : "Upload a recording"}
            <input type="file" accept="audio/*,video/*,.wav,.mp3,.m4a,.ogg,.webm,.aac,.amr,.3gp" onChange={onFile} disabled={busy} style={{ display: "none" }} />
          </label>
          {live ? <button className="btn btn-primary btn-sm" onClick={stopLive}><MicOff size={14} style={{ marginRight: 6 }} />Stop listening</button>
            : <button className="btn btn-secondary btn-sm" onClick={startLive}><Mic size={14} style={{ marginRight: 6 }} />Listen live</button>}
        </div>
      </div>
      <p style={{ fontSize: 12.5, color: "#6B7280", margin: "0 0 10px" }}>
        Record the running generator with a phone (about 1 m away, 10–60 seconds) and upload it, or listen live with this device's microphone.
        The system reads the engine speed from the firing rhythm and checks for misfire, knocking, speed hunting, bearing whine, belt squeal and leaks.
        Save one healthy recording as this generator's normal; later recordings are compared with it.
      </p>
      {live && <div style={{ height: 6, borderRadius: 3, background: "var(--gray-light, #F3F4F6)", marginBottom: 10, overflow: "hidden" }}><div style={{ width: `${Math.round(level * 100)}%`, height: "100%", background: "#16A34A", transition: "width .1s" }} /></div>}
      {note && <div style={{ fontSize: 12.5, color: "#16A34A", marginBottom: 8 }}>{note}</div>}
      {error && <div style={{ fontSize: 12.5, color: "#DC2626", marginBottom: 8 }}>{error}</div>}
      {audioUrl && !live && <audio controls src={audioUrl} style={{ width: "100%", maxWidth: 420, marginBottom: 10 }} />}

      {result && (
        <div className="grid-2" style={{ gap: 16 }}>
          <div>
            <div style={{ padding: "10px 12px", borderRadius: 8, marginBottom: 10, borderLeft: `4px solid ${COLOUR[result.status]}`, background: "var(--gray-light, #F8FAFC)" }}>
              <span className="pill" style={{ background: COLOUR[result.status], color: "#fff", marginRight: 8 }}>{WORD[result.status]}</span>
              <span style={{ fontSize: 13, fontWeight: 600 }}>{result.summary}</span>
            </div>
            {f && result.running && (
              <div style={{ display: "flex", gap: 14, flexWrap: "wrap", fontSize: 12.5, marginBottom: 8 }}>
                <span>Engine speed <b>{f.rpm} rpm</b> <span style={{ color: "#6B7280" }}>(firing {f.firing_hz} Hz)</span></span>
                <span>Level <b>{f.level_db} dB</b>{result.baseline ? <span style={{ color: "#6B7280" }}> (normal {result.baseline.level_db})</span> : null}</span>
                {f.speed_wander_pct != null && <span>Speed steadiness <b>±{f.speed_wander_pct} %</b></span>}
                <span style={{ color: "#6B7280" }}>{f.seconds} s analysed</span>
              </div>
            )}
            <Spectrum feat={f} base={result.baseline} />
            <div style={{ fontSize: 11.5, color: "#6B7280" }}>Bars: this recording's sound spectrum{result.baseline ? "; dashed line: this generator's saved normal" : ". No normal saved yet: findings use general limits only"}.</div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginTop: 10 }}>
              <button className="btn btn-secondary btn-sm" disabled={busy || !result.running} onClick={saveNormal} title="Use when the generator is known to be healthy"><Save size={14} style={{ marginRight: 6 }} />Save as this generator's normal</button>
              {result.baseline && <button className="btn btn-secondary btn-sm" onClick={clearNormal}><Trash2 size={14} style={{ marginRight: 6 }} />Remove saved normal</button>}
            </div>
          </div>
          <div>
            {result.findings.length === 0 && result.running && <p style={{ fontSize: 13, color: "#16A34A", fontWeight: 600 }}>No fault sounds found. Keep recording once a week to catch changes early.</p>}
            {result.findings.map((x) => (
              <div key={x.key} style={{ borderLeft: `4px solid ${COLOUR[x.severity]}`, padding: "8px 12px", marginBottom: 10, background: "var(--bg-card)", border: "1px solid var(--border)", borderRadius: 8 }}>
                <div style={{ fontWeight: 700, fontSize: 13.5 }}>{x.title} <span style={{ fontWeight: 400, color: "#6B7280", fontSize: 12 }}>· {x.part}</span></div>
                <div style={{ fontSize: 12.5, color: "#6B7280", margin: "3px 0 6px" }}>Why: {x.why}</div>
                <div style={{ fontSize: 12.5, fontWeight: 600 }}><Wrench size={12} style={{ verticalAlign: -1, marginRight: 4 }} />What to do</div>
                <ol style={{ margin: "4px 0 6px 18px", padding: 0, fontSize: 12.5 }}>{x.steps.map((s) => <li key={s}>{s}</li>)}</ol>
                <div style={{ fontSize: 12, color: "#6B7280" }}>Have ready: {x.parts.join(", ")}.</div>
              </div>
            ))}
            {history.length > 1 && (
              <table style={{ marginTop: 6 }}>
                <thead><tr><th>Time</th><th>Source</th><th>Speed</th><th>Result</th></tr></thead>
                <tbody>{history.map((h, i) => <tr key={i}><td>{h.t}</td><td style={{ maxWidth: 140, overflow: "hidden", textOverflow: "ellipsis" }}>{h.label}</td><td>{h.rpm ?? "—"}</td><td style={{ color: COLOUR[h.status], fontWeight: 600 }}>{WORD[h.status]}</td></tr>)}</tbody>
              </table>
            )}
          </div>
        </div>
      )}
      <div style={{ fontSize: 11.5, color: "#9CA3AF", marginTop: 8 }}>A sound points to the part to check; a technician confirms. Findings are rules from engine acoustics, not a model trained on recorded generator faults (no such library exists yet); saving this generator's normal makes them sharper.</div>
    </div>
  )
}

export default AcousticMonitor
