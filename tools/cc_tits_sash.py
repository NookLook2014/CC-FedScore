#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS round-2 extension E-SASH: historical-conditional shrinkage target.

External review (round 2), section 16.1:
  SAS always shrinks conditional parameters toward the GLOBAL reference,
      mu_tilde_b = lambda_b mu_hat_b + (1-lambda_b) mu_hat_0.
  The independent historical experiment showed that at low participation the
  frozen historical CONDITIONAL model is much better than the historical
  global model. Natural question: is the congestion failure caused by
  shrinkage itself, or by the choice of shrinkage target?

Design (identical temporal split, frozen edges and frozen CRITIC weights as
cc_tits_historical.py):
  SAS-H : shrink current conditional estimates toward the FROZEN HISTORICAL
          CONDITIONAL parameters of the same bin,
          mu_tilde_b = lambda_b mu_hat_b,t + (1-lambda_b) mu_hat_b,hist
  SAS-G : shrink toward the historical GLOBAL reference (existing E-HIST).
  lambda_b = K_eff,b,t/(K_eff,b,t + kappa), kappa = 5, UNCHANGED.
  When a historical conditional bin is unavailable, SAS-H falls back to the
  historical global reference for that bin.

Methods: frozen historical conditional, current hard, SAS-G, SAS-H,
and SAS with the full-fleet global reference as a control.
No new tuning, no frozen result modified; negative results reported as-is.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cc_sas_score import (  # noqa: E402
    load_data, stats_for_mask, params_from_acc,
    global_params, k_eff_per_bin, score_by_params, r2_mse,
)
from cc_sas_ablation import shrink_params, lam_from_measure  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402
import eco_common as C  # noqa: E402

HIST_WEEKS = 20
UPDATE_END = 30
TAUS = [0.05, 0.1, 0.2, 0.5]
N_REPS = 30
KAPPA = 5.0
N_BINS = 3


def edges_from(Zh, dim):
    return [float(np.quantile(Zh[:, dim], k / N_BINS)) for k in (1, 2)]


def labels_from_edges(Z, dim, edges):
    lo, hi = edges
    lab = np.zeros(Z.shape[0], dtype=int)
    lab[Z[:, dim] <= lo] = 0
    lab[(Z[:, dim] > lo) & (Z[:, dim] <= hi)] = 1
    lab[Z[:, dim] > hi] = 2
    return lab


def build_params(X, labels, d, bins):
    out = {}
    for b in bins:
        p = params_from_acc(stats_for_mask(X, labels == b), d)
        if p is not None:
            out[int(b)] = p
    return out


def shrink_to_conditional(bin_params, target_by_bin, global_p, lam_b, w):
    """Shrink each bin toward its own historical conditional (mu,sd)."""
    out = {}
    for b, p in bin_params.items():
        mu_b, sd_b = p[0], p[1]
        if b in target_by_bin:
            mu_t, sd_t = target_by_bin[b][0], target_by_bin[b][1]
        else:
            mu_t, sd_t = global_p[0], global_p[1]
        lam = lam_b.get(b, 1.0)
        out[b] = (lam * mu_b + (1 - lam) * mu_t,
                  lam * sd_b + (1 - lam) * sd_t, w, None)
    return out


def main():
    X, Z, vids = load_data()
    d = X.shape[1]

    df = pd.read_csv(C.cache_dir() / "trip_metrics_full.csv")
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= C.MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    file_order = sorted(df["file"].unique().tolist())
    week_idx = {f: i for i, f in enumerate(file_order)}
    week = np.array([week_idx[f] for f in df["file"].to_numpy()])
    assert len(week) == len(X), "week alignment failed"

    m_hist = week < HIST_WEEKS
    m_upd = (week >= HIST_WEEKS) & (week < UPDATE_END)
    m_test = week >= UPDATE_END

    out = {
        "artifact": "cc_tits_sash",
        "mode": "EXPLORATORY / TITS-ROUND2 (historical-conditional shrinkage target)",
        "splits": {"historical_weeks": [0, HIST_WEEKS],
                   "update_weeks": [HIST_WEEKS, UPDATE_END],
                   "test_weeks": [UPDATE_END, len(file_order)]},
        "counts": {"hist_trips": int(m_hist.sum()), "update_trips": int(m_upd.sum()),
                   "test_trips": int(m_test.sum()), "n_weeks_total": len(file_order)},
        "kappa": KAPPA, "taus": TAUS, "n_reps": N_REPS,
        "shrinkage_weight": "lambda_b = K_eff,b,t/(K_eff,b,t+5), unchanged across all SAS variants",
        "sas_h_target": "frozen historical conditional (mu,sd) of the same bin; "
                        "falls back to historical global if unavailable",
        "frozen_edges_source": "historical-period tertiles of each context dimension",
        "critic_weights_source": "historical-period global CRITIC-DM weights (frozen for all methods and target)",
        "reference_target": "test-period full-participation conditional hard-gating score C_H(eval), frozen edges",
        "boundary": "within-eVED temporal split; NOT a new-fleet or new-city extrapolation; "
                    "no parameter tuning",
        "results": {},
    }

    X_h, Z_h, v_h = X[m_hist], Z[m_hist], vids[m_hist]
    X_u, v_u = X[m_upd], vids[m_upd]
    X_t, Z_t = X[m_test], Z[m_test]

    g_hist = global_params(X_h, d)
    w_hist = g_hist[2]
    g_full = global_params(X, d)

    for dim, name in enumerate(DIMS):
        edges = edges_from(Z_h, dim)
        lab_h = labels_from_edges(Z_h, dim, edges)
        lab_u = labels_from_edges(Z, dim, edges)[m_upd]
        lab_t = labels_from_edges(Z_t, dim, edges)
        bins = list(range(N_BINS))

        cen_hist = build_params(X_h, lab_h, d, bins)
        cen_test = build_params(X_t, lab_t, d, bins)
        y_target = score_by_params(X_t, lab_t, cen_test, w_hist)
        y_frozen_cond = score_by_params(X_t, lab_t, cen_hist, w_hist)

        rec = {"dim": dim, "edges": edges,
               "frozen_historical_conditional_x1e4": r2_mse(y_frozen_cond, y_target)[1] * 1e4,
               "by_tau": {}}

        upd_clients = sorted(set(v_u.tolist()))
        n_upd_cli = len(upd_clients)

        for tau in TAUS:
            k = max(1, int(np.ceil(tau * n_upd_cli)))
            methods = ["current_hard", "sas_g", "sas_h", "sas_fullref",
                       "frozen_historical_conditional"]
            accum = {m: [] for m in methods}
            for rep in range(N_REPS):
                rng = np.random.default_rng(91000 + dim * 10000 + int(tau * 100) + rep)
                chosen = rng.choice(n_upd_cli, size=k, replace=False)
                chosen_vids = set(upd_clients[i] for i in chosen)
                mask_client = np.isin(v_u, list(chosen_vids))

                fed_params = {}
                for b in bins:
                    p = params_from_acc(
                        stats_for_mask(X_u, (lab_u == b) & mask_client), d)
                    if p is not None:
                        fed_params[int(b)] = p
                k_eff_fed = k_eff_per_bin(v_u[mask_client], lab_u[mask_client])
                lam_b = lam_from_measure(k_eff_fed, KAPPA)

                ys = {
                    "current_hard": score_by_params(X_t, lab_t, fed_params, w_hist),
                    "sas_g": score_by_params(
                        X_t, lab_t, shrink_params(fed_params, g_hist, lam_b, w_hist), w_hist),
                    "sas_h": score_by_params(
                        X_t, lab_t,
                        shrink_to_conditional(fed_params, cen_hist, g_hist, lam_b, w_hist),
                        w_hist),
                    "sas_fullref": score_by_params(
                        X_t, lab_t, shrink_params(fed_params, g_full, lam_b, w_hist), w_hist),
                    "frozen_historical_conditional": y_frozen_cond,
                }
                for m, y in ys.items():
                    accum[m].append(r2_mse(y, y_target)[1])

            t_rec = {"n_participating": k, "n_reps": N_REPS, "methods": {}, "paired_tests": {}}
            for m, vals in accum.items():
                t_rec["methods"][m] = {
                    "mse_x1e4": float(np.mean(vals) * 1e4),
                    "ci95_x1e4": [float(np.percentile(vals, 2.5) * 1e4),
                                  float(np.percentile(vals, 97.5) * 1e4)]}
            for a, b in [("sas_g", "sas_h"), ("current_hard", "sas_h"),
                         ("frozen_historical_conditional", "sas_h"),
                         ("sas_fullref", "sas_h"), ("current_hard", "sas_g")]:
                x, y = np.array(accum[a]), np.array(accum[b])
                _w, p = st.wilcoxon(x, y)
                t_rec["paired_tests"][f"{b}_vs_{a}"] = {
                    "mean_mse_diff_x_minus_y_x1e4": float((x - y).mean() * 1e4),
                    "wilcoxon_p": float(p), "n_pairs": len(x)}
            rec["by_tau"][str(tau)] = t_rec

        out["results"][name] = rec

    rp = HERE.parent / "results" / "cc_tits_sash.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 106)
    print(" E-SASH historical-conditional shrinkage target (kappa=5, %d reps)" % N_REPS)
    print("=" * 106)
    for name, r in out["results"].items():
        print("\n[%s] frozen historical conditional = %.3f" %
              (name, r["frozen_historical_conditional_x1e4"]))
        print("  %-6s %12s %12s %12s %12s" % ("tau", "cur_hard", "sas_g", "sas_h", "sas_fullref"))
        for t in TAUS:
            v = r["by_tau"][str(t)]["methods"]
            print("  %-6s %12.4f %12.4f %12.4f %12.4f" %
                  (t, v["current_hard"]["mse_x1e4"], v["sas_g"]["mse_x1e4"],
                   v["sas_h"]["mse_x1e4"], v["sas_fullref"]["mse_x1e4"]))
        print("  paired p (sas_h vs sas_g / cur_hard / frozen_cond):")
        for t in TAUS:
            pt = r["by_tau"][str(t)]["paired_tests"]
            print("    tau=%-5s %s" % (t, {k: "%.3g" % q["wilcoxon_p"] for k, q in pt.items()}))
    print("\nwrote:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
