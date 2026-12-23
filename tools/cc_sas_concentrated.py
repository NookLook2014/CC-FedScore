#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · C002 补充实验：集中贡献子集上 K_eff 的增量激活（TITS 扩展）

背景（回应 IEEE TITS 评审 C002）：
  主消融 cc_sas_ablation.py 在 eVED 全车队上，scale-matched 公平调参下
  trip-count / client-count / SAS 三者 MSE 几乎相同（load 0.00055/0.00055/0.00061），
  即 K_eff 相对朴素 client-count 的增量在真实数据上「不可辨识」。原因是 eVED
  车队贡献相对均衡，箱内 K_eff ≈ K_b（λ 几乎一致），SAS 退化为 client-count。

  本实验不造数据、不换判据，而是直接回答审稿人追问：
  「当贡献集中（少数高行程车辆占绝大多数行程）时，K_eff 权重相对 client-count
   是否显现可辨识优势？」

  做法：在 eVED 内按行程量构造「贡献集中度梯度」子集（Top-N 高行程车辆），
  在每个子集上复用 ablation 的 τ × rep 抽样框架，对比 trip_count / client_count / sas，
  并报告平均 K_eff/K_b 比值作为集中度诊断量。预期机制：子集越小（越集中），
  K_eff/K_b 越低于 1，SAS 相对 client-count 的收缩强度差越大，MSE 增益越可辨识。

方法论边界（诚实声明，写入 JSON）：
  - 这是「真实数据的子集分析」，不是合成数据；它刻画 K_eff 增量的**触发条件**
    （贡献集中），而非在 eVED 全车队上声称普遍优势。
  - 参考目标 C_H = 子集自身的全参与集中式硬分箱评分（与 ablation 一致）。
  - 全局参考 = 子集自身的全参与全局参数（Protocol A，广播的全局模型）。
  - 每档子集独立抽样，τ ∈ {0.05,0.1,0.2,0.5}，N_REPS=30，κ=5（主）。
  - 集中度梯度档位 CONC_LEVELS 为「行程量 Top-N 车辆」，N 取预注册固定值，
    不事后挑选；每档报告平均箱内 K_eff/K_b 以证明集中度确实改变。
  - 本脚本 EXPLORATORY / TITS-EXTENSION，独立命名产物，不改任何冻结判据。

用法：python tools/cc_sas_concentrated.py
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
TAUS = [0.05, 0.1, 0.2, 0.5]
N_REPS = 30
# 贡献集中度梯度：行程量 Top-N 车辆。N 递减 → 集中度递增。
# 全车队 265 车；Top-120 为中等集中，Top-40 为高集中（预注册固定，不事后挑）。
CONC_LEVELS = [40, 80, 120, 265]
SEED = 20261215


def mean_k_eff_over_kb(vids, labels):
    """平均箱内 K_eff/K_b 比值（集中度诊断量：=1 均衡，<1 集中）。"""
    ratios = []
    for b in sorted(set(labels.tolist())):
        m = labels == b
        v = vids[m]
        if len(v) == 0:
            continue
        counts = pd.Series(v).value_counts().to_numpy()
        n_sum = counts.sum()
        k_b = float(len(counts))
        k_eff = float(n_sum ** 2 / (counts ** 2).sum())
        ratios.append(k_eff / k_b)
    return float(np.mean(ratios)) if ratios else None


def run_level(X_lvl, Z_lvl, vids_lvl, d, w_global, name, label):
    """在单个集中度档位上，跑 trip_count/client_count/sas 三方法的 τ×rep 对比。"""
    labels = bin_labels(Z_lvl, [label])
    clients = sorted(set(vids_lvl.tolist()))
    n_cli = len(clients)

    # 参考目标 C_H：该子集全参与硬分箱
    cen_params = {}
    for b in sorted(set(labels.tolist())):
        p = params_from_acc(stats_for_mask(X_lvl, labels == b), d)
        if p is not None:
            cen_params[int(b)] = p
    y_ref = score_by_params(X_lvl, labels, cen_params, w_global)

    g_p = global_params(X_lvl, d)

    methods = ["trip_count", "client_count", "sas"]
    accum = {m: {str(t): {"mse": []} for t in TAUS} for m in methods}

    for tau in TAUS:
        k = max(1, int(np.ceil(tau * n_cli)))
        for rep in range(N_REPS):
            rng = np.random.default_rng(10000 + label * 1000 + int(tau * 100) + rep)
            chosen = set(rng.choice(n_cli, size=k, replace=False).tolist())
            chosen_vids = set(clients[i] for i in chosen)
            mask_client = np.isin(vids_lvl, list(chosen_vids))

            fed_params = {}
            for b in sorted(set(labels.tolist())):
                p = params_from_acc(stats_for_mask(X_lvl, (labels == b) & mask_client), d)
                if p is not None:
                    fed_params[int(b)] = p

            k_eff_fed = k_eff_per_bin(vids_lvl[mask_client], labels[mask_client])
            n_b_fed = {}
            k_b_fed = {}
            for b in sorted(set(labels.tolist())):
                mb = (labels == b) & mask_client
                n_b_fed[int(b)] = float(mb.sum())
                vv = vids_lvl[mb]
                k_b_fed[int(b)] = float(len(set(vv.tolist()))) if len(vv) else 0.0

            def score_for(m):
                if m == "trip_count":
                    sp = shrink_params(fed_params, g_p, lam_from_measure(n_b_fed, KAPPA), w_global)
                elif m == "client_count":
                    sp = shrink_params(fed_params, g_p, lam_from_measure(k_b_fed, KAPPA), w_global)
                elif m == "sas":
                    sp = shrink_params(fed_params, g_p, lam_from_measure(k_eff_fed, KAPPA), w_global)
                else:
                    raise ValueError(m)
                return score_by_params(X_lvl, labels, sp, w_global)

            for m in methods:
                y_m = score_for(m)
                _r2, mse = r2_mse(y_m, y_ref)
                if mse is not None:
                    accum[m][str(tau)]["mse"].append(float(mse))

    # 汇总
    rec = {"name": name, "n_clients": n_cli, "n_trips": int(len(X_lvl)),
           "mean_k_eff_over_kb_full": mean_k_eff_over_kb(vids_lvl, labels),
           "methods": {}}
    for m in methods:
        rec["methods"][m] = {}
        for t in TAUS:
            mses = np.array(accum[m][str(t)]["mse"])
            rec["methods"][m][str(t)] = {
                "mse_mean": float(mses.mean()) if len(mses) else None,
                "mse_ci95": [float(np.percentile(mses, 2.5)), float(np.percentile(mses, 97.5))]
                if len(mses) >= 5 else None,
            }

    # 配对 Wilcoxon：SAS vs client-count（MSE 差>0=SAS 更优）
    from scipy import stats as st
    rec["paired_sas_vs_client"] = {}
    for t in TAUS:
        sas = np.array(accum["sas"][str(t)]["mse"])
        cli = np.array(accum["client_count"][str(t)]["mse"])
        if len(sas) == len(cli) and len(sas) >= 5:
            w, p = st.wilcoxon(cli, sas)
            rec["paired_sas_vs_client"][str(t)] = {
                "mean_mse_diff": float((cli - sas).mean()),
                "wilcoxon_p": float(p),
                "n_pairs": int(len(sas)),
            }
    return rec


def main():
    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)

    gacc = stats_for_mask(X, np.ones(len(X), dtype=bool))
    _, _, w_global, _ = params_from_acc(gacc, d)

    # 行程量排序，得到 Top-N 车辆索引
    tpd = pd.Series(vids).value_counts().sort_values(ascending=False)
    top_vids_ranked = tpd.index.tolist()  # 行程量降序

    out = {
        "artifact": "cc_sas_concentrated",
        "mode": "EXPLORATORY / TITS-EXTENSION (C002: concentrated-contribution subset analysis)",
        "n_clients_total": n_cli, "n_trips_total": int(len(X)), "d": d,
        "kappa": KAPPA, "taus": TAUS, "n_reps": N_REPS,
        "conc_levels": CONC_LEVELS,
        "conc_definition": "Top-N vehicles by trip count; smaller N = more concentrated contribution",
        "reference_target": "full-participation centralized hard-gating score C_H of each subset",
        "global_distribution": "full-participation global reference of each subset (Protocol A)",
        "k_eff_note": "K_eff on participating subset at each tau; K_eff/K_b ratio = concentration diagnostic",
        "scope_note": "REAL eVED data subset analysis, NOT synthetic; activates K_eff gain under concentrated contribution",
        "results": {},
    }

    for dim, name in enumerate(DIMS):
        out["results"][name] = {"dim": dim, "levels": []}
        for N in CONC_LEVELS:
            top_set = set(top_vids_ranked[:N])
            m_lvl = np.isin(vids, list(top_set))
            X_lvl, Z_lvl, vids_lvl = X[m_lvl], Z[m_lvl], vids[m_lvl]
            if len(X_lvl) < 100 or len(set(vids_lvl.tolist())) < 5:
                out["results"][name]["levels"].append(
                    {"name": "Top-%d" % N, "skipped": True, "n_trips": int(len(X_lvl))})
                continue
            rec = run_level(X_lvl, Z_lvl, vids_lvl, d, w_global, "Top-%d" % N, dim)
            out["results"][name]["levels"].append(rec)

    rp = HERE.parent / "results" / "cc_sas_concentrated.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    # 控制台摘要
    print("=" * 92)
    print(" CC-FedScore C002 集中贡献子集分析（K_eff 增量激活，TITS 扩展）")
    print("=" * 92)
    for name, dim_rec in out["results"].items():
        print("\n[%s]" % name)
        print("  %-10s %-10s %-22s %-18s" % (
            "subset", "n_cli", "K_eff/K_b(full)", "τ sas vs client ΔMSE"))
        for lvl in dim_rec["levels"]:
            if lvl.get("skipped"):
                print("  %-10s skipped (n_trips=%d)" % (lvl["name"], lvl["n_trips"]))
                continue
            ke = lvl["mean_k_eff_over_kb_full"]
            ke_s = "%.3f" % ke if ke is not None else "-"
            deltas = []
            for t in TAUS:
                v = lvl["paired_sas_vs_client"].get(str(t), {})
                dm = v.get("mean_mse_diff")
                deltas.append("%s:%s" % (t, ("%.2e" % dm) if dm is not None else "-"))
            print("  %-10s %-10d %-22s %s" % (lvl["name"], lvl["n_clients"], ke_s, " ".join(deltas)))

    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
