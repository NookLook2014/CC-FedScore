#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS extension E-BV: empirical bias-variance decomposition + support-gain data.

External review P1-3 / P1-7 / section 8.4:
  - The paper explains SAS gains theoretically (variance reduction) but does
    not measure them. With 30 client-sampling repetitions per tau, per-trip
    predictions can be decomposed:
        Bias^2   = mean_i ( mean_r S_i^(r) - C_H,i )^2
        Variance = mean_{i,r} ( S_i^(r) - mean_r S_i^(r) )^2
        MSE      = Bias^2 + Variance   (identity, checked against direct mean)
  - For Fig. 2 redesign, export one record per (context, tau, repetition, bin):
    current-round K_eff, current-round lambda, per-bin Delta MSE (SAS - hard),
    and a descriptive conditional-global discrepancy computed from the FULL
    fleet (not a noisy per-round estimate, and never used for tuning).

Streaming accumulators keep memory O(n_trips). No frozen result is modified.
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
    global_params, k_eff_per_bin, score_by_params, r2_mse,
)
from cc_sas_ablation import shrink_params, lam_from_measure  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402

TAUS = [0.05, 0.1, 0.2, 0.5]
N_REPS = 30
KAPPA = 5.0
METHODS = ["hard", "sas", "fixed_0.5", "global"]


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)
    g_p_full = global_params(X, d)
    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    w_full = params_from_acc(gacc, d)[2]
    mu0, sd0 = g_p_full[0], g_p_full[1]

    out = {
        "artifact": "cc_tits_biasvariance",
        "mode": "EXPLORATORY / TITS-EXTENSION (empirical bias-variance decomposition)",
        "n_clients": n_cli, "n_trips": len(X), "d": d,
        "taus": TAUS, "n_reps": N_REPS, "kappa": KAPPA,
        "reference_target": "full-participation centralized hard-gating score C_H",
        "definitions": {
            "bias2": "mean_i (mean_r S_i^r - C_H,i)^2",
            "variance": "mean_{i,r} (S_i^r - mean_r S_i^r)^2",
            "identity": "MSE_mean_over_reps = bias2 + variance",
        },
        "results": {},
    }
    gain_records = []

    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        bins = sorted(set(labels.tolist()))
        cen_params = {}
        for b in bins:
            p = params_from_acc(stats_for_mask(X, labels == b), d)
            if p is not None:
                cen_params[int(b)] = p
        y_ref = score_by_params(X, labels, cen_params, w_full)

        # descriptive conditional-global discrepancy from the FULL fleet
        discrep = {}
        for b in bins:
            mu_b, sd_b = cen_params[b][0], cen_params[b][1]
            discrep[int(b)] = float(np.mean(np.abs(mu_b - mu0) / np.maximum(sd0, 1e-9)))

        rec = {"dim": dim, "conditional_global_discrepancy_full_fleet": discrep,
               "by_tau": {}}

        for tau in TAUS:
            k = max(1, int(np.ceil(tau * n_cli)))
            n = len(X)
            S_sum = {m: np.zeros(n) for m in METHODS}
            S_sq = {m: np.zeros(n) for m in METHODS}
            mse_direct = {m: [] for m in METHODS}

            for rep in range(N_REPS):
                rng = np.random.default_rng(10000 + dim * 1000 + int(tau * 100) + rep)
                chosen = rng.choice(n_cli, size=k, replace=False)
                chosen_vids = set(clients[i] for i in chosen)
                mask_client = np.isin(vids, list(chosen_vids))

                fed_params = {}
                for b in bins:
                    p = params_from_acc(stats_for_mask(X, (labels == b) & mask_client), d)
                    if p is not None:
                        fed_params[int(b)] = p
                k_eff_fed = k_eff_per_bin(vids[mask_client], labels[mask_client])
                lam_b = lam_from_measure(k_eff_fed, KAPPA)

                y_hard = score_by_params(X, labels, fed_params, w_full)
                y_sas = score_by_params(
                    X, labels, shrink_params(fed_params, g_p_full, lam_b, w_full), w_full)
                lam_fixed = {b: 0.5 for b in bins}
                y_fixed = score_by_params(
                    X, labels, shrink_params(fed_params, g_p_full, lam_fixed, w_full), w_full)
                y_global = score_by_params(
                    X, labels, {b: g_p_full for b in bins}, w_full)
                ys = {"hard": y_hard, "sas": y_sas,
                      "fixed_0.5": y_fixed, "global": y_global}

                for m, y in ys.items():
                    S_sum[m] += y
                    S_sq[m] += y ** 2
                    mse_direct[m].append(r2_mse(y, y_ref)[1])

                # per-round, per-bin support-gain records
                for b in bins:
                    mb = labels == b
                    if not mb.any():
                        continue
                    e_h = float(np.mean((y_hard[mb] - y_ref[mb]) ** 2))
                    e_s = float(np.mean((y_sas[mb] - y_ref[mb]) ** 2))
                    gain_records.append({
                        "context": name, "tau": tau, "rep": rep, "bin": int(b),
                        "k_eff_round": float(k_eff_fed.get(b, 0.0)),
                        "lambda_round": float(lam_b.get(b, 0.0)),
                        "n_b_round": float(((labels == b) & mask_client).sum()),
                        "discrepancy_full": discrep[int(b)],
                        "delta_mse_hard_minus_sas": e_h - e_s,
                        "mse_hard": e_h, "mse_sas": e_s,
                    })

            t_rec = {"n_reps": N_REPS, "n_participating": k, "methods": {}}
            for m in METHODS:
                mean_s = S_sum[m] / N_REPS
                mean_sq = S_sq[m] / N_REPS
                bias2 = float(np.mean((mean_s - y_ref) ** 2))
                var = float(np.mean(np.maximum(mean_sq - mean_s ** 2, 0.0)))
                direct = float(np.mean(mse_direct[m]))
                t_rec["methods"][m] = {
                    "bias2_x1e4": bias2 * 1e4,
                    "variance_x1e4": var * 1e4,
                    "mse_decomp_x1e4": (bias2 + var) * 1e4,
                    "mse_direct_x1e4": direct * 1e4,
                    "identity_abs_error": abs((bias2 + var) - direct),
                }
            rec["by_tau"][str(tau)] = t_rec

        out["results"][name] = rec

    rp = HERE.parent / "results" / "cc_tits_biasvariance.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    gp = HERE.parent / "results" / "cc_tits_supportgain.json"
    gp.write_text(json.dumps({
        "artifact": "cc_tits_supportgain",
        "mode": "EXPLORATORY / TITS-EXTENSION (per-round per-bin support-gain records for Fig. 2 redesign)",
        "n_records": len(gain_records),
        "kappa": KAPPA,
        "discrepancy_note": "conditional-global discrepancy computed from FULL-fleet conditional "
                            "parameters for descriptive analysis only; NOT used to tune any parameter",
        "records": gain_records,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 104)
    print(" E-BV empirical bias-variance decomposition (kappa=%g, %d reps)" % (KAPPA, N_REPS))
    print("=" * 104)
    for name, r in out["results"].items():
        print("\n[%s] full-fleet discrepancy per bin: %s" %
              (name, {k: round(v, 3) for k, v in r["conditional_global_discrepancy_full_fleet"].items()}))
        print("  %-6s %-10s %10s %10s %10s" % ("tau", "method", "bias2", "variance", "mse"))
        for t in TAUS:
            for m in ["hard", "sas", "fixed_0.5", "global"]:
                v = r["by_tau"][str(t)]["methods"][m]
                print("  %-6s %-10s %10.4f %10.4f %10.4f" %
                      (t, m, v["bias2_x1e4"], v["variance_x1e4"], v["mse_decomp_x1e4"]))
    print("\nwrote:", rp)
    print("wrote:", gp, "(records=%d)" % len(gain_records))
    return 0


if __name__ == "__main__":
    sys.exit(main())
