"""The ONE split of the 40 simulated generators, shared by every GEN-001 script.

Split BY MACHINE, never by random row:
  TEST (8)         np.random.default_rng(0).choice(all 40 units, 8, replace=False)
  CALIBRATION (8)  np.random.default_rng(1).choice(the 32 non-test units, 8, replace=False)
  TRAINING (24)    everything else
Training units fit the twin, the fault classifier and the survival table. Calibration units only set the
amber / red limits. Test units are only used for evaluation.

Also holds the ONE definition of warning time used in every report:
  warning time of a fault episode = days_to_failure at the first reading where the CORRECT alert is on
  (alert state == the episode's fault type; for a model that does not name a fault, the first alert of any
  kind); the reported figure is the median over the test episodes that were caught.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

EXPECTED_TEST = ["SIM-00", "SIM-01", "SIM-02", "SIM-09", "SIM-11", "SIM-17", "SIM-21", "SIM-28"]
EXPECTED_CALIBRATION = ["SIM-04", "SIM-07", "SIM-16", "SIM-19", "SIM-27", "SIM-33", "SIM-34", "SIM-38"]
N_UNITS, N_TEST, N_CAL, N_TRAIN = 40, 8, 8, 24


def get_generator_split(units) -> dict:
    """{'train': [...24], 'calibration': [...8], 'test': [...8]} with the checks below asserted."""
    units = sorted(str(u) for u in pd.unique(pd.Series(list(units))))
    test = sorted(str(u) for u in np.random.default_rng(0).choice(units, N_TEST, replace=False))
    rest = [u for u in units if u not in test]
    calibration = sorted(str(u) for u in np.random.default_rng(1).choice(rest, N_CAL, replace=False))
    train = [u for u in rest if u not in calibration]
    split = {"train": train, "calibration": calibration, "test": test}
    check_split(split, units)
    return split


def check_split(split: dict, units) -> dict:
    """Asserts the split; returns the printed results."""
    tr, ca, te = set(split["train"]), set(split["calibration"]), set(split["test"])
    res = {
        "n_units": len(set(units)), "n_train": len(tr), "n_calibration": len(ca), "n_test": len(te),
        "train_calibration_disjoint": tr.isdisjoint(ca), "train_test_disjoint": tr.isdisjoint(te),
        "calibration_test_disjoint": ca.isdisjoint(te), "union_is_all_units": (tr | ca | te) == set(units),
        "test_equals_expected": sorted(te) == EXPECTED_TEST, "calibration_equals_expected": sorted(ca) == EXPECTED_CALIBRATION,
    }
    assert res["n_units"] == N_UNITS, res
    assert (res["n_train"], res["n_calibration"], res["n_test"]) == (N_TRAIN, N_CAL, N_TEST), res
    assert res["train_calibration_disjoint"] and res["train_test_disjoint"] and res["calibration_test_disjoint"], res
    assert res["union_is_all_units"], res
    assert res["test_equals_expected"], (sorted(te), EXPECTED_TEST)
    assert res["calibration_equals_expected"], (sorted(ca), EXPECTED_CALIBRATION)
    return res


def assert_only_training(frame_units, split: dict, what: str) -> dict:
    """The unit ids actually present in a frame used for fitting must all be training units."""
    present = sorted(set(map(str, pd.unique(pd.Series(list(frame_units))))))
    bad = sorted(set(present) & (set(split["calibration"]) | set(split["test"])))
    res = {"frame": what, "units_present": len(present), "calibration_or_test_units_present": bad,
           "all_training": set(present) <= set(split["train"])}
    print(f"  ASSERT {what}: {len(present)} units, calibration/test units present: {bad or 'none'}", flush=True)
    assert not bad and res["all_training"], res
    return res


def print_split(split: dict, checks: dict) -> None:
    print("  SPLIT train (24):", split["train"], flush=True)
    print("  SPLIT calibration (8):", split["calibration"], flush=True)
    print("  SPLIT test (8):", split["test"], flush=True)
    print("  SPLIT checks:", checks, flush=True)


def warning_episodes(df: pd.DataFrame, alert_state, named: bool = True) -> pd.DataFrame:
    """Per fault episode in df (rows in unit/time order): caught, warning_days (ONE definition, see top).
    alert_state: per-row alert label ('none' = no alert). named=False: any alert counts (unnamed baseline)."""
    st = pd.Series(np.asarray(alert_state, dtype=object), index=df.index).fillna("none").astype(str)
    ep = (df.fault_type.ne(df.fault_type.shift()) | df.unit.ne(df.unit.shift())).cumsum()
    rows = []
    for _, e in df[df.fault_type != "none"].groupby(ep[df.fault_type != "none"]):
        s = st[e.index]
        hit = e[(s == e.fault_type.iloc[0]) if named else (s != "none")]
        rows.append({"unit": str(e.unit.iloc[0]), "fault": str(e.fault_type.iloc[0]), "caught": bool(not hit.empty),
                     "warning_days": float(hit.days_to_failure.iloc[0]) if not hit.empty else np.nan})
    return pd.DataFrame(rows)


def clean_nan(o):
    """NaN / inf -> None (null), recursively: strict JSON readers reject NaN."""
    if isinstance(o, float) and not np.isfinite(o):
        return None
    if isinstance(o, dict):
        return {k: clean_nan(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean_nan(v) for v in o]
    return o


def to_jsonable(o):
    """json.dump default=: numpy scalars and arrays -> plain Python."""
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (pd.Timestamp,)):
        return o.isoformat()
    if isinstance(o, set):
        return sorted(o)
    return str(o)
