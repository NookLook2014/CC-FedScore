#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TITS Fig. 2 redraw (fig3_support_gain.pdf): move the legend and the colour
bar OUT of the data panels.

DEFECT in the previous rendering (tools/cc_tits_figures.py :: make_figure):
  1. axes[0].legend(loc="upper right") placed the "binned mean +/- SD" key
     inside a data panel.
  2. fig.colorbar(sc, ax=axes.ravel().tolist(), fraction=0.02, pad=0.015)
     produced a tall vertical bar squeezed against the third panel; its
     lower tick ("0.0") and the long vertical label ran outside the tight
     bounding box.
FIX: a figure-level legend plus a short HORIZONTAL colour bar on a dedicated
     row above the panels, placed with an explicit fig.add_axes box. No
     in-panel legend, no vertical bar. v3 (final layout): the legend and the
     horizontal colour bar share a dedicated row BELOW the panels, so the
     colour-bar ticks cannot collide with the third panel title; x-labels
     sit above that row with an explicit bottom margin.

Data source: results/cc_tits_supportgain.json (unchanged; same records,
same quintile binning and same vmin/vmax as the previous rendering).
Usage: python tools/cc_tits_fig3_redraw.py [figs_dir]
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
    fig, axes = plt.subplots(1, 3, figsize=(7.0, 2.35))
    eb = None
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
        eb = ax.errorbar(gx, gy, yerr=ge, color="crimson", fmt="-o", ms=3,
                         lw=1.1, capsize=2)
        ax.set_title(ctx)
        ax.set_xlabel("current-round $K_{\\mathrm{eff},b}$")
        ax.grid(alpha=0.25, lw=0.4)
    axes[0].set_ylabel("$\\Delta$MSE (hard $-$ SAS) $\\times 10^4$")

    # FIX: legend and colour bar share a dedicated row BELOW the panels.
    fig.legend([eb], ["binned mean $\\pm$ SD"], loc="lower left",
               bbox_to_anchor=(0.075, 0.045), frameon=False, fontsize=7,
               handlelength=1.8, borderpad=0.2, handletextpad=0.5)
    cbax = fig.add_axes([0.615, 0.055, 0.315, 0.020])
    cb = fig.colorbar(sc, cax=cbax, orientation="horizontal")
    cb.ax.xaxis.set_label_position("top")
    cb.set_label("conditional-global discrepancy", fontsize=7, labelpad=2)
    cb.ax.tick_params(labelsize=6.5, pad=1)

    fig.subplots_adjust(left=0.075, right=0.985, bottom=0.265, top=0.915,
                        wspace=0.32)
    out = FIGS / "fig3_support_gain.pdf"
    fig.savefig(out, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out


if __name__ == "__main__":
    print("figure:", make_figure())
