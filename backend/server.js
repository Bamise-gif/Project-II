const express = require("express")
const cors = require("cors")
const bcrypt = require("bcryptjs")
const db = require("./db")

const jwt = require("jsonwebtoken")

const app = express()
app.use(cors())
app.use(express.json())

// ---------------- accounts and roles (PRD "Sign-up and login") ----------------
const JWT_SECRET = process.env.JWT_SECRET || "campuspulse_secret_key_2025"
const STAFF_ROLES = ["admin", "manager", "technician", "executive"]

function publicUser(u) {
  return { id: u.id, username: u.username, full_name: u.full_name, email: u.email, role: u.role,
           staff_id: u.staff_id, matric_no: u.matric_no, status: u.status, created_at: u.created_at, approved_by: u.approved_by }
}

function signToken(u) {
  return jwt.sign({ id: u.id, username: u.username, role: u.role }, JWT_SECRET, { expiresIn: "24h" })
}

// Reads "Authorization: Bearer <token>". Puts the user on req.user, or answers 401 / 403.
function requireRole(...roles) {
  return (req, res, next) => {
    const header = req.headers.authorization || ""
    const token = header.startsWith("Bearer ") ? header.slice(7) : null
    if (!token) return res.status(401).json({ error: "Please log in first" })
    let claims
    try { claims = jwt.verify(token, JWT_SECRET) } catch (e) {
      return res.status(401).json({ error: "Your session has expired. Please log in again." })
    }
    const user = db.prepare("SELECT * FROM users WHERE username = ?").get(claims.username)
    if (!user || user.status !== "active") return res.status(401).json({ error: "This account is not active" })
    if (roles.length && !roles.includes(user.role)) {
      return res.status(403).json({ error: `This action needs one of these roles: ${roles.join(", ")}` })
    }
    req.user = user
    next()
  }
}

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/

// New account request. Every new account waits for an admin to approve it.
function signup(req, res, forcedRole) {
  const b = req.body || {}
  const role = forcedRole || String(b.role || "").toLowerCase()
  const full_name = String(b.full_name || "").trim()
  const email = String(b.email || "").trim().toLowerCase()
  const password = String(b.password || "")
  const staff_id = String(b.staff_id || "").trim().toUpperCase() || null
  const matric_no = String(b.matric_no || "").trim().toUpperCase() || null
  if (!["student", "technician", "admin"].includes(role)) return res.status(400).json({ error: "Choose Student, Technician or Admin" })
  if (full_name.length < 3) return res.status(400).json({ error: "Enter your full name" })
  if (!EMAIL_RE.test(email)) return res.status(400).json({ error: "Enter a valid email address" })
  if (password.length < 8) return res.status(400).json({ error: "Use a password with at least 8 characters" })
  if (role === "student" && !matric_no) return res.status(400).json({ error: "Students need a matric number" })
  if (role !== "student" && !staff_id) return res.status(400).json({ error: "Staff need a staff ID" })
  const username = role === "student" ? matric_no : staff_id   // what the person types to sign in (email also works)
  try {
    const result = db.prepare(
      `INSERT INTO users (username, password_hash, role, full_name, email, staff_id, matric_no, status, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', datetime('now'))`
    ).run(username, bcrypt.hashSync(password, 10), role, full_name, email,
          role === "student" ? null : staff_id, role === "student" ? matric_no : null)
    return res.status(201).json({ id: result.lastInsertRowid, status: "pending",
      message: "Request sent. An administrator must approve your account before you can sign in." })
  } catch (error) {
    if (String(error.code).startsWith("SQLITE_CONSTRAINT")) {
      return res.status(409).json({ error: "An account with that email, staff ID or matric number already exists" })
    }
    return res.status(500).json({ error: "The account could not be created" })
  }
}

app.post("/api/signup", (req, res) => signup(req, res))

// Who is logged in (used to restore a session after a page refresh)
app.get("/api/me", requireRole(), (req, res) => res.json(publicUser(req.user)))

// Admin: every account, newest first; pending requests are what needs action
app.get("/api/users", requireRole("admin"), (req, res) => {
  res.json(db.prepare("SELECT * FROM users ORDER BY (status = 'pending') DESC, id DESC").all().map(publicUser))
})

// Admin: approve or reject a request, or change a role
app.patch("/api/users/:id", requireRole("admin"), (req, res) => {
  const target = db.prepare("SELECT * FROM users WHERE id = ?").get(req.params.id)
  if (!target) return res.status(404).json({ error: "No such user" })
  const status = req.body?.status
  const role = req.body?.role
  if (status && !["active", "rejected", "pending"].includes(status)) return res.status(400).json({ error: "Unknown status" })
  if (role && !["student", "technician", "admin", "manager", "executive", "reporter"].includes(role)) return res.status(400).json({ error: "Unknown role" })
  if (target.id === req.user.id && (status && status !== "active" || role && role !== "admin")) {
    return res.status(400).json({ error: "You cannot remove your own admin access" })
  }
  db.prepare("UPDATE users SET status = COALESCE(?, status), role = COALESCE(?, role), approved_by = CASE WHEN ? = 'active' THEN ? ELSE approved_by END WHERE id = ?")
    .run(status || null, role || null, status || null, req.user.username, target.id)
  res.json(publicUser(db.prepare("SELECT * FROM users WHERE id = ?").get(target.id)))
})

const MODEL_SERVICE = process.env.MODEL_SERVICE_URL || "http://127.0.0.1:5000"  // 127.0.0.1, not localhost: avoids a slow IPv6 attempt on Windows
const MODEL_TIMEOUT_MS = 900

// Ask the generator model service. It is the only place health is computed, so every
// endpoint reports the same score. Fails fast with a clear message if the service is down.
async function modelService(pathname, options = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), MODEL_TIMEOUT_MS)
  try {
    const response = await fetch(MODEL_SERVICE + pathname, { ...options, signal: controller.signal })
    const body = await response.json().catch(() => ({}))
    if (!response.ok) {
      return { ok: false, status: 502, body: { error: "Generator model service returned an error", details: body.error || response.statusText } }
    }
    return { ok: true, status: 200, body }
  } catch (error) {
    const timedOut = error.name === "AbortError"
    return {
      ok: false,
      status: 503,
      body: {
        error: timedOut ? "Generator model service did not answer in time" : "Generator model service is down",
        details: timedOut ? `No answer within ${MODEL_TIMEOUT_MS} ms` : "Start it with: python ml/serve_generator.py (port 5000)"
      }
    }
  }
}

// PUMP-001, AC-001 and FAN-001 have their own model service (port 5001, python ml/serve_assets.py).
// Same response shape as the generator; the generator routes above and below are unchanged.
const ASSET_SERVICE = process.env.ASSET_SERVICE_URL || "http://127.0.0.1:5001"
async function assetService(pathname, options = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), MODEL_TIMEOUT_MS)
  try {
    const response = await fetch(ASSET_SERVICE + pathname, { ...options, signal: controller.signal })
    const body = await response.json().catch(() => ({}))
    if (!response.ok) return { ok: false, status: response.status === 404 ? 404 : 502, body: { error: body.error || "Asset model service returned an error" } }
    return { ok: true, status: 200, body }
  } catch (error) {
    const timedOut = error.name === "AbortError"
    return { ok: false, status: 503, body: {
      error: timedOut ? "Asset model service did not answer in time" : "Asset model service is down",
      details: timedOut ? `No answer within ${MODEL_TIMEOUT_MS} ms` : "Start it with: python ml/serve_assets.py (port 5001)" } }
  } finally {
    clearTimeout(timer)
  }
}

app.get("/api/assets", async (req, res) => {
  const result = await assetService("/assets")
  return res.status(result.status).json(result.body)
})
app.get("/api/assets/:id/health", async (req, res) => {
  const result = await assetService(`/asset/${encodeURIComponent(req.params.id)}/state`)
  return res.status(result.status).json(result.body)
})
app.get("/api/assets/:id/trend", async (req, res) => {
  const n = Math.max(1, Math.min(500, parseInt(req.query.n, 10) || 36))
  const result = await assetService(`/asset/${encodeURIComponent(req.params.id)}/trend?n=${n}`)
  return res.status(result.status).json(result.body)
})
app.get("/api/assets/:id/demo", async (req, res) => {
  const result = await assetService(`/asset/${encodeURIComponent(req.params.id)}/demo`)
  return res.status(result.status).json(result.body)
})
app.post("/api/assets/:id/demo/fault", requireRole("admin"), async (req, res) => {
  const result = await assetService(`/asset/${encodeURIComponent(req.params.id)}/demo/fault`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fault: req.body?.fault, command: req.body?.command || "start" })
  })
  return res.status(result.status).json(result.body)
})

// Live (real) readings as CSV for GEN-001 (vibration) and PUMP-001 (vibration + temperature).
// The CSV is the request body; ?filename=<name>&replace=1 to drop earlier live readings.
app.get("/api/assets/:id/live", async (req, res) => {
  const result = await assetService(`/asset/${encodeURIComponent(req.params.id)}/live`)
  return res.status(result.status).json(result.body)
})
app.post("/api/assets/:id/live/upload", requireRole("admin", "manager", "technician"), express.text({ type: "*/*", limit: "60mb" }), async (req, res) => {
  const qs = new URLSearchParams({ filename: req.query.filename || "uploaded.csv", replace: req.query.replace === "1" ? "1" : "0" })
  try {
    const response = await fetch(`${ASSET_SERVICE}/asset/${encodeURIComponent(req.params.id)}/live/upload?${qs}`, {
      method: "POST", headers: { "Content-Type": "text/csv" }, body: req.body, signal: AbortSignal.timeout(60000)
    })
    const body = await response.json().catch(() => ({ error: "Asset model service sent an unreadable answer" }))
    return res.status(response.status).json(body)
  } catch (error) {
    return res.status(503).json({ error: "Asset model service is down or did not answer within 60 s", details: "Start it with: python ml/serve_assets.py (port 5001)" })
  }
})
app.post("/api/assets/:id/live/mode", requireRole("admin", "manager", "technician"), async (req, res) => {
  const result = await assetService(`/asset/${encodeURIComponent(req.params.id)}/live/mode`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ mode: req.body?.mode })
  })
  return res.status(result.status === 502 ? 400 : result.status).json(result.body)
})
app.delete("/api/assets/:id/live", requireRole("admin", "manager", "technician"), async (req, res) => {
  const result = await assetService(`/asset/${encodeURIComponent(req.params.id)}/live`, { method: "DELETE" })
  return res.status(result.status).json(result.body)
})

// GET reports: students see only their own, staff see all
app.get("/api/reports", requireRole(), (req, res) => {
  const reports = req.user.role === "student"
    ? db.prepare("SELECT * FROM reports WHERE reporter_username = ? ORDER BY id DESC").all(req.user.username)
    : db.prepare("SELECT * FROM reports ORDER BY id DESC").all()
  res.json(reports)
})

// POST a new report (a student "Connect To Technician" opens one; its message thread starts with the description)
app.post("/api/reports", requireRole(), (req, res) => {
  const location = String(req.body?.location || "").trim()
  const description = String(req.body?.description || "").trim()
  const category = String(req.body?.category || "Other")
  const urgency = String(req.body?.urgency || "Soon")
  if (!location || description.length < 5) return res.status(400).json({ error: "Say where the problem is and describe it" })
  const name = req.user.full_name || req.user.username
  const result = db.prepare(
    "INSERT INTO reports (location, category, description, urgency, status, reporter_username, reporter_name) VALUES (?, ?, ?, ?, 'Pending', ?, ?)"
  ).run(location, category, description, urgency, req.user.username, name)
  db.prepare("INSERT INTO messages (thread_type, thread_id, sender_username, sender_name, sender_role, body) VALUES ('report', ?, ?, ?, ?, ?)")
    .run(result.lastInsertRowid, req.user.username, name, req.user.role, description)
  res.status(201).json({ id: result.lastInsertRowid })
})

// Technicians and admins move a report along: Pending -> In Progress -> Resolved
app.patch("/api/reports/:id", requireRole("technician", "admin", "manager"), (req, res) => {
  const status = req.body?.status
  if (!["Pending", "In Progress", "Resolved"].includes(status)) return res.status(400).json({ error: "Unknown status" })
  db.prepare("UPDATE reports SET status = ? WHERE id = ?").run(status, req.params.id)
  res.json({ success: true })
})

// ---------------- messaging (PRD "Messaging"): a thread on each report or work order ----------------
// Student: own report threads (read + write). Technician: any report or work order thread (read + write).
// Admin / manager / executive: read all threads.
function threadAccess(user, type, id) {
  if (type === "report") {
    const report = db.prepare("SELECT * FROM reports WHERE id = ?").get(id)
    if (!report) return { error: 404 }
    const title = `${report.category || "Report"} · ${report.location}`
    if (user.role === "student") {
      return report.reporter_username === user.username ? { read: true, write: true, title, item: report } : { error: 403 }
    }
    return { read: true, write: user.role === "technician", title, item: report }
  }
  if (type === "workorder") {
    const order = db.prepare("SELECT * FROM work_orders WHERE id = ?").get(id)
    if (!order) return { error: 404 }
    if (user.role === "student") return { error: 403 }
    return { read: true, write: user.role === "technician", title: `Work order #${order.id} · ${order.asset}`, item: order }
  }
  return { error: 404 }
}

app.get("/api/messages/:type/:id", requireRole(), (req, res) => {
  const access = threadAccess(req.user, req.params.type, Number(req.params.id))
  if (access.error) return res.status(access.error).json({ error: access.error === 403 ? "You cannot see this conversation" : "No such conversation" })
  const messages = db.prepare("SELECT id, sender_username, sender_name, sender_role, body, created_at FROM messages WHERE thread_type = ? AND thread_id = ? ORDER BY id").all(req.params.type, Number(req.params.id))
  res.json({ type: req.params.type, id: Number(req.params.id), title: access.title, can_write: access.write, item: access.item, messages })
})

app.post("/api/messages/:type/:id", requireRole(), (req, res) => {
  const access = threadAccess(req.user, req.params.type, Number(req.params.id))
  if (access.error) return res.status(access.error).json({ error: access.error === 403 ? "You cannot see this conversation" : "No such conversation" })
  if (!access.write) return res.status(403).json({ error: "Your role can read this conversation but not write in it" })
  const body = String(req.body?.body || "").trim()
  if (!body) return res.status(400).json({ error: "Write a message first" })
  if (body.length > 2000) return res.status(400).json({ error: "Keep messages under 2,000 characters" })
  const r = db.prepare("INSERT INTO messages (thread_type, thread_id, sender_username, sender_name, sender_role, body) VALUES (?, ?, ?, ?, ?, ?)")
    .run(req.params.type, Number(req.params.id), req.user.username, req.user.full_name || req.user.username, req.user.role, body)
  res.status(201).json(db.prepare("SELECT id, sender_username, sender_name, sender_role, body, created_at FROM messages WHERE id = ?").get(r.lastInsertRowid))
})

// Inbox: the threads this person can see, newest activity first
app.get("/api/threads", requireRole(), (req, res) => {
  const last = db.prepare("SELECT body, sender_name, sender_role, created_at, (SELECT COUNT(*) FROM messages m2 WHERE m2.thread_type = ? AND m2.thread_id = ?) AS count FROM messages WHERE thread_type = ? AND thread_id = ? ORDER BY id DESC LIMIT 1")
  const reports = req.user.role === "student"
    ? db.prepare("SELECT * FROM reports WHERE reporter_username = ? ORDER BY id DESC").all(req.user.username)
    : db.prepare("SELECT * FROM reports ORDER BY id DESC").all()
  const threads = reports.map((r) => ({ type: "report", id: r.id, title: `${r.category || "Report"} · ${r.location}`, status: r.status,
    from: r.reporter_name || r.reporter_username, last: last.get("report", r.id, "report", r.id) || null }))
  if (req.user.role !== "student") {
    db.prepare("SELECT DISTINCT thread_id FROM messages WHERE thread_type = 'workorder'").all().forEach(({ thread_id }) => {
      const o = db.prepare("SELECT * FROM work_orders WHERE id = ?").get(thread_id)
      if (o) threads.push({ type: "workorder", id: o.id, title: `Work order #${o.id} · ${o.asset}`, status: o.status, from: null, last: last.get("workorder", o.id, "workorder", o.id) })
    })
  }
  threads.sort((a, b) => String(b.last?.created_at || "").localeCompare(String(a.last?.created_at || "")))
  res.json(threads)
})

app.get("/api/buildings", (req, res) => {
  const buildings = db.prepare("SELECT * FROM buildings").all()
  res.json(buildings)
})

// GET all work orders
app.get("/api/workorders", requireRole(...STAFF_ROLES), (req, res) => {
  const orders = db.prepare("SELECT * FROM work_orders ORDER BY id DESC").all()
  res.json(orders)
})

// POST a new work order
app.post("/api/workorders", requireRole("admin", "manager", "technician"), (req, res) => {
  const { asset, detail, priority, due_date } = req.body
  const result = db.prepare(
    "INSERT INTO work_orders (asset, detail, status, priority, due_date) VALUES (?, ?, ?, ?, ?)"
  ).run(asset, detail, "Pending", priority || "Medium", due_date || null)
  res.json({ id: result.lastInsertRowid })
})

app.post("/api/predict", async (req, res) => {
  const result = await modelService("/predict", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...req.body, data_origin: req.body?.data_origin || "simulated" })
  })
  return res.status(result.status).json({ data_origin: req.body?.data_origin || "simulated", ...result.body })
})

// Latest GEN-001 readings with the model's expected values
app.get("/api/generator/latest", async (req, res) => {
  const result = await modelService("/generator/state")
  if (!result.ok) return res.status(result.status).json(result.body)
  const s = result.body
  return res.json({ data_origin: s.data_origin, asset: s.asset, time: s.time, readings: s.readings, expected: s.expected })
})

// GEN-001 health, exactly as computed by the model service
app.get("/api/generator/health", async (req, res) => {
  const result = await modelService("/generator/state")
  return res.status(result.status).json(result.body)
})

// Recent GEN-001 history for the live actual-versus-expected chart
app.get("/api/generator/trend", async (req, res) => {
  const n = Math.max(1, Math.min(500, parseInt(req.query.n, 10) || 60))
  const result = await modelService(`/generator/trend?n=${n}`)
  return res.status(result.status).json(result.body)
})

// Fault-injection demo (PRD): which faults can be injected, and whether a demo is running
app.get("/api/demo", async (req, res) => {
  const result = await modelService("/demo")
  return res.status(result.status).json(result.body)
})

// Start a chosen fault, or reset to healthy: { fault, command: "start" | "reset" }
// Admins only: checked here from the login token, not just hidden in the UI.
app.post("/api/demo/fault", requireRole("admin"), async (req, res) => {
  const result = await modelService("/demo/fault", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fault: req.body?.fault, command: req.body?.command || "start" })
  })
  return res.status(result.status).json(result.body)
})

// GET settings
app.get("/api/settings", (req, res) => {
  const settings = db.prepare("SELECT * FROM settings WHERE id = 1").get()
  res.json(settings)
})

// PATCH settings
app.patch("/api/settings", requireRole("admin", "manager"), (req, res) => {
  const { alert_threshold, refresh_interval, email_notifs, push_notifs, auto_work_order, max_temperature, max_vibration, max_current } = req.body
  db.prepare(`
    UPDATE settings SET
      alert_threshold = ?,
      refresh_interval = ?,
      email_notifs = ?,
      push_notifs = ?,
      auto_work_order = ?,
      max_temperature = ?,
      max_vibration = ?,
      max_current = ?
    WHERE id = 1
  `).run(alert_threshold, refresh_interval, email_notifs ? 1 : 0, push_notifs ? 1 : 0, auto_work_order ? 1 : 0, max_temperature, max_vibration, max_current)
  res.json({ success: true })
})

// PATCH work order status
app.patch("/api/workorders/:id", requireRole("admin", "manager", "technician"), (req, res) => {
  const { status, outcome } = req.body
  db.prepare("UPDATE work_orders SET status = ?, outcome = ? WHERE id = ?").run(status, outcome, req.params.id)
  res.json({ success: true })
})

// Older student sign-up address, kept so nothing that still calls it breaks: same rules as /api/signup
app.post("/api/students/register", (req, res) => signup(req, res, "student"))

// POST login: username, email, staff ID or matric number + password. Only approved (active) accounts get in.
app.post("/api/login", (req, res) => {
  const id = String(req.body?.username || req.body?.identifier || "").trim()
  const password = String(req.body?.password || "")
  const user = db.prepare(
    "SELECT * FROM users WHERE username = ? OR lower(email) = lower(?) OR upper(staff_id) = upper(?) OR upper(matric_no) = upper(?)"
  ).get(id, id, id, id)
  if (!user || !bcrypt.compareSync(password, user.password_hash)) {
    return res.status(401).json({ error: "Wrong sign-in details or password" })
  }
  if (user.status === "pending") {
    return res.status(403).json({ error: "Your account is waiting for an administrator to approve it" })
  }
  if (user.status === "rejected") {
    return res.status(403).json({ error: "This account request was not approved. Contact the facilities office." })
  }
  return res.json({ ...publicUser(user), token: signToken(user) })
})

// GET report download
app.get("/api/reports/download/:type", (req, res) => {
  const type = req.params.type
  let csv = ""
  let filename = ""
  if (type === "maintenance") {
    filename = "maintenance_report.csv"
    csv = "ID,Asset,Detail,Status,Priority,Due Date,Outcome\n"
    const orders = db.prepare("SELECT * FROM work_orders ORDER BY id DESC").all()
    orders.forEach((o) => {
      csv += [o.id, o.asset, o.detail, o.status, o.priority || "Medium", o.due_date || "TBD", o.outcome || ""].join(",") + "\n"
    })
  } else if (type === "performance") {
    filename = "performance_report.csv"
    csv = "ID,Location,Category,Description,Urgency,Status,Created At\n"
    const reports = db.prepare("SELECT * FROM reports ORDER BY id DESC").all()
    reports.forEach((r) => {
      csv += [r.id, r.location, r.category, r.description, r.urgency, r.status, r.created_at].join(",") + "\n"
    })
  } else {
    filename = "alerts_report.csv"
    csv = "ID,Asset,Detail,Status,Created At\n"
    const orders = db.prepare("SELECT * FROM work_orders ORDER BY id DESC").all()
    orders.forEach((o) => {
      csv += [o.id, o.asset, o.detail, o.status, o.created_at].join(",") + "\n"
    })
  }
  res.setHeader("Content-Type", "text/csv")
  res.setHeader("Content-Disposition", "attachment; filename=" + filename)
  res.send(csv)
})

// GET latest sensor reading per equipment
app.get("/api/sensors/latest", (req, res) => {
  const equipment = ["FC-001", "GEN-001", "PUMP-001", "AC-001", "LIFT-001"]
  const results = equipment.map((id) => {
    const row = db.prepare(
      "SELECT * FROM sensor_readings WHERE equipment_id = ? ORDER BY timestamp DESC LIMIT 1"
    ).get(id)
    return row
  }).filter(Boolean)
  res.json(results)
})

// GET aggregated trend data for one equipment
app.get("/api/sensors/trend/:equipment_id", (req, res) => {
  const { equipment_id } = req.params
  const hours = parseInt(req.query.hours) || 24
  const latestRow = db.prepare("SELECT MAX(timestamp) as latest FROM sensor_readings WHERE equipment_id = ?").get(equipment_id)
  if (!latestRow || !latestRow.latest) return res.json([])
  const latest = latestRow.latest
  const rows = db.prepare(`
    SELECT
      strftime('%Y-%m-%dT%H:00:00', timestamp) as hour,
      ROUND(AVG(temperature), 1) as temperature,
      ROUND(AVG(vibration), 3) as vibration,
      ROUND(AVG(current_draw), 2) as current_draw,
      COUNT(*) as reading_count
    FROM sensor_readings
    WHERE equipment_id = ?
      AND timestamp >= datetime(?, '-' || ? || ' hours')
      AND timestamp <= ?
    GROUP BY strftime('%Y-%m-%dT%H:00:00', timestamp)
    ORDER BY hour ASC
  `).all(equipment_id, latest, hours, latest)
  res.json(rows)
})

// GET aggregated trend for ALL equipment
app.get("/api/sensors/trend-all", (req, res) => {
  const hours = parseInt(req.query.hours) || 1
  const equipment = ["FC-001", "GEN-001", "PUMP-001", "AC-001", "LIFT-001"]
  const latestRow = db.prepare("SELECT MAX(timestamp) as latest FROM sensor_readings").get()
  if (!latestRow || !latestRow.latest) return res.json([])
  const latest = latestRow.latest
  const timePoints = db.prepare(`
    SELECT DISTINCT strftime('%Y-%m-%dT%H:%M:00', timestamp) as minute
    FROM sensor_readings
    WHERE timestamp >= datetime(?, '-' || ? || ' hours')
      AND timestamp <= ?
    ORDER BY minute ASC
    LIMIT 60
  `).all(latest, hours, latest).map((r) => r.minute)
  const result = timePoints.map((tp) => {
    const point = { time: tp.substring(11, 16) }
    equipment.forEach((id) => {
      const row = db.prepare(`
        SELECT
          ROUND(AVG(temperature), 1) as temperature,
          ROUND(AVG(vibration), 3) as vibration,
          ROUND(AVG(current_draw), 2) as current_draw
        FROM sensor_readings
        WHERE equipment_id = ?
          AND timestamp >= datetime(?, '-30 minutes')
          AND timestamp <= datetime(?, '+30 minutes')
      `).get(id, tp, tp)
      if (row) {
        point[id + "_temp"] = row.temperature
        point[id + "_vib"] = row.vibration
        point[id + "_current"] = row.current_draw
      }
    })
    return point
  })
  res.json(result)
})

// ---------------- work orders from serious alerts (PRD nice-to-have) ----------------
// Every 15 s, when "Auto work order" is switched on in Settings: any monitored machine that is critical
// with an alert gets one High-priority work order. The tag [auto:<machine>:<alert>] stops duplicates
// while that order is still open. Demo (injected) faults are marked as such.
const AUTO_ASSETS = { "GEN-001": "Main Generator", "PUMP-001": "Water Pump", "AC-001": "Server AC", "FAN-001": "Ceiling Fans" }

async function autoWorkOrders() {
  const settings = db.prepare("SELECT auto_work_order FROM settings WHERE id = 1").get()
  if (!settings || settings.auto_work_order !== 1) return
  for (const [id, name] of Object.entries(AUTO_ASSETS)) {
    const result = id === "GEN-001" ? await modelService("/generator/state") : await assetService(`/asset/${id}/state`)
    const s = result.ok ? result.body : null
    if (!s || !s.alert || s.status !== "critical") continue
    const tag = `[auto:${id}:${s.alert}]`
    const open = db.prepare("SELECT id FROM work_orders WHERE status != 'Done' AND detail LIKE ?").get(`%${tag}%`)
    if (open) continue
    const demo = s.mode === "demo" || s.demo ? " (DEMO: injected fault)" : ""
    const detail = `Raised automatically${demo}: ${s.reason} · health ${s.health_score ?? "—"} · reading of ${String(s.time || "").replace("T", " ")} ${tag}`
    const r = db.prepare("INSERT INTO work_orders (asset, detail, status, priority, due_date) VALUES (?, ?, 'Pending', 'High', NULL)").run(name, detail)
    console.log(`auto work order #${r.lastInsertRowid} for ${id}: ${s.alert}${demo}`)
  }
}
setInterval(() => { autoWorkOrders().catch((e) => console.log("auto work order check failed:", e.message)) }, 15000)

app.listen(3000, () => {
  console.log("Server running on http://localhost:3000")
})