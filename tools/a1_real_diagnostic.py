#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CDF-DE | A1 overlap kill-test on REAL eVED data.

CRITICAL DISTINCTION
--------------------
This script RUNS the real-data A1 diagnostic. It is NOT the synthetic pipeline
validation (tools/a1_synthetic_validation.py). Its verdict is a genuine A1
read on the eVED data scope actually processed.

Frozen diagnostic functions are IMPORTED VERBATIM from a1_synthetic_validation.py
so the pre-registered criteria cannot drift:
  W_FLOOR=0.05, GPS_COVERAGE_MIN=0.60, ESS_MIN=100.0,
  SUPPORT_D2_CUTOFF=9.0, PASS_FRAC=0.80, COV_REG=1e-3, SEED=20261215, N_REF=2000.

Real-data design choices (NEW, pre-registered here BEFORE running; do not tune
after seeing the verdict):
  - Z dim 1 grade      = mean(|Gradient|) per trip. Signed Gradient is 83% zero
                         (std=0.003) and cancels out; magnitude is the signal.
  - Z dim 2 congestion = fraction of timesteps with speed < CONGESTION_SPEED_KMH.
  - Z dim 3 load       = mean(Absolute Load[%]) over non-null timesteps.
  - CONGESTION_SPEED_KMH = 15.0
  - MIN_TRIPS_PER_DRIVER = 30  (below -> excluded from A1 eval, reported).
  - Trip key = (VehId, file, Trip) because Trip IDs are reused across vehicles.
  - Per-driver context matrix rows = trips aggregated ACROSS ALL processed weeks.
  - STANDARDIZE = True: pooled z-score for conditioning. Mahalanobis d2 and the
                         Gaussian density ratio w(z) are invariant under this
                         nonsingular diagonal transform, so it does not alter the
                         diagnostic, only numerical conditioning. A dim with zero
                         variance is flagged and zeroed (degenerate).
  - p_ref = pooled bootstrap of all evaluated drivers' trip contexts (matches the
             synthetic build_reference; peer-group p_ref remains a G3 decision).

CAVEATS that MUST accompany any verdict (written into the JSON):
  - grade is near-degenerate (83% of raw Gradient = 0); the Gaussian assumption
    on z-scored grade marginals is approximate, not guaranteed.
  - VED "VehId" is a vehicle, used as a driver proxy (one-person-one-car unknown).
  - congestion and load are proxies, not ground truth.
  - A1 PASS only clears the overlap precondition; it does NOT validate the claim.

Usage:
  python tools/a1_real_diagnostic.py pilot   # smoke test on smallest week; verdict NOT interpretable
  python tools/a1_real_diagnostic.py full    # all 54 weeks; real A1 verdict
Dependencies: numpy + pandas.
"""
import json
import math
import sys
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
except ImportError as e:
    sys.stderr.write("ERROR: numpy and pandas required: %s\n" % e)
    sys.exit(3)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# Import the FROZEN diagnostic function and constants verbatim (no re-implementation).
from a1_synthetic_validation import (  # noqa: E402
    diagnose_driver as frozen_diagnose_driver,
    SEED, W_FLOOR, GPS_COVERAGE_MIN, ESS_MIN,
    SUPPORT_D2_CUTOFF, PASS_FRAC, COV_REG, N_REF,
)

# ------------------ real-data pre-registered design choices ------------------
CONGESTION_SPEED_KMH = 15.0
MIN_TRIPS_PER_DRIVER = 30
STANDARDIZE = True
USECOLS = ["VehId", "Trip", "Vehicle Speed[km/h]", "Absolute Load[%]", "Gradient"]
PILOT_FILE = "eVED_181107_week.csv"

CAVEATS = [
    "grade is near-degenerate: raw Gradient is 83% zero with std~0.003; Gaussian assumption on z-scored grade is approximate",
    "VehId is a vehicle used as a driver proxy; one-person-one-car is unknown",
    "congestion (low-speed fraction) and load (Absolute Load[%]) are proxies, not ground truth",
    "A1 PASS only clears the overlap precondition, NOT the counterfactual-validity claim",
    "p_ref = pooled bootstrap; peer-group p_ref remains a pending G3 decision",
]


def data_dir():
    return HERE.parent / "data" / "eved"


def result_dir():
    d = HERE.parent / "results"
    d.mkdir(parents=True, exist_ok=True)
    return d


def list_files(mode):
    dd = data_dir()
    if mode == "pilot":
        return [dd / PILOT_FILE]
    if mode == "full":
        files = sorted(dd.glob("eVED_*_week.csv"))
        if len(files) != 54:
            sys.stderr.write("ERROR: expected 54 eVED week files, found %d\n" % len(files))
            sys.exit(4)
        return files
    raise ValueError("unknown mode: %s" % mode)


def build_trip_contexts(files):
    """Return dict VehId -> list of 3-d trip context rows, plus raw-dim stats."""
    per_driver = {}
    n_trips_total = 0
    grade_vals = []
    load_vals = []
    congestion_vals = []
    imputed_load_trips = 0
    dropped_trips = 0

    for f in files:
        # Read each file in FULL (only 5 columns) so a trip is never split across
        # chunk boundaries. Aggregate by (VehId, Trip) within the file.
        df = pd.read_csv(f, usecols=USECOLS)
        g = df.assign(
            _grade=df["Gradient"].abs(),
            _cong=(df["Vehicle Speed[km/h]"] < CONGESTION_SPEED_KMH).astype(float),
            _load=df["Absolute Load[%]"],
        )
        agg = g.groupby(["VehId", "Trip"], sort=False).agg(
            grade_sum=("_grade", "sum"), grade_cnt=("_grade", "count"),
            cong_sum=("_cong", "sum"), cong_cnt=("_cong", "count"),
            load_sum=("_load", "sum"), load_cnt=("_load", "count"),
        )
        for (_vid, _trip), r in agg.iterrows():
            if r["grade_cnt"] == 0 or r["cong_cnt"] == 0:
                dropped_trips += 1
                continue
            grade = r["grade_sum"] / r["grade_cnt"]
            cong = r["cong_sum"] / r["cong_cnt"]
            if r["load_cnt"] > 0:
                load = r["load_sum"] / r["load_cnt"]
            else:
                imputed_load_trips += 1
                load = float("nan")
            per_driver.setdefault(float(_vid), []).append((grade, cong, load))
            grade_vals.append(grade)
            congestion_vals.append(cong)
            if not math.isnan(load):
                load_vals.append(load)
            n_trips_total += 1
        del df, g, agg

    return per_driver, {
        "n_trips_total": n_trips_total,
        "dropped_trips": dropped_trips,
        "imputed_load_trips": imputed_load_trips,
        "grade_raw_mean": float(np.mean(grade_vals)) if grade_vals else None,
        "grade_raw_std": float(np.std(grade_vals)) if grade_vals else None,
        "grade_raw_zero_frac": float(np.mean(np.array(grade_vals) == 0)) if grade_vals else None,
        "congestion_raw_mean": float(np.mean(congestion_vals)) if congestion_vals else None,
        "load_raw_mean": float(np.mean(load_vals)) if load_vals else None,
    }


def collate(per_driver):
    """Filter by min trips, handle NaN load by pooled median, standardize."""
    eligible = {}
    excluded = {}
    for vid, rows in per_driver.items():
        if len(rows) < MIN_TRIPS_PER_DRIVER:
            excluded[str(int(vid))] = {"n_trips": len(rows)}
        else:
            eligible[vid] = np.array(rows, dtype=float)  # (n_trips, 3)

    if not eligible:
        return eligible, excluded, None

    pooled = np.vstack(list(eligible.values()))
    # impute NaN load with pooled median of non-null load
    load_col = pooled[:, 2]
    med = float(np.nanmedian(load_col))
    nan_mask = np.isnan(load_col)
    if nan_mask.any():
        load_col[nan_mask] = med

    stats = None
    if STANDARDIZE:
        mu = pooled.mean(axis=0)
        sd = pooled.std(axis=0)
        degenerate = [int(i) for i in range(3) if sd[i] < 1e-12]
        sd_safe = np.where(sd < 1e-12, 1.0, sd)
        pooled = (pooled - mu) / sd_safe
        for vid in eligible:
            eligible[vid] = (eligible[vid] - mu) / sd_safe
            # re-apply median imputation in standardized space for that driver's NaNs
            col2 = eligible[vid][:, 2]
            col2[np.isnan(col2)] = (med - mu[2]) / sd_safe[2]
        stats = {"mean": mu.tolist(), "std": sd.tolist(), "degenerate_dims": degenerate,
                 "load_impute_value_raw": med}
    return eligible, excluded, stats


def evaluate(eligible, mode):
    rng = np.random.default_rng(SEED)
    pooled = np.vstack(list(eligible.values()))
    idx = rng.integers(0, pooled.shape[0], size=N_REF)
    z_ref = pooled[idx]

    per_driver = {}
    for vid in sorted(eligible.keys()):
        per_driver[str(int(vid))] = frozen_diagnose_driver(eligible[vid], z_ref, pooled)

    pass_frac = float(np.mean([v["passed"] for v in per_driver.values()]))
    if mode == "pilot":
        verdict = "PILOT_SMOKE_ONLY"
    else:
        verdict = "PASS" if pass_frac >= PASS_FRAC else "KILL"
    return {
        "n_drivers_evaluated": len(eligible),
        "pass_fraction": round(pass_frac, 4),
        "verdict": verdict,
        "verdict_rule": "PASS iff pass_frac >= %.2f" % PASS_FRAC,
        "per_driver": per_driver,
    }


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    if mode not in ("pilot", "full"):
        sys.stderr.write("usage: a1_real_diagnostic.py {pilot|full}\n")
        sys.exit(2)

    files = list_files(mode)
    per_driver, raw_stats = build_trip_contexts(files)
    eligible, excluded, std_stats = collate(per_driver)
    diag = evaluate(eligible, mode) if eligible else {
        "n_drivers_evaluated": 0, "pass_fraction": None,
        "verdict": "KILL" if mode == "full" else "PILOT_SMOKE_ONLY",
        "verdict_rule": "PASS iff pass_frac >= %.2f" % PASS_FRAC,
        "per_driver": {},
    }

    payload = {
        "artifact": "a1_real_diagnostic",
        "purpose": "REAL eVED A1 overlap diagnostic; pilot mode is smoke-only",
        "mode": mode,
        "files_processed": [f.name for f in files],
        "n_files": len(files),
        "frozen_config": {
            "seed": SEED, "w_floor": W_FLOOR, "gps_coverage_min": GPS_COVERAGE_MIN,
            "ess_min": ESS_MIN, "support_d2_cutoff": SUPPORT_D2_CUTOFF,
            "pass_frac": PASS_FRAC, "cov_reg": COV_REG, "n_ref": N_REF,
        },
        "real_data_design": {
            "grade": "mean(|Gradient|) per trip",
            "congestion": "frac(speed < %.1f km/h) per trip" % CONGESTION_SPEED_KMH,
            "load": "mean(Absolute Load[%]) over non-null timesteps",
            "min_trips_per_driver": MIN_TRIPS_PER_DRIVER,
            "standardize": STANDARDIZE,
            "trip_key": "(VehId, file, Trip)",
            "p_ref": "pooled bootstrap of evaluated drivers' trip contexts",
        },
        "raw_stats": raw_stats,
        "standardization": std_stats,
        "n_drivers_total": len(per_driver),
        "n_drivers_excluded_low_trips": len(excluded),
        "excluded_drivers": excluded,
        "diagnostic": diag,
        "caveats": CAVEATS,
    }

    out = result_dir() / ("a1_real_diagnostic_%s.json" % mode)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 72)
    print(" A1 OVERLAP DIAGNOSTIC - REAL eVED DATA")
    print(" mode=%s files=%d" % (mode, len(files)))
    print("=" * 72)
    print("drivers: total=%d evaluated=%d excluded(low_trips)=%d" %
          (len(per_driver), diag["n_drivers_evaluated"], len(excluded)))
    print("raw grade: mean=%s std=%s zero_frac=%s" %
          (raw_stats["grade_raw_mean"], raw_stats["grade_raw_std"], raw_stats["grade_raw_zero_frac"]))
    print("pass_fraction=%s verdict=%s (rule: pass_frac>=%.2f)" %
          (diag["pass_fraction"], diag["verdict"], PASS_FRAC))
    if diag["per_driver"]:
        gps = [v["gps_coverage"] for v in diag["per_driver"].values()]
        sup = [v["support_coverage"] for v in diag["per_driver"].values()]
        ess = [v["ess"] for v in diag["per_driver"].values()]
        print("gps_coverage mean=%.3f min=%.3f max=%.3f" % (np.mean(gps), np.min(gps), np.max(gps)))
        print("support_cover mean=%.3f min=%.3f max=%.3f" % (np.mean(sup), np.min(sup), np.max(sup)))
        print("ess           mean=%.1f min=%.1f max=%.1f" % (np.mean(ess), np.min(ess), np.max(ess)))
    print("-" * 72)
    for c in CAVEATS:
        print("CAVEAT: %s" % c)
    if mode == "pilot":
        print("NOTE: pilot verdict is SMOKE-ONLY; do NOT interpret as A1 result.")
    print("wrote: %s" % out)
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
