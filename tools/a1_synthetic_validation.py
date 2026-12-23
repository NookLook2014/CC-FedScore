#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CDF-DE | A1 overlap kill-test: SYNTHETIC PIPELINE VALIDATION ONLY.

PURPOSE
-------
Validate that the A1 diagnostic procedure correctly separates two extremes:
  (S1) shared_support   - drivers share a common context support -> should PASS
  (S2) segregated_support - drivers occupy disjoint context zones -> should KILL

This script does NOT evaluate real VED data and does NOT constitute an A1
verdict for any dataset. It only tests the diagnostic instrument itself.

The three signals mirror P1 section 3 / P3 section 4:
  1. support_coverage : fraction of reference-context draws falling inside a
     driver's Mahalanobis support ellipsoid (d2 <= SUPPORT_D2_CUTOFF).
  2. gps_coverage     : fraction of reference points where the density ratio
     w(z) = f_d(z) / f_ref(z) exceeds W_FLOOR (positivity proxy).
  3. ess              : effective sample size from importance weights w(z).
Pre-registered driver rule (P1 section 3, P3 section 4):
  driver passes A1 iff gps_coverage >= GPS_COVERAGE_MIN and ess >= ESS_MIN.
Scenario rule: PASS iff fraction of passing drivers >= PASS_FRAC (0.80).

To use on real VED later (T2, not done here): replace gen_contexts() with per-
VehId trip-aggregated context vectors Z (grade from DEM inversion, congestion
and load proxies). Do NOT treat DEM/proxies as ground truth.

Dependencies: numpy only. Run with the WSL interpreter provided by the user:
  /home/lulin/anaconda3/envs/fedscore/bin/python a1_synthetic_validation.py
"""

import json
import sys
from pathlib import Path

try:
    import numpy as np
except ImportError:
    sys.stderr.write("ERROR: numpy is required but not importable by this interpreter.\n")
    sys.exit(3)

# ----------------------------- frozen configuration -----------------------------
SEED = 20261215
P = 3                       # context dims: (grade, congestion, load) proxies
N_DRIVERS = 40
N_TRIPS_PER_DRIVER = 500
N_REF = 2000                # reference-context draws from pooled p_ref

W_FLOOR = 0.05              # positivity proxy: w(z) > floor
GPS_COVERAGE_MIN = 0.60     # per-driver min fraction of ref points with w > floor
ESS_MIN = 100.0             # per-driver min effective sample size
SUPPORT_D2_CUTOFF = 9.0     # Mahalanobis squared cutoff (~3 sigma ellipsoid, p=3)
PASS_FRAC = 0.80            # scenario passes iff >=80% drivers pass
COV_REG = 1e-3              # covariance ridge for numerical stability

LOG2PI = np.log(2.0 * np.pi)


# ----------------------------- data generation ----------------------------------
def gen_contexts(scenario, rng):
    """Return dict driver_id -> Z array (n_trips, P) for the given scenario."""
    drivers = {}
    if scenario == "shared_support":
        # All drivers draw from near-identical context distributions.
        mu0 = np.zeros(P)
        sigma0 = np.eye(P)
        for d in range(N_DRIVERS):
            mu_d = mu0 + rng.normal(0.0, 0.15, size=P)
            cov_d = sigma0 * rng.uniform(0.85, 1.15)
            drivers[d] = rng.multivariate_normal(mu_d, cov_d, size=N_TRIPS_PER_DRIVER)
    elif scenario == "segregated_support":
        # Drivers are split into 4 disjoint context zones, far apart in Z space.
        centers = np.array([
            [-3.0, -3.0, -3.0],
            [ 3.0, -3.0,  3.0],
            [-3.0,  3.0,  3.0],
            [ 3.0,  3.0, -3.0],
        ])
        for d in range(N_DRIVERS):
            center = centers[d % 4] + rng.normal(0.0, 0.10, size=P)
            cov_d = np.eye(P) * rng.uniform(0.20, 0.35)
            drivers[d] = rng.multivariate_normal(center, cov_d, size=N_TRIPS_PER_DRIVER)
    else:
        raise ValueError("unknown scenario: %s" % scenario)
    return drivers


def build_reference(drivers, rng):
    """p_ref proxy: bootstrap draws from the pooled observed contexts."""
    pooled = np.vstack(list(drivers.values()))
    idx = rng.integers(0, pooled.shape[0], size=N_REF)
    return pooled[idx], pooled


# ----------------------------- diagnostics --------------------------------------
def _mean_cov(Z):
    mu = Z.mean(axis=0)
    cov = np.cov(Z, rowvar=False) + COV_REG * np.eye(Z.shape[1])
    return mu, cov


def _log_gauss_density(Z_eval, mu, cov):
    sign, logdet = np.linalg.slogdet(cov)
    if sign <= 0:
        raise FloatingPointError("non-positive covariance determinant")
    inv = np.linalg.inv(cov)
    diff = Z_eval - mu
    d2 = np.einsum("ij,jk,ik->i", diff, inv, diff)
    log_density = -0.5 * (P * LOG2PI + logdet + d2)
    return log_density, d2


def diagnose_driver(Z_driver, z_ref, pooled):
    mu_d, cov_d = _mean_cov(Z_driver)
    mu_ref, cov_ref = _mean_cov(pooled)
    log_f_d, d2_d = _log_gauss_density(z_ref, mu_d, cov_d)
    log_f_ref, _ = _log_gauss_density(z_ref, mu_ref, cov_ref)

    log_w = np.clip(log_f_d - log_f_ref, -50.0, 50.0)
    w = np.exp(log_w)

    gps_coverage = float(np.mean(w > W_FLOOR))
    support_coverage = float(np.mean(d2_d <= SUPPORT_D2_CUTOFF))
    w_sum = float(w.sum())
    ess = float(w_sum ** 2 / np.sum(w ** 2)) if w_sum > 0 else 0.0
    leverage_max = float(d2_d.max())

    passed = bool(gps_coverage >= GPS_COVERAGE_MIN and ess >= ESS_MIN)
    return {
        "gps_coverage": round(gps_coverage, 4),
        "support_coverage": round(support_coverage, 4),
        "ess": round(ess, 2),
        "leverage_max_d2": round(leverage_max, 3),
        "w_median": round(float(np.median(w)), 6),
        "passed": passed,
    }


def evaluate_scenario(scenario, rng):
    drivers = gen_contexts(scenario, rng)
    z_ref, pooled = build_reference(drivers, rng)
    per_driver = {}
    for d in sorted(drivers.keys()):
        per_driver[str(d)] = diagnose_driver(drivers[d], z_ref, pooled)
    pass_frac = float(np.mean([v["passed"] for v in per_driver.values()]))
    verdict = "PASS" if pass_frac >= PASS_FRAC else "KILL"
    return {
        "scenario": scenario,
        "n_drivers": N_DRIVERS,
        "pass_fraction": round(pass_frac, 4),
        "verdict": verdict,
        "expected_verdict": "PASS" if scenario == "shared_support" else "KILL",
        "per_driver": per_driver,
    }


# ----------------------------- reporting ----------------------------------------
def summary_lines(results):
    lines = []
    lines.append("=" * 72)
    lines.append("A1 OVERLAP DIAGNOSTIC - SYNTHETIC PIPELINE VALIDATION")
    lines.append("NOT a real-data A1 verdict. Instrument check only.")
    lines.append("=" * 72)
    lines.append("config: seed=%d, drivers=%d, trips/driver=%d, p=%d, n_ref=%d"
                 % (SEED, N_DRIVERS, N_TRIPS_PER_DRIVER, P, N_REF))
    lines.append("rules : driver pass if gps_cov>=%.2f and ess>=%.0f; scenario pass if pass_frac>=%.2f"
                 % (GPS_COVERAGE_MIN, ESS_MIN, PASS_FRAC))
    lines.append("-" * 72)
    for r in results:
        lines.append("scenario=%-20s pass_frac=%.3f verdict=%-4s expected=%-4s"
                     % (r["scenario"], r["pass_fraction"], r["verdict"], r["expected_verdict"]))
        gps = [v["gps_coverage"] for v in r["per_driver"].values()]
        sup = [v["support_coverage"] for v in r["per_driver"].values()]
        ess = [v["ess"] for v in r["per_driver"].values()]
        lines.append("  gps_coverage  mean=%.3f min=%.3f max=%.3f"
                     % (float(np.mean(gps)), float(np.min(gps)), float(np.max(gps))))
        lines.append("  support_cover mean=%.3f min=%.3f max=%.3f"
                     % (float(np.mean(sup)), float(np.min(sup)), float(np.max(sup))))
        lines.append("  ess           mean=%.1f min=%.1f max=%.1f"
                     % (float(np.mean(ess)), float(np.min(ess)), float(np.max(ess))))
    lines.append("-" * 72)
    return lines


def main():
    out_dir = Path(__file__).resolve().parent.parent / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    results = []
    for scenario in ("shared_support", "segregated_support"):
        rng = np.random.default_rng(SEED)
        results.append(evaluate_scenario(scenario, rng))

    validated = all(r["verdict"] == r["expected_verdict"] for r in results)
    payload = {
        "artifact": "a1_synthetic_validation",
        "purpose": "synthetic pipeline validation of A1 diagnostic instrument; NOT a real-data A1 verdict",
        "seed": SEED,
        "config": {
            "n_drivers": N_DRIVERS,
            "n_trips_per_driver": N_TRIPS_PER_DRIVER,
            "p": P,
            "n_ref": N_REF,
            "w_floor": W_FLOOR,
            "gps_coverage_min": GPS_COVERAGE_MIN,
            "ess_min": ESS_MIN,
            "support_d2_cutoff": SUPPORT_D2_CUTOFF,
            "pass_frac": PASS_FRAC,
            "cov_reg": COV_REG,
        },
        "results": results,
        "pipeline_validated": validated,
    }

    summary = summary_lines(results)
    summary.append("PIPELINE VALIDATED: %s (shared->PASS and segregated->KILL)"
                   % ("YES" if validated else "NO"))
    summary.append("=" * 72)
    print("\n".join(summary))

    json_path = out_dir / "a1_synthetic_validation.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    print("wrote: %s" % json_path)

    return 0 if validated else 2


if __name__ == "__main__":
    sys.exit(main())
