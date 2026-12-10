"""Make realistic SAMPLE upload files for GEN-001 and PUMP-001 (synthetic, clearly labelled).

Run in the VS Code terminal from the project folder:
    python ml/make_sample_uploads.py

Writes four files to data/live_samples/, one reading per minute, like a cheap data logger:
    GEN-001_sample_simulated_healthy.csv   a day of grid outages: 3 generator runs, all healthy
    GEN-001_sample_simulated_small_dip.csv the same day, with one mild episode in the hot afternoon at peak load
                                         (coolant a few C warmer, a little more vibration) that settles again:
                                         health dips slightly, stays healthy, no alert
    GEN-001_sample_simulated_fault.csv     the same day, but in the last run the radiator clogs
                                         and the engine mounting loosens (temperature and vibration rise)
    PUMP-001_sample_simulated_healthy.csv  two days of pump cycles, healthy
    PUMP-001_sample_simulated_fault.csv    the same two days, a bearing wears in the second afternoon
Columns: time, vibration_mms, temperature_c, data_origin (= "synthetic").

Every file says data_origin = synthetic, so the app shows "Sample data (simulated)", never "live
sensors". For a REAL pump file use data/live_samples/pump_real_newater_pump2.csv (university water
pump, Zenodo 13808085) or a recording from the generator converted with convert_phone_vibration.py.

How realistic the numbers are, and where they come from:
  generator temperature  coolant model of ml/simulate_generator.py: thermostat about 82 C + 7 C at full load
                         + 0.18 C per C of outdoor heat, warms up over about 10 minutes after a start,
                         cools down when stopped; DSE alarm 95 C, shutdown 98 C
  generator vibration    a small diesel set on rubber mounts: about 7 mm/s RMS on the frame (ISO 8528-9 range
                         for small sets); it runs at a fixed 1,500 rpm, so load changes it only a few %;
                         short spike at start-up
  pump vibration         the real NeWater Pump 2 level: about 0.6-0.75 mm/s when healthy (pump_anchors.json),
                         about 5 mm/s on its documented failure days; ISO 10816 class I amber 1.8, red 4.5
  pump temperature       real NeWater sensor temperature: about 30-32 C while running
  load / weather         campus pattern: busier 10:00-16:00, hotter early afternoon (Akungba, November)
"""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "live_samples")
DAY = pd.Timestamp("2026-11-17")
DIP = (4.0, 0.05)   # small afternoon episode: +4 C coolant, +5 % vibration at its peak


def ambient(t):
    """Outdoor temperature over the day: about 23 C at 05:00, 33 C at 14:00."""
    h = t.hour + t.minute / 60
    return 28.0 + 5.0 * np.sin((h - 8.0) / 24 * 2 * np.pi)


def campus_load(t, rng):
    """Share of 16 kW rated load: low early morning, labs and offices 10:00-16:00, lights in the evening."""
    h = t.hour + t.minute / 60
    base = 0.32 + 0.38 * np.exp(-((h - 13.0) / 3.2) ** 2) + 0.15 * np.exp(-((h - 20.0) / 1.5) ** 2)
    return float(np.clip(base + rng.normal(0, 0.04), 0.15, 0.95))


def generator(fault: bool, seed: int = 4, dip: tuple[float, float] = (0.0, 0.0)):
    """dip = (extra coolant C, extra vibration share) at the peak of a short afternoon episode."""
    rng = np.random.default_rng(seed)
    runs = [("06:20", "11:40"), ("13:05", "17:35"), ("18:40", "22:30")]   # three outages
    runs = [(DAY + pd.Timedelta(a + ":00"), DAY + pd.Timedelta(b + ":00")) for a, b in [(r[0], r[1]) for r in runs]]
    times = pd.date_range(DAY + pd.Timedelta("05:30:00"), DAY + pd.Timedelta("23:00:00"), freq="1min")
    coolant, rows, mount = ambient(times[0]), [], 7.0
    fault_start = runs[-1][0] + pd.Timedelta(minutes=50)
    fault_end = runs[-1][1]
    for t in times:
        run = next((r for r in runs if r[0] <= t <= r[1]), None)
        amb = ambient(t)
        if run is None:                                  # stopped: engine cools, vibration ~ floor noise
            coolant = amb + (coolant - amb) * np.exp(-1 / 45)
            rows.append((t, round(abs(rng.normal(0.06, 0.02)), 2), round(coolant + rng.normal(0, 0.3), 1)))
            continue
        mins = (t - run[0]).total_seconds() / 60
        load = campus_load(t, rng)
        severity = 0.0
        if fault and t >= fault_start:
            severity = min(1.0, (t - fault_start) / (fault_end - fault_start)) ** 1.3
        bump = np.exp(-(((t - (DAY + pd.Timedelta("14:20:00"))).total_seconds() / 60) / 18.0) ** 2)  # 14:20, about 40 min
        target = 82.0 + 7.0 * load + 0.18 * (amb - 27) + 14.0 * severity + dip[0] * bump   # clogged radiator adds heat
        tau = 10.0 if mins < 30 else 6.0
        coolant = target + (coolant - target) * np.exp(-1 / tau)
        # fixed 1,500 rpm: vibration changes only a few % with load; a loosening mount raises it
        vib = mount * (0.97 + 0.06 * load) * (1 + 1.5 * severity) * (1 + dip[1] * bump)
        if mins < 2:
            vib *= 1.8                                                           # start-up shake
        vib *= 1 + rng.normal(0, 0.05)
        rows.append((t, round(vib, 2), round(coolant + rng.normal(0, 0.35), 1)))
    df = pd.DataFrame(rows, columns=["time", "vibration_mms", "temperature_c"])
    df["data_origin"] = "synthetic"
    return df


def pump(fault: bool, seed: int = 9):
    rng = np.random.default_rng(seed)
    start, end = DAY - pd.Timedelta(days=1), DAY + pd.Timedelta("23:59:00")
    times = pd.date_range(start, end, freq="1min")
    # pump cycles: the tank level switch starts the pump every 50-90 min by day, every 2-3 h at night
    on = np.zeros(len(times), bool)
    k = 0
    while k < len(times):
        h = times[k].hour
        k += int(rng.uniform(50, 90) if 5 <= h < 23 else rng.uniform(120, 180))
        dur = int(rng.uniform(12, 22))
        on[k:k + dur] = True
        k += dur
    surface, rows = 29.0, []
    fault_start = DAY + pd.Timedelta("12:00:00")
    for t, running in zip(times, on):
        amb = ambient(t) - 1.0          # pump house shade
        severity = min(1.0, max(0.0, (t - fault_start).total_seconds() / (11 * 3600))) ** 1.4 if fault else 0.0
        if running:
            target = amb + 3.5 + 7.0 * severity                                   # worn bearing runs hot
            surface = target + (surface - target) * np.exp(-1 / 8)
            vib = 0.70 * (1 + 4.5 * severity) * (1 + rng.normal(0, 0.06))       # 0.7 -> about 3.8 mm/s
        else:
            surface = amb + (surface - amb) * np.exp(-1 / 25)
            vib = abs(rng.normal(0.08, 0.02))
        rows.append((t, round(vib, 2), round(surface + rng.normal(0, 0.2), 1)))
    df = pd.DataFrame(rows, columns=["time", "vibration_mms", "temperature_c"])
    df["data_origin"] = "synthetic"
    return df


def check(name, df, aid):
    """Score the file exactly as the upload would, and print what the dashboard will show."""
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import live_readings as L
    spec = L.LIVE_SPECS[aid]
    raw = df.drop(columns=["data_origin"]).copy()
    rows = L.to_rows(raw, spec)
    scored, meta = L.score(rows, spec)
    last = scored.iloc[-1]
    worst = scored["health"].min() if "health" in scored else None
    print(f"  {name}: {len(df):,} readings, {len(rows)} running 5-min rows, learned normal from {meta['learning_rows']} rows")
    print(f"     normal: " + ", ".join(f"{k} {v['median']:.2f}" if isinstance(v, dict) and 'median' in v else f"{k} {v}" for k, v in meta["normal"].items()))
    print(f"     at the end: health {last.get('health')}, status {last.get('status')}, alert {last.get('alert_state', last.get('alert'))}; lowest health in the file {worst}")


def main():
    os.makedirs(OUT, exist_ok=True)
    files = {
        "GEN-001_sample_simulated_healthy.csv": ("GEN-001", generator(False)),
        "GEN-001_sample_simulated_small_dip.csv": ("GEN-001", generator(False, dip=DIP)),
        "GEN-001_sample_simulated_fault.csv": ("GEN-001", generator(True)),
        "PUMP-001_sample_simulated_healthy.csv": ("PUMP-001", pump(False)),
        "PUMP-001_sample_simulated_fault.csv": ("PUMP-001", pump(True)),
    }
    for name, (aid, df) in files.items():
        df.to_csv(os.path.join(OUT, name), index=False, date_format="%Y-%m-%d %H:%M:%S")
        check(name, df, aid)
    print(f"saved to {OUT}")


if __name__ == "__main__":
    main()
