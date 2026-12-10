import { useEffect, useRef, useState } from "react"
import { Box, RotateCcw, Eye, EyeOff, Pause, Play, Volume2, VolumeX } from "lucide-react"
import { startMachine, stopMachine, startAlarm, stopAlarm, stopAll } from "../machineSound"

// 3D view of a machine (Google <model-viewer>, bundled: works offline). Each marker sits on a part and
// takes that part's colour from the model service's health result (parts[key].status / score).
// Models: Sketchfab, CC-BY-4.0 (credit shown under the view, as the licence requires).
// Generator colours were converted from the old KHR_materials_pbrSpecularGlossiness format.

const MODELS = {
  "GEN-001": {
    src: "/models/gen001_parts.glb", orbit: "90deg 75deg auto",
    // engine set and radiator fan cut into their own parts by ml/split_gen_model.py
    parts3d: { engine: "EngineSet", fan: "Fan", vibration: "/twin/gen001_vibration.json" },
    credit: { title: "Mobile diesel generator set", author: "MrdT", url: "https://sketchfab.com/3d-models/mobile-diesel-generator-set-125ad1f014da4186b2703ed733c0226c" },
    note: "A stand-in model of a trailer generating set (not the Mikano SP-20 itself); markers show where each part sits.",
    xray: { materials: ["0056_Yellow", "0047_Khaki", "0046_Gold"], alpha: 0.12, label: "See inside the canopy" },
    motion: false, sound: "generator",   // a generator stands still: no turning or shaking, just its sound
    spots: {
      engine: { label: "Engine", pos: "50m 60m -100m", alias: ["vibration"] },   // uploaded readings call it "vibration"
      alternator: { label: "Alternator", pos: "50m 38m -72m" },
      cooling: { label: "Cooling", pos: "50m 65m -152m" },
      oil: { label: "Oil", pos: "50m 22m -100m" },
      battery: { label: "Battery", pos: "50m 22m -55m" },
    },
  },
  "PUMP-001": {
    src: "/models/pump001_parts.glb", orbit: "50deg 65deg auto",
    // schematic internals added by ml/add_pump_internals.py (the downloaded pump is only a shell)
    spin: { names: ["PumpShaft", "PumpRotor", "PumpImpeller", "PumpFan"], turnsPerSecond: 1.2 },
    credit: { title: "Water Pump", author: "OOtis_Pro", url: "https://sketchfab.com/3d-models/water-pump-76ca12fd7aec4748b96445892b1a5d95" },
    note: "A stand-in model of a motor-driven centrifugal pump; markers show where each part sits.",
    xray: { materials: ["lambert1"], alpha: 0.16, label: "See inside the pump", orbit: "62deg 72deg 0.62m" },
    insideNote: "Inside view: the shaft, rotor, stator, seal, impeller and fan are a drawn model of a typical close-coupled pump, not a scan of this one. Moving parts shown slowed down (the real pump turns about 2,900 rpm).",
    motion: false, sound: "pump",   // stands still like the real pump; the running sound stays
    spots: {
      motor: { label: "Motor", pos: "0.2m 0.08m 0.04m", inside: "0.14m 0.02m 0.0m" },
      bearings: { label: "Bearings", pos: "0.13m 0.14m 0.15m", inside: "0.029m 0.075m 0.135m" },
      impeller: { label: "Impeller", pos: "0.1m 0.065m 0.28m", inside: "0.029m 0.125m 0.302m" },
      seal: { label: "Seal", pos: "0.12m 0m 0.21m", inside: "0.029m 0.025m 0.258m" },
    },
    // names of the parts, shown in the inside view (like a manual's cutaway)
    anatomy: [
      ["Capacitor", "-0.12m 0.16m 0.0m"], ["Stator + windings", "0.115m 0.06m 0.06m"], ["Rotor", "0.029m -0.0m -0.02m"],
      ["Shaft", "0.029m 0.064m 0.2m"], ["Volute (casing)", "-0.065m 0.0m 0.3m"], ["Suction inlet", "0.029m 0.0525m 0.35m"],
      ["Discharge outlet", "0.029m 0.215m 0.27m"], ["Cooling fan", "0.029m -0.04m -0.1m"],
    ],
  },
  "FAN-001": {
    src: "/models/fan001.glb", orbit: "35deg 70deg 2.5m",
    credit: { title: "Low-Poly Crompton Aura Ceiling Fan", author: "Ronstu", url: "https://sketchfab.com/3d-models/low-poly-crompton-aura-ceiling-fan-3760b3a8d54d40efb441c1dde78e0862" },
    note: "A stand-in model of a 3-blade ceiling fan (not the exact NLT 450(A) fans); the blades turn at the speed the fan reports.",
    xray: null, motion: false, sound: "fan",
    // blades cut into their own part by ml/split_fan_model.py; they turn at the reported speed (real rpm)
    spin: { names: ["FanRotor"], axis: "y", rpmFrom: "speed_rpm", turnsPerSecond: 2.5 },
    spots: {
      motor: { label: "Motor", pos: "0.33m 2.93m 0m" },
      bearings: { label: "Bearings", pos: "-0.3m 3.08m 0m" },
      blades: { label: "Blades", pos: "0.75m 2.66m 0.35m" },
    },
  },
}

const COLOUR = { green: "#16A34A", amber: "#D97706", red: "#DC2626" }
const WORD = { green: "normal", amber: "a bit off", red: "far off" }

// running: the machine is on. Sound (after "Sound on"): its running sound, and a beep while any part is red.
// Pump only: slow turntable and a slight shake while running.
function Model3D({ assetId, parts, title = "3D view", running = false, readings = null }) {
  const m = MODELS[assetId]
  const [ready, setReady] = useState(false)
  const [inside, setInside] = useState(false)
  const [spin, setSpin] = useState(true)
  const [sound, setSound] = useState(false)   // browsers only allow sound after a click
  const [failed, setFailed] = useState(null)
  const [loaded, setLoaded] = useState(false)
  const viewer = useRef(null)
  useEffect(() => {
    import("@google/model-viewer").then(() => setReady(true)).catch((e) => setFailed("3D viewer could not start: " + e.message))
  }, [])
  // 3D needs WebGL (the graphics card). Without it the box stays empty, so say why and how to fix it.
  useEffect(() => {
    let gl = null
    try { const c = document.createElement("canvas"); gl = c.getContext("webgl2") || c.getContext("webgl") } catch { gl = null }
    if (!gl) setFailed("This browser cannot draw 3D (WebGL is off). Fix: turn on hardware acceleration — Chrome/Edge: Settings → System → \"Use graphics acceleration when available\" → On, then restart the browser. Or open the app in Chrome.")
  }, [])
  // a slow load (big model on a slow laptop) says so instead of looking broken
  const [slow, setSlow] = useState(false)
  useEffect(() => {
    if (loaded) return
    const t = setTimeout(() => setSlow(true), 15000)
    return () => clearTimeout(t)
  }, [loaded, ready])
  useEffect(() => {   // React does not forward model-viewer's own events, so listen on the element
    const el = viewer.current
    if (!el) return
    const onLoad = () => setLoaded(true)
    const onError = () => setFailed("The 3D model file could not be loaded (" + m.src + ")")
    if (el.loaded) setLoaded(true)
    el.addEventListener("load", onLoad); el.addEventListener("error", onError)
    return () => { el.removeEventListener("load", onLoad); el.removeEventListener("error", onError) }
  }, [ready, m && m.src])

  // "see inside": fade the outer shell (canopy / pump body) so the engine and parts inside show
  useEffect(() => {
    const el = viewer.current
    if (!loaded || !el || !el.model || !m || !m.xray) return
    for (const mat of el.model.materials) {
      if (!(m.xray.materials.includes("*") || m.xray.materials.includes(mat.name))) continue
      const pbr = mat.pbrMetallicRoughness, c = pbr.baseColorFactor
      if (mat.__base === undefined) mat.__base = { alpha: c[3], mode: mat.getAlphaMode() }
      mat.setAlphaMode(inside ? "BLEND" : mat.__base.mode)
      pbr.setBaseColorFactor([c[0], c[1], c[2], inside ? m.xray.alpha : mat.__base.alpha])
    }
    if (m.xray.orbit) { el.cameraOrbit = inside ? m.xray.orbit : m.orbit }
  }, [inside, loaded, m && m.src])

  // running shake: tiny random tilt many times a second, stronger when a part is red / amber
  const level = !parts ? 0 : Object.values(parts).some((p) => p && p.status === "red") ? 1 : Object.values(parts).some((p) => p && p.status === "amber") ? 0.45 : 0.12
  useEffect(() => {
    const el = viewer.current
    if (!loaded || !el) return
    const still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
    if (!running || still || !m.motion) { el.orientation = "0deg 0deg 0deg"; return }
    const amp = 0.08 + 0.55 * level
    const t = setInterval(() => {
      const j = () => ((Math.random() * 2 - 1) * amp).toFixed(3)
      el.orientation = `${j()}deg ${j()}deg ${j()}deg`
    }, 45)
    return () => { clearInterval(t); el.orientation = "0deg 0deg 0deg" }
  }, [running, level, loaded])

  // sound: running hum while on, double beep while any part is red; silent when leaving the page
  const anyRed = !!parts && Object.values(parts).some((p) => p && p.status === "red")
  useEffect(() => {
    if (sound && running) startMachine(m.sound); else stopMachine()
  }, [sound, running, m && m.sound])
  useEffect(() => {
    if (sound && anyRed) startAlarm(); else stopAlarm()
  }, [sound, anyRed])
  useEffect(() => () => stopAll(), [])

  // pump: shaft, rotor, impeller and fan turn about the shaft axis while running (spin up / down smoothly)
  useEffect(() => {
    const el = viewer.current
    if (!loaded || !el || !m || !m.spin) return
    const sym = Object.getOwnPropertySymbols(el).find((k) => k.description === "scene")
    const scene = sym && el[sym]
    const parts = scene ? m.spin.names.map((n) => scene.getObjectByName(n)).filter(Boolean) : []
    if (!parts.length) return
    const still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
    let raf = 0, last = performance.now(), w = 0
    const tick = (now) => {
      const dt = Math.min(0.1, (now - last) / 1000); last = now
      const rpm = m.spin.rpmFrom && rpmRef.current ? rpmRef.current : null
      const target = runRef.current && !still ? (rpm ? rpm / 60 : m.spin.turnsPerSecond) * 2 * Math.PI : 0
      w += (target - w) * Math.min(1, dt * 1.5)
      if (Math.abs(w) > 1e-3) { parts.forEach((o) => { o.rotation[m.spin.axis || "z"] += w * dt }); if (scene.queueRender) scene.queueRender() }
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [loaded, m && m.src])

  // generator: the engine set shakes with the REAL vibration recorded on the school's GEN-001 (phone on the
  // canopy, 1 reading per second, looped), enlarged so it can be seen; the radiator fan turns (slowed down:
  // at 1,500 rpm it would only blur). Trailer and canopy stay still, like the real machine.
  const [vibNow, setVibNow] = useState(null)
  const runRef = useRef(running), redRef = useRef(anyRed), rpmRef = useRef(null)
  runRef.current = running; redRef.current = anyRed
  rpmRef.current = m && m.spin && m.spin.rpmFrom && readings ? readings[m.spin.rpmFrom] : null
  useEffect(() => {
    const el = viewer.current
    if (!loaded || !el || !m || !m.parts3d) return
    const sym = Object.getOwnPropertySymbols(el).find((k) => k.description === "scene")
    const scene = sym && el[sym]
    const engine = scene && scene.getObjectByName(m.parts3d.engine)
    const fan = scene && scene.getObjectByName(m.parts3d.fan)
    if (!scene || (!engine && !fan)) return
    const base = engine ? engine.position.clone() : null
    let series = null, median = 1, raf = 0, last = performance.now(), t0 = last, spin = 0
    fetch(m.parts3d.vibration).then((r) => r.json()).then((d) => { series = d.series.map((x) => x.vibration_mms); median = d.median_mms || 1 }).catch(() => {})
    const still = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches
    let shown = -1
    const tick = (now) => {
      const dt = Math.min(0.1, (now - last) / 1000); last = now
      const on = runRef.current && !still
      // fan: spins up / down smoothly, about 1.5 turns a second on screen
      spin += ((on ? 1.5 * 2 * Math.PI : 0) - spin) * Math.min(1, dt * 1.2)
      if (fan) fan.rotation.y += spin * dt
      // engine: shake strength follows the recording second by second
      if (engine && base) {
        const sec = Math.floor((now - t0) / 1000)
        const v = series ? series[sec % series.length] : median
        if (on && sec !== shown) { shown = sec; setVibNow(series ? v : null) }
        const amp = on ? 0.32 * (v / median) * (redRef.current ? 1.8 : 1) : 0
        const j = () => (Math.random() * 2 - 1) * amp
        engine.position.set(base.x + j(), base.y + j(), base.z + j() * 0.6)
      }
      if (scene.queueRender) scene.queueRender()
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => { cancelAnimationFrame(raf); if (engine && base) engine.position.copy(base); if (scene.queueRender) scene.queueRender() }
  }, [loaded, m && m.src])

  if (!m) return null
  // each marker takes the first part the health result has for it (replay names, then upload names)
  const shown = Object.entries(m.spots)
    .map(([k, s]) => [k, s, parts && [k, ...(s.alias || [])].map((n) => parts[n]).find(Boolean)])
    .filter(([, , p]) => p)

  return (
    <div className="card model3d-card">
      <div className="card-header">
        <div className="card-title"><Box size={15} style={{ verticalAlign: -2, marginRight: 6 }} />{title}</div>
        <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          <span className={"pill " + (running ? "pill-healthy" : "pill-pending")} title={running ? "The machine is running" : "The machine is not running"}>{running ? "● Running" : "Stopped"}</span>
          {sound && anyRed && <span className="pill pill-critical">🔔 Alarm</span>}
          {m.xray && <button className={"btn btn-sm " + (inside ? "btn-primary" : "btn-secondary")} onClick={() => setInside((v) => !v)} disabled={!loaded} aria-pressed={inside}>
            {inside ? <EyeOff size={14} style={{ marginRight: 6 }} /> : <Eye size={14} style={{ marginRight: 6 }} />}{inside ? "Show outside" : m.xray.label}
          </button>}
          <button className={"btn btn-sm " + (sound ? "btn-primary" : "btn-secondary")} onClick={() => setSound((v) => !v)} aria-pressed={sound}
            title={sound ? "Sound off" : "Play the machine's running sound, and beep when a part is red"}>
            {sound ? <Volume2 size={14} style={{ marginRight: 6 }} /> : <VolumeX size={14} style={{ marginRight: 6 }} />}{sound ? "Sound on" : "Sound off"}
          </button>
          {m.motion && <button className="btn btn-sm btn-secondary" onClick={() => setSpin((v) => !v)} disabled={!loaded} aria-pressed={spin} title={spin ? "Stop turning" : "Turn slowly"}>
            {spin ? <Pause size={14} /> : <Play size={14} />}
          </button>}
        </div>
      </div>
      {failed ? <p style={{ fontSize: 13, color: "#DC2626" }}>{failed}</p> : ready && (
        <model-viewer
          class="model3d"
          src={m.src}
          alt={`3D model of ${assetId}`}
          camera-controls=""
          camera-orbit={m.orbit}
          {...(spin && m.motion ? { "auto-rotate": "" } : {})}
          auto-rotate-delay="2500"
          rotation-per-second="14deg"
          shadow-intensity="0.8"
          exposure="1.05"
          interaction-prompt="none"
          touch-action="pan-y"
          loading="eager"
          ref={viewer}
        >
          <div slot="progress-bar" />
          {!loaded && <div className="model3d-progress">{slow ? "Still loading the 3D model (about 15 MB): the first load on a slow laptop can take up to a minute. If nothing appears, reload the page." : "Loading 3D model…"}</div>}
          {shown.map(([k, s, p]) => {
            const c = COLOUR[p.status] || "#6B7280"
            return (
              <button key={k + (inside ? "-in" : "")} slot={`hotspot-${k}${inside ? "-in" : ""}`} data-position={inside && s.inside ? s.inside : s.pos} className="model3d-spot"
                style={{ "--spot": c }} title={`${s.label}: ${p.score ?? "?"} / 100, ${WORD[p.status] || "no data"}`}>
                <i />{s.label} <b>{p.score ?? "–"}</b>
              </button>
            )
          })}
          {inside && (m.anatomy || []).map(([label, pos]) => (
            <span key={label} slot={`hotspot-a-${label}`} data-position={pos} className="model3d-label">{label}</span>
          ))}
        </model-viewer>
      )}
      <div className="model3d-foot">
        <span><RotateCcw size={11} style={{ verticalAlign: -1, marginRight: 4 }} />Drag to turn, scroll or pinch to zoom. Marker colour = the part's status from the model ({Object.entries(WORD).map(([k, w]) => <span key={k}><i style={{ background: COLOUR[k] }} />{w} </span>)}). {m.note}</span>
        {inside && m.insideNote && <span>{m.insideNote}</span>}
        {m.spin && m.spin.rpmFrom && running && rpmRef.current ? <span>Blades turning at the fan's reported speed: <b>{Math.round(rpmRef.current)} rpm</b> (real speed, not slowed down).</span> : null}
        {m.parts3d && running && <span>Engine shake follows the real vibration recorded on the school's generator{vibNow != null ? <> (now <b>{vibNow.toFixed(1)} mm/s</b>)</> : ""}, enlarged so it can be seen. Fan shown slowed down.</span>}
        <span>3D model: <a href={m.credit.url} target="_blank" rel="noreferrer">“{m.credit.title}”</a> by {m.credit.author}, <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a>.</span>
      </div>
    </div>
  )
}

export default Model3D
