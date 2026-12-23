# CC-FedScore — Reproduction Code for the IEEE T-ITS Manuscript

Reproduction package for **"Balancing Contextual Specificity and Estimation Stability in Federated Driving Behavior Scoring"**, submitted to *IEEE Transactions on Intelligent
Transportation Systems* (single-blind, IEEEtran `journal`).

The manuscript (10-page main text, 5-page standalone appendix, 18 references)
is **not** included here; see `SUBMISSION_GUIDE.md` in the sibling `paper_en/`
tree. This repository contains every frozen script, result JSON, verdict
report and figure-generation entry point behind the reported numbers.

**Core contribution:** support-aware shrinkage (SAS) driven by the effective
vehicle count $K_{\mathrm{eff},b}$, reliability limits under partial client
participation, and the interaction between missingness and contextual binning.

---

## Quick start

```bash
pip install -r requirements.txt
python setup_data.py --check          # verify data links and 8 metric caches
bash run_all.sh check                 # environment check; runs nothing, changes nothing
bash run_all.sh run                   # reproduce the original (frozen) experiment chain
bash tools/run_tits_all.sh all        # reproduce all IEEE T-ITS revision experiments
bash tools/run_tits_all.sh figures <figs_dir>   # redraw the 3 vector figure PDFs
```

`PYTHON=/path/to/python` overrides the interpreter for every runner.
`CDF_DATA=/path/to/data python setup_data.py` points to the raw eVED root.

**Most experiments need no raw data.** `data/metrics/` ships 8 physical CSV
caches (~17 MB). Only `run_all.sh foundation`, `cc_support_killtest.py full`
and the enviroCar stages require the 5.8 GB eVED corpus.

## Layout

| Path | Contents |
|---|---|
| `tools/` | 40 Python scripts (shared data foundation, frozen experiments, T-ITS revision experiments, figure generators) + 4 runners |
| `results/` | 36 frozen result JSONs, 9 run logs (incl. the v1 defect log), 17 verdict/interpretation reports |
| `data/metrics/` | 8 metric-cache CSVs (~17 MB), physical copies |
| `data/{eved,envirocar,raw,eved_probe}` | Local symlinks to the shared raw-data root; **excluded by `.gitignore`**, rebuild with `setup_data.py` |
| `docs/` | Pre-registration, frozen criteria, data dictionary/acquisition, audit dispositions, dual-track plan, portability fix note |
| `MANIFEST.md` | Full script → result → manuscript table/section mapping (Chinese, detailed) |

## Claim–evidence map

| Manuscript location | Frozen evidence | Generator |
|---|---|---|
| Main Table I, Fig. 1 (SAS vs baselines) | `cc_sas_ablation.json` | `cc_sas_ablation.py`; redrawn by `cc_tits_fig1_redraw.py` |
| Main Table II (contribution imbalance) | `cc_tits_imbalance.json` | `cc_tits_imbalance.py` |
| Main Table III (bias–variance) | `cc_tits_biasvariance.json` | `cc_tits_biasvariance.py` |
| Main Fig. 2 (support–gain) | `cc_tits_supportgain.json` | `cc_tits_figures.py` |
| Main Table IV (2×2 protocols) | `cc_tits_protocol2x2.json` | `cc_tits_protocol2x2.py` |
| Main Table V (historical reference) | `cc_tits_historical.json`, `cc_tits_fallback_stats.json`, `cc_tits_sash.json` | `cc_tits_historical.py`, `cc_tits_fallback_stats.py`, `cc_tits_sash.py` |
| Main Table VI (generalization × participation) | `cc_tits_tables.json`, `cc_sas_generalization*.json` | `cc_tits_figures.py`, `cc_sas_generalization*.py` |
| Main Table VII (external energy association) | `cc_tits_external.json`, `cc_tits_external_powertrain.json`, `audit_c2_by_powertrain*.json` | `cc_tits_external.py`, `cc_tits_external_powertrain.py`, `audit_c2_by_powertrain.py` |
| $\kappa$ sensitivity | `cc_sas_kappa_sensitivity.json` | `cc_sas_kappa_sensitivity.py` |
| Appendix communication ledger | `cc_m1_score_full.json` | `cc_m1_score.py` |
| Appendix missingness / bin degeneration | `cc_sas_e5_missingness.json`, `cc_envirocar_full.json` | `cc_sas_e5_missingness.py`, `cc_envirocar_full.py` |
| Appendix powertrain-stratified association | `cc_tits_external_powertrain.json` | `cc_tits_external_powertrain.py` |
| Pre-registered K1/K2 kill-test, Protocol A/B audit | `cc_support_killtest_full.json`, `cc_sas_v03_audit.json`, `cc_verdict_diagnostic.json` | corresponding `tools/cc_*.py` |

Interpretation reports `TITS_REVISION_EXPERIMENTS_VERDICT_20261222.md` and
`TITS_EXTENSION_VERDICT_REPORT_20261222.md` document the P0 code-level fact
checks, the defect→fix trail, and the negative findings.

## Reproduction order

```
shared metric caches → support kill-test / diagnostic / M1
→ SAS score → SAS ablation (main result)
→ κ sensitivity / E5 missingness / R11 synthetic / R8 biased participation
→ v0.3 audit (full participation, Protocol A/B)
→ T-ITS revision: E-IMB, E-BV, E-HIST, E-EXT, E-2x2, E-FALLBACK, E-SASH
→ powertrain / generalization / non-IID / enviroCar extension
→ figure generators (3 vector PDFs)
```

`run_all.sh run` covers the first five groups; `tools/run_tits_all.sh all`
covers the revision groups. Scripts are executed unchanged; all paths are
self-locating from `__file__`, with no hard-coded host mount point.

## Integrity boundaries

- Full participation ($\tau=1.0$) is a deterministic consistency check, not
  part of the 30-draw client-sampling significance tests.
- Under strict partial participation (Protocol B) the SAS gain disappears;
  this negative result is reported in the manuscript. The applicable scope is
  conditional-model federated updating **with an established fleet-wide
  reference**, not a universal superiority claim over fixed 0.5 shrinkage.
- Congestion (speed-derived) is a consistent negative case: shrinkage adds
  bias; bias–variance decomposition attributes this to $\delta_b$ in
  $\kappa\approx\sigma_u^2/(V_0+\delta_b^2)$. SAS-H (historical conditional
  target) is analysed as the repair, with its low-participation limits stated.
- Reconstruction fidelity against $C_H$ is **not** behavioural validity.
  Energy is a derived external-association proxy, not a driving-quality label;
  stratified AUC is lower and the pooled difference may partly reflect
  powertrain energy scale and fleet composition.
- Plaintext federated simulation; no end-to-end secure aggregation or
  cryptographic protocol is implemented.
- Frozen scripts, defect-version evidence (`cc_tits_imbalance_v1_defect.log`)
  and every negative result are retained unmodified.

## Notes for publishing on GitHub

- `.gitignore` excludes the four host-specific data symlinks, `__pycache__`,
  editor files and LaTeX build artifacts. The 8 CSV caches (~17 MB) and all
  `results/*.log` are intentionally tracked for reproducibility.
- The frozen results were produced under WSL Python 3.8.19
  (numpy 1.24.4 / pandas 2.0.3 / scipy 1.10.1); `requirements.txt` lists
  unpinned dependencies and `run_all.sh check` verifies the environment.
- No LICENSE file is included; the author should choose a licence before
  making the repository public.
- Manuscript source, `references.bib` and figure PDFs are kept in the
  separate `paper_en/latex/` submission directory, not duplicated here.
