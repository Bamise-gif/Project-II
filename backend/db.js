const Database = require("better-sqlite3")
const bcrypt = require("bcryptjs")

const db = new Database(require("path").join(__dirname, "campuspulse.db"))  // fixed path: works from any folder

db.exec(`
  CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    location TEXT,
    category TEXT,
    description TEXT,
    urgency TEXT,
    status TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
  )
`)

db.exec(`
  CREATE TABLE IF NOT EXISTS work_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset TEXT,
    detail TEXT,
    status TEXT DEFAULT 'Pending',
    outcome TEXT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
  )
`)

try {
  db.exec("ALTER TABLE work_orders ADD COLUMN outcome TEXT")
} catch (e) {
  // column already exists, ignore
}

try {
  db.exec("ALTER TABLE work_orders ADD COLUMN priority TEXT DEFAULT 'Medium'")
} catch (e) {
  // column already exists, ignore
}

try {
  db.exec("ALTER TABLE work_orders ADD COLUMN due_date TEXT")
} catch (e) {
  // column already exists, ignore
}

db.exec(`
  CREATE TABLE IF NOT EXISTS buildings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    health INTEGER,
    status TEXT
  )
`)

db.exec(`
  CREATE TABLE IF NOT EXISTS equipment (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id TEXT UNIQUE,
    name TEXT,
    location TEXT,
    status TEXT,
    health_score INTEGER,
    category TEXT
  )
`)

db.exec(`
  CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE,
    password_hash TEXT,
    role TEXT
  )
`)

// ---- accounts (PRD "Sign-up and login"): who the person is, how they sign in, and approval status ----
// status: 'pending' (signed up, waiting for an admin), 'active' (can log in), 'rejected'
// Students sign in with a matric number, staff (technician / admin) with a staff ID; email works for everyone.
for (const column of [
  "full_name TEXT",
  "email TEXT",
  "staff_id TEXT",
  "matric_no TEXT",
  "status TEXT DEFAULT 'active'",
  "created_at TEXT",
  "approved_by TEXT",
]) {
  try { db.exec(`ALTER TABLE users ADD COLUMN ${column}`) } catch (e) { /* column already exists */ }
}
db.exec("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users (lower(email)) WHERE email IS NOT NULL")
db.exec("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_staff ON users (upper(staff_id)) WHERE staff_id IS NOT NULL")
db.exec("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_matric ON users (upper(matric_no)) WHERE matric_no IS NOT NULL")
db.exec("UPDATE users SET status = 'active' WHERE status IS NULL")   // accounts made before approvals existed

db.exec(`
  CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY,
    alert_threshold INTEGER DEFAULT 70,
    refresh_interval INTEGER DEFAULT 30,
    email_notifs INTEGER DEFAULT 1,
    push_notifs INTEGER DEFAULT 1,
    auto_work_order INTEGER DEFAULT 0,
    max_temperature REAL DEFAULT 60,
    max_vibration REAL DEFAULT 3.5,
    max_current REAL DEFAULT 15
  )
`)

db.exec(`
  CREATE TABLE IF NOT EXISTS sensor_readings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    equipment_id TEXT,
    timestamp TEXT,
    temperature REAL,
    vibration REAL,
    current_draw REAL,
    status TEXT
  )
`)

try {
  db.exec("CREATE INDEX IF NOT EXISTS idx_sensor_equipment_time ON sensor_readings (equipment_id, timestamp)")
} catch (e) {}

const settingsCount = db.prepare("SELECT COUNT(*) as count FROM settings").get()
if (settingsCount.count === 0) {
  db.prepare("INSERT INTO settings (id) VALUES (1)").run()
}

// ---- technician staff codes: the admin generates one per new technician (format AAUA/TECH/2026/001);
// the technician signs up with it and is active at once. Each code works once.
db.exec(`
  CREATE TABLE IF NOT EXISTS staff_codes (
    code TEXT PRIMARY KEY,
    role TEXT NOT NULL DEFAULT 'technician',
    note TEXT,
    created_by TEXT,
    created_at TEXT DEFAULT (datetime('now')),
    used_by TEXT,
    used_at TEXT,
    revoked INTEGER DEFAULT 0
  )
`)
// ---- assignment: the admin assigns a technician (username) to a report or a work order ----
try { db.exec("ALTER TABLE work_orders ADD COLUMN assigned_to TEXT") } catch (e) { /* exists */ }
try { db.exec("ALTER TABLE reports ADD COLUMN assigned_to TEXT") } catch (e) { /* exists */ }

// ---- messaging (PRD "Messaging"): one thread per report or work order ----
// thread_type: 'report' | 'workorder'; thread_id: the report's or work order's id
db.exec(`
  CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_type TEXT NOT NULL,
    thread_id INTEGER NOT NULL,
    sender_username TEXT NOT NULL,
    sender_name TEXT,
    sender_role TEXT,
    body TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now'))
  )
`)
db.exec("CREATE INDEX IF NOT EXISTS idx_messages_thread ON messages (thread_type, thread_id, id)")
// who filed a report (students may only see their own reports and threads)
try { db.exec("ALTER TABLE reports ADD COLUMN reporter_username TEXT") } catch (e) { /* exists */ }
try { db.exec("ALTER TABLE reports ADD COLUMN reporter_name TEXT") } catch (e) { /* exists */ }
// help desk extras: "alert all technicians" on a report, photo / voice attachments on messages,
// and when each account was last active (shown as online / offline to the admin)
try { db.exec("ALTER TABLE reports ADD COLUMN alert_all INTEGER DEFAULT 0") } catch (e) { /* exists */ }
try { db.exec("ALTER TABLE messages ADD COLUMN attachment_url TEXT") } catch (e) { /* exists */ }
try { db.exec("ALTER TABLE messages ADD COLUMN attachment_type TEXT") } catch (e) { /* exists */ }
try { db.exec("ALTER TABLE users ADD COLUMN last_seen TEXT") } catch (e) { /* exists */ }

// ---- equipment: the five real campus machines (PRD cleanup) ----
// Earlier versions seeded 3 invented buildings and 150 invented machines (boilers, chillers, panels...)
// that do not exist at AAUA and that no screen used. They are removed here and replaced by the real list.
const REAL_EQUIPMENT = [
  ["GEN-001", "Main Generator", "Comp. Sci Annex", "Generator"],
  ["PUMP-001", "Water Pump", "Glass House", "Water Pump"],
  ["AC-001", "Server AC", "Comp. Sci Annex", "Air Conditioner"],
  ["FAN-001", "Ceiling Fans", "NLT 450(A)", "Ceiling Fan"],
  ["LIFT-001", "Elevator", "Senate Building", "Elevator"],
]
const invented = db.prepare(
  "SELECT COUNT(*) as count FROM equipment WHERE category IN ('Boiler','Chiller','Compressor','Electrical Panel','HVAC Unit','Exhaust Fan','AC Unit')"
).get()
if (invented.count > 0) {
  db.prepare("DELETE FROM equipment").run()
  console.log(`Removed ${invented.count}+ invented equipment records.`)
}
const insertReal = db.prepare("INSERT OR IGNORE INTO equipment (equipment_id, name, location, status, health_score, category) VALUES (?, ?, ?, NULL, NULL, ?)")
REAL_EQUIPMENT.forEach(([id, name, location, category]) => insertReal.run(id, name, location, category))
const fakeBuildings = db.prepare(
  "DELETE FROM buildings WHERE name IN ('Hartwell Engineering Hall', 'Linden Residence Tower B', 'Meridian Library')"
).run()
if (fakeBuildings.changes) console.log(`Removed ${fakeBuildings.changes} invented building records.`)

const userCount = db.prepare("SELECT COUNT(*) as count FROM users").get()
if (userCount.count === 0) {
  const insertUser = db.prepare("INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)")
  const accounts = [
    { username: "reporter1", password: "report123", role: "reporter" },
    { username: "manager1", password: "manage123", role: "manager" },
    { username: "tech1", password: "tech123", role: "technician" },
    { username: "exec1", password: "exec123", role: "executive" }
  ]
  accounts.forEach((acc) => {
    const hash = bcrypt.hashSync(acc.password, 10)
    insertUser.run(acc.username, hash, acc.role)
  })
  console.log("Seeded default user accounts.")
}

// There must always be one admin (facility manager with full rights, sees the demo panel).
// Created once with a demo password: change it after the showcase.
const adminCount = db.prepare("SELECT COUNT(*) as count FROM users WHERE role = 'admin'").get()
if (adminCount.count === 0) {
  db.prepare("INSERT OR IGNORE INTO users (username, password_hash, role) VALUES (?, ?, ?)")
    .run("admin", bcrypt.hashSync("admin123", 10), "admin")
  console.log("Created the admin account (username admin). Change its password after the showcase.")
}

module.exports = db