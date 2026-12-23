#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS extension E-EXT: external associational validity against energy use.

External review section 7.1 / P1-5:
  The main evaluation measures fidelity to a centrally constructed
  conditional score C_H. This experiment separates that from behavioral
  validity by relating the resulting scores to distance-normalized energy
  use, which is NOT part of the scoring features.

Metrics (all associational, never a ground-truth label of driving quality):
  - trip-level Spearman correlation of score with energy_per_km;
  - vehicle-level Spearman correlation of mean score with mean energy;
  - vehicle-fixed-effects regression controlling for the three context
    covariates (within-vehicle demeaning);
  - rank-based AUC for identifying the top-10% highest-energy vehicles.

Scores compared: global, hard (full participation), SAS (full participation,
kappa=5), and SAS at tau=0.05 (one frozen client subset) for stability.
No frozen result is modified; negative findings are reported as-is.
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
    load_data, bin_labels, stats_for_mask, params_from_acc,
    global_params, k_eff_per_bin, score_by_params,
)
from cc_sas_ablation import shrink_params, lam_from_measure  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402
import eco_common as C  # noqa: E402

KAPPA = 5.0
TAU_LOW = 0.05


def within_fe_regression(y, x, groups):
    """Vehicle fixed effects via within-group demeaning. x: (n,p)."""
    df = pd.DataFrame({"y": y, "g": groups})
    for j in range(x.shape[1]):
        df["x%d" % j] = x[:, j]
    gm = df.groupby("g")
    Y = (df["y"] - gm["y"].transform("mean")).to_numpy()
    Xs = np.column_stack([
        (df["x%d" % j] - gm["x%d" % j].transform("mean")).to_numpy()
        for j in range(x.shape[1])])
    beta, *_ = np.linalg.lstsq(Xs, Y, rcond=None)
    resid = Y - Xs @ beta
    n, p = Xs.shape
    dof = max(n - p - df["g"].nunique(), 1)
    sigma2 = float(resid @ resid) / dof
    xtx_inv = np.linalg.pinv(Xs.T @ Xs)
    se = np.sqrt(np.maximum(np.diag(xtx_inv) * sigma2, 0.0))
    tvals = np.divide(beta, se, out=np.zeros_like(beta), where=se > 0)
    pvals = 2 * st.t.sf(np.abs(tvals), dof)
    return {
        "beta_score": float(beta[0]), "se_score": float(se[0]),
        "t_score": float(tvals[0]), "p_score": float(pvals[0]),
        "beta_contexts": [float(v) for v in beta[1:]],
        "n": int(n), "dof": int(dof),
        "partial_r2_score": float(max(0.0, 1.0 - (resid @ resid) /
                                      (np.sum((Y - np.mean(Y)) ** 2) + 1e-30))),
    }


def auc_high_energy(score, energy):
    """P(score_i < score_j | energy_i > energy_j): higher is better agreement."""
    from scipy.stats import rankdata
    es = rankdata(energy)
    n = len(es)
    hi = np.argsort(-es)[:max(1, int(np.ceil(0.1 * n)))]
    lo = np.argsort(es)[:max(1, int(np.floor(0.9 * n)))]
    # AUC between high-energy and remaining, score lower == worse
    pos, neg = score[hi], np.delete(score, hi)
    a = np.searchsorted(np.sort(neg), pos, side="left")
    # fraction of neg with score > pos score
    return float(np.mean(1.0 - a / len(neg)))


def main():
    X, Z, vids = load_data()
    d = X.shape[1]

    df = pd.read_csv(C.cache_dir() / "trip_metrics_full.csv")
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= C.MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    X_raw = df[C.SCORE_FEATURES].to_numpy(dtype=float)
    X_aligned = np.nan_to_num(X_raw, nan=np.nanmedian(X_raw, axis=0))
    assert len(df) == len(X) and np.allclose(X_aligned, X, atol=1e-6), \
        "row alignment with load_data() failed"
    assert np.array_equal(df["vid"].to_numpy(), vids), "vehicle-id alignment failed"

    energy = df["energy_per_km"].to_numpy(dtype=float)
    m = np.isfinite(energy)
    g_p_full = global_params(X, d)
    w_full = g_p_full[2]

    out = {
        "artifact": "cc_tits_external",
        "mode": "EXPLORATORY / TITS-EXTENSION (external associational validity)",
        "n_trips": len(X), "n_clients": len(set(vids.tolist())),
        "n_finite_energy": int(m.sum()),
        "truth": "energy_per_km (distance-normalized energy), NOT a score feature",
        "interpretation": "associational validity only; NOT a ground-truth label of driving quality",
        "kappa": KAPPA, "tau_low": TAU_LOW,
        "scores": {},
    }

    score_defs = {}

    # global score (context-free)
    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        bins = sorted(set(labels.tolist()))
        cen_params = {}
        for b in bins:
            p = params_from_acc(stats_for_mask(X, labels == b), d)
            if p is not None:
                cen_params[int(b)] = p
        k_eff_full = k_eff_per_bin(vids, labels)
        lam_full = lam_from_measure(k_eff_full, KAPPA)
        score_defs[f"{name}__global"] = score_by_params(
            X, labels, {b: g_p_full for b in bins}, w_full)
        score_defs[f"{name}__hard"] = score_by_params(X, labels, cen_params, w_full)
        score_defs[f"{name}__sas"] = score_by_params(
            X, labels, shrink_params(cen_params, g_p_full, lam_full, w_full), w_full)

        # low-participation SAS on one frozen client subset
        clients = sorted(set(vids.tolist()))
        n_cli = len(clients)
        k = max(1, int(np.ceil(TAU_LOW * n_cli)))
        rng = np.random.default_rng(20261222 + dim)
        chosen = rng.choice(n_cli, size=k, replace=False)
        mask_client = np.isin(vids, [clients[i] for i in chosen])
        fed_params = {}
        for b in bins:
            p = params_from_acc(stats_for_mask(X, (labels == b) & mask_client), d)
            if p is not None:
                fed_params[int(b)] = p
        k_eff_fed = k_eff_per_bin(vids[mask_client], labels[mask_client])
        lam_fed = lam_from_measure(k_eff_fed, KAPPA)
        score_defs[f"{name}__sas_tau005"] = score_by_params(
            X, labels, shrink_params(fed_params, g_p_full, lam_fed, w_full), w_full)

    ctx = Z.copy()
    for tag, s in score_defs.items():
        mm = m & np.isfinite(s)
        y = energy[mm]
        sc = s[mm]
        g = vids[mm]
        zz = ctx[mm]

        rho, p_rho = st.spearmanr(sc, y)
        vdf = pd.DataFrame({"g": g, "s": sc, "e": y}).groupby("g").mean()
        rho_v, p_v = st.spearmanr(vdf["s"].to_numpy(), vdf["e"].to_numpy())
        fe = within_fe_regression(y, np.column_stack([sc, zz]), g)
        auc = auc_high_energy(sc, y)

        out["scores"][tag] = {
            "spearman_trip": float(rho), "spearman_trip_p": float(p_rho),
            "spearman_vehicle": float(rho_v), "spearman_vehicle_p": float(p_v),
            "n_vehicles_vehicle_level": int(len(vdf)),
            "fe_beta_score": fe["beta_score"], "fe_se_score": fe["se_score"],
            "fe_t_score": fe["t_score"], "fe_p_score": fe["p_score"],
            "fe_partial_r2": fe["partial_r2_score"],
            "fe_beta_contexts": fe["beta_contexts"],
            "auc_top10pct_high_energy": auc,
        }

    rp = HERE.parent / "results" / "cc_tits_external.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 108)
    print(" E-EXT external associational validity (truth = energy_per_km, n_finite=%d)" % m.sum())
    print("=" * 108)
    print(" %-24s %10s %10s %10s %10s %10s" %
          ("score", "rho_trip", "rho_veh", "FE beta", "FE p", "AUCtop10"))
    for tag, v in out["scores"].items():
        print(" %-24s %10.4f %10.4f %10.4f %10.3g %10.3f" %
              (tag, v["spearman_trip"], v["spearman_vehicle"],
               v["fe_beta_score"], v["fe_p_score"], v["auc_top10pct_high_energy"]))
    print("\nwrote:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
