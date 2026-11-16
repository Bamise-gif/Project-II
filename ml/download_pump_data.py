"""Download the water-pump files the PUMP-001 model needs (small selection, resumable, checksum-checked).

Run in the VS Code terminal from the project folder:
    python ml/download_pump_data.py            # download what is missing
    python ml/download_pump_data.py --list     # only show what would be downloaded

Source: "Water Pump Dataset for a Water Supply System", Zenodo record 13808085, CC BY-SA 4.0.
https://doi.org/10.5281/zenodo.13808085  (real field data, one reading per minute, Jul 2023 - Jun 2024)

Why only these files (the record has 48 files, about 1.6 GB):
  - current of BOTH NeWater pumps: the failure log does not say which NeWater pump failed
  - NeWater tank level: separates "pump failed" from "control system started the pump late"
  - NeWater Pump 2 vibration speed X/Y/Z and sensor temperature: wear signals
  - NeWater Pump 2 incoming pressure: suction / dry-running problems
Partly downloaded files (".part") are resumed, and every file is checked against Zenodo's MD5.
"""
import hashlib
import json
import os
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEST = os.path.join(ROOT, "data", "external", "water_pump_zenodo")
RECORD = "https://zenodo.org/api/records/13808085"
WANTED = [
    "Current Sensor - NeWater Pump 2.csv",
    "Power Sensor - NeWater Pump 2.csv",
    "Current Sensor - NeWater Pump 1.csv",
    "Water Level Sensor - NeWater Tank.csv",
    "Vibration Sensor - NeWater Pump 2 X-Axis Speed.csv",
    "Vibration Sensor - NeWater Pump 2 Y-Axis Speed.csv",
    "Vibration Sensor - NeWater Pump 2 Z-Axis Speed.csv",
    "Vibration Sensor - NeWater Pump 2 Temperature.csv",
    "Pressure Sensor - NeWater Incoming Pump 2.csv",
]
UA = {"User-Agent": "pump-dataset-downloader/1.0"}
RETRIES = 30   # slow / unstable connection: keep resuming


def md5(path):
    h = hashlib.md5()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def download(url, final, size):
    part = final + ".part"
    have = os.path.getsize(part) if os.path.exists(part) else 0
    if have > size:          # bigger than the real file: start again
        os.remove(part)
        have = 0
    req = urllib.request.Request(url, headers={**UA, **({"Range": f"bytes={have}-"} if have else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        if have and r.status != 206:          # server ignored the resume request
            have = 0
        mode = "ab" if have else "wb"
        t0, done, last = time.time(), have, 0
        with open(part, mode) as fh:
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if time.time() - last > 10:
                    rate = (done - have) / max(time.time() - t0, 1e-6) / 1e6
                    print(f"    {done / 1e6:6.1f} / {size / 1e6:.1f} MB  ({rate * 1000:.0f} KB/s)", flush=True)
                    last = time.time()
    got = os.path.getsize(part)
    if got != size:   # the server closed the connection early: keep the .part file and resume
        raise ConnectionError(f"connection closed early at {got / 1e6:.1f} of {size / 1e6:.1f} MB")
    os.replace(part, final)


def main():
    os.makedirs(DEST, exist_ok=True)
    print("Step 1: reading the file list from Zenodo...", flush=True)
    with urllib.request.urlopen(urllib.request.Request(RECORD, headers=UA), timeout=30) as r:
        files = {f["key"]: f for f in json.load(r)["files"]}
    todo, total = [], 0
    print("Step 2: what is already here")
    for name in WANTED:
        f = files[name]
        size, want_md5 = f["size"], f["checksum"].split(":", 1)[1]
        final = os.path.join(DEST, name)
        if os.path.exists(final) and os.path.getsize(final) == size:
            print(f"  have      {size / 1e6:6.1f} MB  {name}")
            continue
        part = final + ".part"
        have = os.path.getsize(part) if os.path.exists(part) else 0
        print(f"  {'resume' if have else 'download':9s} {(size - have) / 1e6:6.1f} MB  {name}")
        todo.append((name, f["links"]["self"], final, size, want_md5))
        total += size - have
    print(f"  to download: {total / 1e6:.1f} MB")
    if "--list" in sys.argv or not todo:
        return
    print("Step 3: downloading (resumes if interrupted; run the same command again)")
    for name, url, final, size, want_md5 in todo:
        print(f"  {name}", flush=True)
        for attempt in range(1, RETRIES + 1):
            try:
                download(url, final, size)
                break
            except Exception as e:  # noqa: BLE001  (network drop: resume from the .part file)
                wait = min(60, 5 * attempt)
                print(f"    interrupted ({e}); resuming, try {attempt}/{RETRIES} in {wait} s", flush=True)
                time.sleep(wait)
        else:
            print("    giving up on this file for now; run the command again later")
            continue
        got = md5(final)
        if got != want_md5:
            os.replace(final, final + ".bad")
            print(f"    CHECKSUM MISMATCH (got {got}, expected {want_md5}): kept as .bad, run again")
        else:
            print("    ok, checksum matches")
    print("done")


if __name__ == "__main__":
    main()
