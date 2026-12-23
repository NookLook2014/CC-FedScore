#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore | Slope direction split (exploratory, additive — does NOT modify frozen
grade_abs_mean).

Extract signed slope aggregates per (vid, trip):
  - grade_up_mean = mean(max(Gradient, 0))   (uphill)
  - grade_dn_mean = mean(max(-Gradient, 0))  (downhill)

These complement the frozen grade_abs_mean (|Gradient| mean) which mixes direction.
Output: data/metrics/trip_slope_direction.csv (NEW file; original trip_metrics untouched).

Also reports sparsity so we can honestly judge whether the directional split is usable
as a context covariate (P2 enhancement, not a frozen-criteria change).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
METRICS = REPO / "data" / "metrics"
RESULTS = REPO / "results"
DATA = REPO / "data" / "eved"


def main():
    files = sorted(DATA.glob("eVED_*_week.csv"))
    rows = []
    for f in files:
        try:
            d = pd.read_csv(f, usecols=["VehId", "Trip", "Gradient"], low_memory=False)
        except Exception as e:
            print("skip", f.name, e)
            continue
        d = d.rename(columns={"VehId": "vid", "Trip": "trip", "Gradient": "g"})
        d["g"] = pd.to_numeric(d["g"], errors="coerce")
        d["g_up"] = d["g"].clip(lower=0.0)
        d["g_dn"] = (-d["g"]).clip(lower=0.0)
        g = d.groupby(["vid", "trip"], sort=False).agg(
            grade_up_mean=("g_up", "mean"),
            grade_dn_mean=("g_dn", "mean"),
            grade_signed_mean=("g", "mean"),
        ).reset_index()
        rows.append(g)

    out = pd.concat(rows, ignore_index=True)
    out = out.sort_values(["vid", "trip"]).reset_index(drop=True)
    out.to_csv(METRICS / "trip_slope_direction.csv", index=False)

    # ---- sparsity report ----
    n = len(out)
    rep = {
        "artifact": "slope_direction_split",
        "status": "exploratory (additive; frozen grade_abs_mean unchanged)",
        "n_trips": int(n),
        "covariates": {
            "grade_up_mean": {
                "nonzero_frac": float((out["grade_up_mean"] > 0).mean()),
                "nonnull_frac": float(out["grade_up_mean"].notna().mean()),
                "median_nonzero": float(out.loc[out["grade_up_mean"] > 0, "grade_up_mean"].median())
                if (out["grade_up_mean"] > 0).any() else None,
            },
            "grade_dn_mean": {
                "nonzero_frac": float((out["grade_dn_mean"] > 0).mean()),
                "nonnull_frac": float(out["grade_dn_mean"].notna().mean()),
                "median_nonzero": float(out.loc[out["grade_dn_mean"] > 0, "grade_dn_mean"].median())
                if (out["grade_dn_mean"] > 0).any() else None,
            },
            "grade_signed_mean": {
                "nonnull_frac": float(out["grade_signed_mean"].notna().mean()),
                "pos_frac": float((out["grade_signed_mean"] > 0).mean()),
                "neg_frac": float((out["grade_signed_mean"] < 0).mean()),
                "zero_frac": float((out["grade_signed_mean"] == 0).mean()),
            },
        },
    }
    with open(RESULTS / "cc_slope_direction.json", "w", encoding="utf-8") as f:
        json.dump(rep, f, indent=2, ensure_ascii=False)

    print(json.dumps(rep, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
