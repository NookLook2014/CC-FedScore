#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore R1.4 | S3 INDEPENDENT K1/K2 kill-test on the SECOND dataset (enviroCar).

Pre-registration: CC_FEDSCORE_PREREG_20261216.md §9.3 (S3) and §9.4
(cross-dataset claim-level decision table).
Dataset novelty check: SECOND_DATASET_NOVELTY_CHECK_20261216.md §4 (frozen field mapping).

INPUT
-----
data/envirocar/tracks.csv  -- unified intermediate format produced by S2:
  track_id, sensor_id, time, longitude, latitude,
  Speed(km/h), GPS Altitude(m), Engine Load(%),
  Consumption(l/h), CO2(kg/h), Rpm(u/min), Throttle Position(%)
One row = one measurement; a track is one scoring unit; client = sensor_id.

DISCIPLINE
----------
1. K1/K2/claim_level are IMPORTED VERBATIM from cc_support_killtest.py
   (which itself imports diagnose_driver verbatim). No re-implementation,
   no constant edits, no bin-count / threshold changes.
2. Context vector z uses the FROZEN field mapping of PR §9.3:
     grade      = mean(|d(GPS Altitude)/d(horizontal distance)|) per track  [PROXY]
     congestion = frac(Speed < CONGESTION_SPEED_KMH) per track               [identical]
     load       = mean(Engine Load(%)) per track, pooled-median imputation    [PROXY]
3. MIN_TRIPS_PER_DRIVER, pooled z-score standardization, p_ref and N_BINS are
   the SAME frozen values as the eVED kill-test.
4. The eVED LEVEL_B_GROUP verdict is NOT reused here: this is an INDEPENDENT
   verdict. Interpretation follows PR §9.4, performed by the Agent.
5. Writes ONLY results/cc_second_killtest.json; never overwrites eco_* or
   cc_support_killtest_* artifacts.

Usage:  python tools/cc_second_killtest.py [--out PATH]
Dependencies: numpy + pandas.
"""
import json
import sys
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
except ImportError as e:
    sys.stderr.write("ERROR: numpy/pandas required: %s\n" % e)
    sys.exit(3)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from a1_synthetic_validation import (  # noqa: E402
    SEED, W_FLOOR, GPS_COVERAGE_MIN, ESS_MIN,
    SUPPORT_D2_CUTOFF, PASS_FRAC, COV_REG, N_REF,
)
from a1_real_diagnostic import CONGESTION_SPEED_KMH, MIN_TRIPS_PER_DRIVER  # noqa: E402
from cc_support_killtest import (  # noqa: E402
    N_BINS, BIN_METHOD, DIMS, K1_MIN_TRIPS, K1_MIN_DRIVERS,
    k1_group_level, k2_individual_level, claim_level,
)

INPUT_CSV = HERE.parent / "data" / "envirocar" / "tracks.csv"
REQUIRED = ["track_id", "sensor_id", "Speed(km/h)", "GPS Altitude(m)", "Engine Load(%)"]
OPTIONAL = ["time", "longitude", "latitude", "Consumption(l/h)", "CO2(kg/h)",
            "Rpm(u/min)", "Throttle Position(%)"]

EXTRA_CAVEATS = [
    "INDEPENDENT verdict: eVED LEVEL_B_GROUP is a comparison baseline ONLY, not a claim basis here",
    "grade is a GPS-altitude-derived SLOPE PROXY, not eVED's map-derived road Gradient; scale/noise differ",
    "load uses Engine Load(%) (calculated engine load PID), NOT eVED's Absolute Load[%]; proxy, not identical quantity",
    "congestion is identical in definition to the eVED kill-test (frac speed < %.1f km/h)" % CONGESTION_SPEED_KMH,
    "client = anonymized sensor.id, NOT driver; enviroCar data cannot be linked to a driver",
    "no Speed Limit field -> behaviour domain mapping (incl. overspeed proxy) must be reported separately; this script only tests support/overlap",
    "ODbL anonymized open data; third-party derived content is cite-only, not redistributed",
    "thresholds/bin count are frozen and MUST NOT be tuned to obtain PASS (PR §9.3/§9.4)",
]


def result_dir():
    d = HERE.parent / "results"
    d.mkdir(parents=True, exist_ok=True)
    return d


def haversine_m(lon, lat):
    """Approximate horizontal distance (m) between consecutive GPS points."""
    R = 6371000.0
    p1, p2 = np.radians(lat[:-1]), np.radians(lat[1:])
    dphi = p2 - p1
    dl = np.radians(lon[1:] - lon[:-1])
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * R * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0)))


def track_contexts(df):
    """One row per track: (client_code, z vector [grade, congestion, load])."""
    rows = []
    for tid, g in df.groupby("track_id", sort=False):
        if "time" in g.columns:
            g = g.sort_values("time", kind="mergesort")
        n = len(g)
        if n < 2:
            continue
        alt = g["GPS Altitude(m)"].to_numpy(dtype=float)
        spd = g["Speed(km/h)"].to_numpy(dtype=float)
        load = g["Engine Load(%)"].to_numpy(dtype=float)
        # grade proxy: |dAlt / dHorizontalDistance|, clipped to finite
        if {"longitude", "latitude"}.issubset(g.columns):
            dist = haversine_m(g["longitude"].to_numpy(dtype=float),
                               g["latitude"].to_numpy(dtype=float))
        else:
            dist = np.full(n - 1, np.nan)
        with np.errstate(divide="ignore", invalid="ignore"):
            slope = np.abs(np.diff(alt)) / np.where(dist > 1e-6, dist, np.nan)
        slope = slope[np.isfinite(slope)]
        grade = float(np.mean(slope)) if slope.size else 0.0
        sp = spd[np.isfinite(spd)]
        congestion = float(np.mean(sp < CONGESTION_SPEED_KMH)) if sp.size else 0.0
        ld = load[np.isfinite(load)]
        rows.append({"track_id": tid, "sensor": str(g["sensor_id"].iloc[0]),
                     "n_points": n, "grade": grade, "congestion": congestion,
                     "load": float(np.mean(ld)) if ld.size else np.nan})
    return pd.DataFrame(rows)


def build_eligible(ctx):
    """Mirror a1_real_diagnostic.collate: min trips, imputation, pooled z-score."""
    # pooled median imputation for load (same rule as eVED)
    zmat = ctx[["grade", "congestion", "load"]].to_numpy(dtype=float).copy()
    for j in range(3):
        m = np.isnan(zmat[:, j])
        if m.any():
            med = np.nanmedian(zmat[:, j])
            zmat[m, j] = med if np.isfinite(med) else 0.0
    mu, sd = zmat.mean(axis=0), zmat.std(axis=0)
    degener = [bool(s < 1e-12) for s in sd]
    for j, deg in enumerate(degener):
        zmat[:, j] = 0.0 if deg else (zmat[:, j] - mu[j]) / sd[j]

    codes, uniques = pd.factorize(ctx["sensor"].astype(str), sort=True)
    per_client = {float(c): zmat[codes == c] for c in range(len(uniques))}
    eligible = {k: v for k, v in per_client.items() if len(v) >= MIN_TRIPS_PER_DRIVER}
    excluded = {k: len(v) for k, v in per_client.items() if len(v) < MIN_TRIPS_PER_DRIVER}
    pooled = np.vstack(list(eligible.values())) if eligible else np.zeros((0, 3))
    return eligible, pooled, excluded, {
        "mean": [round(float(v), 4) for v in mu],
        "std": [round(float(v), 4) for v in sd],
        "degenerate_dims_zeroed": degener,
        "imputation": "pooled median",
        "method": "pooled z-score (identical to eVED kill-test)",
        "n_clients_total": len(per_client),
    }


def main():
    out = result_dir() / "cc_second_killtest.json"
    if len(sys.argv) > 2 and sys.argv[1] == "--out":
        out = Path(sys.argv[2])
    if not INPUT_CSV.exists():
        sys.stderr.write("ERROR: %s missing; S2 (download + unify) not completed\n" % INPUT_CSV)
        sys.exit(4)
    df = pd.read_csv(INPUT_CSV)
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        sys.stderr.write("ERROR: missing required columns: %s\n" % missing)
        sys.exit(4)

    ctx = track_contexts(df)
    eligible, pooled, excluded, std_stats = build_eligible(ctx)
    if not eligible:
        sys.stderr.write("ERROR: no eligible clients after MIN_TRIPS_PER_DRIVER=%d\n" % MIN_TRIPS_PER_DRIVER)
        sys.exit(4)

    k1, k1_verdict = k1_group_level(eligible, pooled)
    k2 = k2_individual_level(eligible, pooled, "full")
    independent = claim_level(k1_verdict, k2["overall_verdict"], "full")

    payload = {
        "artifact": "cc_second_killtest",
        "purpose": "R1.4 S3 INDEPENDENT K1/K2 kill-test on enviroCar (cross-dataset transferability)",
        "prereg": "CC_FEDSCORE_PREREG_20261216.md §9.3/§9.4",
        "novelty_check": "SECOND_DATASET_NOVELTY_CHECK_20261216.md",
        "dataset": "enviroCar open XFCD (ODbL, anonymized); unified data/envirocar/tracks.csv",
        "field_mapping_frozen": {
            "client": "sensor.id (anonymized; NOT driver)",
            "scoring_unit": "track.id (one track = one trip)",
            "grade": "mean(|d GPS Altitude / d horizontal distance|) per track  [PROXY]",
            "congestion": "frac(Speed(km/h) < %.1f) per track  [IDENTICAL]" % CONGESTION_SPEED_KMH,
            "load": "mean(Engine Load(%)) per track, pooled-median imputation  [PROXY]",
        },
        "frozen_config": {
            "seed": SEED, "w_floor": W_FLOOR, "gps_coverage_min": GPS_COVERAGE_MIN,
            "ess_min": ESS_MIN, "support_d2_cutoff": SUPPORT_D2_CUTOFF,
            "pass_frac": PASS_FRAC, "cov_reg": COV_REG, "n_ref": N_REF,
            "congestion_speed_kmh": CONGESTION_SPEED_KMH,
            "min_trips_per_driver": MIN_TRIPS_PER_DRIVER,
            "n_bins": N_BINS, "bin_method": BIN_METHOD,
            "k1_min_trips": K1_MIN_TRIPS, "k1_min_drivers": K1_MIN_DRIVERS,
        },
        "n_measurements": int(len(df)),
        "n_tracks": int(len(ctx)),
        "n_clients_total": std_stats["n_clients_total"],
        "n_clients_evaluated": len(eligible),
        "n_clients_excluded_low_trips": len(excluded),
        "excluded_trip_counts": {str(int(k)): int(v) for k, v in sorted(excluded.items())},
        "standardization": std_stats,
        "optional_columns_present": [c for c in OPTIONAL if c in df.columns],
        "k1_group_level": k1, "k1_verdict": k1_verdict,
        "k2_individual_level": k2, "k2_verdict": k2["overall_verdict"],
        "independent_claim_level": independent,
        "cross_dataset_rule": "PR §9.4: final paper claim = LOWER BOUND across datasets; main claim stays eVED LEVEL_B_GROUP; psi_d/Delta_d and P2 remain SEALED; a PASS on this dataset NEVER upgrades the main claim",
        "eved_baseline_for_comparison_only": {
            "k1_verdict": "PASS", "k2_verdict": "KILL", "claim_level": "LEVEL_B_GROUP",
            "pass_frac": {"grade": 0.5547, "congestion": 0.6264, "load": 0.5245},
            "source": "results/cc_support_killtest_full.json",
        },
        "caveats": EXTRA_CAVEATS,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 72)
    print(" CC-FedScore R1.4 S3 INDEPENDENT KILL-TEST - enviroCar")
    print(" tracks=%d clients_evaluated=%d excluded=%d" %
          (len(ctx), len(eligible), len(excluded)))
    print("=" * 72)
    print("K1 verdict = %s" % k1_verdict)
    print("K2 overall = %s" % k2["overall_verdict"])
    for name in DIMS:
        r = k2[name]
        print("  K2 %-10s pass_frac=%s verdict=%s gps=%.3f sup=%.3f ess=%.1f" %
              (name, r["pass_fraction"], r["verdict"], r["gps_coverage"]["mean"],
               r["support_coverage"]["mean"], r["ess"]["mean"]))
    print("-" * 72)
    print("INDEPENDENT CLAIM LEVEL = %s" % independent)
    print("NOTE: interpret under PR §9.4; does NOT upgrade the eVED LEVEL_B_GROUP main claim.")
    print("wrote: %s" % out)
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
