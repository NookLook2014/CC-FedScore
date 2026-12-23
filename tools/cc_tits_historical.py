#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS extension E-HIST: independent historical reference + frozen conditional model.

External review P1-4 / section 7.3:
  Protocol A uses a full-fleet global reference computed on the SAME data used
  for evaluation, and calls it "historical". This experiment replaces it with a
  genuinely independent temporal split:
      weeks 1-20   : historical global reference + frozen historical conditional model
      weeks 21-30  : current round, partial participation, conditional updates
      weeks 31-54  : independent test period
  It also adds the "frozen historical conditional model" baseline, answering
  "why not simply keep the historical conditional distributions?".

All bin edges, CRITIC weights and historical parameters are estimated on the
historical period only and frozen; the evaluation target is the test-period
full-participation conditional hard-gating score using the SAME frozen edges.
No frozen result from earlier stages is modified.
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


def main():
    X, Z, vids = load_data()
    d = X.shape[1]

    df = pd.read_csv(C.cache_dir() / "trip_metrics_full.csv")
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= C.MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    files = df["file"].to_numpy()
    file_order = sorted(df["file"].unique().tolist())
    week_idx = {f: i for i, f in enumerate(file_order)}
    week = np.array([week_idx[f] for f in files])
    assert len(week) == len(X), "week alignment failed"

    m_hist = week < HIST_WEEKS
    m_upd = (week >= HIST_WEEKS) & (week < UPDATE_END)
    m_test = week >= UPDATE_END

    out = {
        "artifact": "cc_tits_historical",
        "mode": "EXPLORATORY / TITS-EXTENSION (independent historical reference + frozen conditional model)",
        "splits": {
            "historical_weeks": [0, HIST_WEEKS],
            "update_weeks": [HIST_WEEKS, UPDATE_END],
            "test_weeks": [UPDATE_END, len(file_order)],
        },
        "counts": {"hist_trips": int(m_hist.sum()), "update_trips": int(m_upd.sum()),
                   "test_trips": int(m_test.sum()),
                   "n_weeks_total": len(file_order),
                   "hist_clients": int(len(set(vids[m_hist].tolist()))),
                   "update_clients": int(len(set(vids[m_upd].tolist()))),
                   "test_clients": int(len(set(vids[m_test].tolist())))},
        "kappa": KAPPA, "taus": TAUS, "n_reps": N_REPS,
        "reference_target": "test-period full-participation conditional hard-gating score C_H(eval), frozen edges",
        "global_reference": "HISTORICAL-period full-participation global parameters (independent of test period)",
        "frozen_edges_source": "historical-period tertiles of each context dimension",
        "critic_weights_source": "historical-period global CRITIC weights (frozen for all methods and target)",
        "boundary": "within-eVED temporal split; NOT a new-fleet or new-city extrapolation",
        "results": {},
    }

    X_h, Z_h, v_h = X[m_hist], Z[m_hist], vids[m_hist]
    X_u, v_u = X[m_upd], vids[m_upd]
    X_t, Z_t = X[m_test], Z[m_test]

    g_hist = global_params(X_h, d)
    w_hist = g_hist[2]

    for dim, name in enumerate(DIMS):
        edges = edges_from(Z_h, dim)
        lab_h = labels_from_edges(Z_h, dim, edges)
        lab_u = labels_from_edges(Z, dim, edges)[m_upd]
        lab_t = labels_from_edges(Z_t, dim, edges)
        bins = list(range(N_BINS))

        cen_hist = build_params(X_h, lab_h, d, bins)
        cen_test = build_params(X_t, lab_t, d, bins)
        y_target = score_by_params(X_t, lab_t, cen_test, w_hist)

        # frozen baselines
        y_frozen_global = score_by_params(
            X_t, lab_t, {b: g_hist for b in bins}, w_hist)
        y_frozen_cond = score_by_params(X_t, lab_t, cen_hist, w_hist)

        rec = {"dim": dim, "edges": edges, "frozen_baselines": {}, "by_tau": {}}
        for tag, y in [("frozen_global", y_frozen_global),
                       ("frozen_historical_conditional", y_frozen_cond)]:
            rec["frozen_baselines"][tag] = {
                "mse_x1e4": r2_mse(y, y_target)[1] * 1e4}

        upd_clients = sorted(set(v_u.tolist()))
        n_upd_cli = len(upd_clients)

        for tau in TAUS:
            k = max(1, int(np.ceil(tau * n_upd_cli)))
            accum = {m: [] for m in ["current_hard", "current_sas_histref",
                                     "current_sas_fullref", "frozen_historical_conditional"]}
            for rep in range(N_REPS):
                rng = np.random.default_rng(91000 + dim * 10000 + int(tau * 100) + rep)
                chosen = rng.choice(n_upd_cli, size=k, replace=False)
                chosen_vids = set(upd_clients[i] for i in chosen)
                mask_client = np.isin(v_u, list(chosen_vids))

                fed_params = {}
                for b in bins:
                    p = params_from_acc(stats_for_mask(X_u, (lab_u == b) & mask_client), d)
                    if p is not None:
                        fed_params[int(b)] = p
                k_eff_fed = k_eff_per_bin(v_u[mask_client], lab_u[mask_client])
                lam_b = lam_from_measure(k_eff_fed, KAPPA)

                y_hard = score_by_params(X_t, lab_t, fed_params, w_hist)
                y_sas_h = score_by_params(
                    X_t, lab_t, shrink_params(fed_params, g_hist, lam_b, w_hist), w_hist)

                # control: shrink toward the FULL-fleet global reference (Protocol A style)
                g_full = global_params(X, d)
                y_sas_f = score_by_params(
                    X_t, lab_t, shrink_params(fed_params, g_full, lam_b, w_hist), w_hist)

                for tag, y in [("current_hard", y_hard),
                               ("current_sas_histref", y_sas_h),
                               ("current_sas_fullref", y_sas_f),
                               ("frozen_historical_conditional", y_frozen_cond)]:
                    accum[tag].append(r2_mse(y, y_target)[1])

            t_rec = {"n_participating": k, "n_reps": N_REPS, "methods": {}}
            for m, vals in accum.items():
                t_rec["methods"][m] = {
                    "mse_x1e4": float(np.mean(vals) * 1e4),
                    "ci95_x1e4": [float(np.percentile(vals, 2.5) * 1e4),
                                  float(np.percentile(vals, 97.5) * 1e4)]}
            # paired tests: SAS(hist ref) vs current hard / frozen conditional
            for a, b in [("current_hard", "current_sas_histref"),
                         ("frozen_historical_conditional", "current_sas_histref")]:
                x, y = np.array(accum[a]), np.array(accum[b])
                _w, p = st.wilcoxon(x, y)
                t_rec.setdefault("paired_tests", {})[f"{b}_vs_{a}"] = {
                    "mean_mse_diff_x_minus_y": float((x - y).mean()),
                    "wilcoxon_p": float(p), "n_pairs": len(x)}
            rec["by_tau"][str(tau)] = t_rec

        out["results"][name] = rec

    rp = HERE.parent / "results" / "cc_tits_historical.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 106)
    print(" E-HIST independent historical reference (hist 0-%d, update %d-%d, test %d-%d)"
          % (HIST_WEEKS, HIST_WEEKS, UPDATE_END, UPDATE_END, out["counts"]["n_weeks_total"]))
    print(" counts:", out["counts"])
    print("=" * 106)
    for name, r in out["results"].items():
        print("\n[%s] frozen baselines MSE x1e4: %s" %
              (name, {k: round(v["mse_x1e4"], 3) for k, v in r["frozen_baselines"].items()}))
        print("  %-6s %12s %12s %12s %12s" %
              ("tau", "cur_hard", "sas_histref", "sas_fullref", "frozen_cond"))
        for t in TAUS:
            v = r["by_tau"][str(t)]["methods"]
            print("  %-6s %12.4f %12.4f %12.4f %12.4f" %
                  (t, v["current_hard"]["mse_x1e4"],
                   v["current_sas_histref"]["mse_x1e4"],
                   v["current_sas_fullref"]["mse_x1e4"],
                   v["frozen_historical_conditional"]["mse_x1e4"]))
        print("  paired p (sas_histref vs cur_hard / vs frozen_cond):")
        for t in TAUS:
            pt = r["by_tau"][str(t)]["paired_tests"]
            print("    τ=%-5s %s" % (t, {k: "%.3g" % v["wilcoxon_p"] for k, v in pt.items()}))
    print("\nwrote:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
