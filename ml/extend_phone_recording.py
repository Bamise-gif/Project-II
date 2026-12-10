"""Extend the real 5-minute phone recording of GEN-001 into a longer upload file, CLEARLY LABELLED.

Run in the VS Code terminal from the project folder:
    python ml/convert_phone_vibration.py          (once: phone export -> data/live/gen001_vibration_mms.csv)
    python ml/extend_phone_recording.py            (90 minutes)
    python ml/extend_phone_recording.py 120        (any length in minutes)

Why: the upload needs at least 1 running hour to learn the machine's normal before it shows colours,
and the recording is about 5 minutes long.

How (block bootstrap, a standard way to lengthen a measured signal without inventing new values):
  1. the real recording is kept unchanged at the start
  2. the rest is filled with random 10-30 second pieces cut from the real recording's steady part
     (after its first 60 s), in random order
So every value in the file was measured on the generator; only the order after minute 5 is new.
Because of that the file says data_origin = synthetic and the app shows "Sample data (simulated)".
Say on stage: "built from our real 5-minute recording", not "an hour of recording".

Output: data/live_samples/GEN-001_extended_from_real_recording_<N>min.csv  (time, vibration_mms, data_origin)
"""
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "live", "gen001_vibration_mms.csv")
MINUTES = int(sys.argv[1]) if len(sys.argv) > 1 else 90
STEADY_FROM_S = 60
rng = np.random.default_rng(25)   # fixed seed: the same file every time

real = pd.read_csv(SRC, parse_dates=["time"])
vals = real["vibration_mms"].to_numpy()
steady = vals[STEADY_FROM_S:]
total = MINUTES * 60
out = list(vals)
while len(out) < total:
    n = int(rng.integers(10, 31))
    start = int(rng.integers(0, len(steady) - n))
    out.extend(steady[start:start + n])
out = np.array(out[:total])

df = pd.DataFrame({"time": real["time"].iloc[0] + pd.to_timedelta(np.arange(total), unit="s"),
                   "vibration_mms": out.round(3), "data_origin": "synthetic"})
name = f"GEN-001_extended_from_real_recording_{MINUTES}min.csv"
path = os.path.join(ROOT, "data", "live_samples", name)
df.to_csv(path, index=False, date_format="%Y-%m-%d %H:%M:%S")
print(f"real recording: {len(vals)} s, median {np.median(vals):.1f} mm/s, range {vals.min():.1f}-{vals.max():.1f}")
print(f"saved {total:,} readings ({MINUTES} min) to data/live_samples/{name}")
print(f"first {len(vals)} s are the real recording unchanged; the rest re-uses real pieces in random order")

# score it exactly as the upload will
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import live_readings as L  # noqa: E402
spec = L.LIVE_SPECS["GEN-001"]
s, meta = L.score(L.to_rows(df.drop(columns=["data_origin"]), spec), spec)
r = s[s.ready]
print(f"app result: {len(s)} running 5-minute rows, colours from row {L.MIN_BASELINE_ROWS}; "
      + (f"health min {int(r.health.min())}, statuses {r.status.value_counts().to_dict()}, alert {sorted(set(r.alert_state))}"
         if len(r) else "still learning (make it longer)"))
