// Readings of each monitored machine: label, unit and where to find the value and the twin's
// expected value in a model-service answer. Shared by Live Monitoring, Equipment and Predictions.

export const GEN_SIGNALS = [
  { key: "coolant_c", label: "Coolant temperature", unit: "°C", reading: "coolant_c" },
  { key: "oil_bar", label: "Oil pressure", unit: "bar", reading: "oil_bar" },
  { key: "battery_v", label: "Battery voltage", unit: "V", reading: "battery_v" },
  { key: "freq_hz", label: "Frequency", unit: "Hz", reading: "freq_hz" },
  { key: "v_avg", label: "Voltage", unit: "V", reading: "voltage_v" },
]

export const PART_LABEL = {   // generator parts (the other machines send their own labels in part_info)
  cooling: "Cooling", oil: "Oil", alternator: "Alternator", battery: "Battery", engine: "Engine",
}

export const cleanUnit = (u) => String(u || "").replace(/Â/g, "")   // the asset service sends "Â°C"

export const fmt = (v, nd = 1) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(nd))

// readings shown for a machine: the generator list above, or the machine's own parts and signals
export function signalsOf(id, partInfo) {
  if (id === "GEN-001") return GEN_SIGNALS
  return Object.values(partInfo || {}).flatMap((p) =>
    p.signals.map((s) => ({ key: s.key, label: s.label, unit: cleanUnit(s.unit), reading: s.key })))
}

// label of a part, for any machine
export function partLabel(part, partInfo) {
  return partInfo?.[part]?.label || PART_LABEL[part] || part.charAt(0).toUpperCase() + part.slice(1)
}

// "Act within 3.4 days (typically 6.1)" style text for any machine; never shows "null days"
export function lifeText(p) {
  const days = (d) => (d < 2 ? Math.round(d * 24) + " hours" : Number(d).toFixed(1) + " days")
  if (p?.life?.shutdown_imminent) return { short: "Act now", long: "Act now: a reading is close to its shutdown limit" }
  if (p?.predictedDays === null || p?.predictedDays === undefined) {
    if (p?.alert) return { short: "Inspect", long: "Part alert: inspect the part; no fault-type countdown yet" }
    return { short: "No fault", long: "No confirmed fault, so there is nothing to count down" }
  }
  const typical = p?.life?.typical_days
  return { short: "Within " + days(p.predictedDays),
           long: "Act within " + days(p.predictedDays) + (typical ? " (typically " + days(typical) + " before shutdown)" : "") }
}
