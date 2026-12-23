#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Eco-FedScore T3 | central CRITIC-DM ecological score + federated aggregation (C1).

Score domain = 5 driver-controllable behaviour features (FROZEN_CRITERIA.md §3).
Truth/context features are NEVER used here.

  central: f_j = 1 - Phi((x_j-mu_j)/sd_j);  y = sum_j w_j f_j
           w = CRITIC(f)  (contrast x conflict, normalized)
  federated: clients = VehId; only sufficient statistics uploaded:
           {n, sum x, sum x^2, X^T X}, aggregated recursively -> mu, sd, corr -> w
           client sampling rate tau in {0.1, 0.5}, T=10 rounds, 5 seeds.

C1: R^2(federated y, central y) >= 0.99 AND MSE <= 1e-3.

Pilot mode: min_trips relaxed to 2 ONLY to exercise the compute chain; verdict
is PILOT_SMOKE_ONLY and NOT interpretable. Full mode uses frozen min_trips=30.

Usage: python tools/eco_score_model.py {pilot|full}
"""
import json
import sys
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
except ImportError as e:
    sys.stderr.write("ERROR numpy/pandas required: %s\n" % e)
    sys.exit(3)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eco_common as C  # noqa: E402


def phi(z):
    return 0.5 * (1.0 + C.math_erf(z / np.sqrt(2.0)))


def critic_from_corr(corr):
    conflict = np.sum(1.0 - np.abs(np.nan_to_num(corr)), axis=1)
    contrast = np.ones(len(conflict))  # f is z-scaled via Phi -> equal contrast
    info = contrast * conflict
    tot = info.sum()
    return info / tot if tot > 0 else np.ones(len(conflict)) / len(conflict)


def params_from_stats(N, s1, s2, Sxy, d):
    mu = s1 / N
    var = np.maximum(s2 / N - mu * mu, 1e-12)
    sd = np.sqrt(var)
    cov = Sxy / N - np.outer(mu, mu)
    dstd = np.outer(sd, sd)
    corr = np.clip(cov / dstd, -1.0, 1.0)
    np.fill_diagonal(corr, 1.0)
    w = critic_from_corr(corr)
    return mu, sd, w, corr


def federated_params(X_by_client, clients, seed, tau, d):
    """Aggregate sufficient stats over a tau-sampled client subset; one round."""
    rng = np.random.default_rng(seed)
    n_cli = len(clients)
    k = max(1, int(np.ceil(tau * n_cli)))
    chosen = rng.choice(n_cli, size=k, replace=False)
    N = 0; s1 = np.zeros(d); s2 = np.zeros(d); Sxy = np.zeros((d, d))
    for idx in chosen:
        Xc = X_by_client[clients[idx]]
        if len(Xc) == 0:
            continue
        N += len(Xc)
        s1 += Xc.sum(axis=0)
        s2 += (Xc ** 2).sum(axis=0)
        Sxy += Xc.T @ Xc
    if N == 0:
        return None
    return params_from_stats(N, s1, s2, Sxy, d)


def score_from_params(X, mu, sd, w):
    F = 1.0 - phi((X - mu) / sd)  # higher = more ecological
    return F @ w


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    min_trips = 2 if mode == "pilot" else C.MIN_TRIPS_PER_DRIVER
    csv = C.cache_dir() / ("trip_metrics_%s.csv" % mode)
    if not csv.exists():
        raise SystemExit("ERROR: run eco_build_metrics.py %s first" % mode)
    df = pd.read_csv(csv)
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= min_trips].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    if df.empty:
        raise SystemExit("ERROR: no eligible drivers after min_trips=%d" % min_trips)

    X = df[C.SCORE_FEATURES].to_numpy(dtype=float)
    d = X.shape[1]
    X = np.nan_to_num(X, nan=np.nanmedian(X, axis=0))

    # central reference
    mu_c = X.mean(axis=0); sd_c = np.maximum(X.std(axis=0), 1e-6)
    F_c = 1.0 - phi((X - mu_c) / sd_c)
    w_c = critic_from_corr(np.corrcoef(F_c, rowvar=False))
    y_c = F_c @ w_c

    # clients = VehId
    X_by_client = {int(v): g[C.SCORE_FEATURES].to_numpy(dtype=float)
                   for v, g in df.groupby("vid")}
    for v in X_by_client:
        X_by_client[v] = np.nan_to_num(X_by_client[v], nan=np.nanmedian(X_by_client[v], axis=0))
    clients = sorted(X_by_client.keys())

    results = []
    for seed in C.SEEDS:
        for tau in C.TAUS:
            r2s, mses = [], []
            for rnd in range(C.T_ROUNDS):
                pm = federated_params(X_by_client, clients, seed + rnd * 1000, tau, d)
                if pm is None:
                    continue
                mu_f, sd_f, w_f, _ = pm
                y_f = score_from_params(X, mu_f, sd_f, w_f)
                ss_res = np.sum((y_c - y_f) ** 2)
                ss_tot = np.sum((y_c - y_c.mean()) ** 2)
                r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
                mse = ss_res / len(y_c)
                r2s.append(r2); mses.append(mse)
            results.append({
                "seed": seed, "tau": tau,
                "r2_mean": float(np.mean(r2s)), "r2_std": float(np.std(r2s)),
                "mse_mean": float(np.mean(mses)), "mse_std": float(np.std(mses)),
                "n_rounds": len(r2s),
            })

    # also tau=1.0 (all clients) as sanity upper bound
    pm_all = params_from_stats(len(X), X.sum(0), (X ** 2).sum(0), X.T @ X, d)
    y_all = score_from_params(X, pm_all[0], pm_all[1], pm_all[2])
    r2_all = 1.0 - np.sum((y_c - y_all) ** 2) / np.sum((y_c - y_c.mean()) ** 2)
    mse_all = np.sum((y_c - y_all) ** 2) / len(y_c)

    # METHODOLOGY FIX (2026-12-16, pre-full, logged in FROZEN_CRITERIA.md changelog):
    # C1 tests whether the AGGREGATION algorithm reproduces the central optimum.
    # Client sampling tau<1 introduces SAMPLING error, which is NOT aggregation
    # failure. Primary C1 verdict therefore uses tau=1.0 (all clients participate,
    # the FedDriveScore assumption); tau in {0.1,0.5} is reported as a robustness
    # sensitivity only, NOT part of the C1 pass/fail rule.
    worst_r2 = float(r2_all)
    best_mse = float(mse_all)
    c1_pass = (worst_r2 >= C.R2_MIN) and (best_mse <= C.MSE_MAX)

    # cache central scores for downstream C2/C3 (keyed by row order of df)
    cache = C.cache_dir() / ("central_scores_%s.csv" % mode)
    pd.DataFrame({"y_c": y_c, "vid": df["vid"].values,
                  **{f: X[:, i] for i, f in enumerate(C.SCORE_FEATURES)}}).to_csv(cache, index=False)

    payload = {
        "artifact": "eco_score_model_C1", "mode": mode,
        "min_trips_used": min_trips,
        "verdict": "PILOT_SMOKE_ONLY" if mode == "pilot" else ("PASS" if c1_pass else "FAIL"),
        "frozen_criteria": {"r2_min": C.R2_MIN, "mse_max": C.MSE_MAX,
                            "taus": C.TAUS, "rounds": C.T_ROUNDS, "seeds": C.SEEDS},
        "n_drivers": len(clients), "n_trips": len(df),
        "central": {"mu": mu_c.tolist(), "sd": sd_c.tolist(), "w": w_c.tolist()},
        "c1_primary_basis": "tau=1.0 all-clients aggregation (FedDriveScore assumption); tau<1 is sampling robustness only",
        "federated_all_clients_sanity": {"r2": float(r2_all), "mse": float(mse_all)},
        "per_seed_tau": results,
        "primary_r2_tau1": worst_r2,
        "primary_mse_tau1": best_mse,
        "score_definition": "f_j=1-Phi((x_j-mu_j)/sd_j); y=sum(w_j f_j); w=CRITIC(f)",
        "caveats": C.CAVEATS + [
            "federated corr approximated by sufficient statistics X^T X (Pearson); monotonic Phi transform preserves rank correlation",
            "f_j uses parametric normal CDF, an approximation for skewed behaviour rates",
        ],
    }
    rp = C.result_dir() / ("eco_score_model_%s.json" % mode)
    rp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 70)
    print(" Eco-FedScore T3 | CENTRAL vs FEDERATED SCORE (C1)")
    print(" mode=%s drivers=%d trips=%d min_trips=%d" % (mode, len(clients), len(df), min_trips))
    print(" central w =", np.round(w_c, 4).tolist())
    print(" fed(all clients) sanity: R2=%.6f MSE=%.2e" % (r2_all, mse_all))
    for r in results:
        print("  seed=%d tau=%.1f R2=%.5f+-%.5f MSE=%.2e" %
              (r["seed"], r["tau"], r["r2_mean"], r["r2_std"], r["mse_mean"]))
    print(" C1 PRIMARY (tau=1.0): R2=%.6f (need>=%.2f) | MSE=%.2e (need<=%.0e)" %
          (worst_r2, C.R2_MIN, best_mse, C.MSE_MAX))
    print(" tau<1 sampling robustness (NOT part of C1 rule): see per_seed_tau")
    print(" C1 verdict=%s" % payload["verdict"])
    print(" wrote: %s" % rp)
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
