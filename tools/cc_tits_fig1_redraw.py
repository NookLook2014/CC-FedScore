#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS P1 / review 7.1: redraw Figure 1 (fig2_sas_participation.pdf) for
legibility at final IEEE two-column width.

Changes versus the previous rendering (cc_make_figures.fig2):
  1. Physical figure size matched to the final placement width
     (figsize 6.4 x 2.35 in, included at 0.90\\textwidth), so the 8 pt
     fonts are NOT scaled down by ~0.6 as before.
  2. y axis rescaled to MSE (x 10^-4), consistent with all tables;
     no more 0.00xxx tick labels.
  3. Distinct marker shapes in addition to distinct line styles, so the
     four estimators remain distinguishable in greyscale print.
  4. In-figure suptitle removed (it duplicated the LaTeX caption).

Data source: results/cc_sas_ablation.json (unchanged).
Usage: python tools/cc_tits_fig1_redraw.py [figs_dir]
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

_argv = sys.argv[1:]
FIGS = Path(_argv[0]) if _argv else None
if FIGS is None:
    _cands = [
        ROOT / "paper_en" / "latex" / "figs",
        ROOT.parent / "vibe_research" / "ccfa-workfiles" /
        "federated-driving-score-20261216" / "paper_en" / "latex" / "figs",
        Path("/mnt/d/vibe_research/ccfa-workfiles/federated-driving-score-20261216/paper_en/latex/figs"),
    ]
    FIGS = next((c for c in _cands if c.exists()), _cands[0])
FIGS.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "pdf.fonttype": 42,
    "font.size": 8,
    "axes.labelsize": 8.5,
    "axes.titlesize": 9,
    "legend.fontsize": 7.2,
    "xtick.labelsize": 7.5,
    "ytick.labelsize": 7.5,
    "savefig.bbox": "tight",
})

DIM_LABEL = {"grade": "Grade", "congestion": "Congestion", "load": "Engine load"}
# (color, linestyle, marker, label)
METHOD_STYLE = {
    "hard": ("#d62728", "-", "o", "Hard ($\\lambda=1$)"),
    "global": ("#7f7f7f", "--", "s", "Global ($\\lambda=0$)"),
    "fixed_0.5": ("#2ca02c", "-.", "D", "Fixed $\\lambda=0.5$"),
    "sas": ("#1f77b4", "-", "^", "SAS"),
}
TAUS = [0.05, 0.1, 0.2, 0.5]


def main():
    d = json.loads((RESULTS / "cc_sas_ablation.json").read_text(encoding="utf-8"))
    xpos = np.arange(len(TAUS))
    fig, axes = plt.subplots(1, 3, figsize=(6.4, 2.35), sharex=True, sharey=False)
    for ax, (name, rec) in zip(axes, d["results"].items()):
        for m, (color, ls, mk, label) in METHOD_STYLE.items():
            means, lo, hi = [], [], []
            for t in TAUS:
                v = rec["methods"][m][str(t)]
                means.append(v["mse_mean"] * 1e4 if v["mse_mean"] is not None else np.nan)
                ci = v["mse_ci95"]
                lo.append(ci[0] * 1e4 if ci else np.nan)
                hi.append(ci[1] * 1e4 if ci else np.nan)
            means = np.array(means); lo = np.array(lo); hi = np.array(hi)
            yerr = [np.maximum(0.0, means - lo), np.maximum(0.0, hi - means)]
            ax.errorbar(xpos, means, yerr=yerr, color=color, ls=ls,
                        marker=mk, ms=3.5, lw=1.2, capsize=2,
                        elinewidth=0.8, label=label)
        ax.set_title(DIM_LABEL.get(name, name))
        ax.set_xticks(xpos)
        ax.set_xticklabels(["%.2f" % t for t in TAUS])
        ax.set_xlabel("Client participation $\\tau$")
        ax.grid(True, alpha=0.3, lw=0.5)
        ax.tick_params(axis="both", which="major", length=2.5)
    axes[0].set_ylabel("MSE vs $C_H$ ($\\times10^{-4}$)")
    axes[0].legend(loc="upper right", frameon=True, framealpha=0.85,
                   edgecolor="0.8", handlelength=2.4, borderpad=0.3)
    fig.subplots_adjust(left=0.095, right=0.985, bottom=0.20, top=0.90, wspace=0.34)
    out = FIGS / "fig2_sas_participation.pdf"
    fig.savefig(out, dpi=300)
    plt.close(fig)
    print("wrote:", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
