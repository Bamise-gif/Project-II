// Dissertation Part 4: system-testing evidence. Needs the backend (3000), both model services (5000, 5001)
// and Vite (5173) running. Writes ml/reports/dissertation_system.json and docs/screenshots/<width>/<page>.png.
// Passwords are read from backend/db.js seed data / the test student account and are never printed.
//   PLAYWRIGHT_CORE=<path to node_modules/playwright-core> node tests/system_evidence.mjs
import { createRequire } from "node:module"
import { mkdirSync, readFileSync, writeFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..")
const B = "http://127.0.0.1:3000"
const require = createRequire(import.meta.url)
const { chromium } = require(process.env.PLAYWRIGHT_CORE || "playwright-core")

// ---------- accounts (test accounts only) ----------
const seed = readFileSync(join(ROOT, "backend", "db.js"), "utf8")
const pw = (user) => (seed.match(new RegExp(`username: "${user}", password: "([^"]+)"`)) || [])[1]
const ACCOUNTS = {
  admin: ["admin", "admin123"], manager: ["manager1", pw("manager1")], technician: ["tech1", pw("tech1")],
  executive: ["exec1", pw("exec1")], student: ["screencheck@aaua.edu.ng", "checkpass123"],
}
async function login(u, p) {
  const r = await fetch(B + "/api/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ username: u, password: p }) })
  return r.ok ? r.json() : null
}

// ---------- 4.1 role x route ----------
const ALL = ["admin", "manager", "technician", "executive", "student"]
const ROUTES = [ // [method, path, body, intended roles (design: Chapter 3 FR10)]
  ["GET", "/api/reports", null, ALL],
  ["POST", "/api/reports", {}, ALL],                                              // empty body: allowed -> 400, not stored
  ["PATCH", "/api/reports/999999", { status: "Pending" }, ["admin", "manager", "technician"]],
  ["GET", "/api/workorders", null, ["admin", "manager", "technician", "executive"]],
  ["POST", "/api/workorders", { asset: "AUTH-TEST", detail: "auth test", priority: "Low" }, ["admin", "manager", "technician"]],
  ["PATCH", "/api/workorders/999999", { status: "Pending" }, ["admin", "manager", "technician"]],
  ["POST", "/api/messages/report/999999", { body: "auth test" }, ALL],
  ["GET", "/api/users", null, ["admin"]],
  ["PATCH", "/api/users/999999", { status: "active" }, ["admin"]],
  ["GET", "/api/staff-codes", null, ["admin"]],
  ["PATCH", "/api/settings", "CURRENT", ["admin", "manager"]],                    // no POST /api/settings route exists; PATCH sends the current values back
  ["POST", "/api/demo/fault", { command: "reset" }, ["admin"]],
  ["POST", "/api/assets/PUMP-001/live/upload?filename=auth.csv&replace=0", "TEXT", ["admin", "manager", "technician"]],
  ["GET", "/api/reports/download/maintenance", null, ["admin", "manager", "technician", "executive"]],   // staff only since the security fix
  ["POST", "/api/predict", {}, ALL],
  ["GET", "/api/settings", null, ALL],
]
async function call(method, path, body, token) {
  const headers = token ? { Authorization: "Bearer " + token } : {}
  let data
  if (body === "TEXT") { headers["Content-Type"] = "text/csv"; data = "time,vibration_mms\n" }
  else if (body !== null && body !== undefined) { headers["Content-Type"] = "application/json"; data = JSON.stringify(body) }
  const r = await fetch(B + path, { method, headers, body: data })
  return r.status
}

async function roles() {
  const tokens = {}
  for (const [role, [u, p]] of Object.entries(ACCOUNTS)) {
    const s = await login(u, p)
    tokens[role] = s && s.token
    console.log(`login ${role}: ${s ? "ok (role " + s.role + ")" : "FAILED"}`)
  }
  const current = await (await fetch(B + "/api/settings")).json()
  const rows = []
  for (const [method, path, body, intended] of ROUTES) {
    const row = { route: `${method} ${path.split("?")[0]}`, intended: intended.join(", ") }
    const mism = []
    for (const role of [...ALL, "unauthenticated"]) {
      const st = await call(method, path, body === "CURRENT" ? current : body, role === "unauthenticated" ? null : tokens[role])
      row[role] = st
      const allowed = st !== 401 && st !== 403
      const want = role !== "unauthenticated" && intended.includes(role)
      if (allowed !== want) mism.push(`${role} ${allowed ? "ALLOWED" : "DENIED"} (${st})`)
    }
    row.mismatches = mism
    rows.push(row)
    console.log(row.route.padEnd(48), ALL.concat("unauthenticated").map((r) => row[r]).join(" "), mism.length ? " MISMATCH: " + mism.join("; ") : "")
  }
  return { tokens_ok: Object.fromEntries(Object.entries(tokens).map(([k, v]) => [k, !!v])), allowed_means: "status other than 401/403", rows }
}

// ---------- 4.2 timing ----------
async function timing() {
  const t = async (url) => {
    const ms = []
    for (let i = 0; i < 100; i++) { const a = performance.now(); const r = await fetch(url); await r.arrayBuffer(); ms.push(performance.now() - a) }
    ms.sort((x, y) => x - y)
    return { calls: 100, median_ms: +ms[49].toFixed(1), p95_ms: +ms[94].toFixed(1), max_ms: +ms[99].toFixed(1) }
  }
  return { backend_generator_health: { url: B + "/api/generator/health", ...(await t(B + "/api/generator/health")) },
           model_service_direct: { url: "http://127.0.0.1:5000/generator/state", ...(await t("http://127.0.0.1:5000/generator/state")) } }
}

// ---------- 4.3 screenshots ----------
const PAGES = [ // [file name, sidebar label or special, role]
  ["landing", "LANDING", null], ["sign-in", "SIGNIN", null], ["dashboard", "Dashboard", "admin"], ["equipment", "Equipment", "admin"],
  ["alerts", "Alerts", "admin"], ["predictions", "Predictions", "admin"], ["live-monitoring", "Live Monitoring", "admin"],
  ["digital-twin", "Digital Twin", "admin"], ["main-generator", "GENERATOR", "admin"], ["maintenance", "Maintenance", "admin"],
  ["help-desk", "Help desk", "student"], ["reports", "Reports", "admin"], ["settings", "Settings", "admin"], ["users", "Users", "admin"],
]
async function screenshots() {
  const browser = await chromium.launch({ channel: "chrome", headless: true })
  const sessions = {}
  for (const role of ["admin", "student"]) sessions[role] = await login(...ACCOUNTS[role])
  const out = []
  for (const width of [360, 768, 1920]) {
    mkdirSync(join(ROOT, "docs", "screenshots", String(width)), { recursive: true })
    const ctx = await browser.newContext({ viewport: { width, height: 900 }, isMobile: width < 800 })
    const page = await ctx.newPage()
    for (const [name, nav, role] of PAGES.filter((p) => !process.env.ONLY_PAGES || process.env.ONLY_PAGES.split(",").includes(p[0]))) {
      await page.goto("http://localhost:5173/")
      await page.evaluate(([s]) => { localStorage.clear(); sessionStorage.clear(); if (s) { localStorage.setItem("aaua_keeper_session", JSON.stringify(s)); sessionStorage.setItem("aaua_entered", "1") } }, [role ? sessions[role] : null])
      await page.reload(); await page.waitForTimeout(2500)
      if (nav === "SIGNIN") { await page.getByRole("button", { name: /^sign in/i }).first().click(); await page.waitForTimeout(1200) }
      else if (nav === "GENERATOR") { await page.locator("tr", { hasText: "Main Generator" }).first().click(); await page.waitForTimeout(3500) }
      else if (nav !== "LANDING") {
        const b = page.locator(".sidebar-nav button", { hasText: nav }).first()
        await b.evaluate((el) => el.click()); await page.waitForTimeout(nav === "Digital Twin" ? 6000 : 3000)
      }
      const sw = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth])
      const file = join(ROOT, "docs", "screenshots", String(width), `${name}.png`)
      await page.screenshot({ path: file, fullPage: true })
      out.push({ width, page: name, scrollWidth: sw[0], clientWidth: sw[1], horizontal_scroll: sw[0] > sw[1] })
      console.log(`screenshot ${width}px ${name}${sw[0] > sw[1] ? "  HORIZONTAL SCROLL " + sw[0] + ">" + sw[1] : ""}`)
    }
    await ctx.close()
  }
  await browser.close()
  return { shots: out, horizontal_scroll_at_360: out.filter((s) => s.width === 360 && s.horizontal_scroll).map((s) => s.page) }
}

if (process.env.ROLES_ONLY) {   // re-run only the role table and replace it in the saved results
  const path = join(ROOT, "ml", "reports", "dissertation_system.json")
  const saved = JSON.parse(readFileSync(path, "utf8"))
  saved["4.1_roles"] = { ...(await roles()), note: process.env.ROLES_NOTE || "" }
  writeFileSync(path, JSON.stringify(saved, null, 2))
  console.log("updated 4.1_roles in ml/reports/dissertation_system.json")
  process.exit(0)
}
if (process.env.SHOTS_ONLY) {   // retake the screenshots only (after the database was restored) and replace them in the saved results
  const path = join(ROOT, "ml", "reports", "dissertation_system.json")
  const saved = JSON.parse(readFileSync(path, "utf8"))
  saved["4.3_screenshots"] = await screenshots()
  writeFileSync(path, JSON.stringify(saved, null, 2))
  console.log("updated 4.3_screenshots in ml/reports/dissertation_system.json")
  process.exit(0)
}
const result = { "4.1_roles": await roles() }
result["4.2_timing"] = await timing()
console.log("timing", JSON.stringify(result["4.2_timing"]))
result["4.3_screenshots"] = await screenshots()
writeFileSync(join(ROOT, "ml", "reports", "dissertation_system.json"), JSON.stringify(result, null, 2))
console.log("saved ml/reports/dissertation_system.json")
