#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · R8 有偏参与实验（非随机客户端参与，回应审计 F04 / P1-04）

科学问题：非随机参与引入系统性选择偏差（不是方差问题）。SAS 收缩只做方差缩减，
不能消除偏差；逆概率加权（IPW，已知参与概率）能校正偏差。本实验划清 SAS 的能力边界。

三种参与机制（参与概率 π_k 均归一化到均值 τ，保证期望参与数公平）：
  - Uniform          : π_k = τ（均匀随机）
  - Quantity-biased  : π_k ∝ n_k（行程多的客户端更活跃）
  - Context-biased   : π_k ∝ (1 - load_high_frac_k)（高负荷情境倾向越强越不参与）

方法（都 vs 全参与集中式硬分箱 C_H）：
  - Hard (λ=1) / Fixed (λ=0.5) / SAS (K_eff, κ=5)
  - IPW : Horvitz-Thompson 加权条件均值（μ̂_b = Σ I_k n_{k,b}/π_k x̄_{k,b} / Σ I_k n_{k,b}/π_k）

聚焦 load 维度（支撑最弱，也是 Context-biased 操作的情境）。30 次独立抽样，MSE + 95% CI。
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
from cc_sas_ablation import shrink_params, lam_from_measure  # noqa: E402
import eco_common as C  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402

TAUS = [0.1, 0.3, 0.5]
N_REPS = 30
KAPPA = 5.0
LOAD_DIM = 2  # load 维度


def client_bin_stats(X, labels, vids):
    """返回 dict[(vid, bin)] -> (n, sum, sum2, cross)，供客户端级聚合与 IPW 加权。"""
    d = X.shape[1]
    out = {}
    for b in sorted(set(labels.tolist())):
        mb = labels == b
        Xb = X[mb]
        vb = vids[mb]
        for vid in sorted(set(vb.tolist())):
            m = vb == vid
            Xs = Xb[m]
            n = float(len(Xs))
            s = Xs.sum(axis=0)
            s2 = (Xs ** 2).sum(axis=0)
            cross = Xs.T @ Xs
            out[(vid, b)] = (n, s, s2, cross)
    return out


def aggregate(cbs, S, weights=None):
    """聚合参与客户端集合 S 的箱内统计量。weights=None 普通；否则 IPW 权重 1/π_k。"""
    d = None
    acc = {}
    for (vid, b), (n, s, s2, cross) in cbs.items():
        if vid not in S:
            continue
        w = 1.0 if weights is None else weights[vid]
        if d is None:
            d = cross.shape[0]
        if b not in acc:
            acc[b] = [0.0, np.zeros(d), np.zeros(d), np.zeros((d, d))]
        acc[b][0] += n * w
        acc[b][1] += s * w
        acc[b][2] += s2 * w
        acc[b][3] += cross * w
    return acc


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)
    g_p = global_params(X, d)
    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    _, _, w_global, _ = params_from_acc(gacc, d)

    labels = bin_labels(Z, [LOAD_DIM])

    # 参考目标 C_H（全参与集中式硬分箱）
    cen_params = {}
    for b in sorted(set(labels.tolist())):
        p = params_from_acc(stats_for_mask(X, labels == b), d)
        if p is not None:
            cen_params[int(b)] = p
    y_ref = score_by_params(X, labels, cen_params, w_global)

    # 客户端级统计量 + 每个客户端行程数 + load 高情境倾向
    cbs = client_bin_stats(X, labels, vids)
    n_per_client = {}
    load_high_frac = {}
    for vid in clients:
        nk = float((vids == vid).sum())
        n_per_client[vid] = nk
        # load bin 2（高负荷）行程占比
        nk2 = float(((vids == vid) & (labels == 2)).sum())
        load_high_frac[vid] = nk2 / nk if nk > 0 else 0.0

    mean_n = float(np.mean(list(n_per_client.values())))

    def pi_k(mechanism, tau, rng):
        """参与概率 π_k，均值 ≈ τ。"""
        if mechanism == "uniform":
            return {vid: tau for vid in clients}
        if mechanism == "quantity":
            raw = {vid: n_per_client[vid] / mean_n for vid in clients}
        elif mechanism == "context":
            raw = {vid: (1.0 - load_high_frac[vid]) for vid in clients}
        else:
            raise ValueError(mechanism)
        # 归一化使均值 = tau
        m = float(np.mean(list(raw.values())))
        if m <= 0:
            return {vid: tau for vid in clients}
        return {vid: min(0.95, max(0.0, tau * raw[vid] / m)) for vid in clients}

    out = {"artifact": "cc_sas_r8_biased_participation",
           "mode": "EXPLORATORY (R8 biased participation)",
           "n_clients": n_cli, "n_trips": len(X), "d": d,
           "n_reps": N_REPS, "taus": TAUS, "kappa": KAPPA,
           "dim": "load",
           "reference_target": "full-participation centralized hard-gating C_H",
           "results": {}}

    for mech in ["uniform", "quantity", "context"]:
        out["results"][mech] = {}
        for tau in TAUS:
            out["results"][mech][str(tau)] = {}
            accum = {m: {"mse": []} for m in ["hard", "fixed_0.5", "sas", "ipw"]}
            for rep in range(N_REPS):
                rng = np.random.default_rng(30000 + int(tau * 100) + rep)
                pi = pi_k(mech, tau, rng)
                # 伯努利参与
                I = {vid: (rng.random() < pi[vid]) for vid in clients}
                S = {vid for vid in clients if I[vid]}
                if len(S) == 0:
                    continue
                # 普通聚合（参与客户端，不 IPW）
                acc_plain = aggregate(cbs, S, weights=None)
                fed_params = {}
                for b, acc in acc_plain.items():
                    p = params_from_acc(tuple(acc), d)
                    if p is not None:
                        fed_params[int(b)] = p
                # IPW 聚合
                weights = {vid: 1.0 / pi[vid] for vid in S}
                acc_ipw = aggregate(cbs, S, weights=weights)
                fed_params_ipw = {}
                for b, acc in acc_ipw.items():
                    p = params_from_acc(tuple(acc), d)
                    if p is not None:
                        fed_params_ipw[int(b)] = p

                # K_eff（参与客户端子集）
                mask_client = np.isin(vids, list(S))
                k_eff_fed = k_eff_per_bin(vids[mask_client], labels[mask_client])

                # 评分
                y_hard = score_by_params(X, labels, fed_params, w_global)
                lam_b = {b: 0.5 for b in sorted(set(labels.tolist()))}
                sp_fixed = shrink_params(fed_params, g_p, lam_b, w_global)
                y_fixed = score_by_params(X, labels, sp_fixed, w_global)
                lam_b_sas = lam_from_measure(k_eff_fed, KAPPA)
                sp_sas = shrink_params(fed_params, g_p, lam_b_sas, w_global)
                y_sas = score_by_params(X, labels, sp_sas, w_global)
                y_ipw = score_by_params(X, labels, fed_params_ipw, w_global)

                for m, y in [("hard", y_hard), ("fixed_0.5", y_fixed),
                             ("sas", y_sas), ("ipw", y_ipw)]:
                    _, mse = r2_mse(y, y_ref)
                    if mse is not None:
                        accum[m]["mse"].append(float(mse))

            for m in accum:
                mses = np.array(accum[m]["mse"])
                out["results"][mech][str(tau)][m] = {
                    "mse_mean": float(mses.mean()) if len(mses) else None,
                    "mse_ci95": [float(np.percentile(mses, 2.5)), float(np.percentile(mses, 97.5))]
                    if len(mses) >= 5 else None,
                }

    rp = HERE.parent / "results" / "cc_sas_r8_biased.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 90)
    print(" R8 有偏参与实验（load 维度，30 次抽样，MSE vs C_H）")
    print("=" * 90)
    for mech in ["uniform", "quantity", "context"]:
        print("\n### %s ###" % mech)
        for tau in TAUS:
            row = "  τ=%.1f" % tau
            for m in ["hard", "fixed_0.5", "sas", "ipw"]:
                v = out["results"][mech][str(tau)][m]
                row += "  %s=%.5f" % (m, v["mse_mean"] if v["mse_mean"] else -1)
            print(row)
    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
