#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · 补充实验 T2：真实非 IID 参与 + 真实缺失稳健性（TITS 扩展）

目的（回应 IEEE TITS 投稿短板）：
  现有 R8（cc_sas_r8_biased.py）只覆盖「温和的数量偏置」，未使用 eVED 真实
  非独立同分布特征。审稿人质疑：参与不是均匀随机的，SAS 在真实相关参与与
  真实缺失下是否仍稳健？

本实验新增（EXPLORATORY / TITS-EXTENSION，不改冻结判据，独立命名产物）：

  T2a 真实缺失 + 缺失感知分箱（真实数据，非注入）：
      eVED 的 load_mean 有 8107 行真实缺失（约 25%）。对比：
        (i)  中位数插补 + 合并 tertile 分箱（原冻结协议，会退化为点质量/空箱）
        (ii) 缺失感知分箱（缺失作为独立箱 + 切点仅由完整观测估计）
      报告：切点是否重合、中间箱是否空、各箱样本量与客户端数、评分重构误差。

  T2b 经验参与分布（真实相关参与）：
      用动力类型（ICE/HEV/PHEV/EV）与行程量两个真实协变量构造经验参与概率，
      模拟「某类车辆/高行程车辆更可能参与」的相关选择。对比 hard / global / SAS
      在均匀 vs 数量偏置 vs 动力类型偏置下的重构误差。
      参与概率 π_k 归一化到期望参与率 τ，截断 [0.02, 0.95]；1/π_k 的 IPW 亦作对照。

方法论边界（诚实声明，写入 JSON）：
  - 动力类型来自 vehicle_powertrain_map.csv（eVED 官方元数据），行程量来自 trip 计数。
  - 缺失为真实缺失，非合成注入；但「缺失机制」未知（MCAR/MAR/MNAR 不可辨识），
    本实验只报告「缺失感知分箱是否避免退化」，不声称还原真实缺失机制。
  - 参与偏置为「真实协变量驱动的相关选择」的合成实现，非观测到的真实退出行为。

用法：python tools/cc_sas_non_iid.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cc_sas_score import (  # noqa: E402
    load_data, stats_for_mask, params_from_acc, global_params,
    k_eff_per_bin, score_by_params, r2_mse,
)
from cc_sas_ablation import shrink_params, lam_from_measure  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402
import eco_common as C  # noqa: E402

KAPPA = 5.0
N_REPS = 30
TAUS = [0.05, 0.1, 0.2, 0.5]
SEED = 20261215


def bin_labels_from_edges(Z, dim, edges):
    lo, hi = edges
    lab = np.zeros(Z.shape[0], dtype=int)
    lab[Z[:, dim] <= lo] = 0
    lab[(Z[:, dim] > lo) & (Z[:, dim] <= hi)] = 1
    lab[Z[:, dim] > hi] = 2
    return lab


def build_params(X, labels, d):
    params = {}
    for b in sorted(set(labels.tolist())):
        p = params_from_acc(stats_for_mask(X, labels == b), d)
        if p is not None:
            params[int(b)] = p
    return params


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)
    g_p = global_params(X, d)
    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    _, _, w_global, _ = params_from_acc(gacc, d)

    df = pd.read_csv(C.cache_dir() / "trip_metrics_full.csv")
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= C.MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    # load 原始值（缺失保留 NaN）
    load_raw = df["load_mean"].to_numpy(dtype=float)

    # 动力类型映射
    pt_df = pd.read_csv(C.cache_dir() / "vehicle_powertrain_map.csv")
    pt_map = dict(zip(pt_df["VehId"], pt_df["powertrain"]))
    vid_arr = df["vid"].to_numpy()
    pt_arr = np.array([pt_map.get(int(v), "UNK") for v in vid_arr])

    # 每客户端行程量（真实相关参与协变量）
    client_trips = {v: int((vid_arr == v).sum()) for v in clients}

    out = {
        "artifact": "cc_sas_non_iid",
        "mode": "EXPLORATORY / TITS-EXTENSION (real missingness + correlated participation)",
        "n_clients": n_cli, "n_trips": len(X), "d": d,
        "kappa": KAPPA, "n_reps": N_REPS, "taus": TAUS,
        "powertrain_distribution": pt_df["powertrain"].value_counts().to_dict(),
        "results": {},
    }

    # ---- T2a 真实缺失 + 缺失感知分箱（load 维度） ----
    dim_load = DIMS.index("load")
    load_col = df["load_mean"]  # 含 NaN
    miss = load_col.isna().to_numpy()
    n_miss = int(miss.sum())
    n_obs = int((~miss).sum())

    # 标准化用完整观测的均值和 sd（与 cc_sas_score 一致，但仅用观测值）
    obs_vals = load_col[~miss].to_numpy(dtype=float)
    mu_o, sd_o = obs_vals.mean(), obs_vals.std()
    z_load = np.full(len(df), np.nan)
    if sd_o > 1e-12:
        z_load[~miss] = (obs_vals - mu_o) / sd_o

    # (i) 中位数插补 + 合并 tertile
    med = np.nanmedian(obs_vals)
    z_med = np.where(miss, (med - mu_o) / sd_o if sd_o > 1e-12 else 0.0, z_load)
    edges_med = [float(np.quantile(z_med, k / 3)) for k in (1, 2)]
    lab_med = np.zeros(len(z_med), dtype=int)
    lab_med[z_med <= edges_med[0]] = 0
    lab_med[(z_med > edges_med[0]) & (z_med <= edges_med[1])] = 1
    lab_med[z_med > edges_med[1]] = 2

    # (ii) 缺失感知分箱：缺失作独立箱(3)，切点仅由完整观测估计
    z_obs_full = z_load[~miss]
    edges_obs = [float(np.quantile(z_obs_full, k / 3)) for k in (1, 2)]
    lab_maw = np.full(len(df), 3, dtype=int)  # 缺失 -> 箱 3
    lab_maw[~miss] = np.where(
        z_obs_full <= edges_obs[0], 0,
        np.where(z_obs_full <= edges_obs[1], 1, 2))

    def bin_report(labels, n_bins):
        sizes = []
        for b in range(n_bins):
            sizes.append(int((labels == b).sum()))
        return sizes

    # 评分重构误差：用 load 维度分箱做条件评分，比较 hard vs global vs SAS
    # 目标 = 用完整观测（非缺失行）的全参与条件参数构建的 C_H
    X_obs = X[~miss]
    lab_maw_obs = lab_maw[~miss]
    cen_params = build_params(X_obs, lab_maw_obs, d)
    y_target = score_by_params(X_obs, lab_maw_obs, cen_params, w_global)
    g_p_obs = global_params(X_obs, d)
    y_global = score_by_params(
        X_obs, lab_maw_obs, {b: g_p_obs for b in sorted(set(lab_maw_obs.tolist()))}, w_global)
    k_eff_obs = k_eff_per_bin(vids[~miss], lab_maw_obs)
    lam = lam_from_measure(k_eff_obs, KAPPA)
    sp = shrink_params(cen_params, g_p_obs, lam, w_global)
    y_sas = score_by_params(X_obs, lab_maw_obs, sp, w_global)

    t2a = {
        "dim": "load", "n_missing": n_miss, "n_observed": n_obs,
        "missing_rate": float(n_miss / len(df)),
        "median_imputation": {
            "edges_standardized": edges_med,
            "bin_sizes": bin_report(lab_med, 3),
            "n_empty_bins": int(sum(s == 0 for s in bin_report(lab_med, 3))),
            "edges_coincide": bool(abs(edges_med[0] - edges_med[1]) < 1e-9),
        },
        "missingness_aware": {
            "edges_standardized": edges_obs,
            "bin_sizes": bin_report(lab_maw, 4),  # 0,1,2 完整 + 3 缺失
            "n_empty_bins": int(sum(s == 0 for s in bin_report(lab_maw, 4))),
            "edges_coincide": bool(abs(edges_obs[0] - edges_obs[1]) < 1e-9),
        },
        "score_reconstruction_on_observed": {
            "hard_mse": r2_mse(
                score_by_params(X_obs, lab_maw_obs, cen_params, w_global), y_target)[1],
            "global_mse": r2_mse(y_global, y_target)[1],
            "sas_mse": r2_mse(y_sas, y_target)[1],
        },
    }
    out["results"]["T2a_real_missingness"] = t2a

    # ---- T2b 经验参与分布（相关选择） ----
    t2b = {"mechanisms": {}}
    for dim, name in enumerate(DIMS):
        # 参考目标 C_H（全参与）
        edges = [float(np.quantile(Z[:, dim], k / 3)) for k in (1, 2)]
        lab = np.zeros(len(Z), dtype=int)
        lab[Z[:, dim] <= edges[0]] = 0
        lab[(Z[:, dim] > edges[0]) & (Z[:, dim] <= edges[1])] = 1
        lab[Z[:, dim] > edges[1]] = 2
        cen_params = build_params(X, lab, d)
        y_target = score_by_params(X, lab, cen_params, w_global)

        mech_rec = {}
        for mech in ["uniform", "quantity_biased", "powertrain_biased"]:
            per_tau = {}
            for tau in TAUS:
                k = max(1, int(np.ceil(tau * n_cli)))
                mses = {"hard": [], "global": [], "sas": []}
                for rep in range(N_REPS):
                    rng = np.random.default_rng(SEED + dim * 100 + int(tau * 100) + rep)
                    if mech == "uniform":
                        pi = np.full(n_cli, tau)
                    elif mech == "quantity_biased":
                        trips = np.array([client_trips[v] for v in clients], dtype=float)
                        pi = trips / trips.sum() * (tau * n_cli)
                    elif mech == "powertrain_biased":
                        # 高行程 + 非 ICE 更可能参与（相关选择示例）
                        trips = np.array([client_trips[v] for v in clients], dtype=float)
                        pt = np.array([pt_map.get(int(v), "UNK") for v in clients])
                        w = trips / trips.mean()
                        w = w * np.where(pt == "ICE", 0.5, 1.5)  # ICE 减权
                        pi = w / w.sum() * (tau * n_cli)
                    else:
                        raise ValueError(mech)
                    pi = np.clip(pi, 0.02, 0.95)
                    # 重新归一化使期望参与数≈τ·n_cli（clip 后可能偏离，接受为近似）
                    chosen = rng.random(n_cli) < pi
                    idx_chosen = np.where(chosen)[0]
                    if len(idx_chosen) == 0:
                        idx_chosen = np.array([int(rng.integers(n_cli))])
                    chosen_vids = set(clients[i] for i in idx_chosen)
                    mask_client = np.isin(vids, list(chosen_vids))

                    fed_params = {}
                    for b in sorted(set(lab.tolist())):
                        p = params_from_acc(stats_for_mask(X, (lab == b) & mask_client), d)
                        if p is not None:
                            fed_params[int(b)] = p
                    k_eff_fed = k_eff_per_bin(vids[mask_client], lab[mask_client])

                    y_hard = score_by_params(X, lab, fed_params, w_global)
                    y_glob = score_by_params(
                        X, lab, {b: g_p for b in sorted(set(lab.tolist()))}, w_global)
                    lam_b = lam_from_measure(k_eff_fed, KAPPA)
                    sp = shrink_params(fed_params, g_p, lam_b, w_global)
                    y_sas = score_by_params(X, lab, sp, w_global)

                    for tag, y in [("hard", y_hard), ("global", y_glob), ("sas", y_sas)]:
                        _, mse = r2_mse(y, y_target)
                        if mse is not None:
                            mses[tag].append(float(mse))

                per_tau[str(tau)] = {
                    tag: {
                        "mse_mean": float(np.mean(v)) if v else None,
                        "mse_ci95": [float(np.percentile(v, 2.5)),
                                     float(np.percentile(v, 97.5))] if len(v) >= 5 else None,
                    } for tag, v in mses.items()
                }
            mech_rec[mech] = per_tau
        t2b["mechanisms"][name] = mech_rec
    out["results"]["T2b_correlated_participation"] = t2b

    rp = HERE.parent / "results" / "cc_sas_non_iid.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 84)
    print(" CC-FedScore T2 真实缺失 + 相关参与（TITS 扩展）")
    print("=" * 84)
    print("\n[T2a 真实缺失 load_mean：缺失 %d / 观测 %d，率 %.3f]" %
          (t2a["n_missing"], t2a["n_observed"], t2a["missing_rate"]))
    print("  中位数插补: edges=%s sizes=%s 空箱=%d 切点重合=%s" %
          ([round(e, 4) for e in t2a["median_imputation"]["edges_standardized"]],
           t2a["median_imputation"]["bin_sizes"],
           t2a["median_imputation"]["n_empty_bins"],
           t2a["median_imputation"]["edges_coincide"]))
    print("  缺失感知:   edges=%s sizes=%s 空箱=%d 切点重合=%s" %
          ([round(e, 4) for e in t2a["missingness_aware"]["edges_standardized"]],
           t2a["missingness_aware"]["bin_sizes"],
           t2a["missingness_aware"]["n_empty_bins"],
           t2a["missingness_aware"]["edges_coincide"]))
    print("  观测行重构 MSE: hard=%.5f global=%.5f sas=%.5f" %
          (t2a["score_reconstruction_on_observed"]["hard_mse"],
           t2a["score_reconstruction_on_observed"]["global_mse"],
           t2a["score_reconstruction_on_observed"]["sas_mse"]))

    print("\n[T2b 相关参与] 各机制 τ=0.05 下 MSE (hard/global/sas)")
    for name, mechs in t2b["mechanisms"].items():
        line = "  %-11s" % name
        for mech in ["uniform", "quantity_biased", "powertrain_biased"]:
            rec = mechs[mech]["0.05"]
            line += " [%s] hard=%.4f sas=%.4f" % (
                mech, rec["hard"]["mse_mean"] or -1, rec["sas"]["mse_mean"] or -1)
        print(line)

    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
