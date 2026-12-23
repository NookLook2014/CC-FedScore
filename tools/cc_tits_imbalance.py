#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS extension E-IMB: controlled vehicle-contribution imbalance stress test.

Motivation (external simulated review, P1-2): SAS is motivated by
    K_eff,b = (sum_k n_kb)^2 / sum_k n_kb^2,
but eVED contributions are relatively balanced, so the paper cannot claim an
identifiable K_eff advantage on eVED alone. This experiment holds the number
of participating vehicles AND the effective number of trips fixed while
varying the CONCENTRATION of vehicle contributions.

Design v2 (defect -> fix):
  v1 sampled trips without replacement from each vehicle, but a vehicle's
  available trips capped its Dirichlet target, so the achieved trip count
  drifted from 3975 (balanced) to 767 (dominant) and the "fixed N" premise
  failed. The defect is recorded in results/cc_tits_imbalance_v1.log.
  v2 instead applies a controlled WEIGHT to each client's sufficient
  statistics (the natural federated abstraction):
      w_k = N_TARGET * dirichlet_k / N_k
  so sum_k w_k N_k = N_TARGET exactly for every imbalance level, while the
  concentration of contributions varies with the Dirichlet alpha.
  All (n, sum x, sum x^2, sum x x^T) statistics of client k are scaled by
  w_k before aggregation; conditional parameters, n_b, K_b and K_eff,b are
  recomputed from the weighted statistics only.

Honest boundary: this is a controlled weighting of real client sufficient
statistics, NOT a claim about naturally occurring imbalance in the fleet.
No frozen result is modified.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cc_sas_score import (  # noqa: E402
    load_data, bin_labels, stats_for_mask, params_from_acc,
    global_params, score_by_params, r2_mse,
)
from cc_sas_ablation import shrink_params, lam_from_measure  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402

K_CLIENTS = 40
N_TARGET = 4000.0
N_REPS = 20
KAPPA_FIXED = 5.0
KAPPA_SCALE_C = 0.05
LEVELS = [
    ("balanced", 100.0),
    ("mild", 2.0),
    ("moderate", 0.6),
    ("severe", 0.2),
    ("dominant", 0.05),
]
METHODS = ["hard", "global", "fixed_0.5", "trip_count", "client_count", "sas"]


def keff_from_contrib(m):
    """K_eff from a vector of effective contributions m_{k,b}."""
    s = float(np.sum(m))
    ss = float(np.sum(np.asarray(m, dtype=float) ** 2))
    return s * s / ss if ss > 0 else 0.0


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)
    g_p_full = global_params(X, d)
    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    w_full = params_from_acc(gacc, d)[2]

    idx_by_client = {c: np.flatnonzero(vids == c) for c in clients}
    N_k = np.array([len(idx_by_client[c]) for c in clients], dtype=float)

    out = {
        "artifact": "cc_tits_imbalance",
        "version": "v2 (controlled client-statistic weighting; v1 defect logged)",
        "mode": "EXPLORATORY / TITS-EXTENSION (controlled contribution-imbalance stress test)",
        "design": "fixed K participating vehicles, fixed effective trip count N_TARGET, "
                  "Dirichlet concentration over clients applied to their sufficient statistics",
        "k_clients": K_CLIENTS, "n_target_effective_trips": N_TARGET,
        "n_reps": N_REPS,
        "kappa_fixed": KAPPA_FIXED, "kappa_scale_c": KAPPA_SCALE_C,
        "levels": [{"name": n, "dirichlet_alpha": a} for n, a in LEVELS],
        "reference_target": "full-participation centralized hard-gating score C_H",
        "global_distribution": "full-participation global reference (Protocol A)",
        "kappa_scale_note": "scale = median of the full-fleet measure over bins; "
                            "kappa_m = 0.05 * scale (scale-matched fairness check)",
        "boundary": "controlled weighting of real client sufficient statistics; "
                    "NOT a claim about naturally occurring fleet imbalance; "
                    "NOT a new-client or new-trip sampling experiment",
        "results": {},
    }

    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        bins = sorted(set(labels.tolist()))

        cen_params = {}
        for b in bins:
            p = params_from_acc(stats_for_mask(X, labels == b), d)
            if p is not None:
                cen_params[int(b)] = p
        y_ref = score_by_params(X, labels, cen_params, w_full)
        y_global = score_by_params(X, labels, {b: g_p_full for b in bins}, w_full)

        # precompute per-client, per-bin sufficient statistics once
        cs = {}
        for ci, c in enumerate(clients):
            idx = idx_by_client[c]
            lc = labels[idx]
            for b in bins:
                acc = stats_for_mask(X[idx], lc == b)
                cs[(ci, int(b))] = acc

        # full-fleet measure medians (scale-matched kappa)
        n_b_full = {int(b): float((labels == b).sum()) for b in bins}
        k_b_full = {int(b): float(len(set(vids[labels == b].tolist()))) for b in bins}
        # full-fleet K_eff from unweighted per-client counts
        keff_full = {}
        for b in bins:
            mb = labels == b
            vv = vids[mb]
            cnt = pd.Series(vv).value_counts().to_numpy(dtype=float)
            keff_full[int(b)] = float(cnt.sum() ** 2 / (cnt ** 2).sum()) if len(cnt) else 0.0
        scale = {
            "trip_count": float(np.median(list(n_b_full.values()))),
            "client_count": float(np.median(list(k_b_full.values()))),
            "sas": float(np.median(list(keff_full.values()))),
        }
        kappa_sm = {m: KAPPA_SCALE_C * v for m, v in scale.items()}

        rec = {"dim": dim, "kappa_scale_matched": kappa_sm,
               "scale_median_full": scale, "levels": {}}

        for lname, alpha in LEVELS:
            accum = {m: [] for m in METHODS}
            accum_sm = {m: [] for m in ["trip_count", "client_count", "sas"]}
            diag = {"keff_over_k": [], "effective_trips": [], "max_client_share": [],
                    "n_clients_nonempty": []}

            for rep in range(N_REPS):
                rng = np.random.default_rng(71000 + dim * 10000 + int(alpha * 100) + rep)
                chosen = rng.choice(n_cli, size=K_CLIENTS, replace=False)
                dirw = rng.dirichlet(np.full(K_CLIENTS, alpha))
                w_k = N_TARGET * dirw / N_k[chosen]

                fed_params, n_b_fed, k_b_fed, k_eff_fed = {}, {}, {}, {}
                ke_ratios, shares, nonempty = [], [], []
                for b in bins:
                    N_b = 0.0
                    s1 = np.zeros(d); s2 = np.zeros(d); Sxy = np.zeros((d, d))
                    m_kb = []
                    for j, ci in enumerate(chosen):
                        acc = cs[(ci, int(b))]
                        if acc is None or acc[0] <= 0:
                            m_kb.append(0.0)
                            continue
                        wj = w_k[j]
                        N_b += wj * acc[0]
                        s1 += wj * acc[1]
                        s2 += wj * acc[2]
                        Sxy += wj * acc[3]
                        m_kb.append(wj * acc[0])
                    m_kb = np.asarray(m_kb, dtype=float)
                    p = params_from_acc((N_b, s1, s2, Sxy), d) if N_b > 0 else None
                    if p is not None:
                        fed_params[int(b)] = p
                    n_b_fed[int(b)] = float(N_b)
                    k_b_fed[int(b)] = float(np.sum(m_kb > 0))
                    k_eff_fed[int(b)] = keff_from_contrib(m_kb)
                    ke = k_eff_fed[int(b)]
                    kb = k_b_fed[int(b)]
                    if kb > 0:
                        ke_ratios.append(ke / kb)
                    if m_kb.sum() > 0:
                        shares.append(float(m_kb.max() / m_kb.sum()))
                    nonempty.append(float(np.sum(m_kb > 0)))

                diag["keff_over_k"].append(float(np.mean(ke_ratios)) if ke_ratios else 0.0)
                diag["effective_trips"].append(float(sum(n_b_fed.values())))
                diag["max_client_share"].append(float(np.mean(shares)) if shares else 0.0)
                diag["n_clients_nonempty"].append(float(np.mean(nonempty)))

                measures = {"trip_count": n_b_fed, "client_count": k_b_fed,
                            "sas": k_eff_fed}
                scores = {
                    "hard": score_by_params(X, labels, fed_params, w_full),
                    "global": y_global,
                }
                lam_fixed = {b: 0.5 for b in bins}
                scores["fixed_0.5"] = score_by_params(
                    X, labels, shrink_params(fed_params, g_p_full, lam_fixed, w_full), w_full)
                for m in ["trip_count", "client_count", "sas"]:
                    lam_b = lam_from_measure(measures[m], KAPPA_FIXED)
                    scores[m] = score_by_params(
                        X, labels, shrink_params(fed_params, g_p_full, lam_b, w_full), w_full)
                    lam_sm = lam_from_measure(measures[m], kappa_sm[m])
                    y_sm = score_by_params(
                        X, labels, shrink_params(fed_params, g_p_full, lam_sm, w_full), w_full)
                    accum_sm[m].append(r2_mse(y_sm, y_ref)[1])
                for m in METHODS:
                    accum[m].append(r2_mse(scores[m], y_ref)[1])

            lev = {
                "dirichlet_alpha": alpha,
                "n_reps_valid": len(accum["sas"]),
                "diagnostics": {k: {"mean": float(np.mean(v)), "sd": float(np.std(v))}
                                for k, v in diag.items()},
                "mse_x1e4_kappa5": {
                    m: {"mean": float(np.mean(accum[m]) * 1e4),
                        "sd": float(np.std(accum[m]) * 1e4),
                        "ci95": [float(np.percentile(accum[m], 2.5) * 1e4),
                                 float(np.percentile(accum[m], 97.5) * 1e4)]}
                    for m in METHODS},
                "mse_x1e4_scale_matched_kappa": {
                    m: {"mean": float(np.mean(accum_sm[m]) * 1e4),
                        "sd": float(np.std(accum_sm[m]) * 1e4)}
                    for m in accum_sm},
            }
            mm = lev["mse_x1e4_kappa5"]
            lev["ratios_kappa5"] = {
                "sas_over_client_count": mm["sas"]["mean"] / mm["client_count"]["mean"],
                "trip_count_over_client_count": mm["trip_count"]["mean"] / mm["client_count"]["mean"],
                "sas_over_fixed_0p5": mm["sas"]["mean"] / mm["fixed_0.5"]["mean"],
            }
            rec["levels"][lname] = lev

        out["results"][name] = rec

    rp = HERE.parent / "results" / "cc_tits_imbalance.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 104)
    print(" E-IMB v2 controlled contribution imbalance (K=%d, N_eff=%.0f, %d reps)"
          % (K_CLIENTS, N_TARGET, N_REPS))
    print("=" * 104)
    for name, r in out["results"].items():
        print("\n[%s] scale-matched kappa: %s" %
              (name, {k: round(v, 2) for k, v in r["kappa_scale_matched"].items()}))
        print("  %-10s %8s %8s %8s %8s %8s %8s %8s %8s" %
              ("level", "Keff/K", "N_eff", "maxshare", "hard", "fixed.5",
               "trip", "client", "sas"))
        for lname, _ in LEVELS:
            lev = r["levels"][lname]
            mm = lev["mse_x1e4_kappa5"]
            dg = lev["diagnostics"]
            print("  %-10s %8.3f %8.0f %8.3f %8.3f %8.3f %8.3f %8.3f %8.3f" %
                  (lname, dg["keff_over_k"]["mean"], dg["effective_trips"]["mean"],
                   dg["max_client_share"]["mean"],
                   mm["hard"]["mean"], mm["fixed_0.5"]["mean"],
                   mm["trip_count"]["mean"], mm["client_count"]["mean"],
                   mm["sas"]["mean"]))
    print("\nwrote:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
