#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · v0.3 投稿前审计整改核验（独立产物，不覆盖任何冻结结果）

回应 ICIC 2027 英文论文 v0.2 投稿前专项审计报告：
  SC-01 / P0-01  全参与确定性一致性核验（Hard MSE≈0、SAS 收缩诱导偏差）
  P0-02           Protocol A/B：全参与全局参考辅助 vs 严格部分参与
  P0-04           尺度匹配 κ 的公平调参基线（回应"统一 κ 网格尺度不公"）
  4.3 / 6.3       K_eff^(τ,r) 实测表（实际参与数、K_eff 中位数、λ 中位数、ΔMSE）

诚实边界（与工作区科研诚信红线一致）：
  - 本脚本为 EXPLORATORY / AUDIT-RESPONSE，不改 M1 / LEVEL_B_GROUP / 冻结判据；
  - 参考目标仍为全参与集中式硬分箱 C_H，评价性质为"有限总体参考重建"；
  - 结果独立命名 cc_sas_v03_audit.json，不修改 cc_sas_ablation.json 等既有产物；
  - 30 次抽样与既有消融完全相同的种子与参与集合，保证配对可比；
  - 阴性/不利结果如实写入 JSON，不做事后挑选。

用法：python tools/cc_sas_v03_audit.py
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
from cc_support_killtest import DIMS  # noqa: E402

TAUS = [0.05, 0.1, 0.2, 0.5]
N_REPS = 30
KAPPA = 5.0
# 尺度匹配系数网格（审计 P0-04 建议）
C_GRID = [0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0]


def critic_w(p):
    """从 params_from_acc 结果取全局 CRITIC 权重。"""
    return p[2]


def summarize(mses):
    a = np.array(mses, dtype=float)
    if len(a) == 0:
        return None
    return {
        "mse_mean": float(a.mean()),
        "mse_ci95": [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))],
        "n": int(len(a)),
    }


def main():
    from scipy import stats as st

    X, Z, vids = load_data()
    d = X.shape[1]
    clients = sorted(set(vids.tolist()))
    n_cli = len(clients)
    g_p_full = global_params(X, d)
    gacc_full = stats_for_mask(X, np.ones(len(X), dtype=bool))
    w_full = critic_w(params_from_acc(gacc_full, d))

    out = {
        "artifact": "cc_sas_v03_audit",
        "mode": "EXPLORATORY / AUDIT-RESPONSE (v0.3 submission-candidate verification)",
        "n_clients": n_cli, "n_trips": len(X), "d": d,
        "n_reps": N_REPS, "taus": TAUS, "kappa_fixed": KAPPA,
        "c_grid": C_GRID,
        "reference_target": "full-participation centralized hard-gating score C_H",
        "evaluation_scope": "finite-population reference reconstruction; NOT new-fleet generalization",
        "protocol_A": "full-participation global reference (broadcast / historical full reference)",
        "protocol_B": "strict partial participation: global reference AND global CRITIC weights "
                      "estimated only from the participating client subset of this round",
        "parts": {},
    }

    # ---- Part 1: 全参与确定性一致性核验 (SC-01 / P0-01) ----
    p1 = {}
    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        cen_params = {}
        for b in sorted(set(labels.tolist())):
            p = params_from_acc(stats_for_mask(X, labels == b), d)
            if p is not None:
                cen_params[int(b)] = p
        y_ref = score_by_params(X, labels, cen_params, w_full)

        # Hard at full participation = reference by construction
        y_hard_full = score_by_params(X, labels, cen_params, w_full)
        r2_h, mse_h = r2_mse(y_hard_full, y_ref)

        # Global score at full participation
        y_glob_full = score_by_params(
            X, labels, {b: g_p_full for b in sorted(set(labels.tolist()))}, w_full)

        # SAS at full participation: shrink each conditional toward full global
        k_eff_full = k_eff_per_bin(vids, labels)
        lam_full = lam_from_measure(k_eff_full, KAPPA)
        sp_full = shrink_params(cen_params, g_p_full, lam_full, w_full)
        y_sas_full = score_by_params(X, labels, sp_full, w_full)
        r2_s, mse_s = r2_mse(y_sas_full, y_ref)

        # 解析核对：MSE_SAS^(1) = mean_i [ (1-λ_b)^2 (S_global - C_H)^2 ]
        lam_i = np.array([lam_full[int(b)] for b in labels])
        theory = float(np.mean((1.0 - lam_i) ** 2 * (y_glob_full - y_ref) ** 2))

        p1[name] = {
            "hard_mse_vs_C_H": mse_h,
            "hard_r2_vs_C_H": r2_h,
            "hard_max_abs_dev": float(np.max(np.abs(y_hard_full - y_ref))),
            "sas_mse_vs_C_H": mse_s,
            "sas_r2_vs_C_H": r2_s,
            "sas_theoretical_mse_check": theory,
            "mean_lambda_full": float(np.mean(list(lam_full.values()))),
            "min_lambda_full": float(min(lam_full.values())),
            "k_eff_full_per_bin": k_eff_full,
            "note": "single deterministic consistency check; excluded from client-sampling tests",
        }
    out["parts"]["P1_full_participation_check"] = p1

    # ---- Part 2-4: 30 次配对抽样，A/B 协议 + 公平调参 + K_eff 实测 ----
    p2, p3, p4 = {}, {}, {}
    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        bins = sorted(set(labels.tolist()))
        cen_params = {}
        for b in bins:
            p = params_from_acc(stats_for_mask(X, labels == b), d)
            if p is not None:
                cen_params[int(b)] = p
        y_ref = score_by_params(X, labels, cen_params, w_full)

        # 尺度基准：全参与各箱支撑量中位数（固定，不依赖当轮抽样，避免信息泄漏）
        n_b_full = {int(b): float((labels == b).sum()) for b in bins}
        k_eff_full = k_eff_per_bin(vids, labels)
        scale = {
            "trip_count": float(np.median(list(n_b_full.values()))),
            "client_count": float(np.median([
                float(len(set(vids[labels == b].tolist()))) for b in bins])),
            "sas": float(np.median(list(k_eff_full.values()))),
        }

        methods = ["hard", "global_A", "global_B", "fixed_0.5_A", "fixed_0.5_B",
                   "trip_count_A", "trip_count_B", "client_count_A", "client_count_B",
                   "sas_A", "sas_B"]
        accum = {m: {str(t): [] for t in TAUS} for m in methods}
        # 公平调参：每方法 × c × τ
        fair = {m: {str(c): {str(t): [] for t in TAUS} for c in C_GRID}
                for m in ["trip_count", "client_count", "sas"]}
        keff_obs = {str(t): {"n_participating": [], "k_eff": [], "lambda": []} for t in TAUS}

        for tau in TAUS:
            k = max(1, int(np.ceil(tau * n_cli)))
            for rep in range(N_REPS):
                rng = np.random.default_rng(10000 + dim * 1000 + int(tau * 100) + rep)
                chosen = set(rng.choice(n_cli, size=k, replace=False).tolist())
                chosen_vids = set(clients[i] for i in chosen)
                mask_client = np.isin(vids, list(chosen_vids))

                # 参与子集的条件参数
                fed_params = {}
                for b in bins:
                    p = params_from_acc(stats_for_mask(X, (labels == b) & mask_client), d)
                    if p is not None:
                        fed_params[int(b)] = p

                # 支撑量（仅参与子集）
                k_eff_fed = k_eff_per_bin(vids[mask_client], labels[mask_client])
                n_b_fed, k_b_fed = {}, {}
                for b in bins:
                    mb = (labels == b) & mask_client
                    n_b_fed[int(b)] = float(mb.sum())
                    vv = vids[mb]
                    k_b_fed[int(b)] = float(len(set(vv.tolist()))) if len(vv) else 0.0
                measures = {"trip_count": n_b_fed, "client_count": k_b_fed,
                            "sas": k_eff_fed}

                # Protocol B 的全局参考与全局 CRITIC 权重（仅参与子集）
                g_p_B = global_params(X[mask_client], d)
                w_B = critic_w(g_p_B)

                # 各方法评分
                y_hard = score_by_params(X, labels, fed_params, w_full)
                y_global_A = score_by_params(X, labels, {b: g_p_full for b in bins}, w_full)
                y_global_B = score_by_params(X, labels, {b: g_p_B for b in bins}, w_B)

                scores = {
                    "hard": (y_hard, w_full),
                    "global_A": (y_global_A, w_full),
                    "global_B": (y_global_B, w_B),
                }
                for tag, gp, w in [("A", g_p_full, w_full), ("B", g_p_B, w_B)]:
                    lam_fixed = {b: 0.5 for b in bins}
                    scores[f"fixed_0.5_{tag}"] = (
                        score_by_params(X, labels, shrink_params(fed_params, gp, lam_fixed, w), w), w)
                    for m in ["trip_count", "client_count", "sas"]:
                        lam_b = lam_from_measure(measures[m], KAPPA)
                        scores[f"{m}_{tag}"] = (
                            score_by_params(X, labels, shrink_params(fed_params, gp, lam_b, w), w), w)

                for m, (y, _w) in scores.items():
                    _, mse = r2_mse(y, y_ref)
                    if mse is not None:
                        accum[m][str(tau)].append(float(mse))

                # 公平调参（仅 Protocol A 的全局参考，避免与 B 混淆；c 网格尺度匹配）
                for m in ["trip_count", "client_count", "sas"]:
                    for c in C_GRID:
                        kap_m = c * scale[m]
                        lam_b = lam_from_measure(measures[m], kap_m)
                        y = score_by_params(
                            X, labels, shrink_params(fed_params, g_p_full, lam_b, w_full), w_full)
                        _, mse = r2_mse(y, y_ref)
                        if mse is not None:
                            fair[m][str(c)][str(tau)].append(float(mse))

                keff_obs[str(tau)]["n_participating"].append(float(len(chosen)))
                keff_obs[str(tau)]["k_eff"].append(float(np.median(list(k_eff_fed.values()))))
                lam_sas = lam_from_measure(k_eff_fed, KAPPA)
                keff_obs[str(tau)]["lambda"].append(float(np.median(list(lam_sas.values()))))

        # 汇总 P2
        rec2 = {"methods": {}, "paired_tests": {}}
        for m in methods:
            rec2["methods"][m] = {str(t): summarize(accum[m][str(t)]) for t in TAUS}
        for t in TAUS:
            rec2["paired_tests"][str(t)] = {}
            for a, b in [("sas_A", "hard"), ("sas_B", "hard"), ("sas_A", "sas_B"),
                         ("sas_B", "fixed_0.5_B"), ("sas_B", "client_count_B"),
                         ("sas_B", "trip_count_B")]:
                x, y = np.array(accum[a][str(t)]), np.array(accum[b][str(t)])
                if len(x) == len(y) and len(x) >= 5:
                    _w, p = st.wilcoxon(x, y)
                    rec2["paired_tests"][str(t)][f"{a}_vs_{b}"] = {
                        "mean_mse_diff_b_minus_a": float((y - x).mean()),
                        "wilcoxon_p": float(p), "n_pairs": int(len(x))}
        p2[name] = rec2

        # 汇总 P3（公平调参）
        rec3 = {"scale_median_full": scale, "by_method": {}}
        for m in ["trip_count", "client_count", "sas"]:
            rec3["by_method"][m] = {
                str(c): {str(t): summarize(fair[m][str(c)][str(t)]) for t in TAUS}
                for c in C_GRID}
        # 各方法在 c 网格上的 oracle 最优（公平上界参考）
        rec3["oracle_best_per_method"] = {}
        for t in TAUS:
            rec3["oracle_best_per_method"][str(t)] = {}
            for m in ["trip_count", "client_count", "sas"]:
                best = min(((c, fair[m][str(c)][str(t)]) for c in C_GRID),
                           key=lambda z: np.mean(z[1]) if z[1] else np.inf)
                rec3["oracle_best_per_method"][str(t)][m] = {
                    "best_c": best[0], "mse_mean": float(np.mean(best[1]))}
        p3[name] = rec3

        # 汇总 P4
        rec4 = {}
        for t in TAUS:
            dd = rec2["paired_tests"][str(t)].get("sas_A_vs_hard", {})
            rec4[str(t)] = {
                "n_participating_clients": float(np.mean(keff_obs[str(t)]["n_participating"])),
                "k_eff_tau_median": float(np.median(keff_obs[str(t)]["k_eff"])),
                "lambda_median": float(np.median(keff_obs[str(t)]["lambda"])),
                "delta_mse_sasA_vs_hard": dd.get("mean_mse_diff_b_minus_a"),
                "k_eff_full_min": float(min(k_eff_full.values())),
            }
        p4[name] = rec4

    out["parts"]["P2_protocol_A_vs_B"] = p2
    out["parts"]["P3_scale_matched_kappa"] = p3
    out["parts"]["P4_observed_keff_table"] = p4

    rp = HERE.parent / "results" / "cc_sas_v03_audit.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    # ---- 控制台摘要 ----
    print("=" * 96)
    print(" v0.3 审计整改核验（30 次配对抽样，κ=5，参考 C_H）")
    print("=" * 96)
    print("\n[P1 全参与确定性一致性核验]")
    for name, r in p1.items():
        print("  %-11s Hard MSE=%.3e (max|dev|=%.2e) | SAS MSE=%.4e (theory %.4e) "
              "| mean λ=%.3f" % (name, r["hard_mse_vs_C_H"], r["hard_max_abs_dev"],
                                 r["sas_mse_vs_C_H"], r["sas_theoretical_mse_check"],
                                 r["mean_lambda_full"]))
    print("\n[P2 Protocol A vs B: SAS MSE vs C_H]")
    for name, r in p2.items():
        print("  [%s]" % name)
        for t in TAUS:
            A = r["methods"]["sas_A"][str(t)]["mse_mean"]
            B = r["methods"]["sas_B"][str(t)]["mse_mean"]
            H = r["methods"]["hard"][str(t)]["mse_mean"]
            pt = r["paired_tests"][str(t)].get("sas_B_vs_hard", {})
            print("    τ=%-5s Hard=%.5f SAS-A=%.5f SAS-B=%.5f  (B vs Hard p=%.3g)"
                  % (t, H, A, B, pt.get("wilcoxon_p", float("nan"))))
    print("\n[P3 尺度匹配 κ：各方法 oracle 最优 MSE（τ 网格）]")
    for name, r in p3.items():
        print("  [%s] scale=%s" % (name, {k: round(v, 1) for k, v in r["scale_median_full"].items()}))
        for t in TAUS:
            b = r["oracle_best_per_method"][str(t)]
            print("    τ=%-5s %s" % (t, "  ".join(
                "%s=%.5f(c=%s)" % (m, b[m]["mse_mean"], b[m]["best_c"]) for m in b)))
    print("\n[P4 K_eff^(τ,r) 实测表]")
    for name, r in p4.items():
        for t in TAUS:
            q = r[str(t)]
            print("  %-11s τ=%-5s n_part=%3.0f  K_eff^full_min=%6.1f  K_eff^(τ,r)=%5.1f  λ=%.3f  ΔMSE=%+.2e"
                  % (name, t, q["n_participating_clients"], q["k_eff_full_min"],
                     q["k_eff_tau_median"], q["lambda_median"],
                     q["delta_mse_sasA_vs_hard"] or 0))
    print("\n写了:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
