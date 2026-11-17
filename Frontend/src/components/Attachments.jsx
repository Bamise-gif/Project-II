import { useEffect, useRef, useState } from "react"
import { Camera, Mic, Square, X } from "lucide-react"

const BACKEND = "http://localhost:3000"
const MAX_SECONDS = 120   // longest voice note

// Photos are shrunk in the browser (longest side 1280 px, JPEG) so they upload fast on mobile data.
function shrinkImage(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => {
      const scale = Math.min(1, 1280 / Math.max(img.width, img.height))
      const canvas = document.createElement("canvas")
      canvas.width = Math.round(img.width * scale)
      canvas.height = Math.round(img.height * scale)
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height)
      URL.revokeObjectURL(url)
      resolve(canvas.toDataURL("image/jpeg", 0.82))
    }
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("That file is not a photo")) }
    img.src = url
  })
}

function blobToDataUrl(blob) {
  return new Promise((resolve) => { const r = new FileReader(); r.onload = () => resolve(r.result); r.readAsDataURL(blob) })
}

// Photo and voice-note buttons. value / onChange: { dataUrl, type: "image" | "audio" } or null.
export function AttachmentPicker({ value, onChange, disabled }) {
  const fileRef = useRef(null)
  const recRef = useRef(null)
  const streamRef = useRef(null)   // the microphone, kept separately (MediaRecorder.stream is read-only)
  const timerRef = useRef(null)
  const [recording, setRecording] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [error, setError] = useState(null)

  useEffect(() => () => { clearInterval(timerRef.current); streamRef.current?.getTracks().forEach((t) => t.stop()) }, [])

  function pickPhoto(e) {
    const file = e.target.files?.[0]
    e.target.value = ""
    if (!file) return
    setError(null)
    shrinkImage(file).then((dataUrl) => onChange({ dataUrl, type: "image" })).catch((err) => setError(err.message))
  }

  async function startRecording() {
    setError(null)
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
      setError("This browser cannot record voice notes")
      return
    }
    let stream
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      setError("Microphone not allowed. Allow it in the browser's address bar and try again.")
      return
    }
    try {
      streamRef.current = stream
      const rec = new MediaRecorder(stream)
      const chunks = []
      rec.ondataavailable = (ev) => { if (ev.data.size) chunks.push(ev.data) }
      rec.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop())
        clearInterval(timerRef.current)
        setRecording(false)
        const blob = new Blob(chunks, { type: (rec.mimeType || "audio/webm").split(";")[0] })
        if (blob.size) onChange({ dataUrl: await blobToDataUrl(blob), type: "audio" })
      }
      recRef.current = rec
      rec.start()
      setSeconds(0)
      setRecording(true)
      timerRef.current = setInterval(() => setSeconds((s) => {
        if (s + 1 >= MAX_SECONDS) rec.state === "recording" && rec.stop()
        return s + 1
      }), 1000)
    } catch (err) {
      stream.getTracks().forEach((t) => t.stop())
      setError("Could not record: " + (err?.message || err))
    }
  }

  function stopRecording() {
    if (recRef.current?.state === "recording") recRef.current.stop()
  }

  return (
    <div className="attach">
      <div className="attach-buttons">
        <input ref={fileRef} type="file" accept="image/*" capture="environment" hidden onChange={pickPhoto} />
        <button type="button" className="btn btn-secondary btn-sm" disabled={disabled || recording} onClick={() => fileRef.current?.click()}>
          <Camera size={14} style={{ marginRight: 5 }} />Photo
        </button>
        {!recording
          ? <button type="button" className="btn btn-secondary btn-sm" disabled={disabled} onClick={startRecording}><Mic size={14} style={{ marginRight: 5 }} />Voice note</button>
          : <button type="button" className="btn btn-sm attach-recording" onClick={stopRecording}><Square size={12} style={{ marginRight: 5 }} />Stop · {seconds}s</button>}
      </div>
      {value && (
        <div className="attach-preview">
          {value.type === "image" ? <img src={value.dataUrl} alt="Photo to send" /> : <audio controls src={value.dataUrl} />}
          <button type="button" className="attach-remove" onClick={() => onChange(null)} aria-label="Remove attachment"><X size={14} /></button>
        </div>
      )}
      {error && <small style={{ color: "#DC2626" }}>{error}</small>}
    </div>
  )
}

// A sent photo or voice note inside a message.
export function AttachmentView({ url, type }) {
  if (!url) return null
  const src = BACKEND + url
  if (type === "image") {
    return <a href={src} target="_blank" rel="noreferrer"><img className="thread-photo" src={src} alt="Attached photo" /></a>
  }
  return <audio className="thread-audio" controls src={src} />
}
