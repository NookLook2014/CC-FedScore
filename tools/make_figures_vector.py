#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore · 生成论文核心图表的矢量版（PDF）

复用 CODE_CC_FEDSCORE/tools/cc_make_figures.py 的绘图逻辑，仅做两处变更：
1. 输出格式 PNG -> PDF（矢量，供 IEEE TITS 投稿）；
2. 输出目录改为顶层 paper_en/latex/figs/（与 main_tits.tex 的 \includegraphics 路径一致）。

数据源不变：CODE_CC_FEDSCORE/results/ 下 5 个冻结 JSON。
本脚本为派生工具，不改动任何结果 JSON 与冻结判据。
"""
import json
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).resolve().parent          # CODE_CC_FEDSCORE/tools
RESULTS = HERE.parent / "results"                # CODE_CC_FEDSCORE/results
FIGS = HERE.parent.parent / "paper_en" / "latex" / "figs"  # 顶层 paper_en/latex/figs
FIGS.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "legend.fontsize": 8,
    "figure.dpi": 150,
    "savefig.bbox": "tight",
    "pdf.fonttype": 42,   # 嵌入 TrueType 字体，避免 PDF 字体子集问题
    "ps.fonttype": 42,
})

DIM_LABEL = {"grade": "Grade", "congestion": "Congestion", "load": "Engine load"}
METHOD_STYLE = {
    "hard": ("#d62728", "-", "Hard (\u03bb=1)"),
    "global": ("#7f7f7f", "--", "Global (\u03bb=0)"),
    "fixed_0.5": ("#2ca02c", "-.", "Fixed \u03bb=0.5"),
    "sas": ("#1f77b4", "-", "SAS"),
}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fig2():
    d = load(RESULTS / "cc_sas_ablation.json")
    taus = [0.05, 0.1, 0.2, 0.5]
    xpos = np.arange(len(taus))
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.4), sharex=True, sharey=False)
    for ax, (name, rec) in zip(axes, d["results"].items()):
        for m, (color, ls, label) in METHOD_STYLE.items():
            means, lo, hi = [], [], []
            for t in taus:
                v = rec["methods"][m][str(t)]
                means.append(v["mse_mean"] if v["mse_mean"] is not None else np.nan)
                ci = v["mse_ci95"]
                lo.append(ci[0] if ci else np.nan)
                hi.append(ci[1] if ci else np.nan)
            means = np.array(means); lo = np.array(lo); hi = np.array(hi)
            yerr = [np.maximum(0.0, means - lo), np.maximum(0.0, hi - means)]
            ax.errorbar(xpos, means, yerr=yerr, color=color, ls=ls,
                        marker="o", ms=4, lw=1.5, capsize=3, label=label)
        ax.set_title(DIM_LABEL[name])
        ax.set_xticks(xpos)
        ax.set_xticklabels([f"{t:.2f}" for t in taus])
        ax.set_xlabel("Client participation \u03c4")
        ax.grid(True, alpha=0.3)
    axes[0].set_ylabel("MSE vs centralized reference C$_H$")
    axes[0].legend(loc="upper right", framealpha=0.9)
    fig.suptitle("SAS vs baselines under partial client participation (30 client-sampling reps, \u03ba=5)",
                 y=1.02, fontsize=9)
    fig.tight_layout()
    fig.savefig(FIGS / "fig2_sas_participation.pdf")
    plt.close(fig)
    print("saved fig2.pdf")


def fig3():
    d = load(RESULTS / "cc_sas_ablation.json")
    xs, ys, gs, names = [], [], [], []
    for name, rec in d["results"].items():
        k_eff = rec["k_eff_full_per_bin"]
        min_ke = min(v for v in k_eff.values() if v > 0)
        mse_h = rec["methods"]["hard"]["0.05"]["mse_mean"]
        mse_s = rec["methods"]["sas"]["0.05"]["mse_mean"]
        gain = mse_h - mse_s
        g_mse = rec["methods"]["global"]["0.05"]["mse_mean"]
        xs.append(min_ke); ys.append(gain); gs.append(g_mse); names.append(DIM_LABEL[name])

    xs = np.array(xs); ys = np.array(ys); gs = np.array(gs)
    fig, ax = plt.subplots(figsize=(5.6, 4.0))
    sc = ax.scatter(xs, ys, s=300 + gs * 30000, c=gs, cmap="viridis", alpha=0.85,
                    edgecolors="k", linewidths=0.6)
    for x, y, n in zip(xs, ys, names):
        ax.annotate(n, (x, y), textcoords="offset points", xytext=(8, 6), fontsize=8)
    ax.axhline(0, color="k", lw=0.8, ls=":")
    ax.set_xlabel("Min effective client number $K_{eff}$ (full participation)")
    ax.set_ylabel("$\\Delta$MSE = MSE(Hard) $-$ MSE(SAS), \u03c4=0.05")
    cbar = fig.colorbar(sc, ax=ax)
    cbar.set_label("Context\u2013global gap (global MSE)")
    ax.set_title("Shrinkage gain grows as support weakens", fontsize=10)
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGS / "fig3_support_gain.pdf")
    plt.close(fig)
    print("saved fig3.pdf")


def fig4():
    d = load(RESULTS / "cc_sas_e5_missingness.json")
    mrs = [float(m) for m in d["miss_rates"]]
    empty, gap = [], []
    for mr in mrs:
        rec = d["results"][str(mr)]
        empty.append(rec["n_empty_bins_mean"])
        edges = np.array(rec["edges"])
        gap.append(float(np.mean(np.abs(edges[:, 1] - edges[:, 0]))))
    fig, ax1 = plt.subplots(figsize=(5.6, 3.8))
    color = "#1f77b4"
    ax1.plot(mrs, empty, marker="o", color=color, lw=1.5, label="Empty bins")
    ax1.set_xlabel("Injected missingness rate on load covariate")
    ax1.set_ylabel("Mean empty bins", color=color)
    ax1.tick_params(axis="y", labelcolor=color)
    ax1.set_ylim(-0.2, 1.6)
    ax2 = ax1.twinx()
    color2 = "#d62728"
    ax2.plot(mrs, gap, marker="s", color=color2, lw=1.5, ls="--", label="Tertile gap")
    ax2.set_ylabel("Mean |edge1 \u2212 edge0| (tertile gap)", color=color2)
    ax2.tick_params(axis="y", labelcolor=color2)
    ax1.set_title("Missingness-induced bin degeneration", fontsize=10)
    ax1.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(FIGS / "fig4_missingness_degeneracy.pdf")
    plt.close(fig)
    print("saved fig4.pdf")


def fig5():
    d = load(RESULTS / "cc_sas_r11_synthetic.json")
    p_max = [float(x) for x in d["p_max_to_k_eff"]]
    k_eff = [d["p_max_to_k_eff"][str(x)] for x in p_max]
    deltas = d["deltas"]
    tau2s = d["tau2"]
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.6), sharey=True)
    for ax, t2 in zip(axes, tau2s):
        ratio = np.zeros((len(deltas), len(p_max)))
        for i, delta in enumerate(deltas):
            for j, pm in enumerate(p_max):
                cc = d["results"][str(t2)][str(pm)]["deltas"][str(delta)]["client_count"]["mse"]
                ss = d["results"][str(t2)][str(pm)]["deltas"][str(delta)]["sas"]["mse"]
                ratio[i, j] = cc / ss if ss > 0 else np.nan
        logratio = np.log2(np.clip(ratio, 2**-3, 2**5))
        im = ax.imshow(logratio, aspect="auto", origin="lower", cmap="RdBu_r",
                       vmin=-2.0, vmax=4.0, interpolation="nearest")
        ax.set_xticks(range(len(p_max)))
        ax.set_xticklabels([f"{ke:.0f}" for ke in k_eff], fontsize=7)
        ax.set_yticks(range(len(deltas)))
        ax.set_yticklabels([f"{d:.2f}" for d in deltas], fontsize=7)
        ax.set_xlabel("Effective client number $K_{eff}$", fontsize=8)
        if t2 == tau2s[0]:
            ax.set_ylabel("Condition offset $\\delta_b$")
        ax.set_title(f"\u03c4\u00b2={t2}", fontsize=9)
        for i in range(len(deltas)):
            for j in range(len(p_max)):
                r = ratio[i, j]
                label = f"{r:.1f}" if r < 10 else f"{r:.0f}"
                ax.text(j, i, label, ha="center", va="center", fontsize=5.5,
                        color="k" if 0.5 < r < 4 else "w")
    cbar = fig.colorbar(im, ax=axes, location="right", shrink=0.85, pad=0.015)
    cbar.set_label("log\u2082 [ MSE(Client-count) / MSE(SAS) ]\n(>0 = SAS better)", fontsize=7.5)
    cbar.set_ticks([-2, -1, 0, 1, 2, 3, 4])
    cbar.set_ticklabels(["\u00bc", "\u00bd", "1", "2", "4", "8", "16"], fontsize=6.5)
    fig.suptitle("Synthetic R11: SAS vs client-count \u2014 effective-client number drives the gain (\u03c4\u00b2 = within-client variance)",
                 y=1.03, fontsize=9)
    fig.subplots_adjust(left=0.06, right=0.90, top=0.86, bottom=0.14, wspace=0.28)
    fig.savefig(FIGS / "fig5_synthetic_support.pdf")
    plt.close(fig)
    print("saved fig5.pdf")


def fig6():
    d = load(RESULTS / "cc_sas_r8_biased.json")
    mechs = ["uniform", "quantity", "context"]
    taus = d["taus"]
    labels = {"hard": "Hard (\u03bb=1)", "fixed_0.5": "Fixed \u03bb=0.5",
              "sas": "SAS", "ipw": "IPW"}
    colors = {"hard": "#d62728", "fixed_0.5": "#2ca02c", "sas": "#1f77b4", "ipw": "#9467bd"}
    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.4), sharey=True)
    for ax, mech in zip(axes, mechs):
        for m in ["hard", "fixed_0.5", "sas", "ipw"]:
            means, lo, hi = [], [], []
            for tau in taus:
                v = d["results"][mech][str(tau)][m]
                means.append(v["mse_mean"])
                ci = v["mse_ci95"]
                lo.append(ci[0]); hi.append(ci[1])
            means = np.array(means); lo = np.array(lo); hi = np.array(hi)
            ax.errorbar(np.arange(len(taus)), means,
                        yerr=[np.maximum(0, means - lo), np.maximum(0, hi - means)],
                        color=colors[m], marker="o", ms=4, lw=1.5, capsize=3, label=labels[m])
        ax.set_title(mech.replace("_", "-").title())
        ax.set_xticks(np.arange(len(taus)))
        ax.set_xticklabels([f"{t:.1f}" for t in taus])
        ax.set_xlabel("Client participation \u03c4")
        ax.grid(True, alpha=0.3)
    axes[0].set_ylabel("MSE vs C$_H$")
    axes[0].legend(loc="upper right", framealpha=0.9, fontsize=7)
    fig.suptitle("R8: biased client participation (load dimension) \u2014 SAS remains robust, IPW inflates variance",
                 y=1.04, fontsize=9)
    fig.tight_layout()
    fig.savefig(FIGS / "fig6_biased_participation.pdf")
    plt.close(fig)
    print("saved fig6.pdf")


if __name__ == "__main__":
    fig2()
    fig3()
    fig4()
    fig5()
    fig6()
    print("done ->", FIGS)
