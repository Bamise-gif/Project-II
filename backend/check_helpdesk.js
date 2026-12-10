// Checks the help-desk extras against the running backend (port 3000):
// alert all technicians, photo and voice attachments, online status of technicians.
// Run in the VS Code terminal:  cd backend; node check_helpdesk.js
// Creates one test student and one test report, and removes the student's access at the end.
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
// a 1 x 1 pixel PNG and a tiny fake voice note
const PHOTO = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
const VOICE = "data:audio/webm;base64," + Buffer.from("fake voice note for the check").toString("base64")

;(async () => {
  for (let i = 0; i < 20; i++) { try { await fetch(API + "/api/settings"); break } catch { await new Promise((r) => setTimeout(r, 1000)) } }
  const admin = (await call("POST", "/api/login", { username: "admin", password: "admin123" })).data?.token
  const tech = (await call("POST", "/api/login", { username: "tech1", password: "tech123" })).data?.token
  let r = await call("POST", "/api/signup", { role: "student", full_name: "Helpdesk Check", email: `hdcheck${stamp}@aaua.edu.ng`, matric_no: `HD/${stamp}`, password: "checkpass123" })
  const student = r.data?.token, studentId = r.data?.id
  check("test student signed in", !!student)

  r = await call("POST", "/api/reports", { location: "Senate Building lift", category: "Lift", description: "Check: someone is stuck in the lift", urgency: "Urgent / safety", alert_all: true, attachment: PHOTO }, student)
  const reportId = r.data?.id
  check("report with 'alert all technicians' and a photo is accepted", r.status === 201 && r.data?.alert_all === 1)
  r = await call("GET", "/api/reports", null, tech)
  check("technicians see the report marked alert_all", r.data?.find((x) => x.id === reportId)?.alert_all === 1)
  r = await call("GET", `/api/messages/report/${reportId}`, null, tech)
  const first = r.data?.messages?.[0]
  check("the first message carries the photo", first?.attachment_type === "image" && /^\/uploads\/[0-9a-f]{32}\.png$/.test(first?.attachment_url || ""), first?.attachment_url)
  const img = await fetch(API + first.attachment_url)
  check("the photo can be opened", img.status === 200 && (img.headers.get("content-type") || "").startsWith("image/png"))

  r = await call("POST", `/api/messages/report/${reportId}`, { body: "", attachment: VOICE }, student)
  check("a voice note alone can be sent", r.status === 201 && r.data?.attachment_type === "audio", r.data?.error)
  r = await call("POST", `/api/messages/report/${reportId}`, { body: "", attachment: "data:application/pdf;base64,AAAA" }, student)
  check("other file types are refused", r.status === 400, r.data?.error)
  r = await call("POST", `/api/messages/report/${reportId}`, { body: "" }, student)
  check("an empty message is refused", r.status === 400)

  r = await call("GET", "/api/technicians", null, admin)
  const t1 = r.data?.find((t) => t.username === "tech1")
  check("technician list says who is online (tech1 was just active)", t1?.online === true, JSON.stringify(t1))
  check("every technician has an online flag", r.data?.every((t) => typeof t.online === "boolean"))

  r = await call("PATCH", `/api/reports/${reportId}`, { status: "Resolved" }, tech)
  check("technician closes the test report", r.status === 200)
  if (studentId) await call("PATCH", `/api/users/${studentId}`, { status: "rejected" }, admin)
  console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed")
  console.log(`(test report #${reportId} was created by this check and is now Resolved)`)
  process.exit(failures ? 1 : 0)
})()
