"""GEN-001 digital twin: from prediction to decision.

1. SUGGESTED FIXES: for every fault and every part, the likely causes, what a technician should
   check and do, and how urgent it is. Shown with every alert.
2. WHAT-IF SCENARIOS: run the digital twin under conditions you choose (load, weather, running time,
   hours since service) and see what each reading would be, with today's wear carried over, and
   whether the generator would stay inside the DSE controller's shutdown limits. This lets the team
   try a change virtually (e.g. "run the exam-week load of 90 % on a 36 C afternoon") before doing it
   on the real machine.
3. TWIN DESCRIPTION: the generator described in DTDL v3 (Azure Digital Twins' language): properties,
   telemetry, components and relationships, with the live values filled in.

Used by ml/serve_generator.py.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

DTDL_PATH = Path(__file__).resolve().parent / "models" / "generator" / "gen001.dtdl.json"

# ---------------------------------------------------------------------------------------------
# 1. suggested fixes
# ---------------------------------------------------------------------------------------------
FIXES = {
    "cooling_system": {
        "title": "Cooling system: engine running hotter than it should",
        "likely_causes": ["radiator fins blocked with dust or leaves", "low coolant level or a leak",
                          "fan belt slipping or broken", "thermostat stuck closed"],
        "steps": ["Stop the generator and let it cool before opening the radiator cap",
                  "Check the coolant level and top up with the right coolant mix",
                  "Look for leaks at hoses, clamps and the water pump",
                  "Clean the radiator fins (compressed air or a soft brush from the engine side)",
                  "Check fan belt tension and condition; replace if cracked or loose",
                  "If it still runs hot, test or replace the thermostat"],
        "parts": ["coolant", "fan belt", "thermostat", "radiator hose clamps"],
        "task": "Cooling System Service",
    },
    "lubrication": {
        "title": "Lubrication: oil pressure falling",
        "likely_causes": ["low oil level or an oil leak", "blocked oil filter", "worn oil pump",
                          "oil overdue for change (thin, dirty oil)"],
        "steps": ["Stop the generator; check the oil level on the dipstick",
                  "Top up with the grade in the manual (SP-20: SAE 15W-40 diesel engine oil)",
                  "Look under the engine for oil leaks (sump plug, filter seal, gaskets)",
                  "Change the oil and the oil filter if they are due or the oil looks dirty",
                  "If pressure is still low after a fresh change, check the oil pump and pressure sender"],
        "parts": ["engine oil", "oil filter", "sump plug washer"],
        "task": "Oil & Filter Change",
    },
    "charging_alternator": {
        "title": "Charging: battery not being charged while running",
        "likely_causes": ["charge alternator belt loose or broken", "charge alternator or its regulator failing",
                          "loose or corroded battery terminals", "battery at the end of its life"],
        "steps": ["Check the charge alternator belt tension",
                  "Clean and tighten the battery terminals",
                  "Measure battery voltage with the engine running (should be about 13.8-14.2 V)",
                  "If below 13 V with a good belt, test the charge alternator and regulator",
                  "Load-test the battery; replace it if it fails"],
        "parts": ["charge alternator belt", "battery", "terminal cleaner"],
        "task": "Battery & Charging Check",
    },
    "fuel_system": {
        "title": "Fuel system: engine cannot hold its speed under load",
        "likely_causes": ["clogged fuel filter or water separator", "dirty air filter",
                          "air in the fuel line", "worn injectors"],
        "steps": ["Drain water from the fuel water separator",
                  "Replace the fuel filter(s) and bleed the fuel system",
                  "Check and replace the air filter if dirty",
                  "Check the fuel level and the quality of the diesel (water, dirt)",
                  "If speed still drops under load, have the injectors tested"],
        "parts": ["fuel filter", "air filter", "water separator element"],
        "task": "Fuel System Service",
    },
    "avr_voltage": {
        "title": "Voltage regulator (AVR): output voltage drifting",
        "likely_causes": ["failing AVR board", "loose or burnt AVR wiring", "worn alternator brushes or exciter",
                          "badly unbalanced load"],
        "steps": ["Switch off sensitive loads (server room) or move them to grid / UPS",
                  "Check the AVR wiring and connections for looseness or burn marks",
                  "Measure voltage on all three phases at no load and at load",
                  "Adjust the AVR voltage setting if it is only slightly off",
                  "Replace the AVR if the voltage stays unstable"],
        "parts": ["AVR module"],
        "task": "Voltage Regulator (AVR) Check",
    },
}
# a part alert before the fault type is confirmed: point to the part
PART_FIX = {
    "cooling": "cooling_system", "oil": "lubrication", "battery": "charging_alternator",
    "alternator": "avr_voltage", "engine": "fuel_system",
}


def suggest(alert: str | None, status: str | None, life: dict | None) -> dict | None:
    """Fix to suggest for the current alert (None when there is nothing to do)."""
    if not alert or alert == "none":
        return None
    fault = alert[5:] if alert.startswith("part:") else alert
    key = PART_FIX.get(fault, fault)
    fix = FIXES.get(key)
    if not fix:
        return None
    if life and life.get("shutdown_imminent"):
        urgency = "Act now: stop or unload the generator at the next safe moment"
    elif life:
        urgency = f"Plan the job within {life['act_within_days']:.1f} days (typically {life['typical_days']:.1f} days before shutdown)"
    else:
        urgency = "Inspect at the next stop: the part is off, the fault type is not confirmed yet"
    return {**fix, "fault": key, "confirmed": not alert.startswith("part:"), "urgency": urgency}


# ---------------------------------------------------------------------------------------------
# 2. what-if scenarios
# ---------------------------------------------------------------------------------------------
# DSE shutdown limits and normal bands of the readings (SP-20 datasheet and DSE alarm settings)
READINGS = {
    "coolant_c": {"label": "Coolant temperature", "unit": "°C", "high_shutdown": 98.0, "high_warn": 95.0},
    "oil_bar": {"label": "Oil pressure", "unit": "bar", "low_shutdown": 1.5, "low_warn": 2.0},
    "battery_v": {"label": "Battery voltage", "unit": "V", "low_shutdown": 12.0, "low_warn": 12.8},
    "freq_hz": {"label": "Frequency", "unit": "Hz", "low_shutdown": 47.5, "low_warn": 48.5, "high_shutdown": 52.5, "high_warn": 52.0},
    "v_avg": {"label": "Voltage", "unit": "V", "low_shutdown": 207.0, "low_warn": 214.0, "high_shutdown": 253.0, "high_warn": 246.0},
}
RATED_KW = 16.0
# conditions the twin was trained on (healthy rows of data/processed/generator_sim.csv.gz). A tree model
# cannot extrapolate: outside these ranges it repeats the edge of what it learned, so the result is flagged.
TRAINED_RANGE = {"load_frac": (0.05, 1.05, "load", "%", 100), "ambient_c": (17.0, 37.4, "outdoor temperature", "°C", 1),
                 "minutes_running": (5, 1655, "running time", "min", 1), "hours_since_service": (0, 250, "hours since service", "h", 1)}


def _verdict(value: float, spec: dict) -> tuple[str, float | None, str]:
    """('ok' | 'warning' | 'shutdown', margin to the nearest shutdown limit, sentence)."""
    margins = []
    if "high_shutdown" in spec:
        margins.append(spec["high_shutdown"] - value)
    if "low_shutdown" in spec:
        margins.append(value - spec["low_shutdown"])
    margin = min(margins) if margins else None
    if margin is not None and margin <= 0:
        return "shutdown", margin, "past the DSE shutdown limit: the controller would stop the generator"
    if ("high_warn" in spec and value >= spec["high_warn"]) or ("low_warn" in spec and value <= spec["low_warn"]):
        return "warning", margin, "inside the warning band: the controller would sound an alarm"
    return "ok", margin, "within normal limits"


# Simulated fault for the what-if, with the same physics as ml/simulate_generator.py (severity 0..1):
# the change it makes to each reading at the scenario's load and outdoor temperature.
FAULTS = {
    "none": "No fault",
    "cooling_system": "Cooling system (radiator clogging)",
    "lubrication": "Lubrication (worn oil pump / low oil)",
    "charging_alternator": "Charging alternator failing",
    "fuel_system": "Fuel system (blocked filter / injector)",
    "avr_voltage": "AVR (voltage regulator) drifting",
}


def fault_effect(fault: str, sev: float, load_frac: float, ambient_c: float, expected: dict) -> dict:
    sev = max(0.0, min(1.0, float(sev)))
    if fault == "cooling_system":
        return {"coolant_c": sev * (15 + 6 * load_frac) + sev * 0.4 * max(0.0, ambient_c - 27)}
    if fault == "lubrication":
        return {"oil_bar": -0.82 * sev * expected.get("oil_bar", 3.8), "coolant_c": 2.5 * sev}
    if fault == "charging_alternator":
        return {"battery_v": -(expected.get("battery_v", 14.0) - 12.4) * sev - 1.8 * max(0.0, sev - 0.7) / 0.3}
    if fault == "fuel_system":
        return {"freq_hz": -4.0 * sev * (0.5 + load_frac)}
    if fault == "avr_voltage":
        return {"v_avg": -21 * sev * 1.6}
    return {}


def what_if(twin: dict, signals: list[str], conditions: list[str], now: dict, scenario: dict, keep_wear: bool) -> dict:
    """Run the twin at the scenario's conditions. now: current conditions, readings and expected values.
    With keep_wear, today's gap between actual and expected (the wear the twin sees) is added on top."""
    cond_now = {c: float(now["conditions"][c]) for c in conditions}
    cond_new = dict(cond_now)
    for c in conditions:
        if scenario.get(c) is not None:
            cond_new[c] = float(scenario[c])
    cond_new["load_frac"] = float(np.clip(cond_new["load_frac"], 0.0, 1.1))
    X = pd.DataFrame([cond_new])[conditions]
    rows, worst = [], "ok"
    fault = scenario.get("fault") or "none"
    if fault not in FAULTS:
        fault = "none"
    severity = float(scenario.get("severity") or 0) if fault != "none" else 0.0
    exp_all = {s: float(twin["models"][s].predict(X)[0]) for s in signals}
    effects = fault_effect(fault, severity, cond_new.get("load_frac", 0.5), cond_new.get("ambient_c", 28), exp_all)
    for s in signals:
        expected_new = exp_all[s]
        gap = float(now["readings"][s] - now["expected"][s]) if keep_wear and now["readings"].get(s) is not None else 0.0
        injected = effects.get(s, 0.0)
        projected = expected_new + gap + injected
        verdict, margin, sentence = _verdict(projected, READINGS[s])
        if verdict == "shutdown" or (verdict == "warning" and worst == "ok"):
            worst = verdict
        rows.append({"reading": s, "label": READINGS[s]["label"], "unit": READINGS[s]["unit"],
                     "now": round(float(now["readings"][s]), 2) if now["readings"].get(s) is not None else None,
                     "expected_healthy": round(expected_new, 2), "wear_carried": round(gap, 2),
                     "fault_effect": round(injected, 2), "projected": round(projected, 2), "verdict": verdict,
                     "margin_to_shutdown": None if margin is None else round(margin, 2), "note": sentence})
    decision = {
        "ok": "Safe to run under these conditions: every reading stays inside its limits.",
        "warning": "Possible, with care: at least one reading enters the controller's warning band. Watch it, or reduce the load.",
        "shutdown": "Not safe: the controller would shut the generator down. Fix the fault first, or keep the load lower.",
    }[worst]
    outside = []
    for c, (lo, hi, label, unit, k) in TRAINED_RANGE.items():
        v = cond_new.get(c)
        if v is not None and (v < lo or v > hi):
            outside.append(f"{label} {v * k:g} {unit} is outside what the twin learned ({lo * k:g}-{hi * k:g} {unit}); treat this result as a rough guide")
    return {"outside_training": outside, "conditions_now": cond_now, "conditions_scenario": cond_new, "load_kw": round(cond_new["load_frac"] * RATED_KW, 1),
            "keep_wear": keep_wear, "fault": fault, "fault_label": FAULTS[fault], "severity": round(severity, 2),
            "verdict": worst, "decision": decision, "readings": rows}


# ---------------------------------------------------------------------------------------------
# 3. the twin described in DTDL, with live values
# ---------------------------------------------------------------------------------------------
def twin_instance(state: dict) -> dict:
    """The generator as an Azure-Digital-Twins-style twin graph: one twin per component, with its
    properties and live telemetry, and the relationships between them."""
    model = json.loads(DTDL_PATH.read_text(encoding="utf-8"))
    r, e, parts = state.get("readings") or {}, state.get("expected") or {}, state.get("parts") or {}
    part = lambda k: {"status": (parts.get(k) or {}).get("status"), "score": (parts.get(k) or {}).get("score")}
    twins = [
        {"$dtId": "GEN-001", "$model": "dtmi:aaua:keeper:Generator;1",
         "properties": {"assetId": "GEN-001", "make": "Mikano", "modelName": "SP-20", "ratedKVA": 20, "ratedKW": 16,
                        "location": "Comp. Sci Annex", "controller": "DSE (DeepSea Electronics)"},
         "telemetry": {"loadKW": r.get("load_kw"), "ambientC": r.get("ambient_c"), "minutesRunning": r.get("minutes_running"),
                       "healthScore": state.get("health_score"), "status": state.get("status"), "alert": state.get("alert")}},
        {"$dtId": "GEN-001.engine", "$model": "dtmi:aaua:keeper:Engine;1",
         "telemetry": {"rpm": r.get("engine_rpm"), "faultProbability30m": (parts.get("engine") or {}).get("fault_probability_30m")}, **part("engine")},
        {"$dtId": "GEN-001.cooling", "$model": "dtmi:aaua:keeper:CoolingSystem;1",
         "telemetry": {"coolantC": r.get("coolant_c"), "expectedCoolantC": e.get("coolant_c")},
         "properties": {"shutdownC": 98.0}, **part("cooling")},
        {"$dtId": "GEN-001.lubrication", "$model": "dtmi:aaua:keeper:Lubrication;1",
         "telemetry": {"oilBar": r.get("oil_bar"), "expectedOilBar": e.get("oil_bar")},
         "properties": {"shutdownBar": 1.5}, **part("oil")},
        {"$dtId": "GEN-001.alternator", "$model": "dtmi:aaua:keeper:Alternator;1",
         "telemetry": {"voltageV": r.get("voltage_v"), "expectedVoltageV": e.get("v_avg"), "frequencyHz": r.get("freq_hz"),
                       "expectedFrequencyHz": e.get("freq_hz"), "currentA": r.get("current_a")}, **part("alternator")},
        {"$dtId": "GEN-001.battery", "$model": "dtmi:aaua:keeper:Battery;1",
         "telemetry": {"batteryV": r.get("battery_v"), "expectedBatteryV": e.get("battery_v")},
         "properties": {"shutdownV": 12.0}, **part("battery")},
        {"$dtId": "GEN-001.fuel", "$model": "dtmi:aaua:keeper:FuelSystem;1", "telemetry": {"fuelPct": r.get("fuel_pct")}},
    ]
    relationships = [
        {"source": "GEN-001", "name": "hasComponent", "target": t["$dtId"]} for t in twins[1:]
    ] + [
        {"source": "GEN-001.cooling", "name": "cools", "target": "GEN-001.engine"},
        {"source": "GEN-001.lubrication", "name": "lubricates", "target": "GEN-001.engine"},
        {"source": "GEN-001.fuel", "name": "feeds", "target": "GEN-001.engine"},
        {"source": "GEN-001.engine", "name": "drives", "target": "GEN-001.alternator"},
        {"source": "GEN-001.alternator", "name": "charges", "target": "GEN-001.battery"},
        {"source": "GEN-001", "name": "locatedIn", "target": "building:comp-sci-annex"},
        {"source": "GEN-001", "name": "monitoredBy", "target": "model:digital-twin-v3"},
    ]
    return {"model": model, "twins": twins, "relationships": relationships, "time": state.get("time"),
            "data_origin": state.get("data_origin")}
