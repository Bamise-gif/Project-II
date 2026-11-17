import { useEffect, useRef, useState } from "react"
import { Send } from "lucide-react"
import { AttachmentPicker, AttachmentView } from "./Attachments"

const API = "http://localhost:3000"
const ROLE_LABEL = { student: "Student", technician: "Technician", admin: "Admin", manager: "Manager", executive: "Executive" }

function when(t) {
  if (!t) return ""
  const d = new Date(t.replace(" ", "T") + "Z")   // stored as UTC
  return d.toLocaleString([], { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })
}

// One conversation (PRD "Messaging"): a report's or a work order's thread. Refreshes every few seconds.
function MessageThread({ type, id, currentUser, height = 360 }) {
  const [thread, setThread] = useState(null)
  const [error, setError] = useState(null)
  const [text, setText] = useState("")
  const [sending, setSending] = useState(false)
  const [attachment, setAttachment] = useState(null)   // photo or voice note waiting to be sent
  const listRef = useRef(null)
  const lastCount = useRef(0)

  useEffect(() => {
    let cancelled = false
    lastCount.current = 0
    function load() {
      fetch(`${API}/api/messages/${type}/${id}`)
        .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error); return d }))
        .then((d) => { if (!cancelled) { setThread(d); setError(null) } })
        .catch((e) => { if (!cancelled) setError(e.message || "Could not load the conversation") })
    }
    load()
    const t = setInterval(load, 4000)
    return () => { cancelled = true; clearInterval(t) }
  }, [type, id])

  // keep the newest message in view when new ones arrive
  useEffect(() => {
    const n = thread?.messages?.length || 0
    if (n !== lastCount.current && listRef.current) listRef.current.scrollTop = listRef.current.scrollHeight
    lastCount.current = n
  }, [thread])

  function send(e) {
    e.preventDefault()
    const body = text.trim()
    if (!body && !attachment) return
    setSending(true)
    fetch(`${API}/api/messages/${type}/${id}`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ body, attachment: attachment?.dataUrl || null }) })
      .then((r) => r.json().then((d) => { if (!r.ok) throw new Error(d.error); return d }))
      .then((m) => { setThread((t) => ({ ...t, messages: [...(t?.messages || []), m] })); setText(""); setAttachment(null) })
      .catch((e) => setError(e.message))
      .finally(() => setSending(false))
  }

  if (error && !thread) return <div style={{ color: "#DC2626", fontSize: 13 }}>{error}</div>
  if (!thread) return <div style={{ color: "#6B7280", fontSize: 13 }}>Loading conversation…</div>

  return (
    <div className="thread">
      <div className="thread-list" ref={listRef} style={{ maxHeight: height }}>
        {thread.messages.length === 0 && <p className="thread-empty">No messages yet. Start the conversation below.</p>}
        {thread.messages.map((m) => {
          const mine = m.sender_username === currentUser?.username
          return (
            <div key={m.id} className={"thread-msg" + (mine ? " is-mine" : "")}>
              <div className="thread-meta">
                <b>{mine ? "You" : (m.sender_name || m.sender_username)}</b>
                <span className={"thread-role role-" + m.sender_role}>{ROLE_LABEL[m.sender_role] || m.sender_role}</span>
                <span>{when(m.created_at)}</span>
              </div>
              {m.body && <div className="thread-body">{m.body}</div>}
              <AttachmentView url={m.attachment_url} type={m.attachment_type} />
            </div>
          )
        })}
      </div>
      {thread.can_write ? (
        <form onSubmit={send}>
          <div className="thread-compose">
            <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Write a message…" maxLength={2000} />
            <button className="btn btn-primary btn-sm" disabled={sending || (!text.trim() && !attachment)}><Send size={14} style={{ marginRight: 5 }} />{sending ? "Sending…" : "Send"}</button>
          </div>
          <AttachmentPicker value={attachment} onChange={setAttachment} disabled={sending} />
        </form>
      ) : (
        <p className="thread-readonly">You can read this conversation. Only the technicians {thread.type === "report" ? "and the student who reported it " : ""}write here.</p>
      )}
      {error && thread && <div style={{ color: "#DC2626", fontSize: 12, marginTop: 6 }}>{error}</div>}
    </div>
  )
}

export default MessageThread
