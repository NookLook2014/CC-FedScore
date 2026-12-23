#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · SAS κ 敏感性（部分参与下，回应审计 P0-03 / R4）

固定 τ ∈ {0.05, 0.1}（低参与率、SAS 有效区域），扫描 κ ∈ {0.5,1,2,5,10,20}，
对 SAS / trip-count / client-count 三个带 κ 的方法报告 MSE(vs C_H) 均值。
30 次独立客户端抽样。输出 results/cc_sas_kappa_sensitivity.json。
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cc_sas_score import load_data, bin_labels, stats_for_mask, params_from_acc, \
    global_params, k_eff_per_bin, score_by_params, r2_mse  # noqa: E402
from cc_sas_ablation import lam_from_measure, shrink_params  # noqa: E402
import eco_common as C  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402

TAUS = [0.05, 0.1]
KAPPAS = [0.5, 1.0, 2.0, 5.0, 10.0, 20.0]
N_REPS = 30


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)
    g_p = global_params(X, d)
    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    _, _, w_global, _ = params_from_acc(gacc, d)

    out = {"artifact": "cc_sas_kappa_sensitivity", "mode": "EXPLORATORY",
           "n_reps": N_REPS, "taus": TAUS, "kappas": KAPPAS, "results": {}}

    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        cen_params = {}
        for b in sorted(set(labels.tolist())):
            p = params_from_acc(stats_for_mask(X, labels == b), d)
            if p is not None:
                cen_params[int(b)] = p
        y_ref = score_by_params(X, labels, cen_params, w_global)

        rec = {"dim": dim}
        for tau in TAUS:
            k = max(1, int(np.ceil(tau * n_cli)))
            rec[str(tau)] = {}
            for meth in ["trip_count", "client_count", "sas"]:
                rec[str(tau)][meth] = {}
                for kappa in KAPPAS:
                    mses = []
                    for rep in range(N_REPS):
                        rng = np.random.default_rng(20000 + dim * 1000 + int(tau * 100) + rep)
                        chosen = set(rng.choice(n_cli, size=k, replace=False).tolist())
                        chosen_vids = set(clients[i] for i in chosen)
                        mask_client = np.isin(vids, list(chosen_vids))
                        fed_params = {}
                        for b in sorted(set(labels.tolist())):
                            p = params_from_acc(stats_for_mask(X, (labels == b) & mask_client), d)
                            if p is not None:
                                fed_params[int(b)] = p
                        k_eff_fed = k_eff_per_bin(vids[mask_client], labels[mask_client])
                        n_b_fed = {}
                        k_b_fed = {}
                        for b in sorted(set(labels.tolist())):
                            mb = (labels == b) & mask_client
                            n_b_fed[int(b)] = float(mb.sum())
                            vv = vids[mb]
                            k_b_fed[int(b)] = float(len(set(vv.tolist()))) if len(vv) else 0.0
                        if meth == "trip_count":
                            lam_b = lam_from_measure(n_b_fed, kappa)
                        elif meth == "client_count":
                            lam_b = lam_from_measure(k_b_fed, kappa)
                        else:
                            lam_b = lam_from_measure(k_eff_fed, kappa)
                        sp = shrink_params(fed_params, g_p, lam_b, w_global)
                        y_m = score_by_params(X, labels, sp, w_global)
                        _, mse = r2_mse(y_m, y_ref)
                        if mse is not None:
                            mses.append(float(mse))
                    mses = np.array(mses)
                    rec[str(tau)][meth][str(kappa)] = {
                        "mse_mean": float(mses.mean()) if len(mses) else None,
                        "mse_ci95": [float(np.percentile(mses, 2.5)), float(np.percentile(mses, 97.5))]
                        if len(mses) >= 5 else None,
                    }
        out["results"][name] = rec

    rp = HERE.parent / "results" / "cc_sas_kappa_sensitivity.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(out["results"], indent=1, ensure_ascii=False)[:2500])
    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
