"""Why does GEN-001 (replay of SIM-11) show a lubrication alert while it is healthy (June-September)?

Run in the VS Code terminal from the project folder:
    python ml/check_lubrication_alert.py
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
print("Step 1: scoring the replay year with the model service code...", flush=True)
import serve_generator as S  # noqa: E402

R = S.REPLAY
lim = S.SETTINGS["limits"]["oil_bar"]
print(f"oil limits (deviation from twin, after this generator's own normal): amber {lim['amber']}, red {lim['red']}")
print(f"this generator's own normal oil offset: {R['base_oil_bar'].dropna().iloc[0]:.2f}")

print("\nStep 2: what the model sees during the false lubrication alerts (healthy rows only), per month:")
h = R[(R.fault_type == "none") & R.p_none.notna()].copy()
h["month"] = h.time.dt.strftime("%Y-%m")
h["lub_alert_on"] = h.alert_state.astype(str) == "lubrication"
h["lub_strong"] = h.p_lubrication >= S.SETTINGS["alarm_prob"]
print(h.groupby("month").agg(
    readings=("p_none", "size"),
    alert_on_share=("lub_alert_on", "mean"),
    p_lubrication_mean=("p_lubrication", "mean"),
    strong_lub_share=("lub_strong", "mean"),
    p_none_mean=("p_none", "mean"),
    oil_bar=("oil_bar", "mean"),
    expected_oil=("exp_oil_bar", "mean"),
    d_oil=("d_oil_bar", "mean"),
    hours_since_service=("hours_since_service", "mean"),
    health=("health", "mean"),
).round(2).to_string())

print("\nStep 3: when the false alert is raised, what triggers it?")
starts = h[h.lub_alert_on & ~h.lub_alert_on.shift(fill_value=False)]
cols = ["time", "p_lubrication", "p_none", "oil_bar", "exp_oil_bar", "d_oil_bar", "z_oil_bar_3h", "hours_since_service", "minutes_running", "load_frac"]
print(starts[cols].round(2).head(10).to_string(index=False))
print("\nStep 4: why it does not clear (clear needs p_none >= 0.9 and health >= 80):")
on = h[h.lub_alert_on]
print(f"  alert-on healthy readings: {len(on)}; share with p_none >= 0.9: {(on.p_none >= 0.9).mean():.0%}; "
      f"share with health >= 80: {(on.health >= 80).mean():.0%}")
