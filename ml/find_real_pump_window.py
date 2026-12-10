"""Find stretches of REAL pump data (NeWater Pump 2, Zenodo 13808085) that stay healthy, for an honest
upload. The pump ran only about 10 minutes a day (it filled a tank), so a window has to span weeks to hold
enough running time. Scores each window exactly as the upload does and lists those without an alert.

Run in the VS Code terminal from the project folder:
    python ml/find_real_pump_window.py 35                 # list healthy 35-day windows
    python ml/find_real_pump_window.py 35 2023-11-20      # save that window as an upload file
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_readings as L  # noqa: E402
from prepare_pump import PUMP_FAILURE_DAYS  # noqa: E402  (documented failure days)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
df = pd.read_csv(os.path.join(ROOT, "data", "live_samples", "pump_real_newater_pump2.csv"), parse_dates=["time"])
print(f"real pump readings: {len(df):,}, {df.time.min()} to {df.time.max()}")
spec = L.LIVE_SPECS["PUMP-001"]
fail = pd.to_datetime(PUMP_FAILURE_DAYS)
res = []
DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 28
if len(sys.argv) > 2:  # save one window, unchanged real readings (no data_origin column = real)
    start = pd.Timestamp(sys.argv[2])
    end = start + pd.Timedelta(days=DAYS)
    w = df[(df.time >= start) & (df.time < end)][["time", "vibration_mms", "temperature_c"]]
    out = os.path.join(ROOT, "data", "live_samples",
                       f"PUMP-001_real_newater_{start.date()}_to_{(end - pd.Timedelta(days=1)).date()}.csv")
    w.round(3).to_csv(out, index=False)
    s, _ = L.score(L.to_rows(w, spec), spec)
    s = s[s.ready]
    print(f"saved {len(w):,} real readings to {os.path.relpath(out, ROOT)}")
    print(f"running 5-minute rows {len(s)}, health min {int(s.health.min())}, below 100 in {100 * (s.health < 100).mean():.0f} %, "
          f"statuses {s.status.value_counts().to_dict()}")
    sys.exit()
for start in pd.date_range(df.time.min().normalize(), df.time.max().normalize(), freq="3D"):
    w = df[(df.time >= start) & (df.time < start + pd.Timedelta(days=DAYS))]
    if len(w) < 500 or w.time.dt.normalize().isin(fail).any():
        continue
    rows = L.to_rows(w[["time", "vibration_mms", "temperature_c"]], spec)
    if len(rows) < 24:
        continue
    s, _ = L.score(rows, spec)
    s = s[s.ready]
    if s.empty:
        continue
    res.append({"start": start.date(), "running_rows": len(rows), "min_health": int(s.health.min()),
                "rows_below_100_pct": round(100 * float((s.health < 100).mean()), 1),
                "rows_not_healthy": int((s.status != "healthy").sum()),
                "alert": bool(s.alert_state.astype(str).ne("none").any()),
                "vib_median": round(float(s.vibration_mms.median()), 2), "temp_median": round(float(s.temperature_c.median()), 1)})
r = pd.DataFrame(res)
if r.empty:
    sys.exit(f"no {DAYS}-day window had enough running time")
print(f"{DAYS}-day windows without an alert:")
print(r[~r.alert].sort_values(["min_health", "running_rows"], ascending=False).to_string(index=False))
