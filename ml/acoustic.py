"""Acoustic monitoring for GEN-001: listen to the generator, say why it sounds the way it does, and what to do.

Input: mono audio as float32 samples (the browser decodes any recording, or the live microphone, and sends
16 kHz samples). Works on a phone or laptop microphone held near the engine, about 1 m away.

HOW IT DECIDES (signal processing grounded in how a diesel engine sounds; no labelled library of generator
fault sounds exists to train a classifier on, so each finding is a rule with the evidence it rests on):
  engine speed  a 4-cylinder 4-stroke fires twice per turn: firing frequency = rpm / 60 x 2. At 1,500 rpm that
                is 50 Hz. It is read from the loudness envelope (the "beat" of the combustion), so the phone
                does not need to hear 50 Hz itself.
  misfire       one cylinder not firing breaks the rhythm: the envelope gets a strong component at the engine
                CYCLE rate (firing / 4 = 12.5 Hz) compared with the firing rate.
  knocking      sharp metallic impacts: spiky (high kurtosis, high crest factor) sound in 1-6 kHz.
  speed hunting the firing frequency wanders over the recording (governor / fuel supply).
  whine         a narrow, steady tone well above the engine noise: bearings (alternator, water pump, fan) or
                a slipping belt (squeal, 1-4 kHz).
  hiss          broad, flat high-frequency noise: exhaust or air leak.
  louder        compared with THIS generator's saved normal recording (same idea as every other part:
                each machine against its own normal).
A finding is "likely", not certain: a sound points to a part to check, the technician confirms.
"""
from __future__ import annotations

import json
import os

import numpy as np
from scipy import signal

SR = 16000
CYLINDERS = 4
RATED_RPM = 1500
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASELINE_DIR = os.path.join(ROOT, "data", "live")

FIX = {
    "misfire": {"title": "Misfire: one cylinder is not firing properly", "part": "engine", "severity": "red",
                "why": "The firing rhythm is uneven: beats at the engine cycle rate ({cycle:.1f} Hz) and its multiples next to the firing rate ({firing:.1f} Hz).",
                "steps": ["Reduce the load and plan to stop the generator soon", "Check the injector of each cylinder (swap-test or pop-test)",
                          "Check the fuel filter and water separator; drain water", "Check valve clearances; a compression test confirms a weak cylinder"],
                "parts": ["Fuel filter", "Injector (nozzle)", "Valve cover gasket"]},
    "knock": {"title": "Knocking: sharp metallic impacts", "part": "engine", "severity": "red",
              "why": "The sound is spiky in 1-6 kHz (kurtosis {kurt:.1f}, normal is about 3).",
              "steps": ["Stop the generator if the knock grows with load", "Check the fuel quality (contaminated or wrong diesel)",
                        "Check the injection timing and injectors", "If it stays: check big-end and main bearings (oil analysis for metal)"],
              "parts": ["Fresh diesel", "Injector", "Engine oil and filter"]},
    "hunting": {"title": "Speed hunting: engine speed rises and falls", "part": "fuel", "severity": "amber",
                "why": "The firing frequency wanders by {wander:.1f} % over the recording (steady engines stay within about 1 %).",
                "steps": ["Check the fuel filter and the fuel lift pump", "Check for air in the fuel lines; bleed the system",
                          "Check the governor linkage and its setting"],
                "parts": ["Fuel filter", "Fuel line seals"]},
    "whine": {"title": "Whine: a steady high tone ({tone:.0f} Hz)", "part": "alternator", "severity": "amber",
              "why": "A narrow tone {prom:.0f} dB above the surrounding noise. Typical of a worn bearing (alternator, water pump, fan) or a belt.",
              "steps": ["With the generator stopped, spin the fan / pulleys by hand and feel for roughness", "Check the alternator and water-pump bearings for play",
                        "Check the fan belt tension and glazing", "Grease or replace the noisy bearing"],
              "parts": ["Bearing (alternator / water pump)", "Fan belt"]},
    "squeal": {"title": "Belt squeal ({tone:.0f} Hz)", "part": "cooling", "severity": "amber",
               "why": "A loud tone in 1-4 kHz with its own harmonics, the pattern of a slipping belt.",
               "steps": ["Check the fan-belt tension (about 10 mm deflection)", "Replace a glazed or cracked belt", "Check the pulleys are aligned"],
               "parts": ["Fan belt"]},
    "hiss": {"title": "Hissing: exhaust or air leak", "part": "engine", "severity": "amber",
             "why": "Broad, flat noise above 4 kHz (flatness {flat:.2f}) that is {db:+.1f} dB stronger than this generator's normal.",
             "steps": ["Look for soot marks at the exhaust manifold and joints", "Check the manifold gasket and clamps",
                       "Check the air intake hoses and the turbo connections"],
             "parts": ["Exhaust manifold gasket", "Hose clamps"]},
    "louder": {"title": "Louder than this generator's normal ({db:+.1f} dB)", "part": "engine", "severity": "amber",
               "why": "Overall level is {db:+.1f} dB above the saved normal recording at a similar distance.",
               "steps": ["Check engine mounts and loose canopy panels", "Check the exhaust silencer", "Compare again under the same load and distance"],
               "parts": ["Engine mounts", "Panel fasteners"]},
    "slow": {"title": "Engine speed off: {rpm:.0f} rpm", "part": "fuel", "severity": "amber",
             "why": "The firing rhythm gives {rpm:.0f} rpm; a 50 Hz generator should run at 1,500 rpm.",
             "steps": ["Check the frequency on the DSE screen", "Reduce the load if the engine is overloaded", "Check fuel supply and governor setting"],
             "parts": ["Fuel filter"]},
}


def _band(x, lo, hi):
    sos = signal.butter(4, [lo / (SR / 2), min(hi, SR / 2 - 50) / (SR / 2)], btype="band", output="sos")
    return signal.sosfiltfilt(sos, x)


def _env_spectrum(x, fmax=120.0):
    """spectrum of the loudness envelope: the combustion 'beat'"""
    env = np.abs(signal.hilbert(_band(x, 100, 3000)))
    env = signal.decimate(env - env.mean(), 40)          # 400 Hz
    f, p = signal.welch(env, fs=SR / 40, nperseg=min(len(env), 2048))
    keep = (f > 2) & (f < fmax)
    return f[keep], p[keep], env


def features(x: np.ndarray) -> dict:
    x = np.asarray(x, dtype=np.float64)
    x = x - x.mean()
    secs = len(x) / SR
    rms = float(np.sqrt(np.mean(x ** 2)) + 1e-12)
    f, psd = signal.welch(x, fs=SR, nperseg=4096)
    tot = psd.sum() + 1e-20
    bands = {name: float(10 * np.log10(psd[(f >= lo) & (f < hi)].sum() / tot + 1e-12))
             for name, (lo, hi) in {"low": (20, 200), "mid": (200, 1000), "high": (1000, 4000), "top": (4000, 7900)}.items()}
    # firing frequency from the envelope (search 30-70 Hz, around 50 Hz)
    fe, pe, env = _env_spectrum(x)
    win = (fe >= 30) & (fe <= 70)
    firing = float(fe[win][np.argmax(pe[win])]) if win.any() else None
    rpm = firing * 60 * 2 / CYLINDERS if firing else None
    beat_strength = float(pe[win].max() / (np.median(pe) + 1e-20)) if win.any() else 0.0
    cyc = None
    if firing:   # beats at 1/4, 2/4 and 3/4 of the firing rate appear when one cylinder fires weakly
        peaks = []
        for frac in (0.25, 0.5, 0.75):
            cw = (fe > firing * frac * 0.92) & (fe < firing * frac * 1.08)
            if cw.any():
                peaks.append(pe[cw].max())
        cyc = float(sum(peaks) / (pe[win].max() + 1e-20)) if peaks else None
    # speed wander: firing frequency in 2-second slices
    wander = None
    if firing and secs >= 6:
        fs_slices = []
        for k in range(int(secs // 2)):
            seg = x[int(k * 2 * SR):int((k + 1) * 2 * SR)]
            fk, pk, _ = _env_spectrum(seg)
            w = (fk >= firing * 0.8) & (fk <= firing * 1.2)
            if w.any():
                fs_slices.append(fk[w][np.argmax(pk[w])])
        if len(fs_slices) >= 3:
            wander = float(100 * np.std(fs_slices) / np.mean(fs_slices))
    # impulsiveness in 1-6 kHz (knock)
    hb = _band(x, 1000, 6000)
    kurt = float(np.mean(hb ** 4) / (np.mean(hb ** 2) ** 2 + 1e-20))
    crest = float(np.max(np.abs(hb)) / (np.sqrt(np.mean(hb ** 2)) + 1e-12))
    # tonal peak 900-7500 Hz: prominence over the local median (dB)
    m = (f >= 900) & (f <= 7500)
    sm = signal.medfilt(psd[m], 31)
    prom_db = 10 * np.log10(psd[m] / (sm + 1e-20) + 1e-12)
    prom_db[:16] = 0; prom_db[-16:] = 0            # the median filter is not reliable at the edges
    j = int(np.argmax(prom_db))
    tone, prom = float(f[m][j]), float(prom_db[j])
    harm = False
    if 1000 <= tone <= 4000:
        h2 = (f > 1.97 * tone) & (f < 2.03 * tone)
        harm = bool(h2.any() and 10 * np.log10(psd[h2].max() / (np.median(psd[m]) + 1e-20)) > 8)
    # flatness of the top band (hiss)
    t = (f >= 4000) & (f <= 7900)
    flat = float(np.exp(np.mean(np.log(psd[t] + 1e-20))) / (np.mean(psd[t]) + 1e-20))
    # a small spectrum for the screen: 24 log-spaced bands, dB
    edges = np.geomspace(30, 7900, 25)
    spec = [float(10 * np.log10(psd[(f >= a) & (f < b)].mean() + 1e-20)) for a, b in zip(edges[:-1], edges[1:])]
    return {"seconds": round(secs, 1), "level_db": round(20 * np.log10(rms), 1), "bands_db": {k: round(v, 1) for k, v in bands.items()},
            "firing_hz": None if firing is None else round(firing, 2), "rpm": None if rpm is None else round(rpm),
            "beat_strength": round(beat_strength, 1), "cycle_ratio": None if cyc is None else round(cyc, 3),
            "speed_wander_pct": None if wander is None else round(wander, 2), "kurtosis": round(kurt, 2), "crest": round(crest, 1),
            "tone_hz": round(tone), "tone_prominence_db": round(prom, 1), "tone_harmonic": harm, "hiss_flatness": round(flat, 3),
            "spectrum": {"edges_hz": [round(float(e)) for e in edges], "db": [round(v, 1) for v in spec]}}


def _baseline_path(asset):
    return os.path.join(BASELINE_DIR, f"acoustic_baseline_{asset}.json")


def load_baseline(asset="GEN-001"):
    try:
        return json.load(open(_baseline_path(asset)))
    except (OSError, ValueError):
        return None


def save_baseline(feat: dict, asset="GEN-001", note=""):
    os.makedirs(BASELINE_DIR, exist_ok=True)
    data = {"features": feat, "note": note}
    json.dump(data, open(_baseline_path(asset), "w"), indent=1)
    return data


def diagnose(feat: dict, base: dict | None) -> dict:
    found = []
    b = (base or {}).get("features") if base else None

    def add(key, **v):
        fx = FIX[key]
        found.append({"key": key, "title": fx["title"].format(**v), "part": fx["part"], "severity": fx["severity"],
                      "why": fx["why"].format(**v), "steps": fx["steps"], "parts": fx["parts"]})

    running = feat["firing_hz"] is not None and feat["beat_strength"] >= 4 and feat["level_db"] > -55
    if not running:
        return {"running": False, "status": "not running", "summary": "No engine rhythm found: the generator seems to be off, or the microphone is too far away.",
                "findings": [], "compared_with_normal": bool(b)}
    if feat["rpm"] and abs(feat["rpm"] - RATED_RPM) > 75:
        add("slow", rpm=feat["rpm"])
    if feat["cycle_ratio"] is not None and feat["cycle_ratio"] > (max(0.2, 3 * b["cycle_ratio"]) if b and b.get("cycle_ratio") is not None else 0.2):
        add("misfire", cycle=feat["firing_hz"] / 4, firing=feat["firing_hz"])
    if feat["kurtosis"] > (max(6.0, 2 * b["kurtosis"]) if b else 6.0):
        add("knock", kurt=feat["kurtosis"])
    if feat["speed_wander_pct"] is not None and feat["speed_wander_pct"] > 1.5:
        add("hunting", wander=feat["speed_wander_pct"])
    new_tone = not b or abs(feat["tone_hz"] - b["tone_hz"]) > 60 or feat["tone_prominence_db"] > b["tone_prominence_db"] + 6
    if feat["tone_prominence_db"] > 18 and new_tone:
        if feat["tone_harmonic"] and 1000 <= feat["tone_hz"] <= 4000:
            add("squeal", tone=feat["tone_hz"])
        else:
            add("whine", tone=feat["tone_hz"], prom=feat["tone_prominence_db"])
    if b:
        d_top = feat["bands_db"]["top"] - b["bands_db"]["top"]
        if feat["hiss_flatness"] > 0.5 and d_top > 6:
            add("hiss", flat=feat["hiss_flatness"], db=d_top)
        d_level = feat["level_db"] - b["level_db"]
        if d_level > 6 and not found:
            add("louder", db=d_level)
    worst = "red" if any(x["severity"] == "red" for x in found) else "amber" if found else "green"
    summary = ("Sounds normal: steady firing at about {rpm} rpm{cmp}.".format(rpm=feat["rpm"], cmp=", close to this generator's saved normal" if b else "")
               if not found else f"{len(found)} sound finding{'s' if len(found) > 1 else ''}: " + "; ".join(x["title"] for x in found) + ".")
    return {"running": True, "status": worst, "summary": summary, "findings": found, "compared_with_normal": bool(b)}


def analyse(samples: np.ndarray, asset="GEN-001") -> dict:
    if len(samples) < SR * 3:
        raise ValueError("Need at least 3 seconds of sound")
    samples = samples[: SR * 120]                    # first 2 minutes are plenty
    feat = features(samples)
    base = load_baseline(asset)
    out = diagnose(feat, base)
    out["features"] = feat
    out["baseline"] = None if not base else {"note": base.get("note"), "level_db": base["features"]["level_db"], "rpm": base["features"]["rpm"],
                                             "spectrum": base["features"]["spectrum"]}
    return out
