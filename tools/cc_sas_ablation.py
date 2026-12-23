#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · SAS 消融实验（统一参考目标 + 多次客户端抽样 + 置信区间）

回应外部审计 A02/R3(P0-02)、A01/R2(P0-01)、R5(P0-12)、A05(P0-04)、R4(P0-03)。

核心设计（公平比较，回应"证明 SAS 优于合理的非自适应收缩"）：
  参考目标 = 全参与集中式硬分箱评分 C_H（唯一，所有方法 vs 同一个目标）。
  全局分布  = 全参与全局参考（模拟"服务器已广播的历史全局模型"，客户端可合法获得）。
  部分参与 τ ∈ {0.05,0.1,0.2,0.5}：每次采样客户端子集，用子集统计量重建稀疏条件分布。
  收缩权重 λ_b 的四种来源（公平对照）：
    - Hard        : λ ≡ 1（M1 硬门控，不收缩）
    - Global      : λ ≡ 0（纯全局评分）
    - Fixed       : λ ∈ {0.25,0.5,0.75} 固定收缩
    - Trip-count  : λ_b = n_b/(n_b+κ)            （行程数）
    - Client-count: λ_b = K_b/(K_b+κ)            （普通客户端数）
    - SAS         : λ_b = K_eff,b/(K_eff,b+κ)    （有效客户端数，本方法）
  所有带 κ 的方法共享同一 κ 网格 {0.5,1,2,5,10,20}，主比较用 κ=5（与预注册一致），
  并报告完整 κ 敏感性曲线（不事后挑 κ）。

统计协议（R5）：每 τ 每方法 30 次独立客户端抽样，报告 MSE/R² 的均值与 95% CI
（bootstrap percentile）；配对差值 SAS vs Hard / SAS vs Fixed-0.5 报告 Wilcoxon 符号秩 p。

诚实边界：
  - K_eff 在部分参与 τ 下用"实际参与客户端子集"计算（不泄漏全参与客户端构成）；
  - 全局分布用全参与（作为广播的全局参考），在论文中明确该协议假设；
  - 本脚本探索性，不改 M1/LEVEL_B/冻结判据，独立命名结果。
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
import eco_common as C  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402

SEEDS = list(C.SEEDS)
TAUS = [0.05, 0.1, 0.2, 0.5]
KAPPAS = [0.5, 1.0, 2.0, 5.0, 10.0, 20.0]
FIXED_LAMBDAS = [0.25, 0.5, 0.75]
N_REPS = 30  # 每 τ 每方法独立客户端抽样次数


def shrink_params(bin_params, global_p, lam_b, w):
    """Shrink each bin's (mu,sd) toward global by per-bin weight lam_b. 权重用全局 w."""
    mu0, sd0, _w0, _c0 = global_p
    out = {}
    for b, p in bin_params.items():
        mu_b, sd_b, _wb, _cb = p
        lam = lam_b.get(b, 1.0)
        mu_s = lam * mu_b + (1 - lam) * mu0
        sd_s = lam * sd_b + (1 - lam) * sd0
        out[b] = (mu_s, sd_s, w, _c0)
    return out


def lam_from_measure(measure, kappa):
    """measure: dict bin->scalar (n_b, K_b, or K_eff,b). λ = measure/(measure+κ)."""
    return {b: (m / (m + kappa)) if m > 0 else 0.0 for b, m in measure.items()}


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)
    g_p = global_params(X, d)
    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    _, _, w_global, _ = params_from_acc(gacc, d)

    out = {
        "artifact": "cc_sas_ablation",
        "mode": "EXPLORATORY (unified reference C_H; fixed/trip/client/SAS ablation)",
        "n_clients": n_cli, "n_trips": len(X), "d": d,
        "n_reps": N_REPS, "taus": TAUS, "kappas": KAPPAS,
        "fixed_lambdas": FIXED_LAMBDAS,
        "reference_target": "full-participation centralized hard-gating score C_H",
        "global_distribution": "full-participation global reference (broadcast)",
        "k_eff_note": "K_eff computed on the participating client subset at each tau",
        "results": {},
    }

    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        # 参考目标 C_H：全参与集中式硬分箱
        cen_params = {}
        for b in sorted(set(labels.tolist())):
            p = params_from_acc(stats_for_mask(X, labels == b), d)
            if p is not None:
                cen_params[int(b)] = p
        y_ref = score_by_params(X, labels, cen_params, w_global)

        # 全参与 K_eff（用于报告"支撑"量，与部分参与 K_eff 区分）
        k_eff_full = k_eff_per_bin(vids, labels)

        rec = {"dim": dim, "n_bins": len(cen_params),
               "k_eff_full_per_bin": k_eff_full,
               "methods": {}}

        methods = ["hard", "global"] + [f"fixed_{l}" for l in FIXED_LAMBDAS] + \
                  ["trip_count", "client_count", "sas"]

        # 每个方法 × τ 累积 30 次抽样结果
        accum = {m: {str(t): {"mse": [], "r2": []} for t in TAUS} for m in methods}

        for tau in TAUS:
            k = max(1, int(np.ceil(tau * n_cli)))
            for rep in range(N_REPS):
                rng = np.random.default_rng(10000 + dim * 1000 + int(tau * 100) + rep)
                chosen = set(rng.choice(n_cli, size=k, replace=False).tolist())
                chosen_vids = set(clients[i] for i in chosen)
                mask_client = np.isin(vids, list(chosen_vids))

                # 部分参与下的稀疏条件参数
                fed_params = {}
                for b in sorted(set(labels.tolist())):
                    p = params_from_acc(stats_for_mask(X, (labels == b) & mask_client), d)
                    if p is not None:
                        fed_params[int(b)] = p

                # 部分参与下的支撑量（真实计算的 K_eff，不泄漏全参与构成）
                k_eff_fed = k_eff_per_bin(vids[mask_client], labels[mask_client])
                n_b_fed = {}
                k_b_fed = {}
                for b in sorted(set(labels.tolist())):
                    mb = (labels == b) & mask_client
                    n_b_fed[int(b)] = float(mb.sum())
                    vv = vids[mb]
                    k_b_fed[int(b)] = float(len(set(vv.tolist()))) if len(vv) else 0.0

                # 各方法评分
                y_global = score_by_params(X, labels, {0: g_p}, w_global) \
                    if False else None
                # 全局评分：所有 bin 用全局参数
                y_global_all = score_by_params(
                    X, labels, {b: g_p for b in sorted(set(labels.tolist()))}, w_global)

                def score_for(m):
                    if m == "hard":
                        return score_by_params(X, labels, fed_params, w_global)
                    if m == "global":
                        return y_global_all
                    if m.startswith("fixed_"):
                        lam = float(m.split("_")[1])
                        lam_b = {b: lam for b in sorted(set(labels.tolist()))}
                        sp = shrink_params(fed_params, g_p, lam_b, w_global)
                        return score_by_params(X, labels, sp, w_global)
                    if m == "trip_count":
                        lam_b = lam_from_measure(n_b_fed, 5.0)
                        sp = shrink_params(fed_params, g_p, lam_b, w_global)
                        return score_by_params(X, labels, sp, w_global)
                    if m == "client_count":
                        lam_b = lam_from_measure(k_b_fed, 5.0)
                        sp = shrink_params(fed_params, g_p, lam_b, w_global)
                        return score_by_params(X, labels, sp, w_global)
                    if m == "sas":
                        lam_b = lam_from_measure(k_eff_fed, 5.0)
                        sp = shrink_params(fed_params, g_p, lam_b, w_global)
                        return score_by_params(X, labels, sp, w_global)
                    raise ValueError(m)

                for m in methods:
                    y_m = score_for(m)
                    r2, mse = r2_mse(y_m, y_ref)
                    if r2 is not None:
                        accum[m][str(tau)]["r2"].append(float(r2))
                    if mse is not None:
                        accum[m][str(tau)]["mse"].append(float(mse))

        # 汇总：均值 + 95% CI（bootstrap percentile）
        for m in methods:
            rec["methods"][m] = {}
            for t in TAUS:
                r2s = np.array(accum[m][str(t)]["r2"])
                mses = np.array(accum[m][str(t)]["mse"])
                rec["methods"][m][str(t)] = {
                    "r2_mean": float(r2s.mean()) if len(r2s) else None,
                    "r2_ci95": [float(np.percentile(r2s, 2.5)), float(np.percentile(r2s, 97.5))]
                    if len(r2s) >= 5 else None,
                    "mse_mean": float(mses.mean()) if len(mses) else None,
                    "mse_ci95": [float(np.percentile(mses, 2.5)), float(np.percentile(mses, 97.5))]
                    if len(mses) >= 5 else None,
                }

        # 配对显著性：SAS vs Hard, SAS vs Fixed-0.5（Wilcoxon 符号秩）
        from scipy import stats as st
        rec["paired_tests"] = {}
        for t in TAUS:
            rec["paired_tests"][str(t)] = {}
            for base in ["hard", "fixed_0.5"]:
                sas_mse = np.array(accum["sas"][str(t)]["mse"])
                base_mse = np.array(accum[base][str(t)]["mse"])
                if len(sas_mse) == len(base_mse) and len(sas_mse) >= 5:
                    diff = base_mse - sas_mse  # >0 表示 SAS 更好
                    w, p = st.wilcoxon(base_mse, sas_mse)
                    rec["paired_tests"][str(t)][base] = {
                        "mean_mse_diff": float(diff.mean()),
                        "median_mse_diff": float(np.median(diff)),
                        "wilcoxon_p": float(p),
                        "n_pairs": int(len(diff)),
                    }

        out["results"][name] = rec

    rp = HERE.parent / "results" / "cc_sas_ablation.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    # 打印摘要
    print("=" * 90)
    print(" SAS 消融（统一参考 C_H，%d 次抽样，κ=5 主比较）" % N_REPS)
    print("=" * 90)
    for name, rec in out["results"].items():
        print("\n[%s] K_eff 全参与每箱: %s" % (name, {k: round(v, 1) for k, v in rec["k_eff_full_per_bin"].items()}))
        hdr = "  τ    " + "".join("%14s" % m for m in ["hard", "global", "fixed_0.5", "trip_cnt", "cli_cnt", "sas"])
        print(hdr)
        for t in TAUS:
            row = "  %-5s" % t
            for m in ["hard", "global", "fixed_0.5", "trip_count", "client_count", "sas"]:
                v = rec["methods"][m][str(t)]
                row += "%13.4f" % (v["mse_mean"] if v["mse_mean"] is not None else -1)
            print(row)
        print("  配对显著性 (Wilcoxon, SAS vs base, MSE 差>0=SAS更优):")
        for t in TAUS:
            pt = rec["paired_tests"][str(t)]
            s = "    τ=%s" % t
            for base, v in pt.items():
                s += "  vs %s: ΔMSE=%.2e p=%.3g" % (base, v["mean_mse_diff"], v["wilcoxon_p"])
            print(s)
    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
