"""Check the remaining life the model service would show for GEN-001 (replay of SIM-11).

Run in the VS Code terminal from the project folder:
    python ml/check_remaining_life.py

Loads the model service exactly as it runs (without starting the web server), walks the
whole replay year, and for every fault alert prints what the dashboard would show next to
what really happened in the simulator.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
print("Step 1: loading the model service and scoring the replay year (about 30-60 s)...", flush=True)
import serve_generator as S  # noqa: E402

R = S.REPLAY
print(f"Step 2: {len(R):,} readings scored. Building the dashboard answer for every reading...", flush=True)
rows, errors = [], 0
for i in range(len(R)):
    try:
        st = S.row_state(R.iloc[i])
    except Exception as e:  # noqa: BLE001
        errors += 1
        if errors <= 3:
            print("  error at reading", i, repr(e))
        continue
    life = st.get("remaining_life")
    if life:
        rows.append({"time": st["time"][:16], "alert": st["alert"], "truth_fault": st["truth"]["fault_type"],
                     "true_days_left": R.iloc[i]["days_to_failure"], "shown": "ACT NOW" if life["shutdown_imminent"] else f"within {life['act_within_days']:.1f} d",
                     "typical": life["typical_days"], "headroom_pct": life["headroom_pct"]})
print(f"  readings served: {len(R) - errors:,}, errors: {errors}")

d = pd.DataFrame(rows)
print(f"\nStep 3: readings that show a remaining life: {len(d):,}")
if len(d):
    d["episode"] = d.alert.ne(d.alert.shift()).cumsum()
    print("\nEvery 2nd day of each alert (what the dashboard shows vs the truth):")
    for _, e in d.groupby("episode"):
        e = e.assign(day=pd.to_datetime(e.time).dt.floor("2D")).drop_duplicates("day")
        print(e[["time", "alert", "truth_fault", "true_days_left", "shown", "typical", "headroom_pct"]].round(2).to_string(index=False), "\n")
    ok = d.dropna(subset=["true_days_left"])
    act = ok.shown.str.startswith("ACT")
    cautious = ok.shown.str.extract(r"within ([\d.]+)")[0].astype(float).fillna(0)
    print(f"shutdown came after the shown 'act within' date: {(ok.true_days_left >= cautious).mean():.0%} of readings")
    print(f"'ACT NOW' shown: {act.mean():.0%} of alert readings; of those, really within 3 days: {(ok.true_days_left[act] < 3).mean():.0%}")
