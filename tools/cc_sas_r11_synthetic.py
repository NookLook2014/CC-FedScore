#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · R11 合成贡献集中实验（验证有效客户端数 K_eff 的价值）— 优化版

回应审计 12.2 最强烈推荐 + P1-02/P1-03。

统计等价（精确，非近似）：
  条件均值估计 μ̂_b = (1/N_b) Σ_{k,i} x_{k,i}，其中 x_{k,i} = δ_b + u_k + ε_{k,i}，
  u_k~N(0,τ²), ε~N(0,σ²)。线性组合仍正态：
      μ̂_b − δ_b ~ N(0,  σ²/N_b + τ²/K_eff )
  其中 K_eff = (Σ n_k)²/Σ n_k² = 1/Σ (n_k/N_b)²。
  → 贡献集中（K_eff↓）或车辆内相关（τ²↑）都会增大 μ̂_b 的估计方差。

方法（收缩估计 μ̃ = λ·μ̂_b + (1−λ)·0，λ 来源不同）：
  Hard λ=1 / Global λ=0 / Fixed λ∈{0.25,0.5,0.75} /
  Trip-count λ=n_b/(n_b+κ) / Client-count λ=K_b/(K_b+κ) / SAS λ=K_eff/(K_eff+κ)。
  每方法扫描 κ∈{0.5,1,2,5,10,20,50,100} 取最优（oracle，公平）。
  另加理论最优 λ* = Var/(δ_b²+Var) 作为上限参考。

评估：MSE = E[(λ·μ̂_b − δ_b)²]，N_MC 次采样（采样复用，所有 λ 共享）。
"""
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "results"

N_B = 1000
K_B = 100
SIGMA2 = 1.0
N_MC = 5000
KAPPAS = [0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0]
FIXED_LAMBDAS = [0.25, 0.5, 0.75]
P_MAX = [0.01, 0.03, 0.05, 0.1, 0.2, 0.35, 0.55, 0.75, 0.9]
DELTAS = [0.0, 0.25, 0.5, 1.0, 2.0]
TAU2 = [0.0, 0.5, 1.0]


def client_counts(p_max):
    n1 = int(round(p_max * N_B))
    rest = N_B - n1
    others = np.full(K_B - 1, rest // (K_B - 1))
    others[: rest % (K_B - 1)] += 1
    n = np.concatenate([[n1], others]).astype(float)
    return np.maximum(n, 1)


def k_eff_from_counts(n):
    return float(n.sum() ** 2 / (n ** 2).sum())


def shrink_weight(method, n_b, k_b, k_eff, kappa):
    if method == "hard":
        return 1.0
    if method == "global":
        return 0.0
    if method.startswith("fixed_"):
        return float(method.split("_")[1])
    if method == "trip_count":
        return n_b / (n_b + kappa)
    if method == "client_count":
        return k_b / (k_b + kappa)
    if method == "sas":
        return k_eff / (k_eff + kappa)
    raise ValueError(method)


def mse_for_lambda(lam, delta, var):
    """闭式 MSE(λ) = (1−λ)²δ² + λ²Var。"""
    return (1 - lam) ** 2 * delta ** 2 + lam ** 2 * var


def main():
    methods = ["hard", "global"] + [f"fixed_{l}" for l in FIXED_LAMBDAS] + \
              ["trip_count", "client_count", "sas"]

    p2ke = {pm: k_eff_from_counts(client_counts(pm)) for pm in P_MAX}

    out = {"artifact": "cc_sas_r11_synthetic",
           "mode": "EXPLORATORY (R11 synthetic contribution-concentration, analytic)",
           "N_b": N_B, "K_b": K_B, "sigma2": SIGMA2, "n_mc": N_MC,
           "kappas": KAPPAS, "fixed_lambdas": FIXED_LAMBDAS,
           "deltas": DELTAS, "tau2": TAU2,
           "p_max_to_k_eff": {str(pm): round(ke, 2) for pm, ke in p2ke.items()},
           "results": {}}

    rng = np.random.default_rng(20261217)

    for t2 in TAU2:
        out["results"][str(t2)] = {}
        for pm in P_MAX:
            n = client_counts(pm)
            k_eff = p2ke[pm]
            var = SIGMA2 / N_B + t2 / k_eff  # Var(μ̂_b − δ_b)
            rec = {"p_max": pm, "k_eff": round(k_eff, 2),
                   "var": float(var), "deltas": {}}
            for delta in DELTAS:
                mrow = {}
                for m in methods:
                    if m.startswith("fixed_"):
                        lam = float(m.split("_")[1])
                        mrow[m] = {"mse": float(mse_for_lambda(lam, delta, var)),
                                   "lambda": lam, "best_kappa": None}
                    elif m in ("hard", "global"):
                        lam = 1.0 if m == "hard" else 0.0
                        mrow[m] = {"mse": float(mse_for_lambda(lam, delta, var)),
                                   "lambda": lam, "best_kappa": None}
                    else:
                        best_mse, best_k = np.inf, None
                        for kappa in KAPPAS:
                            lam = shrink_weight(m, N_B, K_B, k_eff, kappa)
                            mse = mse_for_lambda(lam, delta, var)
                            if mse < best_mse:
                                best_mse, best_k = mse, kappa
                        mrow[m] = {"mse": float(best_mse), "best_kappa": best_k}
                # 理论最优 λ* = var/(δ²+var)
                lam_star = var / (delta ** 2 + var)
                mrow["oracle_opt"] = {"mse": float(mse_for_lambda(lam_star, delta, var)),
                                      "lambda": float(lam_star)}
                rec["deltas"][str(delta)] = mrow
            out["results"][str(t2)][str(pm)] = rec

    rp = RESULTS / "cc_sas_r11_synthetic.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 100)
    print(" R11 合成贡献集中实验（K_eff 价值验证，解析精确）")
    print("=" * 100)
    print("p_max→K_eff:", {pm: round(ke, 1) for pm, ke in p2ke.items()})
    print("Var(μ̂_b−δ_b) = σ²/N_b + τ²/K_eff = %.4f + τ²/K_eff" % (SIGMA2 / N_B))

    for t2 in TAU2:
        print("\n### τ²=%.1f ###" % t2)
        # 集中场景 p_max=0.9 (K_eff≈1.2)，δ_b=0.5
        for pm, label in [(0.9, "高度集中"), (0.01, "均匀")]:
            print("  %s p_max=%.2f (K_eff=%.1f)，δ_b=0.5：" % (label, pm, p2ke[pm]))
            for m in methods + ["oracle_opt"]:
                v = out["results"][str(t2)][str(pm)]["deltas"]["0.5"][m]
                print("    %-14s MSE=%.4f" % (m, v["mse"]))

    print("\n### SAS vs Client-count 相对改善（MSE_cc/MSE_sas，>1=SAS更好）###")
    for t2 in [0.5, 1.0]:
        for pm in [0.55, 0.75, 0.9]:
            for delta in [0.25, 0.5, 1.0]:
                cc = out["results"][str(t2)][str(pm)]["deltas"][str(delta)]["client_count"]["mse"]
                ss = out["results"][str(t2)][str(pm)]["deltas"][str(delta)]["sas"]["mse"]
                ratio = cc / ss if ss > 0 else np.nan
                print("  τ²=%.1f p_max=%.2f(K_eff=%.1f) δ_b=%.2f: ratio=%.3f"
                      % (t2, pm, p2ke[pm], delta, ratio))

    # 固定 κ=5 的自适应证明：SAS(κ=5) vs Fixed(λ=0.5) 跨集中度场景
    print("\n### 自适应证明：固定 κ=5 的 SAS vs 固定 λ=0.5，跨集中度场景（τ²=1.0, δ_b=0.5）###")
    print("  p_max   K_eff    SAS(κ=5)λ   SAS_MSE    Fixed(λ=.5)MSE")
    for pm in P_MAX:
        ke = p2ke[pm]
        var = SIGMA2 / N_B + 1.0 / ke
        lam_sas = ke / (ke + 5.0)
        mse_sas = mse_for_lambda(lam_sas, 0.5, var)
        mse_fixed = mse_for_lambda(0.5, 0.5, var)
        print("  %.2f   %5.1f   %.3f      %.4f     %.4f"
              % (pm, ke, lam_sas, mse_sas, mse_fixed))

    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
