#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore | K1/K2 context-support kill-test on REAL eVED data (EN track, ICIC 2027).

PURPOSE
-------
Pre-registered BEFORE any claim is frozen (see
  ccfa-workfiles/federated-driving-score-20261216/CC_FEDSCORE_PREREG_20261216.md).
Decides the claim level by data, not by author preference (PR §4 decision table).

DISCIPLINE
----------
1. Frozen diagnostic function + constants are IMPORTED VERBATIM from
   a1_synthetic_validation.py. No re-implementation, no constant edits.
2. Context definition, trip key, min-trips, standardization and p_ref are
   IMPORTED from a1_real_diagnostic.py so the verdict is directly comparable
   with the already-KILLED A1 result (pass_frac=0.5094).
3. New here (pre-registered in PR §2.3 / §3): tertile binning, K1 group-level
   estimability, K2 individual-level identifiability via dimension-wise
   discretization (bin-centre replacement) fed into the frozen diagnose_driver.
4. This script does NOT touch any eco_* script or result.

Usage:
  python tools/cc_support_killtest.py pilot   # smoke test only, NOT interpretable
  python tools/cc_support_killtest.py full    # real K1/K2 verdict
Dependencies: numpy + pandas.
"""
import json
import sys
from pathlib import Path

try:
    import numpy as np
except ImportError as e:
    sys.stderr.write("ERROR: numpy required: %s\n" % e)
    sys.exit(3)

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# --- VERBATIM frozen imports (no re-implementation) ---
from a1_synthetic_validation import (  # noqa: E402
    diagnose_driver as frozen_diagnose_driver,
    SEED, W_FLOOR, GPS_COVERAGE_MIN, ESS_MIN,
    SUPPORT_D2_CUTOFF, PASS_FRAC, COV_REG, N_REF,
)
from a1_real_diagnostic import (  # noqa: E402
    build_trip_contexts, collate, list_files,
    CONGESTION_SPEED_KMH, MIN_TRIPS_PER_DRIVER, STANDARDIZE, CAVEATS,
)

# --- Pre-registered NEW design choices (PR §2.3 / §3; do NOT tune post-hoc) ---
N_BINS = 3                    # pooled tertiles: low / mid / high
BIN_METHOD = "pooled_tertile"
K1_MIN_TRIPS = 200            # min trips per primary-analysis bin
K1_MIN_DRIVERS = 10           # min distinct drivers per primary-analysis bin
DIMS = ["grade", "congestion", "load"]

EXTRA_CAVEATS = [
    "K1 ESS/support_coverage are DIAGNOSTIC only, not hard criteria: they come from a Gaussian density ratio and are not meaningful for bin-level estimability",
    "K2 discretizes ONE z dimension at a time (bin-centre replacement); the other two dims stay continuous, so the covariance ridge COV_REG applies as in A1",
    "K2 verdict is conservative: all 3 dimension-wise stratifications must reach PASS_FRAC",
    "pilot mode is SMOKE-ONLY; its verdict must NOT be interpreted",
    "A1 PASS only clears the overlap precondition; it does NOT validate the claim",
]


def result_dir():
    d = HERE.parent / "results"
    d.mkdir(parents=True, exist_ok=True)
    return d


def tertile_edges(values):
    """Pooled tertile cut points for one dimension (standardized space)."""
    return [float(np.quantile(values, k / N_BINS)) for k in (1, 2)]


def assign_bin(v, edges):
    if v <= edges[0]:
        return 0
    if v <= edges[1]:
        return 1
    return 2


def discretize_dim(eligible, pooled, dim):
    """Replace dimension `dim` of every trip context with its bin-centre mean.

    One dimension at a time (PR §2.3 primary analysis). Returns
    (disc_eligible, disc_pooled, edges, centres).
    """
    edges = tertile_edges(pooled[:, dim])
    labels = np.array([assign_bin(v, edges) for v in pooled[:, dim]])
    centres = [float(pooled[labels == b, dim].mean()) if np.any(labels == b) else 0.0
               for b in range(N_BINS)]

    disc_pooled = pooled.copy()
    for b in range(N_BINS):
        disc_pooled[labels == b, dim] = centres[b]

    disc_eligible = {}
    for vid, Z in eligible.items():
        Zc = Z.copy()
        lab = np.array([assign_bin(v, edges) for v in Z[:, dim]])
        for b in range(N_BINS):
            Zc[lab == b, dim] = centres[b]
        disc_eligible[vid] = Zc
    return disc_eligible, disc_pooled, edges, centres


def k1_group_level(eligible, pooled):
    """K1: can a conditional CDF/CRITIC be estimated inside each bin?"""
    out = {}
    overall_pass = True
    for dim, name in enumerate(DIMS):
        edges = tertile_edges(pooled[:, dim])
        bins = []
        for b in range(N_BINS):
            lo = -np.inf if b == 0 else edges[b - 1]
            hi = np.inf if b == N_BINS - 1 else edges[b]
            mask = (pooled[:, dim] > lo) & (pooled[:, dim] <= hi)
            box = pooled[mask]
            n_trips = int(box.shape[0])
            drivers_in = [vid for vid, Z in eligible.items()
                          if np.any((Z[:, dim] > lo) & (Z[:, dim] <= hi))]
            n_drivers = len(drivers_in)
            # DIAGNOSTIC only: frozen diagnose_driver ESS on the bin as local support
            ess_diag = None
            if n_trips >= 2:
                rng = np.random.default_rng(SEED + dim * 10 + b)
                idx = rng.integers(0, pooled.shape[0], size=N_REF)
                try:
                    d = frozen_diagnose_driver(box, pooled[idx], pooled)
                    ess_diag = d["ess"]
                except (FloatingPointError, np.linalg.LinAlgError):
                    ess_diag = None
            ok = (n_trips >= K1_MIN_TRIPS) and (n_drivers >= K1_MIN_DRIVERS)
            overall_pass = overall_pass and ok
            bins.append({
                "bin": b, "lo": None if lo == -np.inf else round(lo, 4),
                "hi": None if hi == np.inf else round(hi, 4),
                "n_trips": n_trips, "n_drivers": n_drivers,
                "ess_diagnostic_only": ess_diag, "pass": bool(ok),
            })
        out[name] = {"edges": [round(e, 4) for e in edges], "bins": bins}

    # sensitivity only (not a hard criterion): 3x3x3 combination bins
    combo_sizes = []
    for i in range(N_BINS):
        for j in range(N_BINS):
            for k in range(N_BINS):
                e0 = tertile_edges(pooled[:, 0])
                e1 = tertile_edges(pooled[:, 1])
                e2 = tertile_edges(pooled[:, 2])
                m = ((pooled[:, 0] > (-np.inf if i == 0 else e0[i - 1])) &
                     (pooled[:, 0] <= (np.inf if i == N_BINS - 1 else e0[i])) &
                     (pooled[:, 1] > (-np.inf if j == 0 else e1[j - 1])) &
                     (pooled[:, 1] <= (np.inf if j == N_BINS - 1 else e1[j])) &
                     (pooled[:, 2] > (-np.inf if k == 0 else e2[k - 1])) &
                     (pooled[:, 2] <= (np.inf if k == N_BINS - 1 else e2[k])))
                combo_sizes.append(int(m.sum()))
    out["combination_bins_sensitivity"] = {
        "n_bins": N_BINS ** 3, "sizes": combo_sizes,
        "n_empty": int(sum(s == 0 for s in combo_sizes)),
        "min": int(min(combo_sizes)), "max": int(max(combo_sizes)),
    }
    return out, ("PASS" if overall_pass else "KILL")


def k2_individual_level(eligible, pooled, mode):
    """K2: is the individual counterfactual fairness criterion identifiable?"""
    out = {}
    verdicts = []
    for dim, name in enumerate(DIMS):
        disc_eligible, disc_pooled, edges, centres = discretize_dim(eligible, pooled, dim)
        rng = np.random.default_rng(SEED + dim)
        idx = rng.integers(0, disc_pooled.shape[0], size=N_REF)
        z_ref = disc_pooled[idx]
        per_driver = {}
        for vid in sorted(disc_eligible.keys()):
            per_driver[str(int(vid))] = frozen_diagnose_driver(
                disc_eligible[vid], z_ref, disc_pooled)
        pass_frac = float(np.mean([v["passed"] for v in per_driver.values()]))
        v = "PASS" if pass_frac >= PASS_FRAC else "KILL"
        if mode == "pilot":
            v = "PILOT_SMOKE_ONLY"
        verdicts.append(v)
        gps = [x["gps_coverage"] for x in per_driver.values()]
        sup = [x["support_coverage"] for x in per_driver.values()]
        ess = [x["ess"] for x in per_driver.values()]
        out[name] = {
            "dim": dim, "edges": [round(e, 4) for e in edges],
            "bin_centres": [round(c, 4) for c in centres],
            "n_drivers": len(per_driver), "pass_fraction": round(pass_frac, 4),
            "verdict": v, "verdict_rule": "PASS iff pass_frac >= %.2f" % PASS_FRAC,
            "gps_coverage": {"mean": round(float(np.mean(gps)), 4),
                             "min": round(float(np.min(gps)), 4)},
            "support_coverage": {"mean": round(float(np.mean(sup)), 4),
                                 "min": round(float(np.min(sup)), 4)},
            "ess": {"mean": round(float(np.mean(ess)), 2),
                    "min": round(float(np.min(ess)), 2)},
            "per_driver": per_driver,
        }
    if mode == "pilot":
        overall = "PILOT_SMOKE_ONLY"
    else:
        overall = "PASS" if all(v == "PASS" for v in verdicts) else "KILL"
    out["overall_verdict"] = overall
    out["overall_rule"] = "conservative: ALL 3 dimension-wise stratifications must PASS"
    return out


def claim_level(k1_verdict, k2_verdict, mode):
    if mode == "pilot":
        return "PILOT_SMOKE_ONLY"
    if k1_verdict == "KILL":
        return "KILL (PR §4: no conditional-scoring claim; change data or re-preregister)"
    if k2_verdict == "PASS":
        return "LEVEL_A_FULL (conditional federated score + psi_d/Delta_d fairness criterion)"
    return "LEVEL_B_GROUP (conditional federated score + group-level standardization; individual counterfactual fairness NOT identifiable, report as negative result)"


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    if mode not in ("pilot", "full"):
        sys.stderr.write("usage: cc_support_killtest.py {pilot|full}\n")
        sys.exit(2)

    files = list_files(mode)
    per_driver, raw_stats = build_trip_contexts(files)
    eligible, excluded, std_stats = collate(per_driver)
    if not eligible:
        sys.stderr.write("ERROR: no eligible drivers after collate\n")
        sys.exit(4)
    pooled = np.vstack(list(eligible.values()))

    k1, k1_verdict = k1_group_level(eligible, pooled)
    k2 = k2_individual_level(eligible, pooled, mode)

    payload = {
        "artifact": "cc_support_killtest",
        "purpose": "CC-FedScore K1/K2 pre-registered kill-test; claim level decided by verdict",
        "mode": mode, "files_processed": [f.name for f in files], "n_files": len(files),
        "frozen_config": {
            "seed": SEED, "w_floor": W_FLOOR, "gps_coverage_min": GPS_COVERAGE_MIN,
            "ess_min": ESS_MIN, "support_d2_cutoff": SUPPORT_D2_CUTOFF,
            "pass_frac": PASS_FRAC, "cov_reg": COV_REG, "n_ref": N_REF,
        },
        "imported_real_data_design": {
            "grade": "mean(|Gradient|) per trip",
            "congestion": "frac(speed < %.1f km/h) per trip" % CONGESTION_SPEED_KMH,
            "load": "mean(Absolute Load[%]) over non-null timesteps",
            "min_trips_per_driver": MIN_TRIPS_PER_DRIVER,
            "standardize": STANDARDIZE, "trip_key": "(VehId, file, Trip)",
            "p_ref": "pooled bootstrap of evaluated drivers' trip contexts",
        },
        "new_preregistered_design": {
            "bin_method": BIN_METHOD, "n_bins": N_BINS,
            "primary_analysis": "dimension-wise stratification (3 independent)",
            "k1_min_trips": K1_MIN_TRIPS, "k1_min_drivers": K1_MIN_DRIVERS,
            "k2_method": "bin-centre replacement of one dim, frozen diagnose_driver on discretized z",
            "combination_bins": "sensitivity only, not a hard criterion",
        },
        "raw_stats": raw_stats, "standardization": std_stats,
        "n_drivers_total": len(per_driver),
        "n_drivers_evaluated": len(eligible),
        "n_drivers_excluded_low_trips": len(excluded),
        "k1_group_level": k1, "k1_verdict": k1_verdict,
        "k2_individual_level": k2, "k2_verdict": k2["overall_verdict"],
        "claim_level": claim_level(k1_verdict, k2["overall_verdict"], mode),
        "caveats": CAVEATS + EXTRA_CAVEATS,
    }

    out = result_dir() / ("cc_support_killtest_%s.json" % mode)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 72)
    print(" CC-FedScore K1/K2 SUPPORT KILL-TEST - REAL eVED DATA")
    print(" mode=%s files=%d drivers_evaluated=%d" % (mode, len(files), len(eligible)))
    print("=" * 72)
    print("K1 verdict = %s   (rule: all primary bins n_trips>=%d and n_drivers>=%d)" %
          (k1_verdict, K1_MIN_TRIPS, K1_MIN_DRIVERS))
    for name in DIMS:
        print("  K1 %-10s bin sizes=%s" %
              (name, [b["n_trips"] for b in k1[name]["bins"]]))
    print("K2 overall = %s   (rule: %s)" % (k2["overall_verdict"], k2["overall_rule"]))
    for name in DIMS:
        r = k2[name]
        print("  K2 %-10s pass_frac=%s verdict=%s gps=%.3f sup=%.3f ess=%.1f" %
              (name, r["pass_fraction"], r["verdict"], r["gps_coverage"]["mean"],
               r["support_coverage"]["mean"], r["ess"]["mean"]))
    print("-" * 72)
    print("CLAIM LEVEL = %s" % payload["claim_level"])
    if mode == "pilot":
        print("NOTE: pilot is SMOKE-ONLY; do NOT interpret as a verdict.")
    for c in payload["caveats"]:
        print("CAVEAT: %s" % c)
    print("wrote: %s" % out)
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
