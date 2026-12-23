#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS round-2 extension E-FALLBACK: descriptive support / fallback statistics.

External review (round 2), section 4.2:
  Level-1 thresholds (N_min=200 trips, K_min=10 clients) are described in
  the manuscript but never enter the estimator, while Algorithm 1 and
  Section IV-C describe different fallback conditions. Code inspection shows
  that the main experiments use only the participating-subset conditional
  parameters; bins with no participating trips produce no conditional score
  and are excluded from the paired evaluation (NaN rows are masked by
  r2_mse). All methods share the SAME conditional parameter set, so no
  method-specific fallback rule can confound the comparison.

This script reports, as DESCRIPTIVE statistics only (never as estimator
inputs), per (context, tau, repetition, bin):
  N_b, K_b, K_eff,b, lambda_b, empty-bin flag, N_b<N_min flag, K_b<K_min flag.
Aggregates: bin pass rate, threshold-trigger frequency, and the fraction of
evaluation trips lying in empty bins (the effective exclusion rate).

No parameter is changed, no frozen result is modified.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cc_sas_score import (  # noqa: E402
    load_data, bin_labels, k_eff_per_bin,
)
from cc_sas_ablation import lam_from_measure  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402

TAUS = [0.05, 0.1, 0.2, 0.5]
N_REPS = 30
KAPPA = 5.0
N_MIN = 200.0
K_MIN = 10.0


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)

    out = {
        "artifact": "cc_tits_fallback_stats",
        "mode": "DESCRIPTIVE ONLY / TITS-ROUND2 (support diagnostics, NOT estimator inputs)",
        "n_clients": n_cli, "n_trips": len(X), "d": d,
        "taus": TAUS, "n_reps": N_REPS, "kappa": KAPPA,
        "descriptive_thresholds": {"N_min": N_MIN, "K_min": K_MIN},
        "estimator_rule": "a bin with no participating trips produces no conditional "
                          "score and is excluded from the paired evaluation; "
                          "all methods share the same conditional parameter set",
        "boundary": "these thresholds are descriptive and do not affect any estimator",
        "results": {},
    }

    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        bins = sorted(set(labels.tolist()))
        bin_sizes = {int(b): float((labels == b).sum()) for b in bins}
        rec = {"dim": dim, "n_eval_trips": int(len(X)), "by_tau": {}}

        for tau in TAUS:
            k = max(1, int(np.ceil(tau * n_cli)))
            records = []
            for rep in range(N_REPS):
                rng = np.random.default_rng(10000 + dim * 1000 + int(tau * 100) + rep)
                chosen = rng.choice(n_cli, size=k, replace=False)
                chosen_vids = set(clients[i] for i in chosen)
                mask_client = np.isin(vids, list(chosen_vids))
                k_eff_fed = k_eff_per_bin(vids[mask_client], labels[mask_client])
                lam_b = lam_from_measure(k_eff_fed, KAPPA)
                for b in bins:
                    mb = (labels == b) & mask_client
                    n_b = float(mb.sum())
                    vv = vids[mb]
                    k_b = float(len(set(vv.tolist()))) if len(vv) else 0.0
                    records.append({
                        "tau": tau, "rep": rep, "bin": int(b),
                        "N_b": n_b, "K_b": k_b,
                        "K_eff_b": float(k_eff_fed.get(int(b), 0.0)),
                        "lambda_b": float(lam_b.get(int(b), 0.0)),
                        "empty": bool(n_b == 0),
                        "below_N_min": bool(0 < n_b < N_MIN),
                        "below_K_min": bool(0 < k_b < K_MIN),
                        "eval_trips_in_bin": bin_sizes[int(b)],
                    })
            df = pd.DataFrame(records)
            n_rows = len(df)
            empty_rows = df[df["empty"]]
            excluded_trips = float(empty_rows["eval_trips_in_bin"].sum())
            t_rec = {
                "n_participating": k, "n_bins_per_rep": len(bins), "n_records": n_rows,
                "bin_pass_rate_N_and_K": float(((df["N_b"] >= N_MIN) &
                                                (df["K_b"] >= K_MIN)).mean()),
                "empty_bin_rate": float(df["empty"].mean()),
                "threshold_trigger_rate_below_N_min": float(df["below_N_min"].mean()),
                "threshold_trigger_rate_below_K_min": float(df["below_K_min"].mean()),
                "empty_bin_eval_trip_fraction": excluded_trips / (N_REPS * len(X)),
                "N_b_median": float(df["N_b"].median()),
                "K_b_median": float(df["K_b"].median()),
                "K_eff_b_median": float(df["K_eff_b"].median()),
                "lambda_b_median": float(df["lambda_b"].median()),
                "n_empty_bins_total": int(df["empty"].sum()),
            }
            rec["by_tau"][str(tau)] = t_rec
        out["results"][name] = rec

    rp = HERE.parent / "results" / "cc_tits_fallback_stats.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 104)
    print(" E-FALLBACK descriptive support statistics (N_min=%.0f, K_min=%.0f)" % (N_MIN, K_MIN))
    print("=" * 104)
    for name, r in out["results"].items():
        print("\n[%s]" % name)
        print("  %-6s %8s %8s %10s %10s %10s %10s %10s" %
              ("tau", "N_b med", "K_b med", "passRate", "emptyRate",
               "trigN", "trigK", "exclFrac"))
        for t in TAUS:
            q = r["by_tau"][str(t)]
            print("  %-6s %8.0f %8.0f %10.3f %10.3f %10.3f %10.3f %10.4f" %
                  (t, q["N_b_median"], q["K_b_median"], q["bin_pass_rate_N_and_K"],
                   q["empty_bin_rate"], q["threshold_trigger_rate_below_N_min"],
                   q["threshold_trigger_rate_below_K_min"],
                   q["empty_bin_eval_trip_fraction"]))
    print("\nwrote:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
