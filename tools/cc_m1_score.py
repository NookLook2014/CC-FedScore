#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore | M1 hard-gated context-bin experts: P1 / P3 / P4 main experiments.

Pre-registration: ccfa-workfiles/federated-driving-score-20261216/
                  CC_FEDSCORE_PREREG_20261216.md  (G3 FROZEN = LEVEL_B_GROUP;
                  R1.4 adds M1 formulation + second-dataset prereg, criteria UNCHANGED)

WHAT THIS SCRIPT IS
-------------------
M1 is a TERMINOLOGY/PARAMETERIZATION restatement of the already-frozen
"per-context-bin sufficient statistics + global CRITIC weights + within-bin
standardization" (PR §9.2). It is NOT a new novelty claim:

    y_i = sum_b 1[z_i in b] * f_b(x_i | z_i in b)
    gating = tertile bin indicator (parameter-free, no gradient upload)

The script does NOT recompute the K1/K2 kill-test verdict and does NOT touch
psi_d / Delta_d (SEALED, LEVEL_A only). It implements the FROZEN P1/P3/P4:
  P1 context-conditioned federated consistency (tau=1.0 primary; 0.1/0.5 sens.)
  P3 privacy-context granularity curve (report only, no hard threshold)
  P4 validity AFTER group-level context standardization (negative result as-is)

DISCIPLINE
----------
1. Frozen config imported verbatim from a1_synthetic_validation / a1_real_diagnostic
   and cc_support_killtest (tertile edges / assign_bin). No constant re-definition.
2. eco_common / eco_score_model utilities reused (cdf_rank_transform, crisp_w,
   spearman, two_sided_p_from_r, params_from_stats, score_from_params).
3. Reads ONLY the existing trip-level cache data/metrics/trip_metrics_full.csv
   (no re-read of the 5.83 GB eVED corpus). Writes ONLY results/cc_m1_score_full.json.
4. No eco_* or cc_support_killtest_* artifact is overwritten.

Usage:  python tools/cc_m1_score.py            # full (default)
        python tools/cc_m1_score.py --out <path>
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

# --- VERBATIM frozen imports ---
from a1_synthetic_validation import (  # noqa: E402
    SEED, W_FLOOR, GPS_COVERAGE_MIN, ESS_MIN,
    SUPPORT_D2_CUTOFF, PASS_FRAC, COV_REG, N_REF,
)
from a1_real_diagnostic import (  # noqa: E402
    CONGESTION_SPEED_KMH, MIN_TRIPS_PER_DRIVER, STANDARDIZE,
)
from cc_support_killtest import (  # noqa: E402
    N_BINS, BIN_METHOD, K1_MIN_TRIPS, K1_MIN_DRIVERS, DIMS,
    tertile_edges, assign_bin, claim_level,
)
import eco_common as C  # noqa: E402
from eco_score_model import params_from_stats, score_from_params  # noqa: E402

# --- Frozen experiment protocol (PR §5) ---
TAU_PRIMARY = 1.0
TAU_SENS = [0.1, 0.5]
SEEDS = list(C.SEEDS)                 # >=5 seeds, mean +/- std
ALPHA = 0.05
R2_MIN = 0.99                         # P1 frozen threshold
MSE_MAX = 1e-3                        # P1 frozen threshold
N_STAT_SCALARS_PER_BIN = 5            # {n, sum x, sum x^2, max, min} proxy

EXTRA_CAVEATS = [
    "M1 is a restatement of frozen per-bin sufficient-statistic aggregation; NOT a new novelty claim and NOT 'first MoE driving score'",
    "P1 uses a normal-CDF approximation (phi) so scores can be reconstructed from sufficient statistics; the empirical within-bin CDF version is reported as a robustness diagnostic, not as the primary estimator",
    "Global CRITIC weights + within-bin standardization (G3 decision R1.2) are used; weights are NOT re-estimated per bin",
    "P4 is measured AFTER group-level context standardization; negative results are reported as-is with no positive threshold",
    "P2 (Delta_d fairness criterion) and psi_d remain SEALED; LEVEL_B_GROUP claim is not upgraded",
    "Dimension-wise stratification is the PRIMARY analysis; combination bins are sensitivity only (PR §2.3)",
    "Client = VehId (NOT driver); context covariates are derived/proxy fields and never enter the score",
    "NaN cells in the behavioural domain are imputed with the column-wise pooled median, VERBATIM the eco_score_model rule; without it a whole bin's mu/sd becomes NaN",
]


def result_dir():
    d = HERE.parent / "results"
    d.mkdir(parents=True, exist_ok=True)
    return d


def load_trips():
    csv = C.cache_dir() / "trip_metrics_full.csv"
    if not csv.exists():
        raise SystemExit("ERROR: trip_metrics_full.csv missing; run eco_build_metrics.py full first")
    df = pd.read_csv(csv)
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    if df.empty:
        raise SystemExit("ERROR: no eligible clients after MIN_TRIPS_PER_DRIVER=%d" % MIN_TRIPS_PER_DRIVER)
    return df


def standardize_z(df):
    Z = df[C.CONTEXT_FEATURES].to_numpy(dtype=float).copy()
    # pooled median imputation for missing (same rule as a1_real_diagnostic)
    for j in range(Z.shape[1]):
        m = np.isnan(Z[:, j])
        if m.any():
            med = np.nanmedian(Z[:, j])
            Z[m, j] = med if np.isfinite(med) else 0.0
    mu = Z.mean(axis=0)
    sd = Z.std(axis=0)
    degener = [bool(s < 1e-12) for s in sd]
    for j, deg in enumerate(degener):
        if deg:
            Z[:, j] = 0.0
        else:
            Z[:, j] = (Z[:, j] - mu[j]) / sd[j]
    return Z, {"mean": [round(float(v), 4) for v in mu],
               "std": [round(float(v), 4) for v in sd],
               "degenerate_dims_zeroed": degener,
               "method": "pooled z-score (same space as A1 / cc_support_killtest)"}


def bin_labels(Z, dims):
    """Hard gating: pooled tertile bin indicator for the requested dims."""
    keys = []
    for i in dims:
        edges = tertile_edges(Z[:, i])
        keys.append(np.array([assign_bin(v, edges) for v in Z[:, i]], dtype=int))
    if not keys:
        return np.zeros(Z.shape[0], dtype=int)
    code = np.zeros(Z.shape[0], dtype=int)
    for k in keys:
        code = code * N_BINS + k
    return code


def stats_for_mask(X, mask):
    Xb = X[mask]
    if len(Xb) == 0:
        return None
    return (float(len(Xb)), Xb.sum(axis=0), (Xb ** 2).sum(axis=0), Xb.T @ Xb)


def add_stats(acc, s):
    if s is None:
        return acc
    if acc is None:
        return s
    return (acc[0] + s[0], acc[1] + s[1], acc[2] + s[2], acc[3] + s[3])


def params_from_acc(acc, d):
    if acc is None or acc[0] <= 0:
        return None
    return params_from_stats(acc[0], acc[1], acc[2], acc[3], d)


def central_bin_params(X, labels, d):
    out = {}
    for b in sorted(set(labels.tolist())):
        p = params_from_acc(stats_for_mask(X, labels == b), d)
        if p is not None:
            out[int(b)] = p
    return out


def federated_bin_params(X, labels, vids, clients, tau, seed, d):
    """Per-bin sufficient-statistic aggregation over a tau-sampled client subset."""
    rng = np.random.default_rng(seed)
    k = max(1, int(np.ceil(tau * len(clients))))
    chosen = set(rng.choice(len(clients), size=k, replace=False).tolist())
    chosen_vids = set(clients[i] for i in chosen)
    bins = sorted(set(labels.tolist()))
    acc = {int(b): None for b in bins}
    for vid in chosen_vids:
        cm = (vids == vid)
        for b in bins:
            acc[int(b)] = add_stats(acc[int(b)], stats_for_mask(X, cm & (labels == b)))
    return {b: params_from_acc(acc[b], d) for b in acc if acc[b] is not None}


def score_by_bins(X, labels, bin_params, w):
    """y_i = score reconstructed from the parameters of the bin gating selects."""
    y = np.full(X.shape[0], np.nan)
    for b, (mu, sd, _w, _corr) in bin_params.items():
        m = labels == b
        if m.any():
            y[m] = score_from_params(X[m], mu, sd, w)
    return y


def r2_mse(a, b):
    m = np.isfinite(a) & np.isfinite(b)
    a, b = a[m], b[m]
    if len(a) < 2:
        return None, None
    mse = float(np.mean((a - b) ** 2))
    ss = float(np.sum((b - b.mean()) ** 2))
    r2 = 1.0 - float(np.sum((a - b) ** 2)) / ss if ss > 0 else None
    return r2, mse


def group_standardize(y, labels):
    """LEVEL_B group-level context standardization: align each bin's marginal
    score distribution to the pooled score distribution (within-bin order kept)."""
    pooled = y[np.isfinite(y)]
    out = np.full_like(y, np.nan)
    for b in sorted(set(labels.tolist())):
        m = (labels == b) & np.isfinite(y)
        if not m.any():
            continue
        yb = y[m]
        q = C._rankdata(yb) / len(yb)          # within-bin CDF in (0, 1]
        out[m] = np.quantile(pooled, np.clip(q, 0.0, 1.0))
    return out


def p1_consistency(X, Z, vids, w):
    """PRIMARY analysis = 3 independent dimension-wise stratifications."""
    clients = sorted(set(vids.tolist()))
    d = X.shape[1]
    out = {}
    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        cen = central_bin_params(X, labels, d)
        y_cen = score_by_bins(X, labels, cen, w)
        rec = {
            "dim": dim, "n_bins": len(cen),
            "bin_sizes": [int((labels == b).sum()) for b in sorted(cen.keys())],
            "primary_tau": TAU_PRIMARY,
        }
        # tau = 1.0 (no client sampling; deterministic)
        fed1 = federated_bin_params(X, labels, vids, clients, TAU_PRIMARY, SEED, d)
        y1 = score_by_bins(X, labels, fed1, w)
        r2, mse = r2_mse(y1, y_cen)
        rec["tau_1_0"] = {"r2": r2, "mse": mse,
                          "pass": bool(r2 is not None and r2 >= R2_MIN and mse <= MSE_MAX),
                          "rule": "R2 >= %.2f and MSE <= %.0e" % (R2_MIN, MSE_MAX)}
        # tau in {0.1, 0.5}: 5 seeds, mean +/- std
        sens = {}
        for tau in TAU_SENS:
            r2s, mses = [], []
            for s in SEEDS:
                fp = federated_bin_params(X, labels, vids, clients, tau, s, d)
                ys = score_by_bins(X, labels, fp, w)
                rr, mm = r2_mse(ys, y_cen)
                if rr is not None:
                    r2s.append(rr); mses.append(mm)
            sens["tau_%.1f" % tau] = {
                "n_seeds": len(r2s),
                "r2_mean": round(float(np.mean(r2s)), 6) if r2s else None,
                "r2_std": round(float(np.std(r2s)), 6) if r2s else None,
                "mse_mean": round(float(np.mean(mses)), 9) if mses else None,
                "mse_std": round(float(np.std(mses)), 9) if mses else None,
                "note": "client-sampling error, NOT aggregation failure (eco C1 lesson)",
            }
        rec["tau_sensitivity"] = sens
        # M1 empirical within-bin CDF version (robustness diagnostic only)
        F_b = np.full(X.shape[0], np.nan)
        for b in sorted(cen.keys()):
            m = labels == b
            if m.any():
                Fm = np.column_stack([C.cdf_rank_transform(X[m, j]) for j in range(d)])
                F_b[m] = Fm @ w
        rr, mm = r2_mse(F_b, y_cen)
        rec["m1_empirical_cdf_vs_normal_approx"] = {
            "r2": rr, "mse": mm,
            "note": "diagnostic only; normal-CDF approx is the P1 primary estimator"
        }
        out[name] = rec
    pass_all = all(r["tau_1_0"]["pass"] for r in out.values())
    return {"stratifications": out, "primary_rule": "conservative: ALL 3 dimension-wise stratifications must pass",
            "overall_pass": bool(pass_all), "verdict": "PASS" if pass_all else "FAIL"}


def p3_granularity(X, Z, w):
    """Sensitivity only (PR §2.3/§5): bin-count vs communication/accuracy curve."""
    d = X.shape[1]
    settings = [("global", []), ("1dim", [0]), ("2dim", [0, 1]), ("3dim", [0, 1, 2])]
    global_labels = bin_labels(Z, [])
    gp = central_bin_params(X, global_labels, d)
    y_global = score_by_bins(X, global_labels, gp, w)
    rows = []
    for name, dims in settings:
        labels = bin_labels(Z, dims)
        bp = central_bin_params(X, labels, d)
        ys = score_by_bins(X, labels, bp, w)
        r2, mse = r2_mse(ys, y_global)
        sizes = [int((labels == b).sum()) for b in sorted(bp.keys())]
        rows.append({
            "granularity": name, "dims": dims, "n_bins": len(bp),
            "n_stat_scalars_comm_proxy": len(bp) * d * N_STAT_SCALARS_PER_BIN,
            "n_empty_bins": int(sum(s == 0 for s in sizes)),
            "min_bin_size": int(min(sizes)) if sizes else None,
            "max_bin_size": int(max(sizes)) if sizes else None,
            "r2_vs_global_central": r2, "mse_vs_global_central": mse,
        })
    return {"settings": rows, "hard_threshold": None,
            "note": "report curve only; granularity NEVER changes the primary criterion"}


def p4_validity(X, Z, df, w):
    """Order: standardize FIRST, then test validity (PR §5 P4)."""
    d = X.shape[1]
    out = {}
    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        bp = central_bin_params(X, labels, d)
        y_cen = score_by_bins(X, labels, bp, w)
        y_std = group_standardize(y_cen, labels)
        rec = {"dim": dim, "n_finite": int(np.isfinite(y_std).sum())}
        for tname in C.TRUTH_FEATURES:
            t = df[tname].to_numpy(dtype=float)
            m = np.isfinite(t) & np.isfinite(y_std) & np.isfinite(y_cen)
            n = int(m.sum())
            if n < 3:
                rec[tname] = {"n": n, "rho_std": None, "p_std": None,
                              "rho_raw": None, "note": "insufficient coverage"}
                continue
            rho_s = C.spearman(y_std[m], t[m])
            rho_r = C.spearman(y_cen[m], t[m])
            rec[tname] = {
                "n": n, "coverage": round(n / len(t), 4),
                "rho_after_standardization": round(rho_s, 4),
                "p_after_standardization": round(C.two_sided_p_from_r(rho_s, n), 6),
                "rho_before_standardization": round(rho_r, 4),
            }
        out[name] = rec
    return {"by_stratification": out,
            "primary": "grade stratification, truth = energy_per_km",
            "rule": "NO positive threshold; negative result reported as-is",
            "cn_track_reference_only": "rho=-0.060, p=0.328 (Eco-FedScore C2) is a cross-track caution, NOT this result"}


def main():
    out = result_dir() / "cc_m1_score_full.json"
    if len(sys.argv) > 2 and sys.argv[1] == "--out":
        out = Path(sys.argv[2])
    df = load_trips()
    Z, zstats = standardize_z(df)
    X = df[C.SCORE_FEATURES].to_numpy(dtype=float).copy()
    n_nan_cells = int(np.isnan(X).sum())
    # VERBATIM eco_score_model rule; prevents NaN propagation into bin mu/sd
    X = np.nan_to_num(X, nan=np.nanmedian(X, axis=0))
    vids = df["vid"].to_numpy(dtype=float)
    d = X.shape[1]

    # Global CRITIC weights (G3 decision: global weights, NOT re-estimated per bin)
    full = params_from_stats(float(len(X)), X.sum(axis=0), (X ** 2).sum(axis=0), X.T @ X, d)
    w = full[2]

    p1 = p1_consistency(X, Z, vids, w)
    p3 = p3_granularity(X, Z, w)
    p4 = p4_validity(X, Z, df, w)

    payload = {
        "artifact": "cc_m1_score_full",
        "purpose": "CC-FedScore M1 hard-gated context-bin experts: frozen P1/P3/P4 main experiments",
        "prereg": "CC_FEDSCORE_PREREG_20261216.md (G3 FROZEN=LEVEL_B_GROUP; R1.4 M1 + second-dataset prereg)",
        "claim_level_frozen": "LEVEL_B_GROUP (NOT upgraded by this script)",
        "dataset": "eVED 54 weeks, trip-level cache data/metrics/trip_metrics_full.csv",
        "n_trips": int(len(df)), "n_clients": int(len(set(vids.tolist()))),
        "score_features": C.SCORE_FEATURES, "context_features": C.CONTEXT_FEATURES,
        "truth_features": C.TRUTH_FEATURES,
        "frozen_config": {
            "seed": SEED, "w_floor": W_FLOOR, "gps_coverage_min": GPS_COVERAGE_MIN,
            "ess_min": ESS_MIN, "support_d2_cutoff": SUPPORT_D2_CUTOFF,
            "pass_frac": PASS_FRAC, "cov_reg": COV_REG, "n_ref": N_REF,
            "congestion_speed_kmh": CONGESTION_SPEED_KMH,
            "min_trips_per_driver": MIN_TRIPS_PER_DRIVER, "standardize": STANDARDIZE,
            "n_bins": N_BINS, "bin_method": BIN_METHOD,
            "k1_min_trips": K1_MIN_TRIPS, "k1_min_drivers": K1_MIN_DRIVERS,
            "r2_min": R2_MIN, "mse_max": MSE_MAX, "alpha": ALPHA,
            "tau_primary": TAU_PRIMARY, "tau_sens": TAU_SENS, "n_seeds": len(SEEDS),
        },
        "m1_formulation": {
            "y": "sum_b 1[z in b] * f_b(x | z in b)",
            "expert": "within-bin conditional CDF scorer f_b",
            "gating": "pooled tertile bin indicator (parameter-free, NO gradient upload)",
            "weights": "global CRITIC (G3 decision), NOT w_j(z)",
            "equivalence": "verbatim equivalent to frozen per-bin sufficient statistics + within-bin standardization",
            "novelty_status": "terminology/parameterization restatement; NOT a new novelty claim",
        },
        "standardization": zstats,
        "nan_imputation": {"n_nan_cells": n_nan_cells,
                           "method": "column-wise pooled median (verbatim eco_score_model rule)"},
        "global_critic_weights": [round(float(v), 6) for v in w],
        "p1_context_conditioned_federated_consistency": p1,
        "p3_privacy_context_granularity": p3,
        "p4_validity_after_standardization": p4,
        "caveats": list(C.CAVEATS) + EXTRA_CAVEATS,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 72)
    print(" CC-FedScore M1 HARD-GATED CONTEXT-BIN EXPERTS - P1/P3/P4")
    print(" trips=%d clients=%d dims=%d" % (len(df), len(set(vids.tolist())), d))
    print(" claim level FROZEN = LEVEL_B_GROUP ; psi_d/Delta_d SEALED")
    print("=" * 72)
    print("P1 verdict = %s (rule: %s)" % (p1["verdict"], p1["primary_rule"]))
    for name, r in p1["stratifications"].items():
        t = r["tau_1_0"]
        print("  P1 %-10s tau=1.0 R2=%s MSE=%s pass=%s" %
              (name, t["r2"], t["mse"], t["pass"]))
    print("P3 granularity (no hard threshold):")
    for r in p3["settings"]:
        print("  %-6s bins=%-3d comm_proxy=%-5d min_bin=%-6s r2_vs_global=%s" %
              (r["granularity"], r["n_bins"], r["n_stat_scalars_comm_proxy"],
               r["min_bin_size"], r["r2_vs_global_central"]))
    print("P4 validity AFTER standardization (primary = grade, energy_per_km):")
    g = p4["by_stratification"]["grade"].get("energy_per_km", {})
    print("  n=%s rho=%s p=%s (rho before standardization=%s)" %
          (g.get("n"), g.get("rho_after_standardization"),
           g.get("p_after_standardization"), g.get("rho_before_standardization")))
    print("-" * 72)
    print("NOTE: P4 has NO positive threshold; negative result reported as-is.")
    print("wrote: %s" % out)
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
