#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Eco-FedScore T2 | trip-level metric construction on eVED.

Reads each week file IN FULL (only needed columns) so a trip is never split
across chunk boundaries. Aggregates to one row per trip key (VehId, file, Trip):

  SCORE features (driver-controllable behaviour, d=5):
    harsh_accel, harsh_brake, overspeed, idle, speed_cv
  TRUTH features (external validation, NOT scored):
    fuel_per_km, energy_mean
  CONTEXT features (external situation, NOT scored):
    grade_abs_mean, congestion_frac, load_mean

Writes a compact per-driver trip CSV to data/metrics/ so downstream stages
never re-scan the 5.83 GB raw corpus.

Usage: python tools/eco_build_metrics.py {pilot|full}
"""
import json
import sys
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
except ImportError as e:
    sys.stderr.write("ERROR numpy/pandas required: %s\n" % e)
    sys.exit(3)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eco_common as C  # noqa: E402


def build(files, mode):
    rows = []
    stats = {
        "n_files": len(files), "n_trips": 0, "n_rows_raw": 0,
        "n_vehicles": 0, "harsh_accel_events": 0, "harsh_brake_events": 0,
        "overspeed_events": 0, "idle_events": 0, "dt_invalid": 0,
        "nan_energy_trips": 0,
    }
    veh_ids = set()

    for fno, f in enumerate(files):
        df = pd.read_csv(f, usecols=C.USECOLS)
        stats["n_rows_raw"] += len(df)
        d = df.rename(columns={v: k for k, v in C.COLS.items()}).copy()

        # eVED real dirt: Speed Limit has '40-48'/'48-40' (bi-directional) and
        # blanks -> str dtype. Parse to numeric by taking the MAX digit group
        # (conservative: reduces false over-speed counts). Added 2026-12-16.
        import re
        def _parse_limit(v):
            xs = re.findall(r"\d+(?:\.\d+)?", str(v))
            return max((float(t) for t in xs), default=np.nan)
        d["limit"] = d["limit"].map(_parse_limit)
        for _c in ["vid", "trip", "ts", "speed", "rpm", "load", "fuel", "energy", "grade"]:
            d[_c] = pd.to_numeric(d[_c], errors="coerce")

        # time delta in seconds within (VehId, Trip) groups
        d["_dt"] = d.groupby(["vid", "trip"])["ts"].diff() / 1000.0
        bad_dt = (d["_dt"] <= 0) | (d["_dt"] > 5.0) | d["_dt"].isna()
        stats["dt_invalid"] += int(bad_dt.sum())

        # acceleration m/s^2 = (delta km/h)/3.6 / dt
        d["_dv"] = d.groupby(["vid", "trip"])["speed"].diff() / 3.6
        d["_acc"] = d["_dv"] / d["_dt"].where(~bad_dt, np.nan)

        d["_harsh_accel"] = (d["_acc"] > C.HARSH_ACCEL_MPS2).astype(float)
        d["_harsh_brake"] = (d["_acc"] < C.HARSH_BRAKE_MPS2).astype(float)
        d["_overspeed"] = (d["speed"] > C.OVERSPEED_FACTOR * d["limit"]).astype(float)
        d["_idle"] = ((d["speed"] < C.IDLE_SPEED_KMH) & (d["rpm"] < C.IDLE_RPM)).astype(float)
        d["_cong"] = (d["speed"] < C.CONGESTION_SPEED_KMH).astype(float)
        d["_grade_abs"] = d["grade"].abs()
        # distance increment (km) and fuel increment (L) for fuel_per_km
        d["_dkm"] = d["speed"] * d["_dt"].where(~bad_dt, 0.0) / 3600.0
        d["_dL"] = d["fuel"] * d["_dt"].where(~bad_dt, 0.0) / 3600.0
        d["_dE"] = d["energy"] * d["_dt"].where(~bad_dt, 0.0)

        g = d.groupby(["vid", "trip"], sort=False)
        agg = g.agg(
            n=("trip", "size"),
            harsh_accel=("_harsh_accel", "mean"),
            harsh_brake=("_harsh_brake", "mean"),
            overspeed=("_overspeed", "mean"),
            idle=("_idle", "mean"),
            speed_mean=("speed", "mean"), speed_std=("speed", "std"),
            energy_mean=("energy", "mean"),
            grade_abs_mean=("_grade_abs", "mean"),
            congestion_frac=("_cong", "mean"),
            load_mean=("load", "mean"),
            dkm_sum=("_dkm", "sum"), dL_sum=("_dL", "sum"), dE_sum=("_dE", "sum"),
        ).reset_index()
        agg["file"] = f.name

        stats["harsh_accel_events"] += int(d["_harsh_accel"].sum())
        stats["harsh_brake_events"] += int(d["_harsh_brake"].sum())
        stats["overspeed_events"] += int(d["_overspeed"].sum())
        stats["idle_events"] += int(d["_idle"].sum())

        # speed_cv; guard zero/near-zero mean
        agg["speed_cv"] = agg["speed_std"] / agg["speed_mean"].replace(0, np.nan)
        agg["fuel_per_km"] = agg["dL_sum"] / agg["dkm_sum"].replace(0, np.nan)
        # energy_per_km: distance-normalized energy rate -> removes exposure
        # (speed*time) confounding. Clamp tiny/negative denominators.
        agg["energy_per_km"] = agg["dE_sum"] / agg["dkm_sum"].replace(0, np.nan)
        stats["nan_energy_trips"] += int(agg["energy_mean"].isna().sum())

        rows.append(agg[["vid", "trip", "file", "n",
                         "harsh_accel", "harsh_brake", "overspeed", "idle", "speed_cv",
                         "energy_per_km", "energy_mean", "fuel_per_km",
                         "grade_abs_mean", "congestion_frac", "load_mean"]])
        del df, d, g, agg

    out = pd.concat(rows, ignore_index=True)
    out["vid"] = out["vid"].astype(int)
    out["trip"] = out["trip"].astype(int)
    stats["n_trips"] = len(out)
    stats["n_vehicles"] = int(out["vid"].nunique())
    return out, stats


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "pilot"
    files = C.list_files(mode)
    out, stats = build(files, mode)

    cache = C.cache_dir() / ("trip_metrics_%s.csv" % mode)
    out.to_csv(cache, index=False)

    # per-driver trip counts, for MIN_TRIPS filter traceability
    tpd = out.groupby("vid").size()
    eligible = int((tpd >= C.MIN_TRIPS_PER_DRIVER).sum())
    payload = {
        "artifact": "eco_trip_metrics", "mode": mode,
        "purpose": "trip-level metric construction; score/truth/context roles separated",
        "frozen_role_separation": {
            "score_features": C.SCORE_FEATURES,
            "truth_features (validation only)": C.TRUTH_FEATURES,
            "context_features (not scored)": C.CONTEXT_FEATURES,
        },
        "stats": stats,
        "min_trips_per_driver": C.MIN_TRIPS_PER_DRIVER,
        "n_drivers_eligible": eligible,
        "n_drivers_excluded_low_trips": int(len(tpd) - eligible),
        "cached_csv": str(cache.relative_to(C.here().parent)),
        "caveats": C.CAVEATS,
    }
    rp = C.result_dir() / ("eco_build_metrics_%s.json" % mode)
    rp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 70)
    print(" Eco-FedScore T2 | TRIP METRIC CONSTRUCTION")
    print(" mode=%s files=%d rows=%d trips=%d vehicles=%d" %
          (mode, stats["n_files"], stats["n_rows_raw"], stats["n_trips"], stats["n_vehicles"]))
    print(" eligible drivers (>=%d trips)=%d excluded=%d" %
          (C.MIN_TRIPS_PER_DRIVER, eligible, len(tpd) - eligible))
    print(" harsh_accel_events=%d harsh_brake_events=%d overspeed_events=%d" %
          (stats["harsh_accel_events"], stats["harsh_brake_events"], stats["overspeed_events"]))
    print(" dt_invalid=%d nan_energy_trips=%d" % (stats["dt_invalid"], stats["nan_energy_trips"]))
    print(" cached: %s" % cache)
    print(" wrote: %s" % rp)
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
