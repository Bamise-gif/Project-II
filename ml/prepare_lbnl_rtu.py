"""Real refrigerant-undercharge effect from the LBNL field rooftop-unit data, used to check AC-001's simulator.

Run: python ml/prepare_lbnl_rtu.py
Source: LBNL Fault Detection and Diagnostics data sets (DOI 10.25984/1881324, CC BY 4.0),
"Field RTU/Site2_Unfaulted.csv" and "Field RTU/Site2_Undercharged40.csv": the same field rooftop
unit, normally charged and 40 % undercharged. Compares readings while the compressor runs, in the
same outdoor-temperature bins, and writes data/processed/ac_lbnl_anchors.json.
"""
import json
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "external", "lbnl_rtu", "Field RTU")
OUT = os.path.join(ROOT, "data", "processed", "ac_lbnl_anchors.json")
COLS = {"RTU_REFG_SUCT_PRES_1": "suction_pressure", "RTU_REFG_DISC_PRES_1": "discharge_pressure",
        "RTU_COMP_WATT": "compressor_power_w", "RTU_SA_TEMP": "supply_air_c", "RTU_RA_TEMP": "return_air_c",
        "RTU_REFG_SUCT_TEMP_1": "suction_line_c"}


def load(name):
    d = pd.read_csv(os.path.join(SRC, name), parse_dates=["Datetime"])
    d = d[d.RTU_COMP_WATT > 1000]                        # compressor running steadily
    d["oa_bin"] = (d.RTU_OA_TEMP // 3) * 3
    return d


def main():
    ok, bad = load("Site2_Unfaulted.csv"), load("Site2_Undercharged40.csv")
    bins = sorted(set(ok.oa_bin) & set(bad.oa_bin))
    bins = [b for b in bins if (ok.oa_bin == b).sum() > 100 and (bad.oa_bin == b).sum() > 100]
    rows = []
    for b in bins:
        a, f = ok[ok.oa_bin == b], bad[bad.oa_bin == b]
        rows.append({"outdoor_c": b, **{v: (f[k].median(), a[k].median()) for k, v in COLS.items()}})
    print(f"compressor-on readings: unfaulted {len(ok):,}, undercharged {len(bad):,}; shared outdoor bins: {bins}")
    out = {"source": "LBNL FDD data sets, Field RTU Site 2 (real field data), 40 % refrigerant undercharge vs normal",
           "bins": [], "ratio_median": {}, "difference_median": {}}
    for r in rows:
        out["bins"].append({"outdoor_c": float(r["outdoor_c"]), **{k: {"undercharged": round(float(v[0]), 3), "normal": round(float(v[1]), 3)}
                                                                 for k, v in r.items() if k != "outdoor_c"}})
    for v in COLS.values():
        ratios = [r[v][0] / r[v][1] for r in rows if r[v][1]]
        diffs = [r[v][0] - r[v][1] for r in rows]
        out["ratio_median"][v] = round(float(np.median(ratios)), 3)
        out["difference_median"][v] = round(float(np.median(diffs)), 2)
    print("undercharged / normal (median over outdoor bins):", out["ratio_median"])
    print("undercharged - normal:", out["difference_median"])
    with open(OUT, "w") as fh:
        json.dump(out, fh, indent=2)
    print("saved", OUT)


if __name__ == "__main__":
    main()
