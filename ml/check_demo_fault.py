"""Show, second by second, what the models see during one fault-injection demo.

Run in the VS Code terminal from the project folder:
    python ml/check_demo_fault.py                  (every fault: how the alert changes, start to end)
    python ml/check_demo_fault.py cooling_system   (one fault in detail; also lubrication, fuel_system, ...)

Prints the fault size, health, the alert on screen, the classifier's top guesses and the
deviation of each reading, every 5 seconds from Start demo to the end of the demo run.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
fault = sys.argv[1] if len(sys.argv) > 1 else "all"
print(f"loading the model service (scores the replay and the demo scenarios)...", flush=True)
import serve_generator as S  # noqa: E402

if fault == "all":
    # one line per fault: every change of the alert on screen, with the second it happened
    for name, f in S.DEMOS.items():
        shown, changes = None, []
        for sec in range(0, len(f) - S._warmup):
            a = str(f["alert_state"].iat[S._warmup + sec])
            if a != shown:
                changes.append(f"{sec}s {a}")
                shown = a
        ok_parts = {"part:" + S.D.FAULTS[name]["part"]} | ({"part:alternator"} if name == "fuel_system" else set())   # fuel shows as low frequency, an alternator-part reading
        wrong = [c for c in changes if c.split(" ", 1)[1] not in ("none", "nan", name) and c.split(" ", 1)[1] not in ok_parts]
        print(f"{name:20s} max size {S.D.FAULTS[name]['severity_max']:.2f} | {' -> '.join(changes)}"
              f"{'   <-- WRONG NAME' if wrong else '   ok'}")
    sys.exit(0)
f = S.DEMOS[fault]
cls = [c for c in S.CLASSES if c != "none"]
print(f"\n{fault}: {len(f) - S._warmup} seconds of demo")
print("  sec | size | health status   | alert on screen      | top classifier guesses              | d_coolant d_oil  d_batt d_freq d_volt")
for sec in range(0, len(f) - S._warmup):
    r = f.iloc[S._warmup + sec]
    if sec % 5 and sec not in (len(f) - S._warmup - 1,):
        continue
    probs = sorted(((r[f"p_{c}"], c) for c in cls), reverse=True)[:2]
    guess = ", ".join(f"{c} {p:.2f}" for p, c in probs)
    d = [r.get(f"d_{s}") for s in ("coolant_c", "oil_bar", "battery_v", "freq_hz", "v_avg")]
    print(f"  {sec:3d} | {r['severity']:.2f} | {r['health']:>4.0f} {str(r['status']):<10} | {str(r['alert_state']):<20} | {guess:<35} | "
          + " ".join(f"{x:6.2f}" for x in d))
