// Checks reports and messaging rules against the running backend (port 3000).
// Run in the VS Code terminal:  cd backend; node check_messaging.js
// Uses the demo accounts admin/admin123 and tech1/tech123, and creates one test student (disabled at the end).
const API = "http://127.0.0.1:3000"
const stamp = Date.now().toString().slice(-6)
let failures = 0

async function call(method, path, body, token) {
  const r = await fetch(API + path, { method, headers: { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}) }, body: body ? JSON.stringify(body) : undefined })
  let data = null
  try { data = await r.json() } catch {}
  return { status: r.status, data }
}
function check(label, cond, extra = "") {
  console.log(`${cond ? "PASS" : "FAIL"}  ${label}${extra ? "  (" + extra + ")" : ""}`)
  if (!cond) failures++
}
const login = async (u, p) => (await call("POST", "/api/login", { username: u, password: p })).data?.token

;(async () => {
  const admin = await login("admin", "admin123")
  const tech = await login("tech1", "tech123")
  check("admin and technician log in", !!admin && !!tech)

  // two students: A reports a problem, B must not see it
  const mk = async (n) => {
    const s = { role: "student", full_name: `Check Student ${n}`, email: `msgcheck${n}${stamp}@aaua.edu.ng`, matric_no: `MSG/${n}/${stamp}`, password: "checkpass123" }
    await call("POST", "/api/signup", s)
    const u = (await call("GET", "/api/users", null, admin)).data.find((x) => x.email === s.email.toLowerCase())
    await call("PATCH", `/api/users/${u.id}`, { status: "active" }, admin)
    return { ...s, id: u.id, token: await login(s.matric_no, s.password) }
  }
  const A = await mk("A"), B = await mk("B")
  check("two test students approved and signed in", !!A.token && !!B.token)

  let r = await call("POST", "/api/reports", { location: "NLT 450(A)", category: "Electrical", description: "Two ceiling fans wobble loudly", urgency: "Soon" })
  check("reporting needs a login", r.status === 401)
  r = await call("POST", "/api/reports", { location: "NLT 450(A)", category: "Electrical", description: "Two ceiling fans wobble loudly", urgency: "Soon" }, A.token)
  const reportId = r.data?.id
  check("student A reports a problem (Connect To Technician)", r.status === 201 && reportId)

  r = await call("GET", `/api/messages/report/${reportId}`, null, A.token)
  check("the report opens a thread with the description as first message", r.data?.messages?.[0]?.body === "Two ceiling fans wobble loudly")
  r = await call("GET", `/api/messages/report/${reportId}`, null, B.token)
  check("student B cannot read A's thread", r.status === 403)
  r = await call("GET", "/api/reports", null, B.token)
  check("student B does not see A's report", Array.isArray(r.data) && !r.data.some((x) => x.id === reportId))

  r = await call("POST", `/api/messages/report/${reportId}`, { body: "On my way to NLT 450(A) at 2 pm." }, tech)
  check("technician replies on the thread", r.status === 201 && r.data?.sender_role === "technician")
  r = await call("POST", `/api/messages/report/${reportId}`, { body: "Thank you, the room is open." }, A.token)
  check("student A answers", r.status === 201)
  r = await call("GET", `/api/messages/report/${reportId}`, null, admin)
  check("admin reads the whole thread (3 messages, with sender and time)", r.data?.messages?.length === 3 && r.data.messages.every((m) => m.sender_name && m.created_at))
  r = await call("POST", `/api/messages/report/${reportId}`, { body: "x" }, admin)
  check("admin can read but not write (PRD)", r.status === 403)

  r = await call("GET", "/api/workorders", null, tech)
  const orderId = r.data?.[0]?.id
  r = await call("POST", `/api/messages/workorder/${orderId}`, { body: "Need a second pair of hands for this one." }, tech)
  check("technician starts a work-order thread", r.status === 201)
  r = await call("GET", `/api/messages/workorder/${orderId}`, null, A.token)
  check("students cannot see work-order threads", r.status === 403)
  r = await call("GET", "/api/threads", null, tech)
  check("technician inbox lists the report and the work-order threads",
    r.data?.some((t) => t.type === "report" && t.id === reportId) && r.data?.some((t) => t.type === "workorder" && t.id === orderId))
  r = await call("PATCH", `/api/reports/${reportId}`, { status: "Resolved" }, tech)
  check("technician marks the report resolved", r.status === 200)
  r = await call("PATCH", `/api/reports/${reportId}`, { status: "Resolved" }, A.token)
  check("student cannot change report status", r.status === 403)

  r = await call("GET", "/api/buildings")
  check("invented buildings removed", Array.isArray(r.data) && r.data.length === 0)

  // tidy up: disable the two test students
  for (const s of [A, B]) await call("PATCH", `/api/users/${s.id}`, { status: "rejected" }, admin)
  console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed")
  process.exit(failures ? 1 : 0)
})()
