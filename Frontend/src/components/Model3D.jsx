import { useEffect, useRef, useState } from "react"
import { Box, RotateCcw } from "lucide-react"

// 3D view of a machine (Google <model-viewer>, bundled: works offline). Each marker sits on a part and
// takes that part's colour from the model service's health result (parts[key].status / score).
// Models: Sketchfab, CC-BY-4.0 (credit shown under the view, as the licence requires).
// Generator colours were converted from the old KHR_materials_pbrSpecularGlossiness format.

const MODELS = {
  "GEN-001": {
    src: "/models/gen001.glb", orbit: "90deg 75deg auto",
    credit: { title: "Mobile diesel generator set", author: "MrdT", url: "https://sketchfab.com/3d-models/mobile-diesel-generator-set-125ad1f014da4186b2703ed733c0226c" },
    note: "A stand-in model of a trailer generating set (not the Mikano SP-20 itself); markers show where each part sits.",
    spots: {
      engine: { label: "Engine", pos: "50m 60m -100m", alias: ["vibration"] },   // uploaded readings call it "vibration"
      alternator: { label: "Alternator", pos: "50m 38m -72m" },
      cooling: { label: "Cooling", pos: "50m 65m -152m" },
      oil: { label: "Oil", pos: "50m 22m -100m" },
      battery: { label: "Battery", pos: "50m 22m -55m" },
    },
  },
  "PUMP-001": {
    src: "/models/pump001.glb", orbit: "50deg 65deg auto",
    credit: { title: "Water Pump", author: "OOtis_Pro", url: "https://sketchfab.com/3d-models/water-pump-76ca12fd7aec4748b96445892b1a5d95" },
    note: "A stand-in model of a motor-driven centrifugal pump; markers show where each part sits.",
    spots: {
      motor: { label: "Motor", pos: "0.2m 0.08m 0.04m" },
      bearings: { label: "Bearings", pos: "0.13m 0.14m 0.15m" },
      impeller: { label: "Impeller", pos: "0.1m 0.065m 0.28m" },
      seal: { label: "Seal", pos: "0.12m 0m 0.21m" },
    },
  },
}

const COLOUR = { green: "#16A34A", amber: "#D97706", red: "#DC2626" }
const WORD = { green: "normal", amber: "a bit off", red: "far off" }

function Model3D({ assetId, parts, title = "3D view" }) {
  const m = MODELS[assetId]
  const [ready, setReady] = useState(false)
  const [failed, setFailed] = useState(null)
  const [loaded, setLoaded] = useState(false)
  const viewer = useRef(null)
  useEffect(() => {
    import("@google/model-viewer").then(() => setReady(true)).catch((e) => setFailed("3D viewer could not start: " + e.message))
  }, [])
  useEffect(() => {   // React does not forward model-viewer's own events, so listen on the element
    const el = viewer.current
    if (!el) return
    const onLoad = () => setLoaded(true)
    const onError = () => setFailed("The 3D model file could not be loaded (" + m.src + ")")
    if (el.loaded) setLoaded(true)
    el.addEventListener("load", onLoad); el.addEventListener("error", onError)
    return () => { el.removeEventListener("load", onLoad); el.removeEventListener("error", onError) }
  }, [ready, m && m.src])
  if (!m) return null
  // each marker takes the first part the health result has for it (replay names, then upload names)
  const shown = Object.entries(m.spots)
    .map(([k, s]) => [k, s, parts && [k, ...(s.alias || [])].map((n) => parts[n]).find(Boolean)])
    .filter(([, , p]) => p)
  const anyRed = shown.some(([, , p]) => p.status === "red")

  return (
    <div className="card model3d-card">
      <div className="card-header">
        <div className="card-title"><Box size={15} style={{ verticalAlign: -2, marginRight: 6 }} />{title}</div>
        <span style={{ fontSize: 11.5, color: "#6B7280", display: "flex", alignItems: "center", gap: 4 }}><RotateCcw size={12} />Drag to turn · scroll or pinch to zoom</span>
      </div>
      {failed ? <p style={{ fontSize: 13, color: "#DC2626" }}>{failed}</p> : ready && (
        <model-viewer
          class={"model3d" + (anyRed ? " model3d-alarm" : "")}
          src={m.src}
          alt={`3D model of ${assetId}`}
          camera-controls=""
          camera-orbit={m.orbit}
          shadow-intensity="0.8"
          exposure="1.05"
          interaction-prompt="none"
          touch-action="pan-y"
          loading="eager"
          ref={viewer}
        >
          <div slot="progress-bar" />
          {!loaded && <div className="model3d-progress">Loading 3D model…</div>}
          {shown.map(([k, s, p]) => {
            const c = COLOUR[p.status] || "#6B7280"
            return (
              <button key={k} slot={`hotspot-${k}`} data-position={s.pos} className="model3d-spot"
                style={{ "--spot": c }} title={`${s.label}: ${p.score ?? "?"} / 100, ${WORD[p.status] || "no data"}`}>
                <i />{s.label} <b>{p.score ?? "–"}</b>
              </button>
            )
          })}
        </model-viewer>
      )}
      <div className="model3d-foot">
        <span>Marker colour = the part's status from the model ({Object.entries(WORD).map(([k, w]) => <span key={k}><i style={{ background: COLOUR[k] }} />{w} </span>)}). {m.note}</span>
        <span>3D model: <a href={m.credit.url} target="_blank" rel="noreferrer">“{m.credit.title}”</a> by {m.credit.author}, <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a>.</span>
      </div>
    </div>
  )
}

export default Model3D
