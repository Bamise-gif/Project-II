import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, PieChart, Pie, Cell, ReferenceLine } from "recharts"
import { Box, CheckCircle2, Zap, AlertTriangle, Clipboard, Download, Hourglass, FileText } from "lucide-react"

// Every number on this page comes from the live system: the model services (equipment health) and the
// database (work orders, help desk reports). Downloads are made at the moment of the click.

const API = "http://localhost:3000"
const STATUS_COLOUR = { Healthy: "#16A34A", Attention: "#D97706", Critical: "#DC2626" }

const csvCell = (v) => {
  const s = v === null || v === undefined ? "" : String(v)
  return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s
}
const stamp = () => new Date().toISOString().slice(0, 16).replace("T", "_").replace(":", "")
const nowText = () => new Date().toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" })

function saveFile(name, text) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }))
  const a = document.createElement("a")
  a.href = url; a.download = name
  document.body.appendChild(a); a.click(); a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

// backend CSVs need the login token, so they are fetched (the token is added by auth.js), not opened as a plain link
function downloadFromBackend(url, name) {
  return fetch(url)
    .then((r) => { if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? "Sign in as staff to download this report" : "Download failed"); return r.text() })
    .then((text) => saveFile(name, text))
    .catch((e) => alert(e.message === "Failed to fetch" ? "Backend on port 3000 is not reachable" : e.message))
}

function healthCsv(predictions) {
  const head = ["Equipment ID", "Name", "Location", "Monitored", "Status", "Health score", "Fault risk %", "Remaining life (days)", "Model's reason", "Data", "Reading time"]
  const rows = predictions.map((p) => [p.id, p.name, p.location, p.monitored === false ? "no" : "yes", p.status,
    p.healthScore ?? "", p.monitored === false ? "" : (p.failureRisk ?? ""), p.predictedDays ?? "", p.reason || "",
    p.dataOrigin || "", p.time || ""])
  return [`# AAUA Keeper equipment health report, generated ${new Date().toISOString()}`, head, ...rows]
    .map((r) => (Array.isArray(r) ? r.map(csvCell).join(",") : r)).join("\n") + "\n"
}

function ReportsScreen({ predictions, equipmentStatus, workOrders, reports }) {
  const monitored = predictions.filter((p) => p.monitored !== false && p.healthScore != null)
  const total = (equipmentStatus || predictions).length   // same count as the dashboard (includes machines without a model)
  const healthy = monitored.filter((p) => p.status === "Healthy").length
  const attention = monitored.filter((p) => p.status === "Attention").length
  const highRisk = monitored.filter((p) => p.status === "Critical").length
  const completed = workOrders.filter((w) => w.status === "Done").length
  const open = workOrders.length - completed
  const openReports = (reports || []).filter((r) => r.status !== "Resolved" && r.status !== "Closed").length
  const pct = (n, of) => (of > 0 ? Math.round((n / of) * 100) : 0)

  const pieData = [
    { name: "Healthy", value: healthy, color: STATUS_COLOUR.Healthy },
    { name: "Needs attention", value: attention, color: STATUS_COLOUR.Attention },
    { name: "High risk", value: highRisk, color: STATUS_COLOUR.Critical },
  ].filter((d) => d.value > 0)

  const barData = monitored.map((p) => ({ name: p.name, id: p.id, health: Math.round(p.healthScore), status: p.status }))

  const downloads = [
    { name: "Equipment health report", what: "Every machine: status, health score, fault risk, remaining life and the model's reason, as of now.",
      type: "Equipment", run: () => saveFile(`equipment_health_${stamp()}.csv`, healthCsv(predictions)) },
    { name: "Maintenance work orders", what: `All ${workOrders.length} work orders with status, priority, due date and outcome.`,
      type: "Maintenance", run: () => downloadFromBackend(API + "/api/reports/download/maintenance", `maintenance_work_orders_${stamp()}.csv`) },
    { name: "Help desk reports", what: `All ${(reports || []).length} problems reported by students and staff, with urgency and status.`,
      type: "Help desk", run: () => downloadFromBackend(API + "/api/reports/download/performance", `helpdesk_reports_${stamp()}.csv`) },
  ]

  return (
    <div>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 12, flexWrap: "wrap", marginBottom: 20 }}>
        <div className="page-header" style={{ marginBottom: 0 }}>
          <h1>Reports</h1>
          <p>Live summary of equipment health and maintenance, with downloadable reports.</p>
        </div>
        <button className="btn btn-primary" onClick={downloads[0].run}><Download size={14} style={{ marginRight: 6 }} />Download health report</button>
      </div>

      <div className="kpi-grid" style={{ marginBottom: 20 }}>
        <div className="kpi-card">
          <div className="kpi-icon blue"><Box size={18} /></div>
          <div>
            <div className="kpi-label">Equipment</div>
            <div className="kpi-value">{total}</div>
            <div className="kpi-sub blue">{monitored.length} of {total} monitored by a model</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon green"><CheckCircle2 size={18} /></div>
          <div>
            <div className="kpi-label">Healthy</div>
            <div className="kpi-value">{healthy}</div>
            <div className="kpi-sub green">{pct(healthy, monitored.length)}% of monitored</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon amber"><Zap size={18} /></div>
          <div>
            <div className="kpi-label">Needs attention</div>
            <div className="kpi-value">{attention}</div>
            <div className="kpi-sub amber">{pct(attention, monitored.length)}% of monitored</div>
          </div>
        </div>
        <div className="kpi-card">
          <div className="kpi-icon red"><AlertTriangle size={18} /></div>
          <div>
            <div className="kpi-label">High risk</div>
            <div className="kpi-value">{highRisk}</div>
            <div className="kpi-sub red">{pct(highRisk, monitored.length)}% of monitored</div>
          </div>
        </div>
      </div>

      <div className="grid-2" style={{ marginBottom: 16 }}>
        <div className="card">
          <div className="card-title" style={{ marginBottom: 14 }}>Health of monitored equipment</div>
          {pieData.length ? (
            <div style={{ display: "flex", alignItems: "center", gap: 20, flexWrap: "wrap" }}>
              <div style={{ width: 150, height: 150 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={pieData} innerRadius={42} outerRadius={68} dataKey="value" stroke="none" startAngle={90} endAngle={-270} isAnimationActive={false}>
                      {pieData.map((d) => <Cell key={d.name} fill={d.color} />)}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </div>
              <div style={{ minWidth: 0 }}>
                <div style={{ fontSize: 20, fontWeight: 700, marginBottom: 6 }}>{monitored.length} monitored</div>
                {pieData.map((d) => (
                  <div key={d.name} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13, marginBottom: 4 }}>
                    <span style={{ width: 10, height: 10, borderRadius: "50%", background: d.color, flexShrink: 0 }} />
                    <span>{d.name}</span>
                    <strong>{d.value}</strong>
                  </div>
                ))}
                {total > monitored.length && <div style={{ fontSize: 12, color: "#6B7280", marginTop: 6 }}>{total - monitored.length} without a model yet</div>}
              </div>
            </div>
          ) : <p style={{ fontSize: 13, color: "#6B7280" }}>Waiting for the model services…</p>}
        </div>

        <div className="card">
          <div className="card-title" style={{ marginBottom: 6 }}>Maintenance and help desk</div>
          {[
            { label: "Work orders", value: workOrders.length, icon: <Clipboard size={15} /> },
            { label: "Completed", value: completed, icon: <CheckCircle2 size={15} />, sub: pct(completed, workOrders.length) + "%" },
            { label: "Open", value: open, icon: <Hourglass size={15} />, sub: pct(open, workOrders.length) + "%" },
            { label: "Help desk reports still open", value: openReports, icon: <FileText size={15} />, sub: `of ${(reports || []).length}` },
          ].map((item) => (
            <div key={item.label} style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "10px 0", borderBottom: "1px solid var(--gray-light, #F3F4F6)", fontSize: 13.5 }}>
              <span style={{ display: "flex", alignItems: "center", gap: 10, color: "var(--text-sub, #374151)" }}>{item.icon}{item.label}</span>
              <span><strong>{item.value}</strong>{item.sub && <span style={{ color: "#6B7280", fontSize: 12, marginLeft: 6 }}>{item.sub}</span>}</span>
            </div>
          ))}
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-header" style={{ marginBottom: 8 }}>
          <div className="card-title">Health score by machine, now</div>
          <span style={{ fontSize: 12, color: "#6B7280" }}>Below 80 needs attention · below 50 is high risk</span>
        </div>
        {barData.length ? (
          <ResponsiveContainer width="100%" height={Math.max(140, barData.length * 52)}>
            <BarChart data={barData} layout="vertical" margin={{ left: 8, right: 40 }}>
              <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11 }} />
              <YAxis type="category" dataKey="name" width={110} tick={{ fontSize: 12 }} />
              <Tooltip formatter={(v) => [v + " / 100", "Health"]} />
              <ReferenceLine x={80} stroke="#D97706" strokeDasharray="4 3" />
              <ReferenceLine x={50} stroke="#DC2626" strokeDasharray="4 3" />
              <Bar dataKey="health" radius={[0, 4, 4, 0]} barSize={22} isAnimationActive={false} label={{ position: "right", fontSize: 12, fontWeight: 600 }}>
                {barData.map((d) => <Cell key={d.id} fill={STATUS_COLOUR[d.status] || "#6B7280"} />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        ) : <p style={{ fontSize: 13, color: "#6B7280" }}>Waiting for the model services…</p>}
      </div>

      <div className="card">
        <div className="card-title" style={{ marginBottom: 4 }}>Download reports</div>
        <div style={{ fontSize: 12, color: "#6B7280", marginBottom: 12 }}>CSV files, made from the current data when you click (opens in Excel or Google Sheets).</div>
        <table>
          <thead>
            <tr><th>Report</th><th>Type</th><th>Contains</th><th></th></tr>
          </thead>
          <tbody>
            {downloads.map((r) => (
              <tr key={r.name}>
                <td style={{ fontWeight: 600 }}>{r.name}</td>
                <td><span className="pill pill-info" style={{ fontSize: 11 }}>{r.type}</span></td>
                <td style={{ color: "#6B7280", fontSize: 12.5, whiteSpace: "normal", minWidth: 220 }}>{r.what}</td>
                <td>
                  {r.run
                    ? <button className="btn btn-secondary btn-sm" onClick={r.run}><Download size={14} style={{ marginRight: 6 }} />Download</button>
                    : <a className="btn btn-secondary btn-sm" href={r.href} download style={{ textDecoration: "none" }}><Download size={14} style={{ marginRight: 6 }} />Download</a>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <div style={{ fontSize: 11.5, color: "#9CA3AF", marginTop: 10 }}>Figures above as of {nowText()}.</div>
      </div>
    </div>
  )
}

export default ReportsScreen
