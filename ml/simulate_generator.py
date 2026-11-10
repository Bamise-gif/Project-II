"""Physics-informed simulator of a 20 kVA standby generator as seen by a DSE controller.

Why: no public run-to-failure data exists for small standby gensets, and GEN-001 has
no extra sensors. This simulator produces the readings a DSE controller already
provides (coolant temperature, oil pressure, battery voltage, frequency / engine speed,
3-phase voltage and current, kW, power factor, fuel level, run hours) for a fleet of
SP-20-class generators over a year of Nigerian grid outages, with five gradual faults
that end in the controller's own shutdown alarms.

Everything here is SIMULATED and is labelled as such. Values are anchored to:
  - Mikano SP-20 datasheet: 20 kVA / 16 kW prime, 1500 rpm, 50 Hz
  - typical small diesel genset behaviour (thermostat about 82 C, warm oil pressure
    about 3.5-4.2 bar, mechanical governor droop, 12 V battery charged at about 14 V)
  - DSE alarm style: high coolant temperature, low oil pressure, charge alternator
    failure, under-frequency, over/under voltage
  - the relative size of cooling and lubrication fault effects observed in the real
    Marine Engine Fault dataset (see train_generator.py)

Output: data/processed/generator_sim.csv.gz - one row per 5 minutes of running per unit.
"""
import argparse
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "processed", "generator_sim.csv.gz")

STEP_MIN = 5
RATED_KW = 16.0
V_LN = 230.0
FAULTS = {
    #  name: (min days, max days from onset to failure)
    "cooling_system": (12, 40),        # radiator clogging / low coolant / slipping fan belt
    "lubrication": (15, 60),           # oil leak / worn oil pump -> falling oil pressure
    "charging_alternator": (6, 25),    # worn belt / failing regulator -> battery not charged
    "fuel_system": (15, 50),           # clogged fuel or air filter / injectors -> cannot hold load
    "avr_voltage": (5, 25),            # failing voltage regulator -> unstable / drifting voltage
}
FAULT_NAMES = list(FAULTS)
SHUTDOWN = {  # failure = the DSE shutdown condition the fault ends in
    "cooling_system": "high coolant temperature shutdown (>= 98 C)",
    "lubrication": "low oil pressure shutdown (<= 1.5 bar)",
    "charging_alternator": "battery below 12.0 V while running, or flat battery / fail to start at the end of the episode",
    "fuel_system": "under-frequency shutdown (< 47.5 Hz under load)",
    "avr_voltage": "over/under voltage shutdown (> 10 % from 230 V)",
}


def ambient_temperature(ts, rng):
    """Ambient air temperature (C) for a south-west Nigerian campus: diurnal + seasonal + weather."""
    hour = ts.hour + ts.minute / 60
    doy = ts.dayofyear
    seasonal = 1.8 * np.cos(2 * np.pi * (doy - 60) / 365)          # hottest around Feb-Mar
    diurnal = 4.0 * np.sin(2 * np.pi * (hour - 9) / 24)             # warmest mid-afternoon
    days = (ts.normalize() - ts[0].normalize()).days
    weather = rng.normal(0, 1.3, days.max() + 1)[days]
    return 27.0 + seasonal + diurnal + weather


def outage_schedule(ts, rng):
    """Boolean array: True while the grid is down (generator runs on AMF start)."""
    n_days = (ts[-1] - ts[0]).days + 1
    down = np.zeros(len(ts), bool)
    t0 = ts[0].normalize()
    for d in range(n_days):
        for _ in range(rng.poisson(1.6)):
            start_h = rng.choice(np.arange(24), p=_hour_weights())
            dur_min = int(np.clip(rng.lognormal(np.log(150), 0.7), 20, 600))
            s = t0 + pd.Timedelta(days=d, hours=int(start_h), minutes=int(rng.integers(0, 60)))
            i0 = ts.searchsorted(s)
            i1 = ts.searchsorted(s + pd.Timedelta(minutes=dur_min))
            down[i0:i1] = True
    # weekly 15-minute exercise run on Monday 10:00
    exercise = (ts.day_of_week == 0) & (ts.hour == 10) & (ts.minute < 15)
    return down | exercise


def _hour_weights():
    w = np.ones(24)
    w[7:22] = 3.0        # outages during the day and evening matter most (and load shedding)
    return w / w.sum()


def load_fraction(ts, rng, n):
    """Fraction of 16 kW demanded by the building (Comp. Sci Annex style profile)."""
    h = ts.hour.values
    weekday = ts.day_of_week.values < 5
    base = np.select([(h >= 8) & (h < 17), (h >= 17) & (h < 22)], [0.62, 0.38], 0.18)
    base = np.where(weekday, base, base * 0.6)
    ar = np.zeros(n)
    eps = rng.normal(0, 0.05, n)
    for i in range(1, n):                       # slow random variation in demand
        ar[i] = 0.97 * ar[i - 1] + eps[i]
    spikes = rng.random(n) < 0.004              # occasional big equipment switched on
    return np.clip(base + ar * 0.5 + spikes * rng.uniform(0.15, 0.35, n), 0.05, 1.05)


def simulate_unit(uid, start, days, rng, n_faults=None):
    ts = pd.date_range(start, periods=days * 24 * 60 // STEP_MIN, freq=f"{STEP_MIN}min")
    n = len(ts)
    amb = ambient_temperature(ts, rng)
    grid_down = outage_schedule(ts, rng)
    demand = load_fraction(ts, rng, n)

    # --- unit-specific constants (manufacturing spread, installation) ---
    thermostat = rng.uniform(80, 84)
    heat_rise_full = rng.uniform(5, 9)           # extra coolant C at full load
    oil_warm = rng.uniform(3.4, 4.2)             # bar at operating temperature
    charge_v = rng.uniform(13.7, 14.2)
    rest_v = rng.uniform(12.55, 12.8)
    f_noload = rng.uniform(51.3, 51.7)           # mechanical governor droop
    droop_hz = rng.uniform(1.3, 1.7)
    phase_w = 1 + np.clip(rng.normal(0, 0.06, 3), -0.15, 0.15)
    phase_w = phase_w / phase_w.mean()
    pf_mean = rng.uniform(0.82, 0.9)
    tank_l = float(rng.choice([65.0, 150.0]))
    fuel_lph_noload, fuel_lph_per_kw = 0.9, rng.uniform(0.24, 0.28)

    # --- fault episodes: onset, duration to failure ---
    if n_faults is None:
        n_faults = rng.choice([0, 1, 2, 3], p=[0.15, 0.35, 0.35, 0.15])
    episodes = []
    cursor = ts[0] + pd.Timedelta(days=int(rng.integers(10, 40)))
    for _ in range(n_faults):
        f = FAULT_NAMES[rng.integers(len(FAULT_NAMES))]
        dmin, dmax = FAULTS[f]
        dur = float(rng.uniform(dmin, dmax))
        if cursor + pd.Timedelta(days=dur) >= ts[-1]:
            break
        episodes.append({"fault": f, "onset": cursor, "days": dur, "shape": rng.uniform(1.6, 2.6),
                         "avr_sign": rng.choice([-1, 1]), "completed": False, "shutdown_time": None})
        cursor = cursor + pd.Timedelta(days=dur + float(rng.uniform(20, 70)))

    # --- state ---
    coolant = amb[0]
    fuel = tank_l
    run_h = float(rng.uniform(200, 3000))
    since_service_h = float(rng.uniform(0, 200))
    minutes_running = 0
    repaired_until = ts[0]
    ep_i = 0
    rows = []
    for i in range(n):
        t = ts[i]
        # active fault and its severity (0 at onset -> 1 at failure)
        fault, sev, dtf, ep = "none", 0.0, np.nan, None
        while ep_i < len(episodes) and (episodes[ep_i].get("completed") or t < episodes[ep_i]["onset"]):
            if episodes[ep_i].get("completed"):
                ep_i += 1
                continue
            break
        if ep_i < len(episodes) and t >= episodes[ep_i]["onset"]:
            ep = episodes[ep_i]
            if ep.get("completed"):
                ep_i += 1
                ep = None
            else:
                frac = (t - ep["onset"]) / pd.Timedelta(days=ep["days"])
                sev = float(frac ** ep["shape"])
                fault = ep["fault"]
                dtf = ep["days"] * (1 - frac)

        running = grid_down[i] and t >= repaired_until
        if not running:
            coolant = amb[i] + (coolant - amb[i]) * np.exp(-STEP_MIN / 45)   # cools down
            minutes_running = 0
            continue

        load = demand[i]
        # fuel-system fault: the engine cannot deliver full power
        cap = 1.0 - (0.55 * sev if fault == "fuel_system" else 0.0)
        shortfall = max(0.0, load - cap)

        # coolant temperature: warms toward a target; cooling fault raises the target
        target = thermostat + heat_rise_full * load + 0.18 * (amb[i] - 27)
        if fault == "cooling_system":
            target += sev * (15 + 6 * load) + sev * 0.4 * max(0.0, amb[i] - 27)
        if fault == "lubrication":
            target += 2.5 * sev
        tau = 10.0 if minutes_running < 30 else 6.0
        coolant = target + (coolant - target) * np.exp(-STEP_MIN / tau)

        # oil pressure: higher when cold, lower when hot, falls with wear or lubrication fault
        oil = oil_warm + 1.1 * np.exp(-minutes_running / 20) - 0.015 * max(0.0, coolant - 82) \
            - 0.00012 * since_service_h
        if fault == "lubrication":
            oil *= (1 - 0.82 * sev)

        # battery: charged by the engine's charge alternator while running
        batt = charge_v - 0.25 * np.exp(-minutes_running / 15)
        if fault == "charging_alternator":
            batt = charge_v - (charge_v - rest_v) * sev - 1.8 * max(0.0, sev - 0.7) / 0.3 * min(1.0, minutes_running / 120)

        # frequency (= engine speed / 30): governor droop, dips when the engine cannot hold the load
        freq = f_noload - droop_hz * min(load, cap) - 9.0 * shortfall
        if fault == "fuel_system":
            freq -= 4.0 * sev
        f_noise = 0.05 + (0.25 * sev if fault == "fuel_system" else 0.0)

        # voltage: AVR holds 230 V; failing AVR drifts and becomes unstable
        v_mean = V_LN + 1.0 - 3.0 * load - 25 * shortfall
        v_noise = 0.8
        if fault == "avr_voltage":
            v_mean += ep["avr_sign"] * 21 * sev
            v_noise += 7 * sev
        volts = v_mean + rng.normal(0, v_noise, 3) + rng.normal(0, 0.4, 3)

        pf = float(np.clip(rng.normal(pf_mean, 0.015), 0.7, 0.98))
        kw = RATED_KW * min(load, cap + 0.02) * (freq / 50) ** 0.5
        p_phase = kw / 3 * phase_w * (1 + rng.normal(0, 0.02, 3))
        amps = p_phase * 1000 / (volts * pf)

        burn = (fuel_lph_noload + fuel_lph_per_kw * kw) * (1 + (0.35 * sev if fault == "fuel_system" else 0.0))
        fuel -= burn * STEP_MIN / 60
        if fuel < 0.25 * tank_l:
            fuel = tank_l                                   # refuelled

        minutes_running += STEP_MIN
        run_h += STEP_MIN / 60
        since_service_h += STEP_MIN / 60
        if since_service_h >= 250 and fault != "lubrication":
            since_service_h = 0.0                           # routine service (oil and filters)

        # failure check: the DSE shutdown the fault ends in
        failed = (ep is not None) and (
            (fault == "cooling_system" and coolant >= 98) or
            (fault == "lubrication" and oil <= 1.5) or
            (fault == "charging_alternator" and batt <= 12.0) or
            (fault == "fuel_system" and freq < 47.5) or
            (fault == "avr_voltage" and abs(np.mean(volts) - V_LN) > 23))

        rows.append((uid, t, amb[i] + rng.normal(0, 0.3), load, minutes_running,
                     round(coolant + rng.normal(0, 0.4)), round(oil + rng.normal(0, 0.05), 1),
                     round(batt + rng.normal(0, 0.03), 2), round(freq + rng.normal(0, f_noise), 1),
                     *np.round(volts), *np.round(amps, 1), round(kw, 2), round(pf, 2),
                     round(100 * fuel / tank_l), round(run_h, 2), round(since_service_h, 1),
                     fault, round(sev, 3), dtf, failed))

        if failed:
            # shutdown, technician repairs within 1-3 days; the fault episode ends here
            # CRITICAL: seal the episode immediately so it cannot leak into later restarted rows.
            ep["completed"] = True
            ep["shutdown_time"] = t
            ep["days"] = (t - ep["onset"]) / pd.Timedelta(days=1)
            ep_i += 1
            repaired_until = t + pd.Timedelta(days=float(rng.uniform(1, 3)))
            if fault == "lubrication":
                since_service_h = 0.0
            minutes_running = 0

    cols = ["unit", "time", "ambient_c", "load_frac", "minutes_running", "coolant_c", "oil_bar",
            "battery_v", "freq_hz", "v_l1", "v_l2", "v_l3", "i_l1", "i_l2", "i_l3", "kw", "pf",
            "fuel_pct", "run_hours", "hours_since_service", "fault_type", "severity",
            "days_to_failure", "failure_event"]
    df = pd.DataFrame(rows, columns=cols)
    df["engine_rpm"] = (df.freq_hz * 30).round()
    # days_to_failure is defined only while a fault episode is active, measured to the actual shutdown
    for e in episodes:
        end = e["onset"] + pd.Timedelta(days=e["days"])
        m = (df.time >= e["onset"]) & (df.time <= end)
        df.loc[m, "days_to_failure"] = (end - df.loc[m, "time"]).dt.total_seconds() / 86400
    return df, episodes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--units", type=int, default=40)
    ap.add_argument("--days", type=int, default=365)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    rng = np.random.default_rng(a.seed)
    frames, summary = [], []
    for u in range(a.units):
        df, eps = simulate_unit(f"SIM-{u:02d}", "2025-01-01", a.days, rng)
        frames.append(df)
        for e in eps:
            failed = bool(df.loc[df.fault_type == e["fault"], "failure_event"].any())
            summary.append({"unit": f"SIM-{u:02d}", "fault": e["fault"], "onset": e["onset"].date(),
                            "days_to_failure": round(e["days"], 1), "ended_in_shutdown": failed})
        print(f"unit {u + 1}/{a.units}: {len(df):,} running rows, faults: {[e['fault'] for e in eps]}", flush=True)
    data = pd.concat(frames, ignore_index=True)
    data["data_origin"] = "simulated"
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    data.to_csv(OUT, index=False, compression="gzip")
    s = pd.DataFrame(summary)
    s.to_csv(OUT.replace(".csv.gz", "_episodes.csv"), index=False)
    print(f"\nrows: {len(data):,}  units: {a.units}  running share of time: {len(data) / (a.units * a.days * 288):.1%}")
    print("fault episodes:\n" + s.groupby("fault").agg(episodes=("unit", "size"), shutdowns=("ended_in_shutdown", "sum"),
                                                       median_days=("days_to_failure", "median")).to_string())
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
