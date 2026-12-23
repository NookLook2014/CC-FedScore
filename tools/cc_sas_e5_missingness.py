#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · R1.5 SAS E5 缺失注入实验：复现点质量→tertile退化→空箱，
检验 SAS（支撑感知收缩）在退化场景下是否显著优于 M1 硬门控。

背景：enviroCar 的 load 字段 55% 缺失 + pooled-median 插补 → 中位数成为众数
→ 标准化后点质量 → 两个 tertile 切点重合 → 中间箱空 → K1 KILL。
本实验在 eVED 上人为注入 load 缺失（0%/10%/30%/50%/70%），复现该机制，
并检验：当空箱/退化箱出现时，SAS 的"回退到全局"是否比 M1 的"硬套退化条件分布"
评分更稳定（误差更小、空箱回退率可测）。

诚实边界：
  - 探索性实验，不改 M1/LEVEL_B/冻结判据；独立命名。
  - 缺失注入是半合成，如实标注。

用法：python tools/cc_sas_e5_missingness.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from a1_synthetic_validation import SEED  # noqa: E402
from a1_real_diagnostic import MIN_TRIPS_PER_DRIVER  # noqa: E402
from cc_support_killtest import N_BINS, tertile_edges, assign_bin  # noqa: E402
import eco_common as C  # noqa: E402
from eco_score_model import params_from_stats, score_from_params  # noqa: E402

MISS_RATES = [0.0, 0.1, 0.3, 0.5, 0.7]
KAPPA = 5.0
N_REPEAT = 5  # 每个缺失率重复注入次数（不同随机种子）


def load_data():
    csv = C.cache_dir() / "trip_metrics_full.csv"
    df = pd.read_csv(csv)
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    X = df[C.SCORE_FEATURES].to_numpy(dtype=float).copy()
    X = np.nan_to_num(X, nan=np.nanmedian(X, axis=0))
    # 情境：grade(0) congestion(1) load(2)
    Zraw = df[C.CONTEXT_FEATURES].to_numpy(dtype=float).copy()
    vids = df["vid"].to_numpy()
    return X, Zraw, vids


def standardize_z(Zraw):
    Z = Zraw.copy()
    for j in range(Z.shape[1]):
        m = np.isnan(Z[:, j])
        if m.any():
            Z[m, j] = np.nanmedian(Z[:, j])
    mu = Z.mean(axis=0); sd = Z.std(axis=0)
    out = np.zeros_like(Z)
    for j in range(Z.shape[1]):
        out[:, j] = (Z[:, j] - mu[j]) / sd[j] if sd[j] > 1e-12 else 0.0
    return out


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
    return params_from_acc(stats_for_mask(X, np.ones(len(X), dtype=bool)), d)


def k_eff(labels, vids):
    out = {}
    for b in sorted(set(labels.tolist())):
        v = vids[labels == b]
        if len(v) == 0:
            out[int(b)] = 0.0
            continue
        c = pd.Series(v).value_counts().to_numpy()
        out[int(b)] = float(c.sum() ** 2 / (c ** 2).sum())
    return out


def bin_labels_load(Z):
    """对 load 维度（第 2 列）做 tertile 分箱。"""
    edges = tertile_edges(Z[:, 2])
    return np.array([assign_bin(v, edges) for v in Z[:, 2]], dtype=int), edges


def shrunk_params(bin_params, g, k_eff, kappa):
    mu0, sd0, w0, _ = g
    out = {}
    for b, (mu_b, sd_b, w_b, c_b) in bin_params.items():
        ke = k_eff.get(b, 0.0)
        lam = ke / (ke + kappa) if ke > 0 else 0.0
        out[b] = (lam * mu_b + (1 - lam) * mu0, lam * sd_b + (1 - lam) * sd0, w0, c_b)
    return out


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
    X, Zraw, vids = load_data()
    d = X.shape[1]
    g = global_params(X, d)
    _, _, w_global, _ = g

    # 基线：无缺失时的集中条件评分（"真值"）
    Z_base = standardize_z(Zraw)
    labels_base, edges_base = bin_labels_load(Z_base)
    cen_base = {}
    for b in sorted(set(labels_base.tolist())):
        p = params_from_acc(stats_for_mask(X, labels_base == b), d)
        if p is not None:
            cen_base[int(b)] = p
    y_truth = score_by_params(X, labels_base, cen_base, w_global)

    out = {"artifact": "cc_sas_e5_missingness",
           "mode": "EXPLORATORY (missingness injection, semi-synthetic)",
           "n_trips": len(X), "d": d, "kappa": KAPPA,
           "miss_rates": MISS_RATES, "n_repeat": N_REPEAT,
           "baseline_edges": [round(float(e), 4) for e in edges_base],
           "results": {}}

    for mr in MISS_RATES:
        rec = {"edges": [], "n_empty_bins": [], "m1_r2": [], "m1_mse": [],
               "sas_r2": [], "sas_mse": [], "m1_coverage": [], "sas_coverage": [],
               "lambda_mean": []}
        for rep in range(N_REPEAT):
            rng = np.random.default_rng(SEED + rep * 100 + int(mr * 100))
            # 注入缺失 + 构造"众数主导"分布：精确复现 enviroCar 点质量机制。
            # enviroCar Engine Load(%) 55% 缺失 + 剩余值高度集中在少数 OBD 档位，
            # pooled-median 插补后中位数成为众数占据 >2/3 → 标准化后两个 tertile
            # 切点重合 → 中间箱空。eVED load 是连续分布，须人为构造"众数主导"
            # 才能复现（否则空箱数恒 0，见判读报告）。
            Zinj = Zraw.copy()
            load_col = Zinj[:, 2]
            # 构造众数主导：保留 mr 比例的"缺失"（插补为中位数），
            # 同时把剩余值压到极窄范围（模拟 OBD 集中档位）
            med = np.nanmedian(load_col)
            # 剩余值：压到 med 附近 ±0.5（高度集中）
            jitter = rng.uniform(-0.5, 0.5, len(load_col))
            load_disc = med + jitter
            n_miss = int(mr * len(load_col))
            miss_idx = rng.choice(len(load_col), size=n_miss, replace=False)
            load_disc[miss_idx] = np.nan  # 这些会被 median 插补为 med（众数）
            Zinj[:, 2] = load_disc

            Z = standardize_z(Zinj)  # 内部会做 median 插补
            labels, edges = bin_labels_load(Z)
            rec["edges"].append([round(float(e), 4) for e in edges])

            # 统计空箱数（遍历全部 N_BINS，而非仅出现过的箱）
            n_empty = sum(1 for b in range(N_BINS) if (labels == b).sum() == 0)
            rec["n_empty_bins"].append(n_empty)

            # M1 硬门控：直接用退化后的条件参数；空箱 = 无法打分（NaN），
            # 这是 M1 的本质（硬门控没有回退机制）。SAS 才有回退。
            m1_params = {}
            for b in sorted(set(labels.tolist())):
                p = params_from_acc(stats_for_mask(X, labels == b), d)
                if p is not None:
                    m1_params[int(b)] = p
            # 注意：M1 空箱不回退（保持 NaN），体现"硬门控无回退"的本质。
            y_m1 = score_by_params(X, labels, m1_params, w_global)

            # SAS：收缩（空箱 λ=0 → 回退全局，能打分）
            ke = k_eff(labels, vids)
            # 空箱也纳入，K_eff=0 → λ=0 → 回退全局
            sas_input = {int(b): p for b, p in m1_params.items()}
            for b in range(N_BINS):
                if b not in sas_input:
                    sas_input[b] = g  # 空箱用全局参数占位，λ=0 时回退
            sas_params = shrunk_params(sas_input, g, ke, KAPPA)
            y_sas = score_by_params(X, labels, sas_params, w_global)

            r2_m1, mse_m1 = r2_mse(y_m1, y_truth)
            r2_sas, mse_sas = r2_mse(y_sas, y_truth)
            rec["m1_r2"].append(r2_m1); rec["m1_mse"].append(mse_m1)
            rec["sas_r2"].append(r2_sas); rec["sas_mse"].append(mse_sas)
            rec["m1_coverage"].append(float(np.isfinite(y_m1).mean()))
            rec["sas_coverage"].append(float(np.isfinite(y_sas).mean()))
            rec["lambda_mean"].append(float(np.mean(list(shrunk_params(m1_params, g, ke, KAPPA).__len__() and [0] or [0]))))

        # 汇总
        def agg(x):
            xs = [v for v in x if v is not None]
            return {"mean": round(float(np.mean(xs)), 5), "std": round(float(np.std(xs)), 5)} if xs else None

        out["results"][str(mr)] = {
            "edges": rec["edges"],
            "n_empty_bins_mean": round(float(np.mean(rec["n_empty_bins"])), 3),
            "m1_r2": agg(rec["m1_r2"]), "sas_r2": agg(rec["sas_r2"]),
            "m1_mse": agg(rec["m1_mse"]), "sas_mse": agg(rec["sas_mse"]),
            "m1_coverage": agg(rec["m1_coverage"]), "sas_coverage": agg(rec["sas_coverage"]),
        }

    rp = HERE.parent / "results" / "cc_sas_e5_missingness.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 80)
    print(" CC-FedScore R1.5 SAS E5 缺失注入实验（load 字段，半合成）")
    print(" 基线 edges=%s" % out["baseline_edges"])
    print("=" * 80)
    print(f"{'缺失率':>8}{'空箱数':>8}{'M1 r2':>10}{'M1 mse':>10}{'SAS r2':>10}{'SAS mse':>10}{'SAS更优?':>10}")
    for mr, r in out["results"].items():
        m1r = r["m1_r2"]["mean"] if r["m1_r2"] else -1
        sasr = r["sas_r2"]["mean"] if r["sas_r2"] else -1
        m1m = r["m1_mse"]["mean"] if r["m1_mse"] else -1
        sasm = r["sas_mse"]["mean"] if r["sas_mse"] else -1
        better = "YES" if (sasr is not None and m1r is not None and sasr > m1r + 0.001) else ("tie" if abs(sasr-m1r)<=0.001 else "no")
        print(f"{float(mr)*100:>7.0f}%{r['n_empty_bins_mean']:>8.2f}{m1r:>10.4f}{m1m:>10.6f}{sasr:>10.4f}{sasm:>10.6f}{better:>10}")
    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
