"""Turn a phone accelerometer recording on the generator into vibration velocity (mm/s RMS).

Run in the VS Code terminal from the project folder:
    python ml/convert_phone_vibration.py                                   (uses data/live/vibra from gen.csv)
    python ml/convert_phone_vibration.py "data/live/<other file>.csv"

Input: a phone sensor app export (e.g. phyphox "Acceleration without g" or "with g") with columns
    Time (s), Acceleration x (m/s^2), Acceleration y (m/s^2), Acceleration z (m/s^2)

Why convert: machine vibration limits (ISO 10816 / 20816) are given as velocity RMS in mm/s, and the
dashboard uses that unit. A phone measures acceleration in m/s^2, including gravity (about 9.8 on the
axis that points down).

Steps, for each 1-second window:
  1. remove the mean of each axis (gravity) and taper the window
  2. go to the frequency domain and keep only 10 Hz and above, the band ISO 10816 uses; this drops
     gravity, hand movement and phone tilt, which would swamp the engine vibration if integrated
  3. turn acceleration into velocity: divide by 2*pi*f at each frequency
  4. velocity RMS of each axis; the three axes are combined (root of the sum of squares); m/s -> mm/s
Limits: a phone samples at about 100-500 Hz, so only vibration below half that rate is seen, and
the phone must be held firmly against the machine. Treat the numbers as an indication, not a
calibrated measurement.

Output: Frontend/public/twin/gen001_vibration.json (the 3D twin replays it) and
        data/live/gen001_vibration_mms.csv (time,vibration_mms: the upload format).
"""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "data", "live", "vibra from gen.csv")
OUT_JSON = os.path.join(ROOT, "Frontend", "public", "twin", "gen001_vibration.json")
OUT_CSV = os.path.join(ROOT, "data", "live", "gen001_vibration_mms.csv")
# ISO 10816-3 style zones for a small machine (velocity RMS, mm/s)
ZONES = [(1.8, "A: good"), (4.5, "B: acceptable"), (11.2, "C: unsatisfactory: plan a check"), (float("inf"), "D: unacceptable: risk of damage")]


def zone(v):
    return next(name for limit, name in ZONES if v <= limit)


def main():
    print(f"Step 1: reading {SRC}", flush=True)
    df = pd.read_csv(SRC)
    t = df.iloc[:, 0].to_numpy(float)
    axes = [c for c in df.columns if "acceleration" in c.lower() and any(f" {a} " in c.lower() for a in "xyz")]
    if len(axes) != 3:
        raise SystemExit(f"expected x, y and z acceleration columns, found: {list(df.columns)}")
    dt = float(np.median(np.diff(t)))
    rate = 1.0 / dt
    win = max(3, int(round(rate)))          # samples in one second
    print(f"  {len(df):,} samples over {t[-1] - t[0]:.0f} s, about {rate:.0f} samples per second")

    print("Step 2: per second, keep 10 Hz and above (ISO 10816 band) and turn acceleration into velocity", flush=True)
    # In the frequency domain, velocity = acceleration / (2 pi f). Working per frequency and dropping
    # everything below 10 Hz removes gravity, hand movement and phone tilt, which would otherwise swamp
    # the engine's vibration when integrated.
    acc_all = df[axes].to_numpy(float)
    sec = np.floor(t - t[0]).astype(int)
    rows = []
    for s in np.unique(sec):
        m = sec == s
        n = int(m.sum())
        if n < win // 2:
            continue
        a = acc_all[m] - acc_all[m].mean(axis=0)
        a = a * np.hanning(n)[:, None] / np.sqrt(np.mean(np.hanning(n) ** 2))   # window, energy kept
        spec = np.fft.rfft(a, axis=0)
        f = np.fft.rfftfreq(n, d=dt)
        band = f >= 10.0
        vel = np.zeros_like(spec)
        vel[band] = spec[band] / (2j * np.pi * f[band, None])
        # Parseval: RMS from the one-sided spectrum
        v_rms = np.sqrt(np.sum(2 * np.abs(vel[1:]) ** 2, axis=0) / n ** 2)
        a_rms = np.sqrt(np.sum(2 * np.abs(spec[1:][band[1:]]) ** 2, axis=0) / n ** 2)
        rows.append({"second": int(s), "vibration_mms": round(float(np.sqrt(np.sum(v_rms ** 2)) * 1000.0), 3),
                     "accel_rms_ms2": round(float(np.sqrt(np.sum(a_rms ** 2))), 3)})
    print("Step 3: velocity RMS for each second (axes combined)", flush=True)
    out = pd.DataFrame(rows)
    med, p95 = float(out.vibration_mms.median()), float(out.vibration_mms.quantile(0.95))
    print(f"  {len(out)} seconds: median {med:.2f} mm/s ({zone(med)}), 95th percentile {p95:.2f} mm/s, max {out.vibration_mms.max():.2f}")

    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w") as fh:
        json.dump({"asset": "GEN-001", "source": os.path.basename(SRC), "data_origin": "real",
                   "method": "phone accelerometer -> gravity removed -> integrated -> 1 s velocity RMS (mm/s)",
                   "sample_rate_hz": round(rate, 1), "seconds": len(out),
                   "median_mms": round(med, 3), "p95_mms": round(p95, 3), "zone": zone(med),
                   "zones": [{"up_to_mms": None if np.isinf(l) else l, "name": n} for l, n in ZONES],
                   "series": out.to_dict("records")}, fh)
    start = pd.Timestamp("2026-11-17 09:00:00")
    pd.DataFrame({"time": [start + pd.Timedelta(seconds=int(s)) for s in out.second], "vibration_mms": out.vibration_mms}) \
        .to_csv(OUT_CSV, index=False, date_format="%Y-%m-%d %H:%M:%S")
    print(f"Step 4: saved {OUT_JSON}\n        and {OUT_CSV}")


if __name__ == "__main__":
    main()
