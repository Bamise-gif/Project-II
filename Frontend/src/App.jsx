import { useState, useEffect } from "react"
import Sidebar from "./components/Sidebar"
import Header from "./components/Header"
import LoginScreen from "./components/LoginScreen"
import DashboardScreen from "./components/DashboardScreen"
import EquipmentScreen from "./components/EquipmentScreen"
import LiveMonitoringScreen from "./components/LiveMonitoringScreen"
import PredictionsScreen from "./components/PredictionsScreen"
import AlertsScreen from "./components/AlertsScreen"
import MaintenanceScreen from "./components/MaintenanceScreen"
import ReportsScreen from "./components/ReportsScreen"
import SettingsScreen from "./components/SettingsScreen"
import GeneratorScreen from "./components/GeneratorScreen"
import AssetScreen from "./components/AssetScreen"
import PageGuard from "./components/PageGuard"
import LandingScreen from "./components/LandingScreen"
import UsersScreen from "./components/UsersScreen"
import TechnicianScreen from "./components/TechnicianScreen"
import HelpDeskScreen from "./components/HelpDeskScreen"
import TwinScreen from "./components/TwinScreen"
import { loadSession, saveSession, clearSession } from "./auth"

// where each role lands after signing in (PRD: technicians on their work orders, everyone else on the dashboard)
const HOME_SECTION = { technician: "workorders", student: "helpdesk" }   // students only use the help desk

const equipmentMeta = [
  { id: "FAN-001", name: "Ceiling Fans", location: "NLT 450(A)", age_years: 11, days_since_maintenance: 60 },
  { id: "GEN-001", name: "Main Generator", location: "Comp. Sci Annex", age_years: 14, days_since_maintenance: 45 },
  { id: "PUMP-001", name: "Water Pump", location: "Glass House", age_years: 9, days_since_maintenance: 30 },
  { id: "AC-001", name: "Server AC", location: "Comp. Sci Annex", age_years: 5, days_since_maintenance: 15 },
  { id: "LIFT-001", name: "Elevator", location: "Senate Building", age_years: 7, days_since_maintenance: 20 }
]

const STATUS_LABEL = { healthy: "Healthy", attention: "Attention", critical: "Critical", starting: "Starting" }

// PUMP-001, AC-001 and FAN-001 come from the asset model service (port 5001) through the backend.
const MODEL_ASSETS = ["PUMP-001", "AC-001", "FAN-001"]

// Shape a health response (generator or asset service, same shape) like the rows the existing screens draw.
function generatorToPrediction(h, id = "GEN-001") {
  const meta = equipmentMeta.find((e) => e.id === id)
  const r = h.readings || {}
  const engine = h.parts ? h.parts.engine : null
  return {
    ...meta,
    status: STATUS_LABEL[h.status] || "Unknown",
    healthScore: h.health_score,
    // generator: fault probability averaged over 30 minutes. Other machines only send the classifier's
    // single-reading guess, which flickers; it is shown only once the model has confirmed something
    // (an alert, or attention / critical), otherwise 0.
    failureRisk: engine ? Math.round(engine.fault_probability_30m * 100)
      : ((h.alert || (h.status && h.status !== "healthy")) && h.confidence != null && h.predicted_fault && h.predicted_fault !== "none"
          ? Math.round(h.confidence * 100) : 0),
    predictedDays: h.remaining_life_days,
    life: h.remaining_life,
    classification: h.alert || h.predicted_fault,
    reason: h.reason,
    alert: h.alert,
    // GEN-001 is labelled "Hybrid data" on its own page (simulated readings anchored to real data)
    dataOrigin: id === "GEN-001" && h.data_origin === "simulated" ? "hybrid" : h.data_origin,
    phase: h.phase,
    demo: h.demo,
    time: h.time,
    // full model answer for the machine detail panel (Equipment and Predictions pages)
    parts: h.parts || null,
    readings: h.readings || {},
    expected: h.expected || {},
    partInfo: h.part_info || null,
    temperature: r.coolant_c ?? r.motor_temp_c ?? r.supply_c ?? null,
    current_draw: r.current_a ?? r.comp_current_a ?? null,
    vibration: r.vibration_mms ?? r.vib_1x_mms ?? null
  }
}

function App() {
  const [currentUser, setCurrentUser] = useState(() => loadSession())   // remembered until logout
  const [authView, setAuthView] = useState("landing")
  // The app always opens on the landing page in a new tab or browser, even when the login is remembered.
  // "Entered" lasts for this tab only (sessionStorage), so a refresh inside the app stays where it is.
  const [entered, setEnteredState] = useState(() => { try { return window.sessionStorage.getItem("aaua_entered") === "1" } catch { return false } })
  function setEntered(v) {
    setEnteredState(v)
    try { v ? window.sessionStorage.setItem("aaua_entered", "1") : window.sessionStorage.removeItem("aaua_entered") } catch { /* ignore */ }
  }
  const [currentSection, setCurrentSection] = useState(() => HOME_SECTION[loadSession()?.role] || "dashboard")

  // a remembered session is checked with the backend: expired or disabled accounts are signed out
  useEffect(() => {
    if (!currentUser) return
    fetch("http://localhost:3000/api/me")
      .then((r) => {
        if (r.status === 401) { clearSession(); setCurrentUser(null); setAuthView("login") }
        // only replace the user when something changed, so the data polling below is not restarted
        else if (r.ok) r.json().then((me) => setCurrentUser((u) => {
          if (!u) return u
          const merged = { ...u, ...me }
          return JSON.stringify(merged) === JSON.stringify(u) ? u : merged
        }))
      })
      .catch(() => { /* backend down: keep the session, screens show their own errors */ })
  }, [currentUser?.token])   // eslint-disable-line react-hooks/exhaustive-deps

  function signIn(user) {
    setEntered(true)
    saveSession(user)
    setCurrentUser(user)
    setCurrentSection(HOME_SECTION[user.role] || "dashboard")
  }

  function signOut() {
    clearSession()
    setCurrentUser(null)
    setEntered(false)
    setViewAs(null)
    setAuthView("landing")
  }

  // Admin preview: "View as" another role to check its screens and menu with one login. Only the screens
  // change: the backend still sees the admin's own login, so permissions do not change.
  const [viewAs, setViewAsState] = useState(() => { try { return window.localStorage.getItem("aaua_view_as") || null } catch { return null } })
  function setViewAs(role) {
    const value = role && role !== "admin" ? role : null
    setViewAsState(value)
    try { value ? window.localStorage.setItem("aaua_view_as", value) : window.localStorage.removeItem("aaua_view_as") } catch { /* ignore */ }
    setCurrentSection(HOME_SECTION[value] || "dashboard")
  }
  const [selectedEquipment, setSelectedEquipment] = useState(null)
  const [workOrders, setWorkOrders] = useState([])
  const [reports, setReports] = useState([])
  const [openThread, setOpenThread] = useState(null)   // conversation to open on the Help desk page
  const [assetHealth, setAssetHealth] = useState({})
  const [assetErrors, setAssetErrors] = useState({})
  const [selectedAssetId, setSelectedAssetId] = useState(null)
  const [generatorHealth, setGeneratorHealth] = useState(null)
  const [generatorError, setGeneratorError] = useState(null)
  const [workOrderPrefill, setWorkOrderPrefill] = useState(null)
  const equipmentList = equipmentMeta
  const [isSidebarOpen, setIsSidebarOpen] = useState(() => window.innerWidth >= 1000)
  const [theme, setTheme] = useState(() => {
    const savedTheme = window.localStorage.getItem("theme")
    return savedTheme === "dark" || savedTheme === "light" ? savedTheme : "light"
  })
  const isDarkMode = theme === "dark"

  useEffect(() => {
    document.documentElement.classList.toggle("dark", isDarkMode)
    document.documentElement.setAttribute("data-theme", theme)
    window.localStorage.setItem("theme", theme)
  }, [theme, isDarkMode])

  // work orders and reports refresh every 15 s, so a new assignment shows up without reloading the page
  useEffect(() => {
    if (!currentUser || currentUser.role === "student") return   // students do not see work orders
    function load() {
      fetch("http://localhost:3000/api/workorders")
        .then((r) => r.json())
        .then((d) => setWorkOrders(Array.isArray(d) ? d : []))
        .catch(() => {})
    }
    load()
    const t = setInterval(load, 15000)
    return () => clearInterval(t)
  }, [currentUser])

  useEffect(() => {
    if (!currentUser) return
    function load() {
      fetch("http://localhost:3000/api/reports")
        .then((r) => r.json())
        .then((d) => setReports(Array.isArray(d) ? d : []))
        .catch(() => {})
    }
    load()
    const t = setInterval(load, 15000)
    return () => clearInterval(t)
  }, [currentUser])

  // The machine list (names and places for the Maintenance form) is the five real campus machines.
  // The old random sensor table (backend sensor_readings) is no longer read by any screen.

  // GEN-001 is the only monitored asset in this release (PRD scope). Its health comes from the
  // generator model service through the backend, polled about once per second.
  useEffect(() => {
    if (!currentUser) return
    let cancelled = false
    function loadGenerator() {
      fetch("http://localhost:3000/api/generator/health")
        .then((r) => r.json().then((body) => ({ ok: r.ok, body })))
        .then(({ ok, body }) => {
          if (cancelled) return
          if (!ok) {
            setGeneratorError(body.error || "Generator model service unavailable")
            return
          }
          setGeneratorError(null)
          setGeneratorHealth(body)
        })
        .catch(() => { if (!cancelled) setGeneratorError("Backend on port 3000 is not reachable") })
    }
    loadGenerator()
    const interval = setInterval(loadGenerator, 1000)
    return () => { cancelled = true; clearInterval(interval) }
  }, [currentUser])

  useEffect(() => {
    if (!currentUser) return
    let cancelled = false
    function loadAssets() {
      // GEN-001 is asked too: it answers only when real (live) readings have been uploaded and switched on
      ;[...MODEL_ASSETS, "GEN-001"].forEach((id) => {
        fetch(`http://localhost:3000/api/assets/${id}/health`)
          .then((r) => r.json().then((body) => ({ ok: r.ok, body })))
          .then(({ ok, body }) => {
            if (cancelled) return
            if (id === "GEN-001") {
              setAssetHealth((a) => { if (ok && body.mode === "live") return { ...a, [id]: body }; const { [id]: _drop, ...rest } = a; return rest })
              return
            }
            setAssetErrors((e) => ({ ...e, [id]: ok ? null : (body.error || "Asset model service unavailable") }))
            if (ok) setAssetHealth((a) => ({ ...a, [id]: body }))
          })
          .catch(() => { if (!cancelled) setAssetErrors((e) => ({ ...e, [id]: "Backend on port 3000 is not reachable" })) })
      })
    }
    loadAssets()
    const interval = setInterval(loadAssets, 1000)
    return () => { cancelled = true; clearInterval(interval) }
  }, [currentUser])

  // one row per monitored asset, same shape for the generator and the other assets
  const genLive = assetHealth["GEN-001"] && assetHealth["GEN-001"].mode === "live"
  const predictions = [
    genLive ? generatorToPrediction(assetHealth["GEN-001"], "GEN-001")
      : (generatorHealth ? generatorToPrediction(generatorHealth, "GEN-001") : null),
    ...MODEL_ASSETS.map((id) => (assetHealth[id] ? generatorToPrediction(assetHealth[id], id) : null))
  ].filter(Boolean)

  function addWorkOrder(newOrder) {
    fetch("http://localhost:3000/api/workorders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(newOrder)
    })
      .then((r) => r.json())
      .then((data) => {
        setWorkOrders([{ ...newOrder, id: data.id, status: "Pending" }, ...workOrders])
      })
  }

  // change a work order's status and outcome; resolves true when the backend accepted it
  function updateWorkOrder(id, status, outcome) {
    return fetch("http://localhost:3000/api/workorders/" + id, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status, outcome })
    })
      .then((r) => {
        if (!r.ok) return false
        setWorkOrders((list) => list.map((w) => w.id === id ? { ...w, status, outcome } : w))
        return true
      })
      .catch(() => false)
  }

  // the admin picked a technician for a work order (AssignSelect already saved it)
  function setWorkOrderAssignee(id, technician) {
    setWorkOrders((list) => list.map((w) => (w.id === id ? { ...w, assigned_to: technician } : w)))
  }

  function completeWorkOrder(id, outcome) {
    return updateWorkOrder(id, "Done", outcome)
  }

  function addReport(newReport) {
    fetch("http://localhost:3000/api/reports", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(newReport)
    })
      .then((r) => r.json())
      .then((data) => {
        setReports([{ ...newReport, id: data.id, status: "Pending" }, ...reports])
      })
  }

  // the user the screens are drawn for: the admin's chosen preview role, or the real user
  const viewUser = currentUser && currentUser.role === "admin" && viewAs
    ? { ...currentUser, role: viewAs, previewOf: "admin" }
    : currentUser

  const notifications = []
  if (generatorHealth) {
    const status = String(generatorHealth.status || "healthy").toLowerCase()
    const alertName = typeof generatorHealth.alert === "string" ? generatorHealth.alert : generatorHealth.predicted_fault
    const hasCampusUpdate = Boolean(generatorHealth.anomaly || generatorHealth.alert || status === "critical" || status === "attention")
    if (hasCampusUpdate) {
      notifications.push({
        id: `generator-${alertName && alertName !== "none" ? alertName : status}-${status}`,
        title: status === "critical" ? "Generator needs attention now" : "Generator health update",
        message: viewUser?.role === "student"   // (students get no machine notices: see audience)
          ? "Facilities is reviewing a generator reading. No action is needed from students."
          : generatorHealth.reason || "Review the latest generator reading.",
        time: generatorHealth.result_time || generatorHealth.time,
        kind: status === "critical" ? "critical" : "attention",
        audience: ["admin", "manager", "technician", "executive"]
      })
    }
  }
  // a technician is told about student reports and work orders assigned to them
  if (viewUser?.role === "technician") {
    // a student pressed "Alert all technicians": every technician is told, assigned or not
    reports.filter((r) => r.alert_all && r.status !== "Resolved" && r.assigned_to !== viewUser.username).forEach((r) => {
      notifications.push({
        id: `report-alert-all-${r.id}`,
        title: "URGENT: a student alerted all technicians",
        message: `${r.category || "Report"} at ${r.location}: ${r.description || ""}`,
        time: r.created_at,
        kind: "critical",
        audience: ["technician"]
      })
    })
    reports.filter((r) => r.assigned_to === viewUser.username && r.status !== "Resolved").forEach((r) => {
      notifications.push({
        id: `report-assigned-${r.id}`,
        title: "A student report was assigned to you",
        message: `${r.category || "Report"} at ${r.location}: ${r.description || ""}`,
        time: r.created_at,
        kind: "work",
        audience: ["technician"]
      })
    })
    workOrders.filter((w) => w.assigned_to === viewUser.username && String(w.status).toLowerCase() !== "done").forEach((w) => {
      notifications.push({
        id: `workorder-assigned-${w.id}`,
        title: "A work order was assigned to you",
        message: `${w.asset || "Equipment"}: ${w.detail || ""}`,
        time: w.created_at,
        kind: "work",
        audience: ["technician"]
      })
    })
  }
  if (["admin", "manager", "technician"].includes(viewUser?.role)) {
    workOrders.filter((order) => String(order.status).toLowerCase() !== "done").slice(0, 4).forEach((order) => {
      notifications.push({
        id: `work-order-${order.id}`,
        title: "Maintenance work is still open",
        message: `${order.asset || "Equipment"}: ${order.detail || order.task || "Review work order"}`,
        time: order.created_at,
        kind: "work",
        audience: ["admin", "manager", "technician"]
      })
    })
  }

  // still signed in from before, but this tab has not entered yet: landing page first;
  // "Sign in" then goes straight in without the password
  if (currentUser && !entered) {
    return <LandingScreen onSignIn={() => setEntered(true)} onStudentSignUp={() => setEntered(true)} />
  }

  if (!currentUser) {
    if (authView === "landing") {
      return <LandingScreen onSignIn={() => setAuthView("login")} onStudentSignUp={() => setAuthView("student-signup")} />
    }
    return <LoginScreen
      initialMode={authView === "student-signup" ? "signup" : "login"}
      onBack={() => setAuthView("landing")}
      onLogin={signIn}
    />
   }
  // All five assets for the dashboard table. Only GEN-001 has a trained model in this release;
  // the others are listed honestly as not monitored instead of showing invented health numbers.
  const hasModel = (eqId) => eqId === "GEN-001" || MODEL_ASSETS.includes(eqId)
  const equipmentStatus = equipmentMeta.map((eq) =>
    predictions.find((p) => p.id === eq.id) ||
    (hasModel(eq.id)
      // a machine with a model whose first answer has not arrived yet (or whose service is down)
      ? { ...eq, status: "Loading", healthScore: null, predictedDays: null, monitored: false,
          reason: (eq.id === "GEN-001" ? generatorError : assetErrors[eq.id]) || "Waiting for the model service" }
      : { ...eq, status: "Not monitored", healthScore: null, predictedDays: null, monitored: false, reason: "No model for this equipment yet" })
  )

  const sharedProps = {
    currentUser: viewUser,
    predictions: predictions,
    equipmentStatus: equipmentStatus,
    generatorHealth: generatorHealth,
    generatorError: generatorError,
    workOrders: workOrders,
    reports: reports,
    equipmentList: equipmentList,
    addWorkOrder: addWorkOrder,
    completeWorkOrder: completeWorkOrder,
    updateWorkOrder: updateWorkOrder,
    setWorkOrderAssignee: setWorkOrderAssignee,
    addReport: addReport,
    onNavigate: setCurrentSection,
    // open one conversation on the Help desk / Messages page
    onOpenThread: function(type, id) {
      setOpenThread({ type, id, at: Date.now() })
      setCurrentSection("helpdesk")
    },
    onOpenAsset: function(id) {
      if (id === "GEN-001") { setCurrentSection("generator"); return }
      if (MODEL_ASSETS.includes(id)) { setSelectedAssetId(id); setCurrentSection("asset") }
    },
    onViewEquipment: function(eq) {
      setSelectedEquipment(eq)
      setCurrentSection("equipment")
    }
  }

  function renderSection() {
    // students only have the help desk: no machine readings, whatever page was last open
    if (viewUser.role === "student") return <HelpDeskScreen {...sharedProps} key={openThread ? openThread.at : "inbox"} openThread={openThread} />
    if (currentSection === "dashboard") return <DashboardScreen {...sharedProps} />
    if (currentSection === "equipment") return <EquipmentScreen {...sharedProps} selectedEquipment={selectedEquipment} />
    if (currentSection === "monitoring") return <LiveMonitoringScreen {...sharedProps} />
    if (currentSection === "predictions") return <PredictionsScreen {...sharedProps} />
    if (currentSection === "alerts") return <AlertsScreen {...sharedProps}
      onCreateWorkOrder={(p) => { setWorkOrderPrefill({ ...p, id: Date.now() }); setCurrentSection("maintenance") }} />
    if (currentSection === "maintenance") return <MaintenanceScreen {...sharedProps} key={workOrderPrefill ? workOrderPrefill.id : "none"} prefill={workOrderPrefill} />
    if (currentSection === "generator" && genLive) return (
      <AssetScreen {...sharedProps} key="GEN-001-live" assetId="GEN-001" assetHealth={assetHealth["GEN-001"]} assetError={null}
        onCreateWorkOrder={(p) => { setWorkOrderPrefill({ ...p, id: Date.now() }); setCurrentSection("maintenance") }} />
    )
    if (currentSection === "generator") return (
      <GeneratorScreen {...sharedProps}
        onCreateWorkOrder={(p) => { setWorkOrderPrefill({ ...p, id: Date.now() }); setCurrentSection("maintenance") }} />
    )
    if (currentSection === "asset" && selectedAssetId) return (
      <AssetScreen {...sharedProps} key={selectedAssetId} assetId={selectedAssetId}
        assetHealth={assetHealth[selectedAssetId]} assetError={assetErrors[selectedAssetId]}
        onCreateWorkOrder={(p) => { setWorkOrderPrefill({ ...p, id: Date.now() }); setCurrentSection("maintenance") }} />
    )
    if (currentSection === "users" && viewUser.role === "admin") return <UsersScreen {...sharedProps} />
    if (currentSection === "workorders") return <TechnicianScreen {...sharedProps} />
    if (currentSection === "twin") return <TwinScreen {...sharedProps} />
    if (currentSection === "helpdesk") return <HelpDeskScreen {...sharedProps} key={openThread ? openThread.at : "inbox"} openThread={openThread} />
    if (currentSection === "reports") return <ReportsScreen {...sharedProps} />
    if (currentSection === "settings") return <SettingsScreen {...sharedProps} currentUser={viewUser} />
    return <DashboardScreen {...sharedProps} />
  }

  const allNavItems = [
    { key: "dashboard", icon: "🏠", label: "Dashboard", roles: ["manager", "technician", "executive", "admin"] },
    { key: "equipment", icon: "🖥", label: "Equipment", roles: ["manager", "technician", "admin"] },
    { key: "monitoring", icon: "📡", label: "Live Monitoring", roles: ["manager", "technician", "admin"] },
    { key: "predictions", icon: "📈", label: "Predictions", roles: ["manager", "admin"] },
    { key: "alerts", icon: "🔔", label: "Alerts", roles: ["manager", "executive", "admin"] },
    { key: "maintenance", icon: "🔧", label: "Maintenance", roles: ["manager", "technician", "admin"] },
    { key: "reports", icon: "📄", label: "Reports", roles: ["manager", "executive", "admin"] },
    { key: "settings", icon: "⚙️", label: "Settings", roles: ["manager", "executive", "admin"] }
  ]

  const navItems = allNavItems.filter((item) => item.roles.includes(viewUser.role))

  function navigate(key) {
    setCurrentSection(key)
  }

  return (
    <div className={"app-shell" + (isSidebarOpen ? " sidebar-open" : "")}>
      <Sidebar
        currentSection={currentSection}
        currentUser={viewUser}
        onNavigate={navigate}
        onLogout={signOut}
        isOpen={isSidebarOpen}
        onClose={() => setIsSidebarOpen(false)}
      />
      <div className="main-area">
        <Header
          currentScreen={currentSection}
          currentUser={viewUser}
          realRole={currentUser.role}
          viewAs={viewAs || "admin"}
          onViewAs={setViewAs}
          notifications={notifications}
          onMenuOpen={() => setIsSidebarOpen((previous) => !previous)}
          theme={theme}
          onThemeToggle={() => setTheme((previous) => previous === "dark" ? "light" : "dark")}
        />
        <div className="content">
          {viewUser.previewOf && (
            <div className="preview-banner">
              <span>Previewing the <b>{viewUser.role}</b> view as admin. Data and permissions are still the admin's.</span>
              <button onClick={() => setViewAs(null)}>Back to admin view</button>
            </div>
          )}
          <PageGuard key={currentSection + (selectedAssetId || "")}>{renderSection()}</PageGuard>
        </div>
      </div>
    </div>
  )
}

export default App