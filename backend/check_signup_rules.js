// Checks the sign-up and assignment rules against the running backend (port 3000).
// Run in the VS Code terminal:  cd backend; node check_signup_rules.js
// Creates one test student, one staff code and one test technician, then disables them again.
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

;(async () => {
  for (let i = 0; i < 20; i++) { try { await fetch(API + "/api/settings"); break } catch { await new Promise((r) => setTimeout(r, 1000)) } }
  const admin = (await call("POST", "/api/login", { username: "admin", password: "admin123" })).data?.token
  check("admin logs in", !!admin)

  // students: active at once, signed in straight away
  let r = await call("POST", "/api/signup", { role: "student", full_name: "Rule Check Student", email: `rulestu${stamp}@aaua.edu.ng`, matric_no: `RULE/${stamp}`, password: "checkpass123" })
  check("student is active at once and gets a sign-in token", r.status === 201 && r.data?.status === "active" && !!r.data?.token, r.data?.message)
  const studentId = r.data?.id, studentToken = r.data?.token

  // technicians: need a code from the admin
  r = await call("POST", "/api/signup", { role: "technician", full_name: "Rule Check Tech", email: `ruletech${stamp}@aaua.edu.ng`, staff_id: "AAUA/TECH/1999/999", password: "checkpass123" })
  check("technician with a made-up staff ID is refused", r.status === 400, r.data?.error)
  r = await call("POST", "/api/staff-codes", { note: "rule check" }, studentToken)
  check("a student cannot generate staff codes", r.status === 403)
  r = await call("POST", "/api/staff-codes", { note: "rule check" }, admin)
  const code = r.data?.code
  check("admin generates a code in the format AAUA/TECH/<year>/<nnn>", /^AAUA\/TECH\/\d{4}\/\d{3}$/.test(code || ""), code)
  r = await call("POST", "/api/signup", { role: "technician", full_name: "Rule Check Tech", email: `ruletech${stamp}@aaua.edu.ng`, staff_id: code.toLowerCase(), password: "checkpass123" })
  check("technician with the admin's code is active at once", r.status === 201 && r.data?.status === "active" && !!r.data?.token, r.data?.message)
  const techId = r.data?.id, techUser = r.data?.username
  r = await call("POST", "/api/signup", { role: "technician", full_name: "Second Tech", email: `ruletech2${stamp}@aaua.edu.ng`, staff_id: code, password: "checkpass123" })
  check("the same code cannot be used twice", r.status === 409, r.data?.error)
  r = await call("GET", "/api/staff-codes", null, admin)
  check("the code list shows who used the code", r.data?.find((c) => c.code === code)?.used_by === techUser)

  // admins: still need approval
  r = await call("POST", "/api/signup", { role: "admin", full_name: "Rule Check Admin", email: `ruleadm${stamp}@aaua.edu.ng`, staff_id: `ADM${stamp}`, password: "checkpass123" })
  check("an admin request still waits for approval", r.status === 201 && r.data?.status === "pending")
  const adminReqId = r.data?.id

  // assignment
  r = await call("GET", "/api/technicians", null, admin)
  check("the new technician is in the technician list", r.data?.some((t) => t.username === techUser))
  r = await call("POST", "/api/reports", { location: "NLT 450(A)", category: "Ceiling fan", description: "Rule check: fan wobbles", urgency: "Soon" }, studentToken)
  const reportId = r.data?.id
  r = await call("PATCH", `/api/reports/${reportId}/assign`, { technician: techUser }, studentToken)
  check("a student cannot assign technicians", r.status === 403)
  r = await call("PATCH", `/api/reports/${reportId}/assign`, { technician: techUser }, admin)
  check("admin assigns the report to the technician", r.status === 200 && r.data?.assigned_to === techUser)
  r = await call("PATCH", `/api/reports/${reportId}/assign`, { technician: "nobody-here" }, admin)
  check("assigning a non-technician is refused", r.status === 400)
  const workOrders = (await call("GET", "/api/workorders", null, admin)).data
  r = await call("PATCH", `/api/workorders/${workOrders[0].id}/assign`, { technician: techUser }, admin)
  check("admin assigns a work order", r.status === 200)
  r = await call("PATCH", `/api/workorders/${workOrders[0].id}/assign`, { technician: workOrders[0].assigned_to || null }, admin)   // put it back

  // tidy up: disable the test accounts, remove the test report's assignment
  await call("PATCH", `/api/reports/${reportId}/assign`, { technician: null }, admin)
  for (const id of [studentId, techId, adminReqId]) if (id) await call("PATCH", `/api/users/${id}`, { status: "rejected" }, admin)
  console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed")
  console.log(`(test report #${reportId} and staff code ${code} were created by this check)`)
  process.exit(failures ? 1 : 0)
})()
