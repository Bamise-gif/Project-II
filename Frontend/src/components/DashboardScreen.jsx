// import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts"

// function DashboardScreen({ predictions, workOrders, reports, onNavigate }) {
//   const healthy = predictions.filter((p) => p.status === "Healthy").length
//   const attention = predictions.filter((p) => p.status === "Attention").length
//   const critical = predictions.filter((p) => p.status === "Critical").length
//   const total = predictions.length
//   const activeIssues = attention + critical
//   const accuracy = total > 0 ? Math.round((healthy / total) * 100) : 0

//   const recentAlerts = predictions
//     .filter((p) => p.status !== "Healthy")
//     .slice(0, 4)
//     .map((p) => ({
//       title: p.status === "Critical" ? "Failure predicted" : "Performance dropping",
//       sub: p.name + " (" + p.id + ")",
//       type: p.status === "Critical" ? "red" : "amber",
//       icon: p.status === "Critical" ? "⚠️" : "⚡",
//       time: Math.floor(Math.random() * 30) + " min ago"
//     }))

//   return (
//     <div>
//       <div className="page-header">
//         <h1>Welcome, Admin 👋</h1>
//         <p>Here's an overview of your facilities.</p>
//       </div>

//       <div className="kpi-grid kpi-grid-alt">
//         <div className="kpi-card-alt soft-gold">
//           <div className="kpi-card-header">
//             <div className="kpi-card-title">Total Equipment</div>

//             <div className="kpi-card-subtitle">All monitored equipment</div>
//           </div>
//           <div className="kpi-card-bottom">
//             <div className="kpi-card-value">{total}</div>
//             <div className="kpi-card-arrow">→</div>
//           </div>
//         </div>
//         <div className="kpi-card-alt soft-blue">
//           <div className="kpi-card-header">
//             <div className="kpi-card-title">Active Issues</div>
//             <div className="kpi-card-subtitle">Equipment requiring attention</div>
//           </div>
//           <div className="kpi-card-bottom">
//             <div className="kpi-card-value">{activeIssues}</div>
//             <div className="kpi-card-arrow">→</div>
//           </div>
//         </div>
//         <div className="kpi-card-alt soft-lavender">
//           <div className="kpi-card-header">
//             <div className="kpi-card-title">AI Accuracy</div>
//             <div className="kpi-card-subtitle">Healthy prediction rate</div>
//           </div>
//           <div className="kpi-card-bottom">
//             <div className="kpi-card-value">{accuracy}%</div>
//             <div className="kpi-card-arrow">→</div>
//           </div>
//         </div>
//       </div>

//       <div className="grid-7-5">
//         <div className="card">
//           <div className="card-header">
//             <div><div className="card-title">Equipment Status</div></div>
//             <span className="view-all" onClick={() => onNavigate("equipment")}>View all</span>
//           </div>
//           <table>
//             <thead>
//               <tr>
//                 <th>ID</th>
//                 <th>Equipment Name</th>
//                 <th>Location</th>
//                 <th>Status</th>
//                 <th>Health Score</th>
//               </tr>
//             </thead>
//             <tbody>
//               {predictions.map((p) => (
//                 <tr key={p.id}>
//                   <td style={{ color: "#6B7280", fontSize: "12px" }}>{p.id}</td>
//                   <td style={{ fontWeight: 500 }}>{p.name}</td>
//                   <td style={{ color: "#6B7280" }}>{p.location}</td>
//                   <td>
//                     <span className={
//                       p.status === "Healthy" ? "pill pill-healthy" :
//                       p.status === "Critical" ? "pill pill-critical" : "pill pill-attention"
//                     }>{p.status}</span>
//                   </td>
//                   <td>
//                     <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
//                       <span style={{ fontWeight: 600 }}>{p.healthScore}%</span>
//                       <div className="health-bar">
//                         <div className="health-bar-fill" style={{
//                           width: p.healthScore + "%",
//                           background: p.status === "Healthy" ? "#16A34A" : p.status === "Critical" ? "#DC2626" : "#D97706"
//                         }}></div>
//                       </div>
//                     </div>
//                   </td>
//                 </tr>
//               ))}
//             </tbody>
//           </table>
//         </div>

//         <div className="card">
//           <div className="card-header">
//             <div><div className="card-title">Recent Alerts</div></div>
//             <span className="view-all" onClick={() => onNavigate("alerts")}>View all</span>
//           </div>
//           {recentAlerts.length === 0 && <p style={{ color: "#6B7280", fontSize: "13px" }}>No active alerts.</p>}
//           {recentAlerts.map((a, i) => (
//             <div key={i} className="alert-item">
//               <div className={"alert-icon " + a.type}>{a.icon}</div>
//               <div style={{ flex: 1 }}>
//                 <div className="alert-title">{a.title}</div>
//                 <div className="alert-sub">{a.sub}</div>
//               </div>
//               <div className="alert-time">{a.time}</div>
//             </div>
//           ))}
//         </div>
//       </div>

//       <div className="quick-nav-grid">
//         <div className="quick-nav-card" onClick={() => onNavigate("monitoring")}>
//           <div className="quick-nav-icon">📡</div>
//           <div>
//             <div className="quick-nav-title">Live Monitoring</div>
//             <div className="quick-nav-sub">View real-time sensor data</div>
//           </div>
//           <span className="quick-nav-arrow">›</span>
//         </div>
//         <div className="quick-nav-card" onClick={() => onNavigate("predictions")}>
//           <div className="quick-nav-icon">📈</div>
//           <div>
//             <div className="quick-nav-title">Predictions</div>
//             <div className="quick-nav-sub">See prediction results</div>
//           </div>
//           <span className="quick-nav-arrow">›</span>
//         </div>
//         <div className="quick-nav-card" onClick={() => onNavigate("maintenance")}>
//           <div className="quick-nav-icon">🔧</div>
//           <div>
//             <div className="quick-nav-title">Maintenance</div>
//             <div className="quick-nav-sub">Manage maintenance tasks</div>
//           </div>
//           <span className="quick-nav-arrow">›</span>
//         </div>
//       </div>
//     </div>
//   )
// }

// export default DashboardScreen
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts"
import DemoPanel, { phaseText } from "./DemoPanel"
import { AlertTriangle, Zap, CheckCircle2, Wifi, TrendingUp, Wrench, ChevronRight, Menu, Search, Mic, Bell, PlusCircle, PlayCircle, Headset } from "lucide-react"

function remainingLife(p) {
  if (p.status === "Loading") return "…"
  if (p.monitored === false) return "Model not built yet"
  if (p.predictedDays === null || p.predictedDays === undefined) {
    if (p.status === "Starting") return "—"
    // a part alert (e.g. frequency off) has no fault-type countdown yet: say so instead of "no fault"
    return p.alert ? "Inspect " + (String(p.alert).startsWith("part:") ? String(p.alert).slice(5) + " part" : "now") : "No fault expected"
  }
  if (p.life && p.life.shutdown_imminent) return "Act now"
  return "Act within " + (p.predictedDays < 2 ? Math.round(p.predictedDays * 24) + " hours" : p.predictedDays.toFixed(1) + " days")
}

function DashboardScreen({ predictions, equipmentStatus, generatorHealth, generatorError, workOrders, reports, onNavigate, onOpenAsset, currentUser }) {
  const audienceName = { student: "Student", technician: "Technician", admin: "Admin", manager: "Manager", executive: "Executive" }[currentUser?.role] || currentUser?.username || "there"
  const rows = equipmentStatus || predictions
  const healthy = predictions.filter((p) => p.status === "Healthy").length
  const attention = predictions.filter((p) => p.status === "Attention").length
  const critical = predictions.filter((p) => p.status === "Critical").length
  const total = rows.length
  const monitored = predictions.length

  const recentAlerts = predictions
    .filter((p) => p.status === "Critical" || p.status === "Attention" || p.alert)
    .slice(0, 4)
    .map((p) => ({
      title: p.alert ? "Alert: " + p.name : (p.status === "Critical" ? "Critical: " + p.name : "Attention: " + p.name),
      sub: p.reason + " (" + p.id + ")",
      type: p.status === "Critical" || p.alert ? "red" : "amber",
      icon: p.status === "Critical" || p.alert ? <AlertTriangle size={16} /> : <Zap size={16} />,
      time: p.time ? new Date(p.time).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) : ""
    }))
  const origin = generatorHealth ? generatorHealth.data_origin : null

  return (
    <div>
      <div className="page-header">
        <h1>Welcome, {audienceName}</h1>
        <p>Here's an overview of your facilities.</p>
      </div>

      {generatorError && (
        <div className="card" style={{ borderLeft: "4px solid #DC2626", marginBottom: "16px" }}>
          <div className="card-title" style={{ color: "#DC2626" }}>Generator monitoring unavailable</div>
          <p style={{ fontSize: "13px", marginTop: "6px" }}>
            {generatorError}. {generatorHealth ? "Showing the last reading received." : "Start the model service (port 5000) and the backend (port 3000)."}
          </p>
        </div>
      )}

      <DemoPanel generatorHealth={generatorHealth} currentUser={currentUser} />

      {currentUser?.role === "technician" && (() => {
        const myReports = (reports || []).filter((x) => x.status !== "Resolved" && (x.assigned_to === currentUser.username || x.alert_all))
        const myOrders = (workOrders || []).filter((w) => w.assigned_to === currentUser.username && String(w.status).toLowerCase() !== "done")
        return (
          <div className="card" style={{ marginBottom: 16, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", borderLeft: "4px solid var(--blue)" }}>
            <div>
              <div className="card-title">Assigned to you</div>
              <p style={{ fontSize: 13, color: "#6B7280", margin: "4px 0 0" }}>
                {myReports.length + myOrders.length === 0
                  ? "Nothing is assigned to you right now."
                  : `${myReports.length} student report${myReports.length === 1 ? "" : "s"} and ${myOrders.length} work order${myOrders.length === 1 ? "" : "s"} waiting for you.`}
              </p>
            </div>
            <button className="btn btn-primary" onClick={() => onNavigate("workorders")}>
              <Wrench size={16} style={{ marginRight: 8 }} />Open my work
            </button>
          </div>
        )
      })()}

      {currentUser?.role === "student" && (
        <div className="card" style={{ marginBottom: 16, display: "flex", alignItems: "center", justifyContent: "space-between", gap: 12, flexWrap: "wrap", borderLeft: "4px solid var(--blue)" }}>
          <div>
            <div className="card-title">Something broken on campus?</div>
            <p style={{ fontSize: 13, color: "#6B7280", margin: "4px 0 0" }}>Report it and talk to a technician directly.</p>
          </div>
          <button className="btn btn-primary" onClick={() => onNavigate("helpdesk")}>
            <Headset size={16} style={{ marginRight: 8 }} />Connect To Technician
          </button>
        </div>
      )}

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-icon blue"><CheckCircle2 size={18} /></div>
          <div>
            <div className="kpi-label">Total Equipment</div>
            <div className="kpi-value">{total}</div>
            <div className="kpi-sub blue">{monitored} of {total} monitored by a model</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon green"><CheckCircle2 size={18} /></div>
          <div>
            <div className="kpi-label">Healthy</div>
            <div className="kpi-value">{healthy}</div>
            <div className="kpi-sub green">{monitored > 0 ? Math.round(healthy / monitored * 100) : 0}% of monitored</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon amber"><Zap size={18} /></div>
          <div>
            <div className="kpi-label">Needs Attention</div>
            <div className="kpi-value">{attention}</div>
            <div className="kpi-sub amber">{monitored > 0 ? Math.round(attention / monitored * 100) : 0}% of monitored</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon red"><AlertTriangle size={18} /></div>
          <div>
            <div className="kpi-label">Critical</div>
            <div className="kpi-value">{critical}</div>
            <div className="kpi-sub red">{monitored > 0 ? Math.round(critical / monitored * 100) : 0}% of monitored</div>
          </div>
        </div>
      </div>
      <br></br>
      <br />

      <div className="grid-7-5">
        <div className="card">
          <div className="card-header">
            <div>
              <div className="card-title">Equipment Status</div>
              {origin && (
                <span className="pill pill-attention" style={{ marginTop: "6px", display: "inline-block" }}
                  title="Hybrid: simulated readings anchored to real data (GEN-001: Mikano SP-20 datasheet, DSE limits, Marine Engine Fault dataset; PUMP-001: university Water Pump Dataset). AC-001 and FAN-001 are simulated. Each detail page shows its own label.">
                  {origin === "real" ? "Live data" : origin === "replay" ? "Replayed data" : "Hybrid data"}
                </span>
              )}
            </div>
            <span className="view-all" onClick={() => onNavigate("equipment")}>View all</span>
          </div>
          <table>
            <thead>
              <tr>
                <th>ID</th>
                <th>Equipment Name</th>
                <th>Location</th>
                <th>Status</th>
                <th>Health Score</th>
                <th>Remaining Life</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => (
                <tr key={p.id} onClick={() => p.monitored !== false && onOpenAsset && onOpenAsset(p.id)}
                  style={{ cursor: p.monitored !== false ? "pointer" : "default" }} title={p.monitored !== false ? "Open the " + p.name + " detail view" : undefined}>
                  <td style={{ color: "#6B7280", fontSize: "12px" }}>{p.id}</td>
                  <td style={{ fontWeight: 500 }}>{p.name}
                    {p.dataOrigin && <div style={{ fontSize: 11, fontWeight: 400, color: "#6B7280" }}>{{ real: "live data", synthetic: "sample data (simulated)", hybrid: "hybrid data", simulated: "simulated data", replay: "replayed data" }[p.dataOrigin] || p.dataOrigin}</div>}
                  </td>
                  <td style={{ color: "#6B7280" }}>{p.location}</td>
                  <td>
                    <span className={
                      p.status === "Healthy" ? "pill pill-healthy" :
                      p.status === "Critical" ? "pill pill-critical" : p.monitored === false ? "pill" : "pill pill-attention"
                    } style={p.monitored === false ? { background: "#F3F4F6", color: "#6B7280" } : undefined}
                      title={p.monitored === false ? p.reason : undefined}>{p.status}</span>
                    {p.demo && <div><span className="pill pill-attention" style={{ marginTop: 4, display: "inline-block", fontSize: 10 }}>SIMULATED</span></div>}
                    {p.phase && p.phase !== "running" && (
                      <div style={{ fontSize: 11, color: "#6B7280", marginTop: 4 }}>{phaseText({ phase: p.phase })}</div>
                    )}
                  </td>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                      <span style={{ fontWeight: 600 }}>{p.healthScore === null || p.healthScore === undefined ? "—" : p.healthScore + "%"}</span>
                      <div className="health-bar">
                        <div className="health-bar-fill" style={{
                          width: (p.healthScore || 0) + "%",
                          background: p.status === "Healthy" ? "#16A34A" : p.status === "Critical" ? "#DC2626" : "#D97706"
                        }}></div>
                      </div>
                    </div>
                  </td>
                  <td style={{ fontWeight: 500, color: p.monitored === false ? "#6B7280" : undefined }}>{remainingLife(p)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <div className="card-header">
            <div><div className="card-title">Recent Alerts</div></div>
            <span className="view-all" onClick={() => onNavigate("alerts")}>View all</span>
          </div>
          {recentAlerts.length === 0 && <p style={{ color: "#6B7280", fontSize: "13px" }}>No active alerts.</p>}
          {recentAlerts.map((a, i) => (
            <div key={i} className="alert-item">
              <div className={"alert-icon " + a.type}>{a.icon}</div>
              <div style={{ flex: 1 }}>
                <div className="alert-title">{a.title}</div>
                <div className="alert-sub">{a.sub}</div>
              </div>
              <div className="alert-time">{a.time}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="quick-nav-grid">
        <div className="quick-nav-card" onClick={() => onNavigate("monitoring")}> 
          <div className="quick-nav-icon"><Wifi size={20} /></div>
          <div>
            <div className="quick-nav-title">Live Monitoring</div>
            <div className="quick-nav-sub">View real-time sensor data</div>
          </div>
          <span className="quick-nav-arrow"><ChevronRight size={18} /></span>
        </div>
        <div className="quick-nav-card" onClick={() => onNavigate("predictions")}>
          <div className="quick-nav-icon"><TrendingUp size={20} /></div>
          <div>
            <div className="quick-nav-title">Predictions</div>
            <div className="quick-nav-sub">See prediction results</div>
          </div>
          <span className="quick-nav-arrow"><ChevronRight size={18} /></span>
        </div>
        <div className="quick-nav-card" onClick={() => onNavigate("maintenance")}>
          <div className="quick-nav-icon"><Wrench size={20} /></div>
          <div>
            <div className="quick-nav-title">Maintenance</div>
            <div className="quick-nav-sub">Manage maintenance tasks</div>
          </div>
          <span className="quick-nav-arrow"><ChevronRight size={18} /></span>
        </div>
      </div>
    </div>
  )
}

export default DashboardScreen