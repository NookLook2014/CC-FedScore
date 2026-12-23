#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS P0-2 / review 5.10: powertrain-stratified re-evaluation of the
external energy association reported in Table VII.

Motivation
----------
energy_per_km is a distance-normalized battery-energy increment whose
magnitude is systematically stratified by powertrain type
(cf. results/audit_c2_by_powertrain.json). Pooling all vehicles into one
Spearman / fixed-effects / AUC computation can therefore mix physical
scales that are not comparable. This script repeats the *identical*
E-EXT metrics inside each powertrain stratum, where the energy unit is
homogeneous by construction.

Design
------
- Score definitions are rebuilt with the same code path and constants as
  tools/cc_tits_external.py (KAPPA=5, full participation, Protocol A).
- Truth = energy_per_km (NOT a score feature).
- Metrics per (stratum, scoring method): trip-level Spearman,
  vehicle-level Spearman on per-vehicle means, vehicle-fixed-effects
  beta on score with the three context covariates as controls, and
  trip-level AUC for rank agreement of the highest-energy decile.
- Strata: E0_ALL (pooled, for reference), ICE, HEV, PHEV, EV.
  Strata with fewer than 3 vehicles with finite energy are reported as
  "insufficient coverage" rather than silently dropped.

Read-only: does not modify cc_tits_external.json or any frozen artifact.
Output: results/cc_tits_external_powertrain.json

Usage: python tools/cc_tits_external_powertrain.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from cc_tits_external import within_fe_regression, auc_high_energy  # noqa: E402
from cc_sas_score import (  # noqa: E402
    load_data, bin_labels, stats_for_mask, params_from_acc,
    global_params, k_eff_per_bin, score_by_params,
)
from cc_sas_ablation import shrink_params, lam_from_measure  # noqa: E402
from cc_support_killtest import DIMS  # noqa: E402
import eco_common as C  # noqa: E402

KAPPA = 5.0
RESULTS = HERE.parent / "results"
METRICS = HERE.parent / "data" / "metrics"
STRATA = ["E0_ALL", "ICE", "HEV", "PHEV", "EV"]


def build_scores():
    """Same score definitions as cc_tits_external.main(), full participation."""
    X, Z, vids = load_data()
    d = X.shape[1]
    df = pd.read_csv(C.cache_dir() / "trip_metrics_full.csv")
    tpd = df.groupby("vid").size()
    keep = set(tpd[tpd >= C.MIN_TRIPS_PER_DRIVER].index.tolist())
    df = df[df["vid"].isin(keep)].reset_index(drop=True)
    X_raw = df[C.SCORE_FEATURES].to_numpy(dtype=float)
    X_aligned = np.nan_to_num(X_raw, nan=np.nanmedian(X_raw, axis=0))
    assert len(df) == len(X) and np.allclose(X_aligned, X, atol=1e-6), \
        "row alignment with load_data() failed"
    assert np.array_equal(df["vid"].to_numpy(), vids), "vehicle-id alignment failed"

    energy = df["energy_per_km"].to_numpy(dtype=float)
    g_p_full = global_params(X, d)
    w_full = g_p_full[2]
    score_defs = {}

    for dim, name in enumerate(DIMS):
        labels = bin_labels(Z, [dim])
        bins = sorted(set(labels.tolist()))
        cen_params = {}
        for b in bins:
            p = params_from_acc(stats_for_mask(X, labels == b), d)
            if p is not None:
                cen_params[int(b)] = p
        k_eff_full = k_eff_per_bin(vids, labels)
        lam_full = lam_from_measure(k_eff_full, KAPPA)
        score_defs[f"{name}__global"] = score_by_params(
            X, labels, {b: g_p_full for b in bins}, w_full)
        score_defs[f"{name}__hard"] = score_by_params(X, labels, cen_params, w_full)
        score_defs[f"{name}__sas"] = score_by_params(
            X, labels, shrink_params(cen_params, g_p_full, lam_full, w_full), w_full)
    return X, Z, vids, energy, score_defs


def main():
    X, Z, vids, energy, score_defs = build_scores()

    pt = pd.read_csv(METRICS / "vehicle_powertrain_map.csv")
    pmap = dict(zip(pt["VehId"].astype(int).tolist(), pt["powertrain"].tolist()))
    pt_arr = np.array([pmap.get(int(v), "UNKNOWN") for v in vids])
    unknown = int((pt_arr == "UNKNOWN").sum())
    assert unknown == 0, "unmapped vehicles: %d" % unknown

    m = np.isfinite(energy)
    out = {
        "artifact": "cc_tits_external_powertrain",
        "mode": "EXPLORATORY / TITS-EXTENSION (powertrain-stratified associational validity)",
        "source_script": "tools/cc_tits_external.py (identical score definitions and metrics)",
        "n_trips": int(len(X)), "n_clients": int(len(set(vids.tolist()))),
        "n_finite_energy": int(m.sum()),
        "truth": "energy_per_km (distance-normalized energy), NOT a score feature",
        "kappa": KAPPA,
        "stratification": "vehicle_powertrain_map.csv (VehId -> ICE/HEV/PHEV/EV)",
        "powertrain_counts_vehicles": {
            s: int(len(set(vids[(pt_arr == s)].tolist()))) if s != "E0_ALL"
            else int(len(set(vids.tolist()))) for s in STRATA},
        "strata": {},
    }

    for s in STRATA:
        sel = m & (pt_arr == s) if s != "E0_ALL" else m
        n_trips = int(sel.sum())
        n_veh = int(len(set(vids[sel].tolist())))
        entry = {"n_trips": n_trips, "n_vehicles": n_veh, "methods": {}}
        for tag, sc_all in score_defs.items():
            mm = sel & np.isfinite(sc_all)
            y = energy[mm]
            sc = sc_all[mm]
            g = vids[mm]
            zz = Z[mm]
            n_veh_m = int(len(set(g.tolist())))
            if n_veh_m < 3 or len(y) < 10:
                entry["methods"][tag] = {"n_trips": int(len(y)),
                                         "n_vehicles": n_veh_m,
                                         "note": "insufficient coverage"}
                continue
            rho, p_rho = st.spearmanr(sc, y)
            vdf = pd.DataFrame({"g": g, "s": sc, "e": y}).groupby("g").mean()
            rho_v, p_v = st.spearmanr(vdf["s"].to_numpy(), vdf["e"].to_numpy())
            fe = within_fe_regression(y, np.column_stack([sc, zz]), g)
            auc = auc_high_energy(sc, y)
            entry["methods"][tag] = {
                "n_trips": int(len(y)), "n_vehicles": n_veh_m,
                "spearman_trip": float(rho), "spearman_trip_p": float(p_rho),
                "spearman_vehicle": float(rho_v), "spearman_vehicle_p": float(p_v),
                "fe_beta_score": fe["beta_score"], "fe_p_score": fe["p_score"],
                "auc_top10pct_high_energy": auc,
            }
        out["strata"][s] = entry

    rp = RESULTS / "cc_tits_external_powertrain.json"
    rp.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 104)
    print(" Powertrain-stratified external association (truth = energy_per_km)")
    print("=" * 104)
    print(" %-9s %9s %8s | %-20s %8s %8s %9s %7s" %
          ("stratum", "n_trips", "n_veh", "method", "rho_trip", "rho_veh", "FE beta", "AUC"))
    for s, e in out["strata"].items():
        for tag, v in e["methods"].items():
            if "note" in v:
                print(" %-9s %9d %8d | %-20s  %s" %
                      (s, e["n_trips"], e["n_vehicles"], tag, v["note"]))
                continue
            print(" %-9s %9d %8d | %-20s %8.3f %8.3f %9.4f %7.3f" %
                  (s, v["n_trips"], v["n_vehicles"], tag,
                   v["spearman_trip"], v["spearman_vehicle"],
                   v["fe_beta_score"], v["auc_top10pct_high_energy"]))
        print("-" * 104)
    print("wrote:", rp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
