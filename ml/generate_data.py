import csv
import random
import os

random.seed(42)

NUM_ASSETS = 50
NUM_DAYS = 90

TYPE_PROBS = [("L", 0.50), ("M", 0.30), ("H", 0.20)]

def pick_type():
    r = random.random()
    acc = 0.0
    for t, p in TYPE_PROBS:
        acc += p
        if r < acc:
            return t
    return "H"

TYPE_BASE = {
    "L": (45.0, 2.0, 15.0),
    "M": (42.0, 1.8, 14.0),
    "H": (39.0, 1.6, 13.0),
}

TYPE_FAIL_PROB = {"L": 0.50, "M": 0.40, "H": 0.30}

rows = []

for asset_id in range(1, NUM_ASSETS + 1):
    qtype = pick_type()
    base_temp, base_vib, base_current = TYPE_BASE[qtype]
    baseline_temp = base_temp + random.gauss(0, 2.5)
    baseline_vibration = base_vib + random.gauss(0, 0.25)
    baseline_current = base_current + random.gauss(0, 1.0)

    age_years = random.randint(1, 19)

    will_fail = random.random() < TYPE_FAIL_PROB[qtype]
    failure_day = random.randint(45, NUM_DAYS - 8) if will_fail else None

    days_since_maintenance = random.randint(0, 60)

    failure_mode = random.choice(["thermal", "bearing", "overload"]) if will_fail else None

    for day in range(NUM_DAYS):
        if will_fail and day >= failure_day - 15:
            progress = (day - (failure_day - 15)) / 15.0
            if progress < 0:
                progress = 0.0
            if progress > 1:
                progress = 1.0
            if failure_mode == "thermal":
                temp = baseline_temp + progress * 22 + random.gauss(0, 1.0)
                vibration = baseline_vibration + progress * 1.2 + random.gauss(0, 0.15)
                current = baseline_current + progress * 2.5 + random.gauss(0, 0.4)
            elif failure_mode == "bearing":
                temp = baseline_temp + progress * 8 + random.gauss(0, 1.0)
                vibration = baseline_vibration + progress * 3.5 + random.gauss(0, 0.2)
                current = baseline_current + progress * 3.0 + random.gauss(0, 0.4)
            else:
                temp = baseline_temp + progress * 12 + random.gauss(0, 1.0)
                vibration = baseline_vibration + progress * 1.8 + random.gauss(0, 0.15)
                current = baseline_current + progress * 6.0 + random.gauss(0, 0.5)
        else:
            temp = baseline_temp + random.gauss(0, 1.5)
            vibration = baseline_vibration + random.gauss(0, 0.15)
            current = baseline_current + random.gauss(0, 0.8)

        if (not (will_fail and failure_day is not None and day >= failure_day - 15)) and random.random() < 0.01:
            temp += random.uniform(8, 14)
            vibration += random.uniform(0.8, 1.4)

        is_anomaly = 1 if (temp > baseline_temp + 8 or vibration > baseline_vibration + 1.2) else 0
        is_emergency_fault = 1 if (will_fail and failure_day - 7 <= day <= failure_day) else 0

        if will_fail:
            days_until_failure = max(failure_day - day, 0)
        else:
            days_until_failure = 999

        rows.append({
            "asset_id": asset_id,
            "day": day,
            "age_years": age_years,
            "days_since_maintenance": days_since_maintenance + day,
            "temperature": round(temp, 2),
            "vibration": round(vibration, 3),
            "current_draw": round(current, 2),
            "is_anomaly": is_anomaly,
            "is_emergency_fault": is_emergency_fault,
            "days_until_failure": days_until_failure,
        })

fieldnames = ["asset_id", "day", "age_years", "days_since_maintenance",
              "temperature", "vibration", "current_draw",
              "is_anomaly", "is_emergency_fault", "days_until_failure"]

out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "sensor_data.csv")
if not os.path.isdir(os.path.dirname(out_path)):
    out_path = "sensor_data.csv"

with open(out_path, "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)

print(f"Generated {len(rows)} rows across {NUM_ASSETS} assets -> {out_path}")

n_fault = sum(1 for r in rows if r["is_emergency_fault"] == 1)
n_anom = sum(1 for r in rows if r["is_anomaly"] == 1)
print(f"Emergency fault rows: {n_fault} ({100.0*n_fault/len(rows):.2f}%)")
print(f"Anomaly rows: {n_anom} ({100.0*n_anom/len(rows):.2f}%)")
failing_assets = len(set(r["asset_id"] for r in rows if r["days_until_failure"] < 999))
print(f"Assets on failure trajectory: {failing_assets}")
