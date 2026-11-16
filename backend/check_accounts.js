// Checks the account rules end to end against the running backend (port 3000).
// Run in the VS Code terminal:  cd backend; node check_accounts.js
// Creates two test requests (a student and a technician) with unique IDs, approves one, rejects the other.
const API = "http://127.0.0.1:3000"
const stamp = Date.now().toString().slice(-6)
let failures = 0

async function call(method, path, body, token) {
  const r = await fetch(API + path, {
    method,
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  })
  let data = null
  try { data = await r.json() } catch {}
  return { status: r.status, data }
}

function check(label, cond, extra = "") {
  console.log(`${cond ? "PASS" : "FAIL"}  ${label}${extra ? "  (" + extra + ")" : ""}`)
  if (!cond) failures++
}

;(async () => {
  const student = { role: "student", full_name: "Test Student", email: `student${stamp}@aaua.edu.ng`, matric_no: `AAUA/TEST/${stamp}`, password: "testpass123" }
  const tech = { role: "technician", full_name: "Test Technician", email: `tech${stamp}@aaua.edu.ng`, staff_id: `STF${stamp}`, password: "testpass123" }

  let r = await call("POST", "/api/signup", { ...student, matric_no: "" })
  check("student without matric number is refused", r.status === 400, r.data?.error)
  r = await call("POST", "/api/signup", { ...tech, email: "not-an-email" })
  check("bad email is refused", r.status === 400, r.data?.error)
  r = await call("POST", "/api/signup", student)
  check("student sign-up accepted as pending", r.status === 201 && r.data?.status === "pending", r.data?.message)
  r = await call("POST", "/api/signup", student)
  check("same matric number twice is refused", r.status === 409, r.data?.error)
  r = await call("POST", "/api/signup", tech)
  check("technician sign-up accepted as pending", r.status === 201)

  r = await call("POST", "/api/login", { username: student.matric_no, password: student.password })
  check("pending student cannot log in", r.status === 403, r.data?.error)

  r = await call("GET", "/api/users")
  check("user list needs a login", r.status === 401)
  r = await call("POST", "/api/login", { username: "tech1", password: "tech123" })
  r = await call("GET", "/api/users", null, r.data?.token)
  check("technician cannot see the user list", r.status === 403, r.data?.error)

  r = await call("POST", "/api/login", { username: "admin", password: "admin123" })
  const admin = r.data?.token
  check("admin logs in", r.status === 200 && r.data?.role === "admin")
  r = await call("GET", "/api/users", null, admin)
  const s = r.data?.find((u) => u.email === student.email), t = r.data?.find((u) => u.email === tech.email)
  check("admin sees both pending requests", s?.status === "pending" && t?.status === "pending")
  check("password hashes are never sent", r.data?.every((u) => !("password_hash" in u)))
  r = await call("PATCH", `/api/users/${s.id}`, { status: "active" }, admin)
  check("admin approves the student", r.data?.status === "active" && r.data?.approved_by === "admin")
  r = await call("PATCH", `/api/users/${t.id}`, { status: "rejected" }, admin)
  check("admin rejects the technician", r.data?.status === "rejected")

  r = await call("POST", "/api/login", { username: student.matric_no.toLowerCase(), password: student.password })
  check("approved student logs in with matric number", r.status === 200 && r.data?.role === "student")
  const studentToken = r.data?.token
  r = await call("POST", "/api/login", { username: student.email.toUpperCase(), password: student.password })
  check("approved student logs in with email", r.status === 200)
  r = await call("POST", "/api/login", { username: tech.staff_id, password: tech.password })
  check("rejected technician cannot log in", r.status === 403, r.data?.error)
  r = await call("GET", "/api/me", null, studentToken)
  check("session restore (/api/me) works", r.status === 200 && r.data?.full_name === "Test Student")

  r = await call("PATCH", "/api/workorders/1", { status: "Done", outcome: "x" }, studentToken)
  check("student cannot change work orders", r.status === 403)
  r = await call("POST", "/api/demo/fault", { command: "reset" }, studentToken)
  check("student cannot start or stop the demo", r.status === 403)
  r = await call("POST", "/api/demo/fault", { command: "reset" }, admin)
  check("admin can use the demo", r.status === 200)
  r = await call("GET", "/api/generator/health")
  check("dashboard data still readable", r.status === 200)

  // tidy up: the test student was approved above; disable it so no test account can sign in afterwards
  r = await call("PATCH", `/api/users/${s.id}`, { status: "rejected" }, admin)
  check("test student disabled again after the checks", r.data?.status === "rejected")

  console.log(failures ? `\n${failures} check(s) failed` : "\nall checks passed")
  process.exit(failures ? 1 : 0)
})()
