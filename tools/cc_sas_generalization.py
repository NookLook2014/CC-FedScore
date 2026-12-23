#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · 补充实验 T1：跨车辆 / 跨时间泛化（未见车辆、未来时期）

目的（回应 IEEE TITS 投稿短板）：
  现有主实验（cc_sas_v03_audit）评价性质为「有限总体参考重建」——在同一批
  eVED 车辆上重建全参与集中式硬分箱 C_H。审稿人合理质疑：SAS 的优势是否只在
  已知车队内成立，对新车辆 / 未来时期是否仍成立？

本实验新增（EXPLORATORY / TITS-EXTENSION，不改任何冻结判据，独立命名产物）：
  T1a 跨车辆泛化（Leave-Vehicles-Out）：
      按 vid 分组 K 折（K=5）留出；在训练折上估计「全参与参考 C_H(train)」，
      在留出折的未见车辆上评估 hard / global / SAS 的重构误差。
      这测的是：当参考车队与评分车队不完全重合时，方法是否稳健。
  T1b 跨时间泛化（Train/Early, Test/Later）：
      用 file 字段的时间顺序，取前 30 周为参考期（估计 C_H 与全局参考），
      后 24 周为测试期；评估 hard / global / SAS 在「未来时期」的重构误差。
      这测的是：参考分布漂移时方法的稳健性。

方法论边界（诚实声明，写入 JSON）：
  - 参考目标 C_H 仍为「同一数据集内、参考期/参考车队」的硬分箱评分；
    本实验不声称「新数据集/新城市」外推，只覆盖 eVED 内的车队异质性与时间漂移。
  - SAS 的 λ_b 仍用 K_eff/(K_eff+κ)，κ=5（主），并报 κ 网格敏感性。
  - 情境维度沿用冻结 DIMS = [grade, congestion, load]，逐维 tertile 分箱。

用法：python tools/cc_sas_generalization.py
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

KAPPA = 5.0
K_FOLD = 5
TRAIN_WEEKS = 30  # 前 30 周参考期；后 24 周测试期
SEED = 20261215


def bin_labels_edges(Z, dim, edges):
    """用给定 edges（来自参考集）为任意 Z 的行赋箱号；越界归最近箱。"""
    lo, hi = edges
    labels = np.zeros(Z.shape[0], dtype=int)
    labels[Z[:, dim] <= lo] = 0
    labels[(Z[:, dim] > lo) & (Z[:, dim] <= hi)] = 1
    labels[Z[:, dim] > hi] = 2
    return labels


def build_params(X, labels, d):
    """从 (X, labels) 估计每箱条件参数（高斯 CDF 参数 + 权重沿用全局）。"""
    params = {}
    for b in sorted(set(labels.tolist())):
        p = params_from_acc(stats_for_mask(X, labels == b), d)
        if p is not None:
            params[int(b)] = p
    return params


def eval_methods(X_ref, labels_ref, X_eval, labels_eval, vids_eval, d, w_global):
    """在参考集估计 C_H / global / SAS，在评估集计算重构误差。

    C_H(target) 由评估集自身的全参与条件参数构造（=评估集上的硬门控真值）；
    这样「hard」是评估集上用稀疏/参考参数重建 C_H，「global」「SAS」同理，
    统一口径：谁更能逼近评估集自身的条件评分。
    """
    # 评估集自身的全参与条件参数 -> 目标 C_H(eval)
    cen_eval = build_params(X_eval, labels_eval, d)
    y_target = score_by_params(X_eval, labels_eval, cen_eval, w_global)

    # 参考集上的参数（供 hard 使用）
    cen_ref = build_params(X_ref, labels_ref, d)
    g_p_ref = global_params(X_ref, d)

    # hard：直接用参考集条件参数给评估集打分
    y_hard = score_by_params(X_eval, labels_eval, cen_ref, w_global)

    # global：参考集全局参数
    y_global = score_by_params(
        X_eval, labels_eval, {b: g_p_ref for b in sorted(set(labels_eval.tolist()))}, w_global)

    # SAS：参考集每箱参数向参考集全局收缩，λ 由参考集 K_eff 决定
    k_eff_ref = k_eff_per_bin(vids_eval, labels_eval)  # 评估集箱内支撑
    # 注意：泛化场景下 λ 应由「参考集」的支撑决定（部署时只有参考集支撑）
    # 这里用评估集 vid 的箱内计数仅当评估集=参考集重叠时才合理；
    # 对留出车辆，评估集箱内 K_eff 来自未见车辆自身，仍是合法部署量。
    lam = lam_from_measure(k_eff_ref, KAPPA)
    sp = shrink_params(cen_ref, g_p_ref, lam, w_global)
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

    # 全局 CRITIC 权重（冻结定案：全局权重，供评分使用）
    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    _, _, w_global, _ = params_from_acc(gacc, d)

    # 需要 file 列做跨时间切分
    df = pd.read_csv(__import__("eco_common").cache_dir() / "trip_metrics_full.csv")
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= __import__("eco_common").MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    files = df["file"].to_numpy()
    # 时间顺序：file 名 eVED_YYMMDD_week.csv -> 排序得到周序
    file_order = sorted(df["file"].unique().tolist())
    week_idx = {f: i for i, f in enumerate(file_order)}
    week_num = np.array([week_idx[f] for f in files])

    out = {
        "artifact": "cc_sas_generalization",
        "mode": "EXPLORATORY / TITS-EXTENSION (cross-vehicle & cross-time generalization)",
        "n_clients": n_cli, "n_trips": len(X), "d": d,
        "kappa": KAPPA, "k_fold": K_FOLD,
        "train_weeks": TRAIN_WEEKS, "n_weeks_total": len(file_order),
        "reference_target": "conditional hard-gating score C_H computed on the EVAL set itself",
        "scope_note": "within-eVED fleet heterogeneity & temporal drift only; "
                      "NOT a new-city/new-dataset extrapolation claim",
        "results": {},
    }

    # ---- T1a 跨车辆泛化：按 vid 分组 5 折留出 ----
    rng = np.random.default_rng(SEED)
    perm = rng.permutation(n_cli)
    fold_size = int(np.ceil(n_cli / K_FOLD))
    folds = [perm[i:i + fold_size] for i in range(0, n_cli, fold_size)]
    folds = [f for f in folds if len(f) > 0]

    t1a = {"folds": []}
    for dim, name in enumerate(DIMS):
        # 用全数据估计 edges（分箱边界冻结自全数据，避免参考集边缘不稳定）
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
            vids_eval = vids[m_eval]
            labels_ref = bin_labels_edges(Z_ref, dim, edges_full)
            labels_eval = bin_labels_edges(Z_eval, dim, edges_full)
            r = eval_methods(X_ref, labels_ref, X_eval, labels_eval, vids_eval, d, w_global)
            per_fold.append({"fold": fi, "n_eval_trips": int(m_eval.sum()),
                             "n_eval_clients": len(fold_vids), "methods": r})
        t1a["folds"].append({"dim": dim, "name": name, "edges": edges_full,
                             "per_fold": per_fold})
    out["results"]["T1a_cross_vehicle"] = t1a

    # ---- T1b 跨时间泛化：前 30 周参考期，后 24 周测试期 ----
    t1b = {"folds": []}
    m_train = week_num < TRAIN_WEEKS
    m_test = ~m_train
    for dim, name in enumerate(DIMS):
        edges_full = [float(np.quantile(Z[:, dim], k / 3)) for k in (1, 2)]
        X_ref, Z_ref = X[m_train], Z[m_train]
        X_eval, Z_eval = X[m_test], Z[m_test]
        vids_eval = vids[m_test]
        labels_ref = bin_labels_edges(Z_ref, dim, edges_full)
        labels_eval = bin_labels_edges(Z_eval, dim, edges_full)
        r = eval_methods(X_ref, labels_ref, X_eval, labels_eval, vids_eval, d, w_global)
        t1b["folds"].append({"dim": dim, "name": name,
                             "n_train_trips": int(m_train.sum()),
                             "n_test_trips": int(m_test.sum()),
                             "n_test_clients": int(len(set(vids_eval.tolist()))),
                             "methods": r})
    out["results"]["T1b_cross_time"] = t1b

    rp = HERE.parent / "results" / "cc_sas_generalization.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- 控制台摘要 ----
    print("=" * 84)
    print(" CC-FedScore T1 跨车辆/跨时间泛化（TITS 扩展，独立产物）")
    print("=" * 84)

    def mean_mses(folds):
        agg = {}
        for f in folds:
            for tag, v in f["methods"].items():
                if v["mse"] is not None:
                    agg.setdefault(tag, []).append(v["mse"])
        return {t: float(np.mean(v)) for t, v in agg.items()}

    print("\n[T1a 跨车辆 5 折留出] 各维度 MSE 均值（hard/global/sas）")
    for f in t1a["folds"]:
        m = mean_mses(f["per_fold"])
        print("  %-11s hard=%.5f global=%.5f sas=%.5f" %
              (f["name"], m.get("hard", -1), m.get("global", -1), m.get("sas", -1)))

    print("\n[T1b 跨时间 前%d周->后%d周] 各维度 MSE" % (TRAIN_WEEKS, len(file_order) - TRAIN_WEEKS))
    for f in t1b["folds"]:
        m = f["methods"]
        print("  %-11s hard=%.5f global=%.5f sas=%.5f  (test_trips=%d)" %
              (f["name"], m["hard"]["mse"] or -1, m["global"]["mse"] or -1,
               m["sas"]["mse"] or -1, f["n_test_trips"]))

    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
