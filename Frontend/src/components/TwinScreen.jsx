import { useEffect, useMemo, useState } from "react"
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, ReferenceLine } from "recharts"
import { Boxes, FlaskConical, Wrench, Activity, Code2, Play } from "lucide-react"
import Model3D from "./Model3D"
import TwinLoop from "./TwinLoop"
import AcousticMonitor from "./AcousticMonitor"

const API = "http://localhost:3000"
const COLOUR = { green: "#16A34A", amber: "#D97706", red: "#DC2626" }
const STATUS_WORD = { green: "Normal", amber: "A bit off", red: "Far off" }
const NODES = {   // where each component sits in the twin graph
  "GEN-001": { x: 300, y: 40, label: "GEN-001 generator" },
  "GEN-001.fuel": { x: 80, y: 150, label: "Fuel system" },
  "GEN-001.cooling": { x: 230, y: 150, label: "Cooling" },
  "GEN-001.lubrication": { x: 370, y: 150, label: "Lubrication" },
  "GEN-001.engine": { x: 300, y: 260, label: "Engine" },
  "GEN-001.alternator": { x: 470, y: 260, label: "Alternator + AVR" },
  "GEN-001.battery": { x: 520, y: 150, label: "Battery" },
}
const fmt = (v, nd = 1) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(nd))
const words = (k) => k.replace(/([A-Z])/g, " $1").replace(/^./, (c) => c.toUpperCase()).replace(/C$/, " (°C)").replace(/Bar$/, " (bar)").replace(/ V$/, " (V)")

function TwinGraph({ twin }) {
  const byId = Object.fromEntries(twin.twins.map((t) => [t.$dtId, t]))
  const edges = twin.relationships.filter((r) => NODES[r.source] && NODES[r.target] && r.name !== "hasComponent")
  return (
    <svg className="twin-graph" viewBox="0 0 600 310" style={{ width: "100%", minWidth: 540, maxHeight: 330 }} role="img" aria-label="Digital twin graph of GEN-001">
      <defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#94A3B8" /></marker></defs>
      {twin.relationships.filter((r) => r.name === "hasComponent" && NODES[r.target]).map((r) => (
        <line key={"h" + r.target} x1={NODES["GEN-001"].x} y1={NODES["GEN-001"].y + 16} x2={NODES[r.target].x} y2={NODES[r.target].y - 18} stroke="#E2E8F0" strokeDasharray="3 3" />
      ))}
      {edges.map((r) => {
        const a = NODES[r.source], b = NODES[r.target]
        return (
          <g key={r.source + r.name + r.target}>
            <line x1={a.x} y1={a.y + 16} x2={b.x} y2={b.y - 18} stroke="#94A3B8" strokeWidth="1.5" markerEnd="url(#arrow)" />
            <text x={(a.x + b.x) / 2 + 4} y={(a.y + b.y) / 2} fontSize="10" fill="#64748B">{r.name}</text>
          </g>
        )
      })}
      {Object.entries(NODES).map(([id, n]) => {
        const t = byId[id] || {}
        const c = COLOUR[t.status] || (id === "GEN-001" ? "#113E2C" : "#64748B")
        return (
          <g key={id}>
            <rect x={n.x - 62} y={n.y - 17} width="124" height="34" rx="8" fill="#fff" stroke={c} strokeWidth="2" />
            <circle cx={n.x - 50} cy={n.y} r="5" fill={c} />
            <text x={n.x - 40} y={n.y + 4} fontSize="11" fontWeight="600" fill="#0F172A">{n.label}</text>
          </g>
        )
      })}
    </svg>
  )
}

function VibrationReplay() {
  const [data, setData] = useState(null)
  const [i, setI] = useState(0)
  useEffect(() => {
    fetch("/twin/gen001_vibration.json").then((r) => (r.ok ? r.json() : null)).then(setData).catch(() => setData(null))
  }, [])
  useEffect(() => {
    if (!data) return
    const t = setInterval(() => setI((x) => (x + 1) % data.series.length), 1000)
    return () => clearInterval(t)
  }, [data])
  if (!data) return <p style={{ fontSize: 12.5, color: "#6B7280" }}>No vibration recording yet. Run <code>python ml/convert_phone_vibration.py</code>.</p>
  const now = data.series[i]
  const ratio = now.vibration_mms / data.median_mms
  const window = data.series.slice(Math.max(0, i - 59), i + 1)
  return (
    <div>
      <div style={{ display: "flex", gap: 18, flexWrap: "wrap", alignItems: "baseline", marginBottom: 6 }}>
        <span style={{ fontSize: 26, fontWeight: 700 }}>{fmt(now.vibration_mms)} <span style={{ fontSize: 13, fontWeight: 500 }}>mm/s</span></span>
        <span style={{ fontSize: 13, color: ratio > 1.5 ? "#DC2626" : ratio > 1.2 ? "#D97706" : "#16A34A", fontWeight: 600 }}>
          {ratio > 1.5 ? "Well above" : ratio > 1.2 ? "Above" : "Around"} this generator's normal ({fmt(data.median_mms)} mm/s, ×{fmt(ratio, 2)})
        </span>
        <span className="pill pill-healthy">Real recording</span>
      </div>
      <ResponsiveContainer width="100%" height={150}>
        <LineChart data={window}>
          <XAxis dataKey="second" tick={{ fontSize: 10 }} unit="s" />
          <YAxis tick={{ fontSize: 10 }} width={34} />
          <Tooltip formatter={(v) => fmt(v, 2) + " mm/s"} />
          <ReferenceLine y={data.median_mms} stroke="#9CA3AF" strokeDasharray="4 3" label={{ value: "normal", fontSize: 10, fill: "#6B7280" }} />
          <Line dataKey="vibration_mms" stroke="#2563EB" dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
      <p style={{ fontSize: 11.5, color: "#6B7280", margin: "6px 0 0" }}>
        Phone held on GEN-001, {data.seconds} s at {fmt(data.sample_rate_hz, 0)} readings/s, replayed second by second. The strongest vibration is at about
        25 Hz, the engine's 1,500 rpm. Measured on the canopy with a phone, so the level is compared with this generator's own normal, not with the ISO zones.
      </p>
    </div>
  )
}

function WhatIf({ twin }) {
  const tele = twin.twins[0].telemetry
  const [form, setForm] = useState(null)
  const [keepWear, setKeepWear] = useState(true)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const start = useMemo(() => ({
    load_pct: Math.round(((tele.loadKW || 8) / 16) * 100), ambient_c: Math.round(tele.ambientC || 30),
    minutes_running: Math.max(60, tele.minutesRunning || 120), hours_since_service: 150, fault: "none", severity: 50,
  }), [])   // eslint-disable-line react-hooks/exhaustive-deps
  const f = form || start
  const set = (k) => (e) => setForm({ ...f, [k]: Number(e.target.value) })

  const [sim, setSim] = useState(null)   // step-by-step simulation: [{severity, verdict}]

  const ask = (v, sev) => fetch(API + "/api/twin/whatif", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ load_frac: v.load_pct / 100, ambient_c: v.ambient_c, minutes_running: v.minutes_running, hours_since_service: v.hours_since_service,
      keep_wear: keepWear, fault: v.fault, severity: (sev ?? v.severity) / 100 }) })
    .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error || "Scenario failed"); return d }))

  function run(preset) {
    const v = preset ? { ...f, ...preset } : f
    if (preset) setForm(v)
    setBusy(true); setError(null); setSim(null)
    ask(v).then(setResult).catch((e) => setError(e.message)).finally(() => setBusy(false))
  }

  // simulation: the chosen fault grows from 0 to 100 % under these conditions; each step is run on the twin
  async function simulate(preset) {
    const v = preset ? { ...f, ...preset } : f
    if (preset) setForm(v)
    if (v.fault === "none") { setError("Pick a fault to simulate"); return }
    setBusy(true); setError(null); setResult(null)
    const steps = []
    try {
      for (let sev = 0; sev <= 100; sev += 10) {
        const d = await ask(v, sev)
        steps.push({ severity: sev, verdict: d.verdict })
        setSim([...steps]); setResult(d)
        await new Promise((ok) => setTimeout(ok, 350))
      }
    } catch (e) { setError(e.message) }
    setBusy(false)
  }
  const firstAt = (verdict) => (sim || []).find((x) => x.verdict === verdict)

  const slider = (k, label, min, max, step, unit) => (
    <label style={{ display: "block", fontSize: 12.5, marginBottom: 10 }}>
      <div style={{ display: "flex", justifyContent: "space-between" }}><span>{label}</span><b>{f[k]} {unit}</b></div>
      <input type="range" min={min} max={max} step={step} value={f[k]} onChange={set(k)} style={{ width: "100%" }} />
    </label>
  )
  const VERDICT = { ok: ["pill pill-healthy", "Safe"], warning: ["pill pill-attention", "Warning"], shutdown: ["pill pill-critical", "Not safe"] }
  const FAULTS = [["none", "No fault"], ["lubrication", "Lubrication (worn oil pump / low oil)"], ["cooling_system", "Cooling (radiator clogging)"],
    ["charging_alternator", "Charging alternator failing"], ["fuel_system", "Fuel system (blocked filter)"], ["avr_voltage", "AVR (voltage regulator)"]]
  const redBtn = { background: "var(--red-light)", color: "#991B1B", border: "1px solid #FCA5A5" }

  return (
    <div className="grid-2" style={{ gap: 18 }}>
      <div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
          <button className="btn btn-secondary btn-sm" onClick={() => run({ load_pct: 90, ambient_c: 36 })}>Exam week: 90 % load, 36 °C</button>
          <button className="btn btn-secondary btn-sm" onClick={() => run({ load_pct: 100, ambient_c: 37, minutes_running: 480 })}>Long outage: 8 h at full load</button>
          <button className="btn btn-secondary btn-sm" onClick={() => run({ hours_since_service: 245 })}>Service overdue: 245 h</button>
        </div>
        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
          <button className="btn btn-sm" style={redBtn} disabled={busy} onClick={() => simulate({ fault: "lubrication", load_pct: 100, ambient_c: 35, minutes_running: 240 })}>Not safe: worn oil pump at full load</button>
          <button className="btn btn-sm" style={redBtn} disabled={busy} onClick={() => simulate({ fault: "cooling_system", load_pct: 95, ambient_c: 37, minutes_running: 480 })}>Not safe: clogged radiator on a hot day</button>
        </div>
        {slider("load_pct", "Load", 5, 105, 5, "%")}
        {slider("ambient_c", "Outdoor temperature", 17, 37, 1, "°C")}
        {slider("minutes_running", "Running time", 10, 900, 10, "min")}
        {slider("hours_since_service", "Hours since last service", 0, 250, 5, "h")}
        <label style={{ display: "block", fontSize: 12.5, marginBottom: 10 }}>
          <div style={{ marginBottom: 4 }}>Simulated fault</div>
          <select value={f.fault} onChange={(e) => setForm({ ...f, fault: e.target.value })} style={{ width: "100%" }}>
            {FAULTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
        </label>
        {f.fault !== "none" && slider("severity", "Fault size (0 = just starting, 100 = about to fail)", 0, 100, 5, "%")}
        <label style={{ display: "flex", gap: 8, fontSize: 12.5, alignItems: "flex-start", margin: "4px 0 12px" }}>
          <input type="checkbox" checked={keepWear} onChange={(e) => setKeepWear(e.target.checked)} />
          <span>Carry over today's wear (the gap between actual and expected right now). Untick to see a perfectly healthy generator.</span>
        </label>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button className="btn btn-primary" disabled={busy} onClick={() => run()}><Play size={14} style={{ marginRight: 6 }} />{busy ? "Running…" : "Run scenario on the twin"}</button>
          <button className="btn btn-secondary" disabled={busy || f.fault === "none"} onClick={() => simulate()} title={f.fault === "none" ? "Pick a fault first" : "Grow the fault from 0 to 100 % and watch the verdict"}>
            <FlaskConical size={14} style={{ marginRight: 6 }} />Simulate the fault growing</button>
        </div>
        {error && <p style={{ color: "#DC2626", fontSize: 12.5 }}>{error}</p>}
      </div>
      <div>
        {!result && <p style={{ fontSize: 13, color: "#6B7280" }}>Pick a scenario or set the sliders, then run it. The twin predicts every reading under those conditions, so a change can be tried virtually before doing it on the real generator.</p>}
        {result && (
          <>
            <div style={{ padding: "10px 12px", borderRadius: 8, marginBottom: 10, fontSize: 13, fontWeight: 600,
              background: result.verdict === "ok" ? "var(--green-light)" : result.verdict === "warning" ? "var(--amber-light)" : "var(--red-light)" }}>
              <span className={VERDICT[result.verdict][0]} style={{ marginRight: 8 }}>{VERDICT[result.verdict][1]}</span>{result.decision}
            </div>
            {sim && (
              <div style={{ marginBottom: 10 }}>
                <div style={{ fontSize: 12, color: "#6B7280", marginBottom: 4 }}>Simulation: {result.fault_label} growing under these conditions</div>
                <div style={{ display: "flex", gap: 3 }}>
                  {sim.map((x) => (
                    <div key={x.severity} title={`${x.severity} % fault: ${VERDICT[x.verdict][1]}`} style={{ flex: 1, textAlign: "center", fontSize: 10, padding: "6px 0", borderRadius: 4, color: "#fff",
                      background: x.verdict === "ok" ? "#16A34A" : x.verdict === "warning" ? "#D97706" : "#DC2626" }}>{x.severity}%</div>
                  ))}
                </div>
                <div style={{ fontSize: 12.5, marginTop: 6 }}>
                  {firstAt("warning") ? <>Warning from <b>{firstAt("warning").severity} %</b> fault size. </> : null}
                  {firstAt("shutdown") ? <span style={{ color: "#DC2626", fontWeight: 700 }}>Not safe from {firstAt("shutdown").severity} %: the controller would shut the generator down.</span>
                    : sim.length === 11 ? <span style={{ color: "#16A34A", fontWeight: 600 }}>Stays safe even when the fault is fully developed under these conditions.</span> : null}
                </div>
              </div>
            )}
            {result.outside_training?.map((w) => <p key={w} style={{ fontSize: 12, color: "#B45309", margin: "0 0 8px" }}>⚠ {w}</p>)}
            <table>
              <thead><tr><th>Reading</th><th>Now</th><th>Scenario</th><th>To shutdown</th><th></th></tr></thead>
              <tbody>
                {result.readings.map((x) => (
                  <tr key={x.reading}>
                    <td>{x.label}</td>
                    <td>{fmt(x.now)} {x.unit}</td>
                    <td><b>{fmt(x.projected)}</b> {x.unit}</td>
                    <td>{x.margin_to_shutdown === null ? "—" : `${fmt(x.margin_to_shutdown)} ${x.unit}`}</td>
                    <td><span className={VERDICT[x.verdict][0]}>{VERDICT[x.verdict][1]}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p style={{ fontSize: 11.5, color: "#6B7280", margin: "8px 0 0" }}>
              Scenario: {fmt(result.load_kw)} kW, {fmt(result.conditions_scenario.ambient_c, 0)} °C outside, {fmt(result.conditions_scenario.minutes_running, 0)} min running,
              {" "}{fmt(result.conditions_scenario.hours_since_service, 0)} h since service. {result.keep_wear ? "Today's wear carried over." : "Healthy generator."}{result.fault && result.fault !== "none" ? ` Simulated fault: ${result.fault_label}, ${Math.round(result.severity * 100)} %.` : ""} Limits are the DSE controller's shutdown settings.
            </p>
          </>
        )}
      </div>
    </div>
  )
}

function TwinScreen({ generatorHealth: h, workOrders }) {
  const [twin, setTwin] = useState(null)
  const [error, setError] = useState(null)
  const [showDtdl, setShowDtdl] = useState(false)

  useEffect(() => {
    let cancelled = false
    function load() {
      fetch(API + "/api/twin").then((r) => r.json().then((d) => ({ ok: r.ok, d })))
        .then(({ ok, d }) => { if (cancelled) return; if (!ok) { setError(d.error || "Twin unavailable"); return } setError(null); setTwin(d) })
        .catch(() => { if (!cancelled) setError("Backend on port 3000 is not reachable") })
    }
    load()
    const t = setInterval(load, 2000)
    return () => { cancelled = true; clearInterval(t) }
  }, [])

  const fix = h?.suggested_fix
  return (
    <div>
      <div className="page-header">
        <h1>Digital twin · GEN-001</h1>
        <p>The generator as a live virtual copy: its parts and how they connect, what each should read right now, what to do when something is off, and what would happen under different conditions.</p>
      </div>
      {error && <div className="card" style={{ borderLeft: "4px solid #DC2626", marginBottom: 16, color: "#DC2626", fontSize: 13 }}>{error}</div>}

      <Model3D assetId="GEN-001" parts={h?.parts} running={!!h && !!h.phase && h.phase !== "off"} title="3D twin · part health on the machine" />
      <AcousticMonitor />
      <TwinLoop h={h} workOrders={workOrders} />

      <div className="grid-2" style={{ gap: 16, marginBottom: 16 }}>
        <div className="card">
          <div className="card-header"><div className="card-title"><Boxes size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Components and relationships</div>
            {h?.demo && <span className="pill pill-attention">SIMULATED</span>}</div>
          {twin ? <TwinGraph twin={twin} /> : <p style={{ fontSize: 13, color: "#6B7280" }}>Loading the twin…</p>}
          <p style={{ fontSize: 11.5, color: "#6B7280", margin: 0 }}>Border colour = the part's status from the model. Arrows are the twin's relationships (cools, lubricates, feeds, drives, charges).</p>
        </div>
        <div className="card">
          <div className="card-title" style={{ marginBottom: 8 }}><Wrench size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Decision: what to do now</div>
          {!h && <p style={{ fontSize: 13, color: "#6B7280" }}>Waiting for the generator…</p>}
          {h && !fix && <p style={{ fontSize: 13 }}><b style={{ color: "#16A34A" }}>No action needed.</b> {h.reason}. Next routine service as planned.</p>}
          {fix && (
            <div style={{ fontSize: 13 }}>
              <div style={{ fontWeight: 700, marginBottom: 4 }}>{fix.title}{fix.confirmed ? "" : " (part alert, fault not confirmed yet)"}</div>
              <div style={{ color: "#B45309", fontWeight: 600, marginBottom: 8 }}>{fix.urgency}</div>
              <div style={{ color: "#6B7280", marginBottom: 4 }}>Likely causes: {fix.likely_causes.join("; ")}.</div>
              <ol style={{ margin: "6px 0 8px 18px", padding: 0 }}>{fix.steps.map((s) => <li key={s} style={{ marginBottom: 3 }}>{s}</li>)}</ol>
              <div style={{ color: "#6B7280" }}>Have ready: {fix.parts.join(", ")}.</div>
            </div>
          )}
          {twin && (
            <table style={{ marginTop: 10 }}>
              <thead><tr><th>Component</th><th>Live telemetry</th><th>Status</th></tr></thead>
              <tbody>
                {twin.twins.slice(1).map((t) => (
                  <tr key={t.$dtId}>
                    <td style={{ fontWeight: 600 }}>{NODES[t.$dtId]?.label || t.$dtId}</td>
                    <td style={{ fontSize: 12 }}>{Object.entries(t.telemetry || {}).filter(([k]) => !k.startsWith("expected")).map(([k, v]) => {
                      const exp = t.telemetry["expected" + k.charAt(0).toUpperCase() + k.slice(1)]
                      return <div key={k}>{words(k)}: <b>{fmt(v, k === "faultProbability30m" ? 2 : 1)}</b>{exp !== undefined ? <span style={{ color: "#6B7280" }}> (expected {fmt(exp)})</span> : null}</div>
                    })}</td>
                    <td>{t.status ? <span style={{ color: COLOUR[t.status], fontWeight: 600 }}>{STATUS_WORD[t.status]} · {t.score}</span> : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-title" style={{ marginBottom: 12 }}><FlaskConical size={15} style={{ verticalAlign: -2, marginRight: 6 }} />What-if: try a change on the twin before the real generator</div>
        {twin ? <WhatIf twin={twin} /> : <p style={{ fontSize: 13, color: "#6B7280" }}>Loading…</p>}
      </div>

      <div className="grid-2" style={{ gap: 16 }}>
        <div className="card">
          <div className="card-title" style={{ marginBottom: 10 }}><Activity size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Live vibration</div>
          <VibrationReplay />
        </div>
        <div className="card">
          <div className="card-header"><div className="card-title"><Code2 size={15} style={{ verticalAlign: -2, marginRight: 6 }} />Twin model (DTDL v3)</div>
            <button className="btn btn-secondary btn-sm" onClick={() => setShowDtdl(!showDtdl)}>{showDtdl ? "Hide" : "Show"} model</button></div>
          <p style={{ fontSize: 12.5, margin: "0 0 8px" }}>
            Written in DTDL, the language of Azure Digital Twins: {twin ? twin.model.length : 7} interfaces with <b>properties</b> (make, rating, shutdown limits),
            {" "}<b>telemetry</b> (live readings and the twin's expected values), <b>components</b> (engine, cooling, lubrication, alternator, battery, fuel) and
            {" "}<b>relationships</b> (cools, lubricates, feeds, drives, charges, located in).
          </p>
          {showDtdl && twin && <pre style={{ maxHeight: 320, overflow: "auto", fontSize: 11, background: "var(--gray-light)", padding: 10, borderRadius: 8 }}>{JSON.stringify(twin.model, null, 2)}</pre>}
        </div>
      </div>
    </div>
  )
}

export default TwinScreen
