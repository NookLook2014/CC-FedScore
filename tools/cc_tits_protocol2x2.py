#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS round-2 extension E-2x2: 2x2 information-protocol factorial.

External review (round 2), section 4.1 / P0:
  Protocol A and B change BOTH the global distribution parameters and the
  CRITIC feature weights, so their difference cannot be attributed to the
  global reference alone. In addition, the "Hard" column of the existing
  protocol table uses full-fleet weights (Hard-A), so "Prop.-B vs Hard"
  is in fact SAS-B vs Hard-A.

Design (context boundaries frozen from the full fleet, as in the frozen
v0.3 audit; same seeds and sampled client subsets, ensuring paired
comparability with cc_sas_v03_audit.json / cc_sas_ablation.json):

                      global params     CRITIC weights
  Protocol A          full fleet        full fleet
  Protocol C          current subset    full fleet
  Protocol D          full fleet        current subset
  Protocol B          current subset    current subset

Hard-A / Hard-B are reported separately.SAS shrinkage weight is always
lambda_b = K_eff,b^(tau,r) / (K_eff,b^(tau,r) + kappa), kappa = 5.

Honest boundary: this is an attribution analysis of information
configurations on the SAME eVED trips; it does not introduce new data,
new tuning, or a claim of necessity. No frozen result is modified.
"""
import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats as st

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

# (global params source, CRITIC weights source): "full" or "subset"
PROTOCOLS = {
    "A": ("full", "full"),
    "C": ("subset", "full"),
    "D": ("full", "subset"),
    "B": ("subset", "subset"),
}
METHODS = ["hard_A", "hard_B"] + ["sas_" + p for p in PROTOCOLS]


def summarize(v):
    a = np.asarray(v, dtype=float)
    return {
        "mse_mean_x1e4": float(a.mean() * 1e4),
        "ci95_x1e4": [float(np.percentile(a, 2.5) * 1e4),
                      float(np.percentile(a, 97.5) * 1e4)],
        "n": int(len(a)),
    }


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)
    g_p_full = global_params(X, d)
    w_full = g_p_full[2]

    out = {
        "artifact": "cc_tits_protocol2x2",
        "mode": "EXPLORATORY / TITS-ROUND2 (2x2 information-protocol factorial)",
        "design": {
            "factor_1": "source of global distribution parameters (full fleet / current subset)",
            "factor_2": "source of CRITIC feature weights (full fleet / current subset)",
            "protocols": {k: {"global_params": v[0], "critic_weights": v[1]}
                          for k, v in PROTOCOLS.items()},
            "context_boundaries": "full-fleet pooled tertiles, frozen across protocols",
            "shrinkage": "lambda_b = K_eff,b^(tau,r)/(K_eff,b^(tau,r)+kappa), kappa=5, shared by all protocols",
            "seeds": "10000 + dim*1000 + int(tau*100) + rep (identical to cc_sas_v03_audit)",
        },
        "n_clients": n_cli, "n_trips": len(X), "d": d,
        "taus": TAUS, "n_reps": N_REPS, "kappa": KAPPA,
        "reference_target": "full-participation centralized hard-gating score C_H",
        "boundary": "attribution of information configurations on the same eVED trips; "
                    "NOT a necessity claim and NOT a new-fleet evaluation",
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

        accum = {m: {str(t): [] for t in TAUS} for m in METHODS}
        for tau in TAUS:
            k = max(1, int(np.ceil(tau * n_cli)))
            for rep in range(N_REPS):
                rng = np.random.default_rng(10000 + dim * 1000 + int(tau * 100) + rep)
                chosen = rng.choice(n_cli, size=k, replace=False)
                chosen_vids = set(clients[i] for i in chosen)
                mask_client = np.isin(vids, list(chosen_vids))

                fed_params = {}
                for b in bins:
                    p = params_from_acc(
                        stats_for_mask(X, (labels == b) & mask_client), d)
                    if p is not None:
                        fed_params[int(b)] = p
                k_eff_fed = k_eff_per_bin(vids[mask_client], labels[mask_client])
                lam_b = lam_from_measure(k_eff_fed, KAPPA)

                g_p_sub = global_params(X[mask_client], d)
                w_sub = g_p_sub[2]
                src = {"global_params": {"full": g_p_full, "subset": g_p_sub},
                       "critic_weights": {"full": w_full, "subset": w_sub}}

                scores = {
                    "hard_A": (score_by_params(X, labels, fed_params, w_full)),
                    "hard_B": (score_by_params(X, labels, fed_params, w_sub)),
                }
                for pkey, (gp_key, w_key) in PROTOCOLS.items():
                    gp, w = src["global_params"][gp_key], src["critic_weights"][w_key]
                    sp = shrink_params(fed_params, gp, lam_b, w)
                    scores["sas_" + pkey] = score_by_params(X, labels, sp, w)

                for m, y in scores.items():
                    _, mse = r2_mse(y, y_ref)
                    if mse is not None:
                        accum[m][str(tau)].append(float(mse))

        rec = {"dim": dim, "by_tau": {}}
        for tau in TAUS:
            t = str(tau)
            r = {"n_participating": max(1, int(np.ceil(tau * n_cli))),
                 "methods": {m: summarize(accum[m][t]) for m in METHODS},
                 "paired_tests": {}}
            for a, b in [("sas_A", "sas_C"), ("sas_A", "sas_D"),
                         ("sas_C", "sas_B"), ("sas_D", "sas_B"),
                         ("sas_B", "hard_A"), ("sas_B", "hard_B"),
                         ("sas_A", "sas_B")]:
                x, y = np.array(accum[a][t]), np.array(accum[b][t])
                if len(x) == len(y) and len(x) >= 5:
                    _w, p = st.wilcoxon(x, y)
                    r["paired_tests"][f"{a}_vs_{b}"] = {
                        "mean_mse_diff_b_minus_a_x1e4": float((y - x).mean() * 1e4),
                        "wilcoxon_p": float(p), "n_pairs": int(len(x))}
            rec["by_tau"][t] = r
        out["results"][name] = rec

    rp = HERE.parent / "results" / "cc_tits_protocol2x2.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 108)
    print(" E-2x2 information-protocol factorial (kappa=5, %d reps)" % N_REPS)
    print("=" * 108)
    for name, r in out["results"].items():
        print("\n[%s]  MSE x1e4:  hardA hardB | sasA sasC sasD sasB" % name)
        for t in TAUS:
            v = r["by_tau"][str(t)]["methods"]
            print("  tau=%-5s %8.3f %8.3f | %8.3f %8.3f %8.3f %8.3f" %
                  (t, v["hard_A"]["mse_mean_x1e4"], v["hard_B"]["mse_mean_x1e4"],
                   v["sas_A"]["mse_mean_x1e4"], v["sas_C"]["mse_mean_x1e4"],
                   v["sas_D"]["mse_mean_x1e4"], v["sas_B"]["mse_mean_x1e4"]))
        print("  paired p at tau=0.05:")
        for k, q in r["by_tau"]["0.05"]["paired_tests"].items():
            print("    %-22s p=%.3g  diff=%.3f" %
                  (k, q["wilcoxon_p"], q["mean_mse_diff_b_minus_a_x1e4"]))
    print("\nwrote:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
