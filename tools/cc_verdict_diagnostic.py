#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore | POST-VERDICT diagnostic decomposition of the K2 KILL (EN track).

PURPOSE
-------
Produce the paper's diagnostic table by decomposing WHY individual drivers
failed the frozen `diagnose_driver` criterion after dimension-wise tertile
discretization. This is an INTERPRETATION aid only.

DISCIPLINE (do not violate)
---------------------------
1. READ-ONLY on all frozen scripts/constants: imports nothing from
   a1_synthetic_validation / a1_real_diagnostic except the two EXISTING result
   JSONs. No verdict is recomputed; the decision table in
   CC_FEDSCORE_PREREG_20261216.md is already executed.
2. `DISPLAY_LEVERAGE_THRESHOLD` is a PRESENTATION cut for grouping, NOT a
   judgement constant, and NOT written back into any criterion.
3. Does NOT touch eco_* scripts/results, does NOT overwrite cc_support_killtest_full.json.
4. Category counts within the "rest" group are NON-EXCLUSIVE (a driver may
   violate several conditions); only `leverage_boom` vs `rest` is a partition.

Usage:
  python tools/cc_verdict_diagnostic.py [--out PATH]
Default out: results/cc_verdict_diagnostic.json
Dependencies: Python standard library only.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = ROOT / "results"
DISPLAY_LEVERAGE_THRESHOLD = 1e5  # presentation only; see DISCIPLINE 2

CC_JSON = RESULTS / "cc_support_killtest_full.json"
A1_JSON = RESULTS / "a1_real_diagnostic_full.json"
DIMS = ("grade", "congestion", "load")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_json(path):
    p = Path(path)
    if not p.exists():
        sys.stderr.write("ERROR: missing required result JSON: %s\n" % p)
        sys.exit(4)
    return json.loads(p.read_text(encoding="utf-8"))


def decompose(rec):
    """Partition failures into 'leverage_boom' vs 'rest'; count rest violations."""
    pd = rec["per_driver"]
    n = len(pd)
    n_pass = sum(1 for v in pd.values() if v["passed"])
    fails = [v for v in pd.values() if not v["passed"]]
    boom = [v for v in fails if v["leverage_max_d2"] > DISPLAY_LEVERAGE_THRESHOLD]
    rest = [v for v in fails if v["leverage_max_d2"] <= DISPLAY_LEVERAGE_THRESHOLD]
    return {
        "n_drivers": n,
        "n_pass": n_pass,
        "n_fail": len(fails),
        "pass_fraction_recomputed": round(n_pass / n, 4),
        "pass_fraction_reported": rec["pass_fraction"],
        "leverage_boom_partition": {
            "n": len(boom),
            "all_failed": True,  # by construction: boom is drawn only from failed drivers
            "w_median_zero": sum(1 for v in boom if v["w_median"] == 0.0),
            "min_d2": round(min([v["leverage_max_d2"] for v in boom]), 1) if boom else None,
            "max_d2": round(max([v["leverage_max_d2"] for v in boom]), 1) if boom else None,
            "driver_ids": sorted(
                [k for k, v in pd.items()
                 if not v["passed"] and v["leverage_max_d2"] > DISPLAY_LEVERAGE_THRESHOLD],
                key=lambda s: int(s)),
        },
        "rest_partition": {
            "n": len(rest),
            "counts_non_exclusive": {
                "ess_lt_100": sum(1 for v in rest if v["ess"] < 100),
                "gps_lt_0_60": sum(1 for v in rest if v["gps_coverage"] < 0.60),
                "support_lt_0_60": sum(1 for v in rest if v["support_coverage"] < 0.60),
                "w_median_zero": sum(1 for v in rest if v["w_median"] == 0.0),
            },
        },
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(RESULTS / "cc_verdict_diagnostic.json"))
    args = ap.parse_args()

    cc = load_json(CC_JSON)
    a1 = load_json(A1_JSON)
    if cc.get("mode") != "full":
        sys.stderr.write("ERROR: cc_support_killtest_full.json is not mode=full\n")
        sys.exit(5)

    k2 = cc["k2_individual_level"]
    out = {
        "artifact": "cc_verdict_diagnostic",
        "purpose": "post-verdict interpretation aid; does NOT recompute or alter any verdict",
        "sources": {
            "cc": {"path": str(CC_JSON), "sha256": sha256(CC_JSON)},
            "a1": {"path": str(A1_JSON), "sha256": sha256(A1_JSON)},
        },
        "verdict_restated": {
            "k1_verdict": cc["k1_verdict"],
            "k2_verdict": cc["k2_verdict"],
            "claim_level": cc["claim_level"],
            "n_drivers_evaluated": cc["n_drivers_evaluated"],
            "n_files": cc["n_files"],
        },
        "k1_summary": {
            n: {
                "bin_sizes": [b["n_trips"] for b in cc["k1_group_level"][n]["bins"]],
                "bin_drivers": [b["n_drivers"] for b in cc["k1_group_level"][n]["bins"]],
            } for n in DIMS
        },
        "k1_combination_sensitivity": cc["k1_group_level"]["combination_bins_sensitivity"],
        "k2_decomposition": {n: decompose(k2[n]) for n in DIMS},
        "boom_cross_dimension": {
            "note": "if the SAME drivers explode across dimensions, the failure is a discretization artefact rather than purely data-level",
            "identical_sets": None,
            "pairwise_jaccard": {},
            "n_common_all_dims": None,
        },
        "a1_comparison": {
            "a1_pass_fraction": a1["diagnostic"]["pass_fraction"],
            "a1_verdict": a1["diagnostic"]["verdict"],
            "k2_pass_fraction_range": [k2[n]["pass_fraction"] for n in DIMS],
            "note": "A1 on continuous z vs K2 on dimension-wise tertile-discretized z; discretization only partially improves overlap.",
        },
        "caveats": [
            "DISPLAY_LEVERAGE_THRESHOLD=1e5 is a presentation grouping cut, NOT a frozen criterion",
            "rest_partition counts are non-exclusive (one driver can violate several conditions)",
            "K2 KILL reflects BOTH data-level lack of cross-context support AND discretization-induced estimation artefacts (near-singular covariance after bin-centre replacement); do not attribute it to data alone",
            "no verdict, threshold, bin count or frozen constant was changed by this script",
        ],
    }

    sets = {n: set(out["k2_decomposition"][n]["leverage_boom_partition"]["driver_ids"])
            for n in DIMS}
    bd = out["boom_cross_dimension"]
    bd["identical_sets"] = bool(sets["grade"] == sets["congestion"] == sets["load"])
    for i, a in enumerate(DIMS):
        for b in DIMS[i + 1:]:
            u = sets[a] | sets[b]
            bd["pairwise_jaccard"]["%s__%s" % (a, b)] = (
                round(len(sets[a] & sets[b]) / len(u), 4) if u else None)
    bd["n_common_all_dims"] = len(sets["grade"] & sets["congestion"] & sets["load"])

    dest = Path(args.out)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 72)
    print(" CC-FedScore K2 KILL - POST-VERDICT DIAGNOSTIC DECOMPOSITION")
    print(" verdict restated: K1=%s K2=%s claim=%s" %
          (out["verdict_restated"]["k1_verdict"],
           out["verdict_restated"]["k2_verdict"],
           out["verdict_restated"]["claim_level"]))
    print("-" * 72)
    print("%-11s %5s %5s %7s | %6s | %5s %7s %7s %7s %7s" %
          ("dim", "n", "pass", "passfrac", "boom", "rest", "ess<100",
           "gps<.6", "sup<.6", "wmed=0"))
    for n in DIMS:
        d = out["k2_decomposition"][n]
        c = d["rest_partition"]["counts_non_exclusive"]
        print("%-11s %5d %5d %7.4f | %6d | %5d %7d %7d %7d %7d" %
              (n, d["n_drivers"], d["n_pass"], d["pass_fraction_recomputed"],
               d["leverage_boom_partition"]["n"], d["rest_partition"]["n"],
               c["ess_lt_100"], c["gps_lt_0_60"], c["support_lt_0_60"],
               c["w_median_zero"]))
    print("-" * 72)
    print("boom driver sets identical across dims = %s ; common to all 3 = %d ; jaccard = %s" %
          (bd["identical_sets"], bd["n_common_all_dims"], bd["pairwise_jaccard"]))
    print("A1 continuous-z pass_frac = %s ; K2 discretized range = %s" %
          (out["a1_comparison"]["a1_pass_fraction"],
           out["a1_comparison"]["k2_pass_fraction_range"]))
    print("NOTE: interpretation aid only; NOT a new verdict.")
    print("wrote: %s" % dest)
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
