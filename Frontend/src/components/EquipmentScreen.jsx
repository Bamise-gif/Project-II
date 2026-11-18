import { useState } from "react"
import MachineDetail from "./MachineDetail"
import { lifeText } from "../machineSignals"

function EquipmentScreen({ predictions, selectedEquipment, addWorkOrder }) {
  // remember only which machine is open; its data is always the latest from the model service
  const [selectedId, setSelectedId] = useState(selectedEquipment ? selectedEquipment.id : null)
  const selected = selectedId ? predictions.find((p) => p.id === selectedId) : null

  function handleSelect(eq) {
    setSelectedId(eq.id)
  }

  function handleCreateWorkOrder(eq) {
    addWorkOrder({
      asset: eq.name,
      detail: `${eq.id}: ${eq.reason || eq.status} (health ${eq.healthScore ?? "—"}%, ${lifeText(eq).long})`,
      priority: eq.status === "Critical" || eq.alert ? "High" : "Medium",
    })
  }

  return (
    <div>
      <div className="page-header">
        <h1>Equipment</h1>
        <p>View and manage all monitored equipment.</p>
      </div>

      <div className="grid-7-5">
        <div className="card" style={{ marginBottom: 0 }}>
          <div className="card-header">
            <div className="card-title">All Equipment</div>
          </div>
          <table>
            <thead>
              <tr>
                <th>Equipment</th>
                <th>Health</th>
                <th>Fault risk</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {predictions.map((p) => (
                <tr key={p.id} style={{ cursor: "pointer" }} onClick={() => handleSelect(p)}>
                  <td>
                    <div style={{ fontWeight: 600, whiteSpace: "nowrap" }}>{p.name} {p.demo && <span className="pill pill-attention" style={{ marginLeft: 4, fontSize: 10 }}>SIMULATED</span>}</div>
                    <div style={{ fontSize: 11.5, color: "#6B7280", whiteSpace: "nowrap" }}><span className="equipment-code">{p.id}</span> · {p.location}</div>
                  </td>
                  <td>
                    <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                      <span style={{ fontWeight: 600, minWidth: 30 }}>{p.healthScore == null ? "—" : p.healthScore}</span>
                      <div className="health-bar">
                        <div className="health-bar-fill" style={{
                          width: (p.healthScore || 0) + "%",
                          background: p.status === "Healthy" ? "#16A34A" : p.status === "Critical" ? "#DC2626" : "#D97706"
                        }}></div>
                      </div>
                    </div>
                  </td>
                  <td>
                    <span style={{
                      fontWeight: 700,
                      color: p.failureRisk > 60 ? "#DC2626" : p.failureRisk > 30 ? "#D97706" : "#16A34A"
                    }}>{p.monitored === false ? <span style={{ color: "#9CA3AF", fontWeight: 400 }}>—</span> : (p.failureRisk ?? 0) + "%"}</span>
                  </td>
                  <td>
                    <span className={
                      p.status === "Healthy" ? "pill pill-healthy" :
                      p.status === "Critical" ? "pill pill-critical" : p.monitored === false ? "pill pill-pending" : "pill pill-attention"
                    } title={p.monitored === false ? p.reason : undefined}>{p.status}</span>
                  </td>
                  <td>
                    <button className="btn btn-secondary btn-sm" style={{ whiteSpace: "nowrap" }} onClick={(e) => { e.stopPropagation(); handleSelect(p) }}>
                      View Details
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {selected ? (
          <MachineDetail machine={selected} onClose={() => setSelectedId(null)} onCreateWorkOrder={handleCreateWorkOrder} />
        ) : (
          <div className="card" style={{ display: "flex", alignItems: "center", justifyContent: "center", minHeight: "200px", color: "#6B7280", fontSize: "13px" }}>
            Click any equipment row to view details
          </div>
        )}
      </div>
    </div>
  )
}

export default EquipmentScreen