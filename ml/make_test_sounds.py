"""Make SYNTHETIC test recordings of a 4-cylinder diesel generator at 1,500 rpm, to check ml/acoustic.py.

These are NOT recordings of GEN-001: they are built from the physics of the engine sound (combustion pulses at
50 Hz, engine-cycle rhythm, mechanical noise) with one known fault added each, and their names say so.
Use them to show what each diagnosis looks like; use a real recording of the generator for real results.

Run in the VS Code terminal from the project folder:
    python ml/make_test_sounds.py        (writes data/live_samples/sounds/*.wav and checks each one)
"""
import os
import sys

import numpy as np
from scipy import signal
from scipy.io import wavfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import acoustic as A  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "live_samples", "sounds")
SR, SECS = A.SR, 20
rng = np.random.default_rng(7)
t = np.arange(SR * SECS) / SR


def engine(firing=50.0, wander=0.0, miss_cyl=None, loud=1.0):
    """combustion pulses (one per cylinder firing), each a short decaying burst of filtered noise"""
    x = np.zeros_like(t)
    # instantaneous firing rate (hunting = slow wander of speed)
    rate = firing * (1 + wander * np.sin(2 * np.pi * 0.35 * t))
    phase = np.cumsum(rate) / SR
    fires = np.where(np.diff(np.floor(phase)) > 0)[0]
    burst = np.exp(-np.arange(int(0.012 * SR)) / (0.003 * SR))
    for k, i in enumerate(fires):
        if miss_cyl is not None and k % CYL == miss_cyl:
            amp = 0.15                              # weak / missing combustion in one cylinder
        else:
            amp = 1.0 + 0.08 * rng.standard_normal()
        seg = burst * amp
        x[i:i + len(seg)] += seg[: len(x) - i]
    body = signal.sosfilt(signal.butter(4, [60, 2500], btype="band", fs=SR, output="sos"), x * rng.standard_normal(len(x)) * 0.6 + x)
    mech = signal.sosfilt(signal.butter(2, [300, 6000], btype="band", fs=SR, output="sos"), rng.standard_normal(len(t))) * 0.04
    return loud * (body / np.max(np.abs(body)) * 0.5 + mech)


CYL = 4
cases = {
    "GEN-001_sound_SYNTHETIC_healthy": engine(),
    "GEN-001_sound_SYNTHETIC_misfire": engine(miss_cyl=2),
    "GEN-001_sound_SYNTHETIC_speed_hunting": engine(wander=0.035),
}
knock = engine()
for i in rng.choice(len(t) - 200, 60, replace=False):     # sharp metallic impacts
    ring = np.sin(2 * np.pi * 3200 * np.arange(160) / SR) * np.exp(-np.arange(160) / 25)
    knock[i:i + 160] += 0.9 * ring
cases["GEN-001_sound_SYNTHETIC_knocking"] = knock
cases["GEN-001_sound_SYNTHETIC_bearing_whine"] = engine() + 0.03 * np.sin(2 * np.pi * 5400 * t)
sq = engine()
for h in (1, 2, 3):
    sq += (0.14 / h) * np.sin(2 * np.pi * h * (2300 * t + 0.4 * np.sin(2 * np.pi * 3 * t)))   # slight wobble, like a slipping belt
cases["GEN-001_sound_SYNTHETIC_belt_squeal"] = sq

os.makedirs(OUT, exist_ok=True)
base_feat = A.features(cases["GEN-001_sound_SYNTHETIC_healthy"])
for name, x in cases.items():
    x = x / np.max(np.abs(x)) * 0.8
    wavfile.write(os.path.join(OUT, name + ".wav"), SR, (x * 32767).astype(np.int16))
    feat = A.features(x.astype(np.float32))
    d = A.diagnose(feat, {"features": base_feat})
    print(f"{name:45s} rpm {feat['rpm']}  -> {d['status']:6s} {[f['key'] for f in d['findings']]}")
print(f"saved to {os.path.relpath(OUT, ROOT)}")
