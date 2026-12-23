#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · 补充实验 D2：跨车辆/跨时间泛化 × 部分参与（交叉实验）

目的（回应 IEEE TITS 投稿短板，衔接 T1 cc_sas_generalization.py）：
  T1 证明「情境条件化在跨车辆/跨时间泛化下稳健（hard 优于 global 约一个数量级）」，
  但 T1 是「全参与参考重建」，λ≈1，SAS 退化为近似 hard，无法回答核心问题：
  「SAS 相对 hard 的优势，在泛化场景（未见车辆/未来时期）+ 低参与双重条件下是否仍成立？」

  主实验（cc_sas_ablation.py）证明 SAS 在「同一批车辆、低参与/弱支撑」下优于 hard，
  但那是有限总体重建，不是泛化。

  本实验把二者交叉：在参考集（留出折外车辆 / 早期周）上按部分参与率 τ 采样客户端子集，
  用子集统计量重建条件参数（hard = 直接用稀疏参数；SAS = 稀疏参数向参考集全局收缩），
  在评估集（未见车辆 / 未来时期）上评估逼近评估集自身全参与硬分箱 C_H(eval) 的误差。

  这测的是：当参考车队/参考期与评分车队/评分期不同，且当前轮次只有少数客户端参与时，
  SAS 的收缩是否仍能降低评分重构误差。

方法论边界（诚实声明，写入 JSON）：
  - 参考目标 C_H(eval) = 评估集自身的全参与条件硬分箱评分（与 T1 一致）。
  - 全局参考 = 参考集（训练折/早期周）的全参与全局参数，模拟「服务器已广播的历史全局模型」。
  - λ_b = K_eff/(K_eff+κ)，κ=5（主），K_eff 用「参考集上参与子集」的箱内计数计算，不泄漏评估集。
  - 情境维度沿用冻结 DIMS = [grade, congestion, load]，逐维 tertile 分箱。
  - 部分参与 τ ∈ {0.05, 0.1, 0.2, 0.5}，每 τ 重复 N_REPS=30 次独立客户端抽样。
  - 本脚本 EXPLORATORY / TITS-EXTENSION，独立命名产物，不改任何冻结判据。

用法：python tools/cc_sas_generalization_partial.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cc_sas_score import (  # noqa: E402
    load_data, bin_labels, stats_for_mask, params_from_acc,
    global_params, k_eff_per_bin, score_by_params, r2_mse,
)
from cc_sas_ablation import shrink_params, lam_from_measure  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402
import eco_common as C  # noqa: E402

KAPPA = 5.0
K_FOLD = 5
TRAIN_WEEKS = 30
TAUS = [0.05, 0.1, 0.2, 0.5]
N_REPS = 30
SEED = 20261215


def bin_labels_edges(Z, dim, edges):
    lo, hi = edges
    labels = np.zeros(Z.shape[0], dtype=int)
    labels[Z[:, dim] <= lo] = 0
    labels[(Z[:, dim] > lo) & (Z[:, dim] <= hi)] = 1
    labels[Z[:, dim] > hi] = 2
    return labels


def build_params(X, labels, d):
    params = {}
    for b in sorted(set(labels.tolist())):
        p = params_from_acc(stats_for_mask(X, labels == b), d)
        if p is not None:
            params[int(b)] = p
    return params


def eval_partial(X_ref, labels_ref, vids_ref, X_eval, labels_eval, d, w_global, tau, rep, rng):
    """在参考集上按 τ 采样部分参与子集，重建条件参数，在评估集评估重构误差。

    目标 C_H(eval) = 评估集自身全参与条件参数评分。
    hard   = 参考集「部分参与子集」的稀疏条件参数直接给评估集打分。
    global = 参考集全参与全局参数。
    sas    = 稀疏条件参数向参考集全局收缩（λ 由参与子集 K_eff 决定）。
    """
    # 参考集上的全参与全局参数（模拟服务器已广播的历史全局模型）
    g_p_ref = global_params(X_ref, d)

    # 评估集目标 C_H(eval)
    cen_eval = build_params(X_eval, labels_eval, d)
    y_target = score_by_params(X_eval, labels_eval, cen_eval, w_global)

    # 参考集客户端列表，按 τ 采样
    ref_clients = sorted(set(vids_ref.tolist()))
    n_ref_cli = len(ref_clients)
    k = max(1, int(np.ceil(tau * n_ref_cli)))
    chosen = set(rng.choice(n_ref_cli, size=k, replace=False).tolist())
    chosen_vids = set(ref_clients[i] for i in chosen)
    mask_client = np.isin(vids_ref, list(chosen_vids))

    # 部分参与下的稀疏条件参数（仅用参与子集）
    fed_params = {}
    for b in sorted(set(labels_ref.tolist())):
        p = params_from_acc(stats_for_mask(X_ref, (labels_ref == b) & mask_client), d)
        if p is not None:
            fed_params[int(b)] = p

    # 参与子集的箱内 K_eff（不泄漏全参与构成，也不碰评估集）
    k_eff_fed = k_eff_per_bin(vids_ref[mask_client], labels_ref[mask_client])

    # hard：稀疏条件参数直接打分
    y_hard = score_by_params(X_eval, labels_eval, fed_params, w_global)

    # global：参考集全局参数
    y_global = score_by_params(
        X_eval, labels_eval, {b: g_p_ref for b in sorted(set(labels_eval.tolist()))}, w_global)

    # sas：稀疏参数向参考集全局收缩
    lam_b = lam_from_measure(k_eff_fed, KAPPA)
    sp = shrink_params(fed_params, g_p_ref, lam_b, w_global)
    y_sas = score_by_params(X_eval, labels_eval, sp, w_global)

    out = {}
    for tag, y in [("hard", y_hard), ("global", y_global), ("sas", y_sas)]:
        r2, mse = r2_mse(y, y_target)
        out[tag] = {"r2": r2, "mse": mse}
    return out


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)

    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    _, _, w_global, _ = params_from_acc(gacc, d)

    df = pd.read_csv(C.cache_dir() / "trip_metrics_full.csv")
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= C.MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    files = df["file"].to_numpy()
    file_order = sorted(df["file"].unique().tolist())
    week_idx = {f: i for i, f in enumerate(file_order)}
    week_num = np.array([week_idx[f] for f in files])

    out = {
        "artifact": "cc_sas_generalization_partial",
        "mode": "EXPLORATORY / TITS-EXTENSION (cross-vehicle/cross-time generalization X partial participation)",
        "n_clients": n_cli, "n_trips": len(X), "d": d,
        "kappa": KAPPA, "k_fold": K_FOLD, "taus": TAUS, "n_reps": N_REPS,
        "train_weeks": TRAIN_WEEKS, "n_weeks_total": len(file_order),
        "reference_target": "conditional hard-gating score C_H computed on the EVAL set itself",
        "global_distribution": "full-participation global reference from the REFERENCE set (broadcast)",
        "k_eff_note": "K_eff computed on the PARTICIPATING SUBSET of the reference set at each tau (no eval leakage)",
        "scope_note": "within-eVED fleet heterogeneity & temporal drift, combined with partial participation",
        "results": {},
    }

    # ---- D2a 跨车辆 × 部分参与 ----
    rng_seed = np.random.default_rng(SEED)
    perm = rng_seed.permutation(n_cli)
    fold_size = int(np.ceil(n_cli / K_FOLD))
    folds = [perm[i:i + fold_size] for i in range(0, n_cli, fold_size)]
    folds = [f for f in folds if len(f) > 0]

    d2a = {"folds": []}
    for dim, name in enumerate(DIMS):
        edges_full = [float(np.quantile(Z[:, dim], k / 3)) for k in (1, 2)]
        labels_all = bin_labels_edges(Z, dim, edges_full)
        per_fold = []
        for fi, fold_vids_idx in enumerate(folds):
            fold_vids = set(clients[i] for i in fold_vids_idx)
            m_eval = np.isin(vids, list(fold_vids))
            m_ref = ~m_eval
            if m_ref.sum() < 10 or m_eval.sum() < 10:
                continue
            X_ref, Z_ref = X[m_ref], Z[m_ref]
            X_eval, Z_eval = X[m_eval], Z[m_eval]
            vids_ref = vids[m_ref]
            labels_ref = bin_labels_edges(Z_ref, dim, edges_full)
            labels_eval = bin_labels_edges(Z_eval, dim, edges_full)

            tau_results = {}
            for tau in TAUS:
                accum = {m: {"mse": [], "r2": []} for m in ["hard", "global", "sas"]}
                for rep in range(N_REPS):
                    rng = np.random.default_rng(10000 + dim * 1000 + int(tau * 100) + rep + fi * 100000)
                    r = eval_partial(X_ref, labels_ref, vids_ref, X_eval, labels_eval,
                                     d, w_global, tau, rep, rng)
                    for tag, v in r.items():
                        if v["mse"] is not None:
                            accum[tag]["mse"].append(v["mse"])
                        if v["r2"] is not None:
                            accum[tag]["r2"].append(v["r2"])
                tau_results[str(tau)] = {
                    m: {
                        "mse_mean": float(np.mean(accum[m]["mse"])) if accum[m]["mse"] else None,
                        "mse_ci95": [float(np.percentile(accum[m]["mse"], 2.5)),
                                     float(np.percentile(accum[m]["mse"], 97.5))]
                        if len(accum[m]["mse"]) >= 5 else None,
                        "r2_mean": float(np.mean(accum[m]["r2"])) if accum[m]["r2"] else None,
                    } for m in ["hard", "global", "sas"]
                }
            per_fold.append({"fold": fi, "n_eval_trips": int(m_eval.sum()),
                             "n_eval_clients": len(fold_vids),
                             "n_ref_clients": len(set(vids_ref.tolist())),
                             "tau_results": tau_results})
        d2a["folds"].append({"dim": dim, "name": name, "edges": edges_full,
                             "per_fold": per_fold})
    out["results"]["D2a_cross_vehicle_partial"] = d2a

    # ---- D2b 跨时间 × 部分参与 ----
    d2b = {"folds": []}
    m_train = week_num < TRAIN_WEEKS
    m_test = ~m_train
    for dim, name in enumerate(DIMS):
        edges_full = [float(np.quantile(Z[:, dim], k / 3)) for k in (1, 2)]
        X_ref, Z_ref = X[m_train], Z[m_train]
        X_eval, Z_eval = X[m_test], Z[m_test]
        vids_ref = vids[m_train]
        labels_ref = bin_labels_edges(Z_ref, dim, edges_full)
        labels_eval = bin_labels_edges(Z_eval, dim, edges_full)

        tau_results = {}
        for tau in TAUS:
            accum = {m: {"mse": [], "r2": []} for m in ["hard", "global", "sas"]}
            for rep in range(N_REPS):
                rng = np.random.default_rng(20000 + dim * 1000 + int(tau * 100) + rep)
                r = eval_partial(X_ref, labels_ref, vids_ref, X_eval, labels_eval,
                                 d, w_global, tau, rep, rng)
                for tag, v in r.items():
                    if v["mse"] is not None:
                        accum[tag]["mse"].append(v["mse"])
                    if v["r2"] is not None:
                        accum[tag]["r2"].append(v["r2"])
            tau_results[str(tau)] = {
                m: {
                    "mse_mean": float(np.mean(accum[m]["mse"])) if accum[m]["mse"] else None,
                    "mse_ci95": [float(np.percentile(accum[m]["mse"], 2.5)),
                                 float(np.percentile(accum[m]["mse"], 97.5))]
                    if len(accum[m]["mse"]) >= 5 else None,
                    "r2_mean": float(np.mean(accum[m]["r2"])) if accum[m]["r2"] else None,
                } for m in ["hard", "global", "sas"]
            }
        d2b["folds"].append({"dim": dim, "name": name,
                             "n_train_trips": int(m_train.sum()),
                             "n_test_trips": int(m_test.sum()),
                             "n_test_clients": int(len(set(vids[m_test].tolist()))),
                             "tau_results": tau_results})
    out["results"]["D2b_cross_time_partial"] = d2b

    rp = HERE.parent / "results" / "cc_sas_generalization_partial.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- 控制台摘要 ----
    print("=" * 92)
    print(" CC-FedScore D2 跨车辆/跨时间泛化 × 部分参与（TITS 扩展，独立产物）")
    print("=" * 92)

    def mean_over_folds(folds):
        agg = {}
        for f in folds:
            for t in TAUS:
                tr = f["tau_results"][str(t)]
                for m in ["hard", "global", "sas"]:
                    v = tr[m]["mse_mean"]
                    if v is not None:
                        agg.setdefault((str(t), m), []).append(v)
        return agg

    print("\n[D2a 跨车辆 × 部分参与] 各维度各 τ MSE 均值（hard/global/sas，跨 5 折平均）")
    for f in d2a["folds"]:
        agg = mean_over_folds(f["per_fold"])
        print("  %-11s" % f["name"])
        for t in TAUS:
            print("    τ=%-5s hard=%.5f global=%.5f sas=%.5f" % (
                t, np.mean(agg[(str(t), "hard")]) if (str(t), "hard") in agg else -1,
                np.mean(agg[(str(t), "global")]) if (str(t), "global") in agg else -1,
                np.mean(agg[(str(t), "sas")]) if (str(t), "sas") in agg else -1))

    print("\n[D2b 跨时间 × 部分参与] 各维度各 τ MSE 均值（hard/global/sas）")
    for f in d2b["folds"]:
        print("  %-11s (test_trips=%d)" % (f["name"], f["n_test_trips"]))
        for t in TAUS:
            tr = f["tau_results"][str(t)]
            print("    τ=%-5s hard=%.5f global=%.5f sas=%.5f" % (
                t, tr["hard"]["mse_mean"] or -1, tr["global"]["mse_mean"] or -1,
                tr["sas"]["mse_mean"] or -1))

    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
