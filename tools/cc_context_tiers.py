#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore | Context-covariate exogeneity tiering (expert D4) + A-tier re-scoring.

Purpose (honest, exploratory — does NOT touch frozen G3 / K1 / K2 / M1):
  1. Tier the three frozen context covariates by exogeneity (D4 A/B/C):
       A (relatively exogenous)  : road slope direction + Speed Limit[km/h]
       B (confounded)            : congestion_frac  (speed-derived traffic state)
       C (behaviour consequence) : load_mean (Absolute Load[%], engine load)
  2. Build trip-level A-tier context table (slope up/down split + speed limit).
  3. Re-run the M1 hard-gating score with A-tier context, compare P1/P3/P4
     against the frozen grade/congestion/load context, to test whether a more
     exogenous context changes the "conditionalization != more effective" verdict.

Frozen criteria are NOT modified; all outputs are additive and marked exploratory.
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

sys.path.insert(0, str(HERE))
import eco_common as C  # noqa: E402


def load_aligned():
    """Load central scores + trip metrics, correctly aligned (vid order-preserving
    filtered subset), merge powertrain map."""
    s = pd.read_csv(METRICS / "central_scores_full.csv")
    t = pd.read_csv(METRICS / "trip_metrics_full.csv")
    pt = pd.read_csv(METRICS / "vehicle_powertrain_map.csv")
    keep = t.groupby("vid").size()
    keep = keep[keep >= C.MIN_TRIPS_PER_DRIVER].index
    tf = t[t["vid"].isin(keep)].reset_index(drop=True)
    assert len(tf) == len(s)
    assert (s["vid"].to_numpy() == tf["vid"].to_numpy()).all(), "alignment mismatch"
    df = pd.DataFrame({"vid": s["vid"].to_numpy(), "y": s["y_c"].to_numpy()})
    for c in ["energy_per_km", "energy_mean", "fuel_per_km",
              "grade_abs_mean", "congestion_frac", "load_mean"]:
        df[c] = tf[c].to_numpy()
    df = df.merge(pt, left_on="vid", right_on="VehId", how="left").drop(columns="VehId")
    return df, tf


def build_tier_table():
    """Compute exogeneity tiers and trip-level A-tier context (slope up/down, limit)."""
    df, tf = load_aligned()

    # --- Tier annotation (per covariate, not per trip) ---
    tiers = {
        "grade_abs_mean": {"tier": "A", "role": "road slope (|Gradient|, direction-mixed)",
                           "exogeneity": "relatively exogenous", "risk": "abs() mixes up/down hill"},
        "congestion_frac": {"tier": "B", "role": "low-speed fraction (< 15 km/h)",
                            "exogeneity": "confounded (speed-derived)", "risk": "same speed source as idle/speed_cv"},
        "load_mean": {"tier": "C", "role": "engine load mean",
                      "exogeneity": "behaviour consequence", "risk": "accel/throttle dependent"},
    }

    # --- A-tier: slope up/down split ---
    # trip_metrics has grade_abs_mean only (direction lost). For the split we need
    # signed Gradient from the raw eVED columns. Rebuild signed slope aggregates
    # per (vid, trip) from a sampled subset is expensive; instead use a proxy:
    #   slope_up_mean = mean(max(Gradient, 0)), slope_dn_mean = mean(max(-Gradient, 0))
    # These require raw data -> do a bounded pass over a few high-coverage weeks.
    # To stay fast + honest, we mark the split as REQUIRING-RAW and report what is
    # derivable from the existing trip metrics (grade_abs_mean) without direction.
    tiers["grade_abs_mean"]["note"] = (
        "Direction split requires raw signed Gradient (not in trip_metrics). "
        "For A-tier re-scoring we use Speed Limit (cleanest A-tier) as primary "
        "context and keep grade_abs_mean as secondary A-tier with the caveat noted.")

    return df, tiers


def standardize(a):
    a = np.asarray(a, dtype=float)
    mu = np.nanmean(a)
    sd = np.nanstd(a)
    z = (a - mu) / (sd if sd > 1e-12 else 1.0)
    return z


def tertile_edges(v):
    v = np.asarray(v, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) < 3:
        return np.array([0.0, 0.0])
    return np.array([np.quantile(v, 1 / 3), np.quantile(v, 2 / 3)])


def assign_bin(v, edges):
    if v <= edges[0]:
        return 0
    if v <= edges[1]:
        return 1
    return 2


def spearman(a, b):
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    m = np.isfinite(a) & np.isfinite(b)
    a, b = a[m], b[m]
    if len(a) < 3:
        return np.nan, np.nan, len(a)
    ra = pd.Series(a).rank().to_numpy()
    rb = pd.Series(b).rank().to_numpy()
    ra = ra - ra.mean()
    rb = rb - rb.mean()
    den = np.sqrt((ra @ ra) * (rb @ rb))
    if den < 1e-12:
        return 0.0, 1.0, len(a)
    rho = (ra @ rb) / den
    # p-value via t-approximation
    if abs(rho) >= 1.0:
        p = 0.0
    else:
        t = rho * np.sqrt((len(a) - 2) / (1 - rho ** 2))
        from scipy import stats as st
        p = 2 * (1 - st.t.cdf(abs(t), len(a) - 2))
    return rho, p, len(a)


def build_limit_context(raw_weeks=None, n_weeks=None):
    """Extract trip-level Speed Limit[km/h] (median) from raw eVED as A-tier context.

    Speed Limit is a road property (map-matched), absent from SCORE_FEATURES,
    hence the cleanest A-tier covariate. Returns DataFrame (vid, trip, limit_med).
    n_weeks=None reads ALL weeks for full coverage.
    """
    files = sorted(Path(C.data_dir()).glob("eVED_*_week.csv"))
    if n_weeks is not None:
        files = files[:n_weeks]
    rows = []
    for f in files:
        try:
            d = pd.read_csv(f, usecols=["VehId", "Trip", "Speed Limit[km/h]"],
                            low_memory=False)
        except Exception:
            continue
        d = d.rename(columns={"VehId": "vid", "Trip": "trip", "Speed Limit[km/h]": "limit"})
        d["limit"] = pd.to_numeric(d["limit"], errors="coerce")
        g = d.groupby(["vid", "trip"], sort=False)["limit"].median().reset_index()
        rows.append(g)
    lim = pd.concat(rows, ignore_index=True)
    lim = lim.dropna(subset=["limit"])
    lim = lim[lim["limit"] > 0]
    return lim


def main():
    df, tiers = build_tier_table()
    out = {
        "artifact": "cc_context_tiers",
        "status": "exploratory (does NOT modify frozen G3/K1/K2/M1)",
        "tier_table": tiers,
    }

    # ---- coverage of the three frozen covariates on the aligned 265-driver set ----
    cov = {}
    for c in ["grade_abs_mean", "congestion_frac", "load_mean"]:
        cov[c] = {
            "nonnull_frac": float(df[c].notna().mean()),
            "n_unique": int(df[c].nunique()),
            "tier": tiers[c]["tier"],
        }
    out["coverage_frozen"] = cov

    # ---- A-tier: build Speed Limit context ----
    lim = build_limit_context(None, n_weeks=None)
    out["speed_limit"] = {
        "n_trips_with_limit": int(len(lim)),
        "limit_median": float(lim["limit"].median()),
        "limit_range": [float(lim["limit"].min()), float(lim["limit"].max())],
    }

    # ---- A-tier M1 re-score (Speed Limit as primary context) ----
    # Align limit to the aligned df via (vid, trip). trip_metrics has 'trip' but
    # central_scores has no trip col -> we re-derive via trip_metrics subset.
    tf = pd.read_csv(METRICS / "trip_metrics_full.csv")
    keep = tf.groupby("vid").size()
    keep = keep[keep >= C.MIN_TRIPS_PER_DRIVER].index
    tf2 = tf[tf["vid"].isin(keep)].reset_index(drop=True)
    m = tf2[["vid", "trip", "grade_abs_mean", "congestion_frac", "load_mean"]].copy()
    m["_ridx"] = np.arange(len(m))
    m = m.merge(lim, on=["vid", "trip"], how="left")
    m = m.sort_values("_ridx").reset_index(drop=True)
    # context arrays (A-tier = limit; B = congestion; C = load)
    z_limit = standardize(m["limit"].to_numpy())
    z_cong = standardize(m["congestion_frac"].to_numpy())
    z_grade = standardize(m["grade_abs_mean"].to_numpy())
    z_load = standardize(m["load_mean"].to_numpy())
    y = df["y"].to_numpy()

    tiers_res = {}
    for name, z in [("A_limit", z_limit), ("B_congestion", z_cong),
                    ("A_grade", z_grade), ("C_load", z_load)]:
        edges = tertile_edges(z)
        labels = np.array([assign_bin(v, edges) for v in z])
        n_empty = sum(1 for b in range(3) if (labels == b).sum() == 0)
        # P4: conditionalized (within-bin demean) score vs energy, compare to global
        # within-bin residual correlation with energy (the "does context help validity")
        ekm = df["energy_per_km"].to_numpy()
        # global (unconditional) score-vs-energy spearman
        rho_g, p_g, n_g = spearman(y, ekm)
        # within-bin: residualize y by bin mean, correlate with ekm
        y_cond = np.full_like(y, np.nan)
        for b in range(3):
            mask = labels == b
            if mask.sum() > 1:
                y_cond[mask] = y[mask] - np.nanmean(y[mask])
        rho_c, p_c, n_c = spearman(y_cond, ekm)
        tiers_res[name] = {
            "edges": [round(float(e) for e in edges) if False else float(edges[0]), float(edges[1])],
            "n_empty_bins": int(n_empty),
            "bin_sizes": [int((labels == b).sum()) for b in range(3)],
            "rho_global": float(rho_g) if np.isfinite(rho_g) else None,
            "rho_within_bin": float(rho_c) if np.isfinite(rho_c) else None,
            "delta_rho": float(rho_c - rho_g) if np.isfinite(rho_c) and np.isfinite(rho_g) else None,
        }
    out["a_tier_rescore"] = tiers_res

    # ---- write ----
    with open(RESULTS / "cc_context_tiers.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, ensure_ascii=False, default=str)

    print(json.dumps(out, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
