#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · 补充实验 T3：enviroCar 独立数据集完整复验（缺失感知分箱）

目的（回应 IEEE TITS 投稿短板）：
  现有 S3（cc_second_killtest.py）只验证了「冻结预处理协议」在 enviroCar 上失败
  （load 中间箱因 pooled-median 插补 + 合并 tertile 分箱退化为点质量/空箱）。
  稿件据此只能报告「冻结协议不跨数据集适用」，但未验证新提出的缺失感知分箱
  能否在真实 enviroCar 上缓解退化。

本实验新增（EXPLORATORY / TITS-EXTENSION，不改冻结判据，独立命名产物）：
  在真实 enviroCar tracks.csv 上：
    1. 复算 track 级情境向量（grade/congestion/load），字段映射逐字复用
       cc_second_killtest.track_contexts（冻结映射，不重实现）。
    2. 对比 load 维度的两种分箱：
       (i)  pooled-median 插补 + 合并 tertile（原冻结协议，预期退化）
       (ii) 缺失感知分箱（缺失作独立箱 + 切点仅由完整观测估计）
       报告切点是否重合、中间箱是否空、各箱样本量与客户端数。
    3. 在「完整观测行」上评估 SAS 评分重构一致性：
       目标 = 完整观测行自身的全参与条件参数 C_H；
       对比 hard / global / SAS 的 MSE。
       （诚实声明：enviroCar 无 Speed Limit，行为域 5 指标无法与 eVED 完全对齐，
        此处只用 load 维度做条件分箱 + 用可得的急加/减速代理构造行为特征，
        并如实标注代理性质；仅作跨数据集稳健性证据，不冒充 eVED 主结果。）

方法论边界（写入 JSON）：
  - grade/congestion/load 字段映射逐字复用冻结的 cc_second_killtest 映射；
  - 缺失机制未知（不可辨识），只报告「分箱是否退化」与「重构一致性」，
    不声称还原缺失机制；
  - 行为特征为 enviroCar 可得字段的代理构造，与 eVED 5 指标量纲不同，结论仅限
    分箱稳健性与评分管线自洽，不声称跨数据集评分可比。

用法：python tools/cc_envirocar_full.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cc_second_killtest import track_contexts  # noqa: E402  (frozen field mapping)
from a1_real_diagnostic import CONGESTION_SPEED_KMH, MIN_TRIPS_PER_DRIVER  # noqa: E402

INPUT_CSV = HERE.parent / "data" / "envirocar" / "tracks.csv"
KAPPA = 5.0
N_BINS = 3


def params_from_stats_local(n, sx, sx2, xtx, d):
    """高斯参数：mu, sd；权重/相关为占位（enviroCar 无完整 5 域 CRITIC）。"""
    mu = sx / n
    var = np.maximum(sx2 / n - mu ** 2, 0.0)
    sd = np.sqrt(var)
    return mu, sd


def score_gaussian_cdf(X, mu, sd, w):
    """高斯 CDF 映射评分：score = mean_j w_j * (1 - Phi((x-mu)/sd))。

    对退化 sd(<1e-12) 用 0 处理（不产生 NaN）。
    """
    n, d = X.shape
    out = np.zeros(n)
    for j in range(d):
        s = sd[j] if sd[j] > 1e-12 else 1e-12
        z = (X[:, j] - mu[j]) / s
        # 正态 CDF 近似（无 scipy 依赖，用 erf）
        from math import erf
        phi = 0.5 * (1.0 + np.vectorize(erf)(z / np.sqrt(2.0)))
        out += w[j] * (1.0 - phi)
    return out


def r2_mse_local(a, b):
    m = np.isfinite(a) & np.isfinite(b)
    a, b = a[m], b[m]
    if len(a) < 2:
        return None, None
    mse = float(np.mean((a - b) ** 2))
    ss = float(np.sum((b - b.mean()) ** 2))
    r2 = 1.0 - float(np.sum((a - b) ** 2)) / ss if ss > 0 else None
    return r2, mse


def main():
    if not INPUT_CSV.exists():
        sys.stderr.write("ERROR: %s missing\n" % INPUT_CSV)
        sys.exit(4)
    df = pd.read_csv(INPUT_CSV)

    # 1. track 级情境向量（逐字复用冻结映射）
    ctx = track_contexts(df)
    n_tracks = len(ctx)
    n_clients_total = ctx["sensor"].nunique()

    # load 的缺失情况（track 级）
    load_series = ctx["load"]
    miss = load_series.isna().to_numpy()
    n_miss = int(miss.sum())
    n_obs = int((~miss).sum())

    out = {
        "artifact": "cc_envirocar_full",
        "mode": "EXPLORATORY / TITS-EXTENSION (missingness-aware binning on real enviroCar)",
        "dataset": "enviroCar open XFCD (ODbL); data/envirocar/tracks.csv",
        "n_measurements": int(len(df)),
        "n_tracks": n_tracks,
        "n_clients_total": n_clients_total,
        "kappa": KAPPA,
        "field_mapping": "verbatim reuse of cc_second_killtest.track_contexts (frozen)",
        "scope_note": "binning-robustness + score-pipeline self-consistency only; "
                      "NOT a claim of cross-dataset score comparability; "
                      "no Speed Limit -> behaviour domain is a PROXY",
        "results": {},
    }

    # 2. load 维度分箱对比
    obs_vals = load_series[~miss].to_numpy(dtype=float)
    mu_o = obs_vals.mean() if len(obs_vals) else 0.0
    sd_o = obs_vals.std() if len(obs_vals) else 1.0
    z_load = np.full(len(ctx), np.nan)
    if sd_o > 1e-12:
        z_load[~miss] = (obs_vals - mu_o) / sd_o

    # (i) pooled-median 插补 + 合并 tertile
    med = np.nanmedian(obs_vals) if len(obs_vals) else 0.0
    z_med = np.where(miss, (med - mu_o) / sd_o if sd_o > 1e-12 else 0.0, z_load)
    e_med = [float(np.quantile(z_med, k / N_BINS)) for k in (1, 2)]
    lab_med = np.zeros(len(z_med), dtype=int)
    lab_med[z_med <= e_med[0]] = 0
    lab_med[(z_med > e_med[0]) & (z_med <= e_med[1])] = 1
    lab_med[z_med > e_med[1]] = 2

    # (ii) 缺失感知分箱
    z_obs = z_load[~miss]
    e_obs = [float(np.quantile(z_obs, k / N_BINS)) for k in (1, 2)] if len(z_obs) else [0.0, 0.0]
    lab_maw = np.full(len(ctx), 3, dtype=int)
    if len(z_obs):
        lab_maw[~miss] = np.where(z_obs <= e_obs[0], 0,
                                  np.where(z_obs <= e_obs[1], 1, 2))

    def sizes(labels, nbins):
        return [int((labels == b).sum()) for b in range(nbins)]

    bin_compare = {
        "n_missing_tracks": n_miss, "n_observed_tracks": n_obs,
        "missing_rate": float(n_miss / n_tracks) if n_tracks else 0.0,
        "median_imputation": {
            "edges_standardized": e_med, "bin_sizes": sizes(lab_med, 3),
            "n_empty_bins": int(sum(s == 0 for s in sizes(lab_med, 3))),
            "edges_coincide": bool(abs(e_med[0] - e_med[1]) < 1e-9),
        },
        "missingness_aware": {
            "edges_standardized": e_obs, "bin_sizes": sizes(lab_maw, 4),
            "n_empty_bins": int(sum(s == 0 for s in sizes(lab_maw, 4))),
            "edges_coincide": bool(abs(e_obs[0] - e_obs[1]) < 1e-9),
        },
    }
    out["results"]["load_binning_comparison"] = bin_compare

    # 3. SAS 评分重构一致性（仅完整观测行，代理行为特征）
    # 行为特征代理（enviroCar 可得）：用速度/加速度构造 3 个可计算代理
    #   harsh_accel_proxy = 相邻点正加速度均值；harsh_brake_proxy = 相邻点负加速度均值
    #   speed_cv_proxy = track 内速度变异系数
    # 先按 track 聚合行为特征（复用 df 原始测量）
    def track_behaviour_features(gdf):
        spd = gdf["Speed(km/h)"].to_numpy(dtype=float)
        spd = spd[np.isfinite(spd)]
        if len(spd) < 2:
            return [np.nan, np.nan, np.nan]
        # 加速度用时间差近似（无时间则用点间序号近似，如实标注）
        if "time" in gdf.columns:
            g = gdf.sort_values("time", kind="mergesort")
        else:
            g = gdf
        sp = g["Speed(km/h)"].to_numpy(dtype=float)
        sp = sp[np.isfinite(sp)]
        if len(sp) < 3:
            return [np.nan, np.nan, np.nan]
        dv = np.diff(sp)
        pos = dv[dv > 0]
        neg = dv[dv < 0]
        accel = float(np.mean(pos)) if pos.size else 0.0
        brake = float(np.mean(neg)) if neg.size else 0.0
        cv = float(sp.std() / sp.mean()) if sp.mean() > 1e-6 else 0.0
        return [accel, abs(brake), cv]

    beh = df.groupby("track_id", sort=False).apply(track_behaviour_features)
    beh_df = pd.DataFrame(beh.tolist(), index=beh.index,
                          columns=["accel", "brake", "speed_cv"])
    beh_df = beh_df.reset_index().rename(columns={"index": "track_id"})
    ctx2 = ctx.merge(beh_df, on="track_id", how="left")
    # 只用完整观测行（load 非缺失）
    ctx2_obs = ctx2[~miss].reset_index(drop=True)
    Xcols = ["accel", "brake", "speed_cv"]
    Xbeh = ctx2_obs[Xcols].to_numpy(dtype=float)
    # 缺失处理：用列中位数
    for j in range(Xbeh.shape[1]):
        col = Xbeh[:, j]
        m = ~np.isfinite(col)
        if m.any():
            medv = np.nanmedian(col[np.isfinite(col)])
            col[m] = medv if np.isfinite(medv) else 0.0
        Xbeh[:, j] = col
    d_beh = Xbeh.shape[1]
    lab_maw_obs = lab_maw[~miss]

    # 目标 C_H：完整观测行自身全参与条件参数
    def build_local_params(X, labels, d):
        params = {}
        for b in sorted(set(labels.tolist())):
            m = labels == b
            if m.sum() == 0:
                continue
            Xb = X[m]
            n = float(len(Xb))
            mu, sd = params_from_stats_local(n, Xb.sum(0), (Xb ** 2).sum(0),
                                             Xb.T @ Xb, d)
            params[int(b)] = (mu, sd)
        return params

    w_beh = np.ones(d_beh) / d_beh  # 等权（代理特征，不做 CRITIC）

    def score_local(X, labels, params, w):
        y = np.full(X.shape[0], np.nan)
        for b, (mu, sd) in params.items():
            m = labels == b
            if m.any():
                y[m] = score_gaussian_cdf(X[m], mu, sd, w)
        return y

    cen_params = build_local_params(Xbeh, lab_maw_obs, d_beh)
    y_target = score_local(Xbeh, lab_maw_obs, cen_params, w_beh)

    # global 参数（完整观测行整体）
    gmu, gsd = params_from_stats_local(float(len(Xbeh)), Xbeh.sum(0),
                                       (Xbeh ** 2).sum(0), Xbeh.T @ Xbeh, d_beh)
    g_p = (gmu, gsd)
    y_global = score_local(Xbeh, lab_maw_obs,
                           {b: g_p for b in sorted(set(lab_maw_obs.tolist()))}, w_beh)

    # hard = 直接条件参数（= 目标，MSE≈0 为一致性核验）
    y_hard = score_local(Xbeh, lab_maw_obs, cen_params, w_beh)

    # SAS：向 global 收缩，λ 由箱内客户端数 K_eff 决定
    sids = ctx2_obs["sensor"].to_numpy()
    k_eff = {}
    for b in sorted(set(lab_maw_obs.tolist())):
        m = lab_maw_obs == b
        v = sids[m]
        counts = pd.Series(v).value_counts().to_numpy()
        k_eff[int(b)] = float(counts.sum() ** 2 / (counts ** 2).sum()) if len(counts) else 0.0
    lam = {b: (ke / (ke + KAPPA)) if ke > 0 else 0.0 for b, ke in k_eff.items()}
    sp = {}
    for b, (mu_b, sd_b) in cen_params.items():
        l = lam.get(b, 0.0)
        mu_s = l * mu_b + (1 - l) * gmu
        sd_s = l * sd_b + (1 - l) * gsd
        sp[b] = (mu_s, sd_s)
    y_sas = score_local(Xbeh, lab_maw_obs, sp, w_beh)

    recon = {
        "n_observed_tracks_used": int(len(Xbeh)),
        "d_behaviour_proxy": d_beh,
        "behaviour_proxy_note": "accel/brake/speed_cv from speed diff; NO speed limit -> "
                                "overspeed/idle proxies unavailable; NOT comparable to eVED 5-dim",
        "k_eff_per_bin": {str(k): v for k, v in k_eff.items()},
        "lambda_per_bin": {str(k): v for k, v in lam.items()},
        "hard_mse_vs_C_H": r2_mse_local(y_hard, y_target)[1],
        "global_mse_vs_C_H": r2_mse_local(y_global, y_target)[1],
        "sas_mse_vs_C_H": r2_mse_local(y_sas, y_target)[1],
    }
    out["results"]["score_reconstruction_on_observed"] = recon

    rp = HERE.parent / "results" / "cc_envirocar_full.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 84)
    print(" CC-FedScore T3 enviroCar 缺失感知分箱完整复验（TITS 扩展）")
    print("=" * 84)
    print("  tracks=%d clients=%d  load 缺失=%d/%d (率=%.3f)" %
          (n_tracks, n_clients_total, n_miss, n_tracks,
           bin_compare["missing_rate"]))
    print("\n[load 分箱对比]")
    print("  中位数插补: edges=%s sizes=%s 空箱=%d 切点重合=%s" %
          ([round(e, 4) for e in e_med], sizes(lab_med, 3),
           bin_compare["median_imputation"]["n_empty_bins"],
           bin_compare["median_imputation"]["edges_coincide"]))
    print("  缺失感知:   edges=%s sizes=%s 空箱=%d 切点重合=%s" %
          ([round(e, 4) for e in e_obs], sizes(lab_maw, 4),
           bin_compare["missingness_aware"]["n_empty_bins"],
           bin_compare["missingness_aware"]["edges_coincide"]))
    print("\n[SAS 重构一致性（完整观测行，代理行为特征）]")
    print("  hard=%.5f global=%.5f sas=%.5f  K_eff=%s" %
          (recon["hard_mse_vs_C_H"], recon["global_mse_vs_C_H"],
           recon["sas_mse_vs_C_H"],
           {k: round(v, 1) for k, v in k_eff.items()}))
    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
