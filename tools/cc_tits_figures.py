#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS revision: (1) redesigned support-gain figure; (2) LaTeX-ready table values.

Fig. 2 redesign (external review P1-7): one point per (context, round, bin),
x = CURRENT-round K_eff (not the full-fleet minimum), y = per-bin Delta MSE
(hard minus SAS), colour = descriptive conditional-global discrepancy;
grouped means with +/- 1 SD over current-K_eff quintiles.

Also aggregates the generalization JSONs into a single table-ready artifact.
"""
import json
import sys
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
RESULTS = ROOT / "results"
# The LaTeX tree lives outside the code repository; accept --figs or probe
# candidates (no single hard-coded mount point as the only option).
_argv = sys.argv[1:]
FIGS = Path(_argv[0]) if _argv else None
if FIGS is None:
    _cands = [
        ROOT / "paper_en" / "latex" / "figs",
        ROOT.parent / "vibe_research" / "ccfa-workfiles" /
        "federated-driving-score-20261216" / "paper_en" / "latex" / "figs",
        Path("/mnt/d/vibe_research/ccfa-workfiles/federated-driving-score-20261216/paper_en/latex/figs"),
        Path("D:/vibe_research/ccfa-workfiles/federated-driving-score-20261216/paper_en/latex/figs"),
    ]
    FIGS = next((c for c in _cands if c.exists()), _cands[0])
FIGS.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "pdf.fonttype": 42,
    "font.size": 7.5,
    "axes.labelsize": 8,
    "axes.titlesize": 8.5,
    "legend.fontsize": 7,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
})

CONTEXTS = ["grade", "congestion", "load"]


def make_figure():
    d = json.loads((RESULTS / "cc_tits_supportgain.json").read_text(encoding="utf-8"))
    recs = d["records"]
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.15), sharey=False)
    for ax, ctx in zip(axes, CONTEXTS):
        r = [q for q in recs if q["context"] == ctx]
        x = np.array([q["k_eff_round"] for q in r])
        y = np.array([q["delta_mse_hard_minus_sas"] for q in r]) * 1e4
        c = np.array([q["discrepancy_full"] for q in r])
        sc = ax.scatter(x, y, c=c, cmap="viridis", s=7, alpha=0.35,
                        edgecolors="none", vmin=0.0, vmax=0.55)
        ax.axhline(0.0, color="0.45", lw=0.7, ls="--")
        # grouped means over current-round K_eff quintiles
        qs = np.quantile(x, [0, 0.2, 0.4, 0.6, 0.8, 1.0])
        gx, gy, ge = [], [], []
        for i in range(5):
            lo, hi = qs[i], qs[i + 1]
            m = (x >= lo) & (x <= hi) if i == 4 else (x >= lo) & (x < hi)
            if m.sum() >= 3:
                gx.append(float(np.mean(x[m])))
                gy.append(float(np.mean(y[m])))
                ge.append(float(np.std(y[m])))
        ax.errorbar(gx, gy, yerr=ge, color="crimson", fmt="-o", ms=3,
                    lw=1.1, capsize=2, label="binned mean $\\pm$ SD")
        ax.set_title(ctx)
        ax.set_xlabel("current-round $K_{\\mathrm{eff},b}$")
        ax.grid(alpha=0.25, lw=0.4)
    axes[0].set_ylabel("$\\Delta$MSE (hard $-$ SAS) $\\times 10^4$")
    axes[0].legend(loc="upper right", frameon=False)
    cb = fig.colorbar(sc, ax=axes.ravel().tolist(), fraction=0.02, pad=0.015)
    cb.set_label("conditional–global discrepancy", fontsize=7)
    cb.ax.tick_params(labelsize=6.5)
    fig.subplots_adjust(left=0.085, right=0.93, bottom=0.19, top=0.88, wspace=0.30)
    out = FIGS / "fig3_support_gain.pdf"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out


def aggregate_tables():
    g = json.loads((RESULTS / "cc_sas_generalization.json").read_text(encoding="utf-8"))
    p = json.loads((RESULTS / "cc_sas_generalization_partial.json").read_text(encoding="utf-8"))
    tab = {"artifact": "cc_tits_tables", "generalization": {}, "partial": {}}

    # T1a cross-vehicle: mean over folds
    for f in g["results"]["T1a_cross_vehicle"]["folds"]:
        name = f["name"]
        vals = {m: [] for m in ["hard", "global", "sas"]}
        for pf in f["per_fold"]:
            for m in vals:
                v = pf.get("methods", {}).get(m, {}).get("mse")
                if v is None:
                    v = pf.get(m, {}).get("mse") if isinstance(pf.get(m), dict) else None
                if v is not None:
                    vals[m].append(v)
        tab["generalization"][f"cross_vehicle_{name}"] = {
            m: {"mse_x1e4": float(np.mean(v) * 1e4), "n_folds": len(v)}
            for m, v in vals.items() if v}
    # T1b cross-time
    for f in g["results"]["T1b_cross_time"]["folds"]:
        tab["generalization"][f"cross_time_{f['name']}"] = {
            m: {"mse_x1e4": float(v["mse"] * 1e4), "n_folds": 1}
            for m, v in f["methods"].items()}

    # D2a cross-vehicle x partial: mean over folds
    for f in p["results"]["D2a_cross_vehicle_partial"]["folds"]:
        name = f["name"]
        for t in ["0.05", "0.1", "0.2", "0.5"]:
            vals = {m: [] for m in ["hard", "global", "sas"]}
            for pf in f["per_fold"]:
                for m in vals:
                    v = pf["tau_results"][t][m]["mse_mean"]
                    if v is not None:
                        vals[m].append(v)
            tab["partial"][f"cross_vehicle_{name}_tau{t}"] = {
                m: {"mse_x1e4": float(np.mean(v) * 1e4), "n_folds": len(v)}
                for m, v in vals.items() if v}
    # D2b cross-time x partial
    for f in p["results"]["D2b_cross_time_partial"]["folds"]:
        for t in ["0.05", "0.1", "0.2", "0.5"]:
            tab["partial"][f"cross_time_{f['name']}_tau{t}"] = {
                m: {"mse_x1e4": float(f["tau_results"][t][m]["mse_mean"] * 1e4),
                    "n_folds": 1}
                for m in ["hard", "global", "sas"]}

    out = RESULTS / "cc_tits_tables.json"
    out.write_text(json.dumps(tab, indent=2, ensure_ascii=False), encoding="utf-8")
    return out, tab


def main():
    f = make_figure()
    t, tab = aggregate_tables()
    print("figure:", f)
    print("tables:", t)
    print("\n--- generalization (MSE x1e4) ---")
    for k, v in tab["generalization"].items():
        print(" %-34s %s" % (k, {m: round(q["mse_x1e4"], 3) for m, q in v.items()}))
    print("\n--- partial, tau=0.05 (MSE x1e4) ---")
    for k, v in tab["partial"].items():
        if k.endswith("tau0.05"):
            print(" %-44s %s" % (k, {m: round(q["mse_x1e4"], 3) for m, q in v.items()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
