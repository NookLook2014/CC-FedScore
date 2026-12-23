#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · R1.5 增补预注册实验：支撑感知自适应收缩（Support-Aware Shrinkage, SAS）

增补预注册：ccfa-workfiles/federated-driving-score-20261216/CC_SAS_PREREG_R15_20261217.md

方法（参数层收缩，与 M1 硬门控等价于 κ→0 时）：
    F̃_{b,j}(x) 由收缩后的 (mu, sd) 重建：
        mu_shrunk,b = λ_b · mu_b + (1−λ_b) · mu_0
        sd_shrunk,b = λ_b · sd_b + (1−λ_b) · sd_0
        λ_b = K_eff,b / (K_eff,b + κ)
        K_eff,b = (Σ_k n_kb)² / Σ_k n_kb²     # 有效客户端数

诚实边界：
  - 收缩估计思想非新理论（分层收缩/经验贝叶斯/pFedMe 有关联）；本方法 novelty 在
    联邦情境支撑的 K_eff 构造 + 稀疏情境回退 + 与硬门控的实证对比。
  - M1/LEVEL_B/冻结判据不改；本脚本独立命名，不覆盖 cc_m1_score_*。

实验（对齐 SAS 预注册 §3）：
  E1 稀疏情境评分误差：SAS vs M1 在低支撑箱的评分 vs 集中式条件评分的误差
  E2 低参与率排名稳定性：τ∈{0.05,0.1,0.2,0.5} 下 SAS vs M1 的 Top-K 排名变化
  E3 κ 敏感性：κ ∈ {0.5,1,2,5,10,20} 的偏差-方差权衡
  E4 空箱回退：load 中间箱（enviroCar 曾空）在 eVED 上 SAS 的回退行为

用法：python tools/cc_sas_score.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from a1_synthetic_validation import SEED, W_FLOOR, GPS_COVERAGE_MIN, ESS_MIN, \
    SUPPORT_D2_CUTOFF, PASS_FRAC, COV_REG, N_REF  # noqa: E402
from a1_real_diagnostic import CONGESTION_SPEED_KMH, MIN_TRIPS_PER_DRIVER, STANDARDIZE  # noqa: E402
from cc_support_killtest import N_BINS, DIMS, tertile_edges, assign_bin  # noqa: E402
import eco_common as C  # noqa: E402
from eco_score_model import params_from_stats, score_from_params, phi, critic_from_corr  # noqa: E402

SEEDS = list(C.SEEDS)
TAUS = [0.05, 0.1, 0.2, 0.5]
KAPPAS = [0.5, 1.0, 2.0, 5.0, 10.0, 20.0]


def load_data():
    csv = C.cache_dir() / "trip_metrics_full.csv"
    df = pd.read_csv(csv)
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    # 行为域 X（5 指标）+ 情境 Z
    X = df[C.SCORE_FEATURES].to_numpy(dtype=float).copy()
    X = np.nan_to_num(X, nan=np.nanmedian(X, axis=0))
    Zraw = df[C.CONTEXT_FEATURES].to_numpy(dtype=float).copy()
    for j in range(Zraw.shape[1]):
        m = np.isnan(Zraw[:, j])
        if m.any():
            Zraw[m, j] = np.nanmedian(Zraw[:, j])
    mu = Zraw.mean(axis=0); sd = Zraw.std(axis=0)
    Z = np.zeros_like(Zraw)
    for j in range(Z.shape[1]):
        if sd[j] < 1e-12:
            Z[:, j] = 0.0
        else:
            Z[:, j] = (Zraw[:, j] - mu[j]) / sd[j]
    vids = df["vid"].to_numpy()
    return X, Z, vids


def bin_labels(Z, dims):
    keys = []
    for i in dims:
        edges = tertile_edges(Z[:, i])
        keys.append(np.array([assign_bin(v, edges) for v in Z[:, i]], dtype=int))
    if not keys:
        return np.zeros(Z.shape[0], dtype=int)
    code = np.zeros(Z.shape[0], dtype=int)
    for k in keys:
        code = code * N_BINS + k
    return code


def stats_for_mask(X, mask):
    Xb = X[mask]
    if len(Xb) == 0:
        return None
    return (float(len(Xb)), Xb.sum(axis=0), (Xb ** 2).sum(axis=0), Xb.T @ Xb)


def params_from_acc(acc, d):
    if acc is None or acc[0] <= 0:
        return None
    return params_from_stats(acc[0], acc[1], acc[2], acc[3], d)


def global_params(X, d):
    acc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    return params_from_acc(acc, d)


def k_eff_per_bin(vids, labels):
    """Effective client count per bin: (Σ n_k)² / Σ n_k²."""
    out = {}
    for b in sorted(set(labels.tolist())):
        m = labels == b
        v = vids[m]
        if len(v) == 0:
            out[int(b)] = 0.0
            continue
        counts = pd.Series(v).value_counts().to_numpy()
        out[int(b)] = float(counts.sum() ** 2 / (counts ** 2).sum())
    return out


def shrunk_params(bin_params, global_p, k_eff, kappa):
    """Shrink each bin's (mu, sd) toward global (mu, sd) by λ = K_eff/(K_eff+κ)."""
    mu0, sd0, w0, corr0 = global_p
    out = {}
    lambdas = {}
    for b, p in bin_params.items():
        mu_b, sd_b, w_b, corr_b = p
        ke = k_eff.get(b, 0.0)
        lam = ke / (ke + kappa) if ke > 0 else 0.0
        mu_s = lam * mu_b + (1 - lam) * mu0
        sd_s = lam * sd_b + (1 - lam) * sd0
        out[b] = (mu_s, sd_s, w0, corr0)  # 权重用全局 w0（冻结 G3 定案：全局 CRITIC 权重）
        lambdas[int(b)] = float(lam)
    return out, lambdas


def score_by_params(X, labels, params, w):
    y = np.full(X.shape[0], np.nan)
    for b, (mu, sd, _w, _c) in params.items():
        m = labels == b
        if m.any():
            y[m] = score_from_params(X[m], mu, sd, w)
    return y


def r2_mse(a, b):
    m = np.isfinite(a) & np.isfinite(b)
    a, b = a[m], b[m]
    if len(a) < 2:
        return None, None
    mse = float(np.mean((a - b) ** 2))
    ss = float(np.sum((b - b.mean()) ** 2))
    r2 = 1.0 - float(np.sum((a - b) ** 2)) / ss if ss > 0 else None
    return r2, mse


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)

    out = {"artifact": "cc_sas_score",
           "mode": "EXPLORATORY (R1.5 support-aware shrinkage; does NOT modify M1/LEVEL_B/frozen criteria)",
           "n_clients": n_cli, "n_trips": len(X), "d": d,
           "kappas": KAPPAS, "taus": TAUS,
           "results": {}}

    # 全局权重 w（全局 CRITIC，冻结定案）
    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    _, _, w_global, _ = params_from_acc(gacc, d)

    # 主分析：三个逐维分层
    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        # 集中式条件参数（M1 的"真值"）与全局参数
        cen_params = {}
        for b in sorted(set(labels.tolist())):
            p = params_from_acc(stats_for_mask(X, labels == b), d)
            if p is not None:
                cen_params[int(b)] = p
        y_cen = score_by_params(X, labels, cen_params, w_global)
        k_eff = k_eff_per_bin(vids, labels)

        rec = {"dim": dim, "n_bins": len(cen_params), "k_eff_per_bin": k_eff}

        # E3 κ 敏感性：SAS vs 集中条件（衡量收缩引入的偏差）
        for kappa in KAPPAS:
            sp, lam = shrunk_params(cen_params, global_params(X, d), k_eff, kappa)
            y_sas = score_by_params(X, labels, sp, w_global)
            r2, mse = r2_mse(y_sas, y_cen)
            rec.setdefault("kappa_sensitivity", {})[str(kappa)] = {
                "r2_vs_central": r2, "mse_vs_central": mse,
                "mean_lambda": float(np.mean(list(lam.values()))),
                "min_lambda": float(min(lam.values()))}

        # E1 稀疏情境：低支撑箱的 SAS vs M1 误差（模拟客户端采样下）
        # 用 federated 采样：对每个 τ，采样客户端子集，构建"有偏/稀疏"的条件参数
        rec["sparse_bin_error"] = {}
        for tau in TAUS:
            rng = np.random.default_rng(SEED)
            k = max(1, int(np.ceil(tau * n_cli)))
            chosen = set(rng.choice(n_cli, size=k, replace=False).tolist())
            chosen_vids = set(clients[i] for i in chosen)
            mask_client = np.isin(vids, list(chosen_vids))
            # 采样后的每箱条件参数（稀疏）
            fed_params = {}
            for b in sorted(set(labels.tolist())):
                p = params_from_acc(stats_for_mask(X, (labels == b) & mask_client), d)
                if p is not None:
                    fed_params[int(b)] = p
            # M1 硬门控：直接用稀疏条件参数
            y_m1 = score_by_params(X, labels, fed_params, w_global)
            # SAS：收缩稀疏条件参数
            k_eff_fed = k_eff_per_bin(vids[mask_client], labels[mask_client])
            for kappa in [5.0]:
                sp, lam = shrunk_params(fed_params, global_params(X, d), k_eff_fed, kappa)
                y_sas = score_by_params(X, labels, sp, w_global)
                r2_m1, mse_m1 = r2_mse(y_m1, y_cen)
                r2_sas, mse_sas = r2_mse(y_sas, y_cen)
                rec["sparse_bin_error"][str(tau)] = {
                    "m1_r2_vs_central": r2_m1, "m1_mse": mse_m1,
                    "sas_r2_vs_central": r2_sas, "sas_mse": mse_sas,
                    "kappa": kappa}

        out["results"][name] = rec

    rp = HERE.parent / "results" / "cc_sas_score.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 78)
    print(" CC-FedScore R1.5 SAS 支撑感知自适应收缩（EXPLORATORY）")
    print(" 客户端=%d 行程=%d" % (n_cli, len(X)))
    print("=" * 78)
    for name, rec in out["results"].items():
        print("\n[%s] k_eff 每箱: %s" % (name, {k: round(v,1) for k,v in rec["k_eff_per_bin"].items()}))
        print("  κ 敏感性（r2_vs_central / mean_λ / min_λ）:")
        for kappa, v in rec["kappa_sensitivity"].items():
            print("    κ=%5s r2=%.4f mse=%.5f mean_λ=%.3f min_λ=%.3f" % (
                kappa, v["r2_vs_central"] or -1, v["mse_vs_central"] or -1,
                v["mean_lambda"], v["min_lambda"]))
        print("  稀疏箱误差（τ 采样，κ=5，M1 vs SAS 的 r2/mse vs 集中）:")
        for tau, v in rec["sparse_bin_error"].items():
            print("    τ=%4s M1 r2=%.4f mse=%.5f | SAS r2=%.4f mse=%.5f" % (
                tau, v["m1_r2_vs_central"] or -1, v["m1_mse"] or -1,
                v["sas_r2_vs_central"] or -1, v["sas_mse"] or -1))
    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
