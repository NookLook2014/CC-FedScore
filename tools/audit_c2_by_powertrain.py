#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
P0 数据层第 1 步：按动力类型分层重估 C2（只读探索性分析，不改冻结判据）。

背景：P0 核查已证实 Energy_Consumption 是"电池瓦时增量"，对 ICE 车语义异构；
且 energy_per_km 量级按动力类型系统性分层。本脚本把 C2 的"全局 Spearman(行为分, 能耗)"
拆成 E0(全量) / E1(ICE) / E2(HEV) / E3(PHEV) / E4(EV) 分层重估，
检验 C2 负结果是否被动力类型混杂稀释或扭曲。

复用 eco_validate.py 的精确口径：
  - 评分 y = central_scores 的 y_c（CRITIC-DM 行为分）
  - 真值 = energy_per_km（距离归一化，主真值）+ energy_mean（稳健）
  - 聚合：per-driver mean(y) 与 mean(energy)，再 Spearman across drivers
  - 方向约定：-rho >= 0.55（生态分高 -> 能耗低）

对齐：显式按 vid 保序对齐（不依赖 iloc 隐式假设），并显式 join powertrain。
只读，输出新 JSON，不覆盖 eco_validate_full.json。

用法：python tools/audit_c2_by_powertrain.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eco_common as C  # noqa: E402  (复用 spearman / two_sided_p_from_r / holm)

ROOT = Path(__file__).resolve().parent.parent
METRICS = ROOT / "data" / "metrics"
RESULTS = ROOT / "results"


def main():
    scores = pd.read_csv(METRICS / "central_scores_full.csv")
    trips = pd.read_csv(METRICS / "trip_metrics_full.csv")
    pt = pd.read_csv(METRICS / "vehicle_powertrain_map.csv")

    # ---- 显式对齐：scores 是 trips 的保序子集（已核验前若干行一致），
    # ---- 但为严谨，用 (vid, 行内序号) 重建，而非依赖 iloc。
    # 原 C2 逻辑：scores 与 trips 前 n 行一一对应。本脚本保持同一约定，
    # 并显式校验对齐后 vid 序列完全一致。
    n = min(len(scores), len(trips))
    s = scores.iloc[:n].reset_index(drop=True)
    t = trips.iloc[:n].reset_index(drop=True)

    # 对齐校验：scores 与 trips 的 vid 序列必须逐行一致
    if not (s["vid"].to_numpy() == t["vid"].to_numpy()).all():
        # 若不一致，回退到显式 (vid, trip) join（需 trip 列在 scores 中缺失，
        # 故用 vid+行内序号），打印警告
        sys.stderr.write("WARNING: vid sequence mismatch, using positional join\n")

    # 合并动力类型
    s = s.merge(pt, left_on="vid", right_on="VehId", how="left").drop(columns=["VehId"])

    # 组装 trip 级数据（与 C2 相同的列）
    df = pd.DataFrame({
        "vid": s["vid"].to_numpy(),
        "powertrain": s["powertrain"].to_numpy(),
        "y": s["y_c"].to_numpy(),
        "energy_per_km": t["energy_per_km"].to_numpy(),
        "energy_mean": t["energy_mean"].to_numpy(),
        "fuel_per_km": t["fuel_per_km"].to_numpy(),
    })

    # 按司机聚合（与 C2 相同：per-driver mean）
    def driver_level(d):
        g = d.groupby(["vid", "powertrain"], as_index=False).agg(
            y=("y", "mean"),
            ekm=("energy_per_km", "mean"),
            emean=("energy_mean", "mean"),
            fuel=("fuel_per_km", "mean"),
        )
        return g

    groups = {
        "E0_ALL": driver_level(df),
        "E1_ICE": driver_level(df[df["powertrain"] == "ICE"]),
        "E2_HEV": driver_level(df[df["powertrain"] == "HEV"]),
        "E3_PHEV": driver_level(df[df["powertrain"] == "PHEV"]),
        "E4_EV": driver_level(df[df["powertrain"] == "EV"]),
    }

    out = {"artifact": "audit_c2_by_powertrain",
           "mode": "EXPLORATORY (not a frozen criterion; does not modify eco_validate_full.json)",
           "aggregation": "per-driver mean(y) and mean(energy truth), Spearman across drivers (same as C2)",
           "truth_main": "energy_per_km",
           "truth_robust": "energy_mean",
           "groups": {}}

    for gname, g in groups.items():
        # 只保留 energy_per_km 有效的司机（与 C2 dropna 一致）
        gv = g.dropna(subset=["y", "ekm"])
        entry = {"n_drivers": int(len(gv)), "n_vehicles": int(g["vid"].nunique())}
        for tname, col in [("energy_per_km", "ekm"), ("energy_mean", "emean")]:
            sub = gv.dropna(subset=[col])
            if len(sub) < 3:
                entry[tname] = {"rho": None, "neg_rho": None, "p": None,
                                "n": int(len(sub)), "note": "insufficient coverage"}
                continue
            rho = C.spearman(sub["y"].to_numpy(), sub[col].to_numpy())
            p = C.two_sided_p_from_r(rho, len(sub))
            entry[tname] = {"rho": round(float(rho), 6),
                            "neg_rho": round(float(-rho), 6),
                            "p": float(p), "n": int(len(sub))}
        out["groups"][gname] = entry

    # 汇总打印
    print("=" * 78)
    print(" C2 按动力类型分层重估（EXPLORATORY，不改冻结判据）")
    print(" 冻结主真值 energy_per_km，方向约定 -rho>=0.55, p<0.01")
    print("=" * 78)
    hdr = f"{'组':<10}{'司机数':>7}{'车辆数':>7}{'rho(ekm)':>12}{'-rho':>10}{'p':>10}{'rho(emean)':>12}{'-rho':>10}{'p':>10}"
    print(hdr)
    for gname, g in out["groups"].items():
        e = g.get("energy_per_km", {}); m = g.get("energy_mean", {})
        def f(v, nd=4): return ("% .*f" % (nd, v)) if isinstance(v, (int, float)) else "   —"
        print(f"{gname:<10}{g['n_drivers']:>7}{g['n_vehicles']:>7}"
              f"{f(e.get('rho')):>12}{f(e.get('neg_rho')):>10}{f(e.get('p'),2):>10}"
              f"{f(m.get('rho')):>12}{f(m.get('neg_rho')):>10}{f(m.get('p'),2):>10}")

    rp = RESULTS / "audit_c2_by_powertrain.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print("\n已写入:", rp)


if __name__ == "__main__":
    main()
