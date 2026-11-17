import { useState } from "react"
import { CheckCircle2, Zap, AlertTriangle } from "lucide-react"
import MachineDetail from "./MachineDetail"
import LiveUpload from "./LiveUpload"
import { lifeText } from "../machineSignals"

function PredictionsScreen({ predictions, addWorkOrder, currentUser }) {
  const [uploadFor, setUploadFor] = useState("GEN-001")   // machine the CSV upload goes to
  const [selected, setSelected] = useState(null)
  const [filter, setFilter] = useState("All Equipment")

  const filtered = filter === "All Equipment" ? predictions :
    predictions.filter((p) => p.status === filter)

  const total = predictions.length
  const healthy = predictions.filter((p) => p.status === "Healthy").length
  const attention = predictions.filter((p) => p.status === "Attention").length
  const highRisk = predictions.filter((p) => p.status === "Critical").length


  const selectedPrediction = selected ? predictions.find((p) => p.id === selected) : null

  function createWorkOrder(p) {
    addWorkOrder({
      asset: p.name,
      detail: `${p.id}: ${p.reason || p.status} (health ${p.healthScore ?? "—"}%, ${lifeText(p).long})`,
      priority: p.status === "Critical" || p.alert ? "High" : "Medium",
    })
  }

  return (
    <div>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", marginBottom: "20px" }}>
        <div className="page-header" style={{ marginBottom: 0 }}>
          <h1>Predictions</h1>
          <p>What each machine's model predicts now: health, fault probability and remaining life.</p>
        </div>
        <select
          style={{ width: "auto", padding: "7px 12px" }}
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        >
          <option>All Equipment</option>
          <option>Healthy</option>
          <option>Attention</option>
          <option>Critical</option>
        </select>
      </div>

      {["admin", "manager", "technician"].includes(currentUser?.role) && (
        <div style={{ marginBottom: 4 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8, flexWrap: "wrap" }}>
            <span style={{ fontWeight: 600, fontSize: 13.5 }}>Upload readings (CSV) for</span>
            {[["GEN-001", "Main Generator"], ["PUMP-001", "Water Pump"]].map(([id, name]) => (
              <button key={id} className={"btn btn-sm " + (uploadFor === id ? "btn-primary" : "btn-secondary")} onClick={() => setUploadFor(id)}>{name} ({id})</button>
            ))}
          </div>
          <LiveUpload key={uploadFor} assetId={uploadFor} currentUser={currentUser} />
        </div>
      )}

      <div className="card" style={{ marginBottom: "16px" }}>
        <div className="card-title" style={{ marginBottom: "16px" }}>Prediction Summary</div>
        <div style={{ display: "flex", gap: "12px", flexWrap: "wrap" }}>
          <div style={{ textAlign: "center", padding: "14px 20px", background: "#F3F4F6", borderRadius: "10px", minWidth: "100px", flex: "1 1 120px" }}>
            <div style={{ fontSize: "28px", fontWeight: 700 }}>{total}</div>
            <div style={{ fontSize: "12px", color: "#6B7280" }}>Total Equipment</div>
          </div>
          <div style={{ textAlign: "center", padding: "14px 20px", background: "#F0FDF4", borderRadius: "10px", minWidth: "100px", flex: "1 1 120px" }}>
            <div style={{ fontSize: "28px", fontWeight: 700, color: "#16A34A", display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px' }}><CheckCircle2 size={24} />{healthy}</div>
            <div style={{ fontSize: "12px", color: "#6B7280" }}>Healthy</div>
          </div>
          <div style={{ textAlign: "center", padding: "14px 20px", background: "#FFFBEB", borderRadius: "10px", minWidth: "100px", flex: "1 1 120px" }}>
            <div style={{ fontSize: "28px", fontWeight: 700, color: "#D97706", display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px' }}><Zap size={24} />{attention}</div>
            <div style={{ fontSize: "12px", color: "#6B7280" }}>Need Attention</div>
          </div>
          <div style={{ textAlign: "center", padding: "14px 20px", background: "#FEF2F2", borderRadius: "10px", minWidth: "100px", flex: "1 1 120px" }}>
            <div style={{ fontSize: "28px", fontWeight: 700, color: "#DC2626", display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '8px' }}><AlertTriangle size={24} />{highRisk}</div>
            <div style={{ fontSize: "12px", color: "#6B7280" }}>High Risk</div>
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: "16px" }}>
        <div className="card-title" style={{ marginBottom: "14px" }}>Equipment Predictions</div>
        <table>
          <thead>
            <tr>
              <th>Equipment</th>
              <th>Health Score</th>
              <th>Fault probability</th>
              <th>Status</th>
              <th>Remaining life</th>
              <th>Action</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((p) => (
              <tr key={p.id} style={{ cursor: "pointer" }} onClick={() => setSelected(p.id)}>
                <td>
                  <div style={{ fontWeight: 600 }}>{p.name} {p.demo && <span className="pill pill-attention" style={{ marginLeft: 4, fontSize: 10 }}>SIMULATED</span>}</div>
                  <div style={{ fontSize: "11.5px", color: "#6B7280" }}>{p.id}</div>
                </td>
                <td>
                  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <span style={{ fontWeight: 600 }}>{p.healthScore}%</span>
                    <div className="health-bar">
                      <div className="health-bar-fill" style={{
                        width: p.healthScore + "%",
                        background: p.status === "Healthy" ? "#16A34A" : p.status === "Critical" ? "#DC2626" : "#D97706"
                      }}></div>
                    </div>
                  </div>
                </td>
                <td>
                  <span style={{
                    fontWeight: 700,
                    color: p.failureRisk > 60 ? "#DC2626" : p.failureRisk > 30 ? "#D97706" : "#16A34A"
                  }}>{p.failureRisk ?? 0}%</span>
                </td>
                <td>
                  <span className={
                    p.status === "Healthy" ? "pill pill-healthy" :
                    p.status === "Critical" ? "pill pill-critical" : "pill pill-attention"
                  }>{p.status}</span>
                </td>
                <td style={{ fontSize: 12.5 }}>{lifeText(p).short}</td>
                <td>
                  <button className="btn btn-secondary btn-sm" onClick={(e) => { e.stopPropagation(); setSelected(p.id) }}>
                    View Details
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selectedPrediction && (
        <MachineDetail machine={selectedPrediction} onClose={() => setSelected(null)} onCreateWorkOrder={createWorkOrder} />
      )}
    </div>
  )
}

export default PredictionsScreen