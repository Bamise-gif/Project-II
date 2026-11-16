"""Play every fault-injection demo second by second, as the dashboard would show it.

Run in the VS Code terminal from the project folder:
    python ml/check_demo.py

For each fault: health, status, alert and remaining life every 5 seconds of the demo, and
the second the alert fires. Also checks the replay's "starting" and "off" phases.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
print("Step 1: loading the model service (scores the replay year and the demo scenarios)...", flush=True)
import serve_generator as S  # noqa: E402

print("\nStep 2: each demo, every 10 seconds after pressing Start demo")
for fault, frame in S.DEMOS.items():
    print(f"\n--- {S.D.FAULTS[fault]['label']} ({S.D.FAULTS[fault]['what']}) ---")
    fired = None
    for sec in range(0, len(frame) - S._warmup):
        st = S.row_state(frame.iloc[S._warmup + sec], frame)
        if fired is None and st["alert"]:
            fired = sec
        if sec % 10 == 0 or sec == fired:
            life = st["remaining_life"]
            life_txt = "-" if not life else ("ACT NOW" if life["shutdown_imminent"] else f"within {life['act_within_days']} d")
            print(f"  {sec:3d} s | severity {frame.severity.iat[S._warmup + sec]:.2f} | health {st['health_score']:>3} "
                  f"{st['status']:<9} | alert {str(st['alert']):<20} | life {life_txt:<14} | {st['reason'][:70]}")
        if sec >= 100:
            break
    print(f"  => alert fired after {fired} s" if fired is not None else "  => NO ALERT within 100 s")

print("\nStep 3: replay phases over the first 400 readings")
phases = {"running": 0, "starting_with_last_result": 0, "starting_no_result": 0}
for i in range(400):
    st = S.row_state(S.REPLAY.iloc[i], S.REPLAY)
    if st["phase"] == "running":
        phases["running"] += 1
    elif st["health_score"] is not None:
        phases["starting_with_last_result"] += 1
    else:
        phases["starting_no_result"] += 1
print(" ", phases, "(no result only before the generator's very first 30 minutes)")
