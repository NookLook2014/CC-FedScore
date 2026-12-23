# CODE_CC_FEDSCORE — 脚本 / 结果 / 手稿证据映射清单（IEEE T-ITS 版）

> 对应手稿：**Balancing Contextual Specificity and Estimation Stability in Federated Driving Behavior Scoring**，
> 目标 IEEE Transactions on Intelligent Transportation Systems（单盲，IEEEtran `journal`）。
> 手稿源文件在包外 `../paper_en/latex/`（`main_tits.tex` 10 页、`appendix_tits.tex` 5 页、
> `references.bib` 18 条），投稿清单见 `../paper_en/SUBMISSION_GUIDE.md`。
> 本清单 2026-12-23 按 TITS 定稿口径重写；旧 ICIC 2027 / LNCS / v0.3 口径已废弃。
> 全部结果均为冻结脚本真实输出，未重算、未覆盖。

## 1 手稿证据链（先看这一张表）

| 手稿位置 | 支撑结果 JSON | 生成脚本 |
|---|---|---|
| 正文 Table I / Fig. 1（SAS vs baselines，$\kappa=5$） | `cc_sas_ablation.json` | `cc_sas_ablation.py`；矢量重绘 `cc_tits_fig1_redraw.py` |
| 正文 Table II（贡献集中度 E-IMB） | `cc_tits_imbalance.json`（+`cc_sas_concentrated.json` C002 前置） | `cc_tits_imbalance.py` / `cc_sas_concentrated.py` |
| 正文 Table III（偏差—方差分解 E-BV） | `cc_tits_biasvariance.json` | `cc_tits_biasvariance.py` |
| 正文 Fig. 2（支撑—收益关系） | `cc_tits_supportgain.json` | `cc_tits_figures.py` |
| 正文 Table IV（2×2 信息协议 E-2x2） | `cc_tits_protocol2x2.json` | `cc_tits_protocol2x2.py` |
| 正文 Table V（历史参考 / SAS-H） | `cc_tits_historical.json`、`cc_tits_fallback_stats.json`、`cc_tits_sash.json` | 同名三个 `cc_tits_*.py` |
| 正文 Table VI（泛化 × 部分参与） | `cc_tits_tables.json`、`cc_sas_generalization.json`、`cc_sas_generalization_partial.json` | `cc_tits_figures.py`、`cc_sas_generalization*.py` |
| 正文 Table VII（外部能耗关联） | `cc_tits_external.json`、`cc_tits_external_powertrain.json`、`audit_c2_by_powertrain*.json` | 同名三个脚本 |
| $\kappa$ 敏感性（$\kappa\in\{0.5,1,2,5,10,20\}$） | `cc_sas_kappa_sensitivity.json` | `cc_sas_kappa_sensitivity.py` |
| 附录 Table I（条件阶段上行标量） | `cc_m1_score_full.json` | `cc_m1_score.py` |
| 附录 Fig. 1 / 缺失分箱退化 | `cc_sas_e5_missingness.json`、`cc_envirocar_full.json` | `cc_sas_e5_missingness.py`、`cc_envirocar_full.py` |
| 附录 Table II/III（完整历史表、收缩目标） | `cc_tits_historical.json`、`cc_tits_sash.json` | 同上 |
| 附录 Table IV（动力类型分层外部关联） | `cc_tits_external_powertrain.json` | `cc_tits_external_powertrain.py` |
| 附录风险差推导 / 协议差异 / 讨论 | `cc_sas_v03_audit.json`、`cc_sas_r11_synthetic.json` | `cc_sas_v03_audit.py`、`cc_sas_r11_synthetic.py` |
| 预注册 K1/K2 kill-test、失败分解 | `cc_support_killtest_full.json`、`cc_verdict_diagnostic.json` | `cc_support_killtest.py full`、`cc_verdict_diagnostic.py` |
| 第二数据集阴性压力测试 | `cc_second_killtest.json`、`cc_ec_probe.json`、`cc_ec_s2_probe.json` | `cc_second_killtest.py` 等 |
| 真实非 IID / 跨车辆跨时间泛化 | `cc_sas_non_iid.json`、`cc_sas_generalization*.json` | 同名脚本 |
| SAS 本体方法（$\lambda_b=K_{\mathrm{eff},b}/(K_{\mathrm{eff},b}+\kappa)$） | `cc_sas_score.json` | `cc_sas_score.py` |
| 情境分级 / 坡度方向（探索性） | `cc_context_tiers.json`、`cc_slope_direction.json` | `cc_context_tiers.py`、`cc_slope_direction.py` |

判读报告：`TITS_REVISION_EXPERIMENTS_VERDICT_20261222.md`（P0 事实核查、E-IMB/E-BV/E-HIST/E-EXT、
第二轮 E-2x2/E-FALLBACK/E-SASH、缺陷→修复留痕）、`TITS_EXTENSION_VERDICT_REPORT_20261222.md`
（T1 泛化 / T2 真实缺失与相关参与 / T3 enviroCar）、`D2_CROSS_VERDICT_REPORT_20261222.md`、
`C002_CONCENTRATED_VERDICT_REPORT_20261222.md`，以及 13 份早期判读报告。

## 2 逐脚本清单

### 2.1 共享数据底座（6 个）

`eco_common.py`（冻结常量、路径解析、Spearman/Holm/CRITIC 工具）、
`eco_build_metrics.py`（54 周 eVED → `trip_metrics_full.csv`）、
`eco_score_model.py`（高斯参数 CDF、CRITIC-DM 权重、`params_from_stats`/`score_from_params`）、
`a1_synthetic_validation.py`（`SEED`/`W_FLOOR`/`GPS_COVERAGE_MIN`/`ESS_MIN` 等冻结常量）、
`a1_real_diagnostic.py`（`CONGESTION_SPEED_KMH`/`MIN_TRIPS_PER_DRIVER`）、
`probe_ved_structure.py`（原始 VED 22 列结构探针）。

### 2.2 冻结主实验（含 v0.3 整改）

`cc_support_killtest.py`、`cc_verdict_diagnostic.py`、`cc_m1_score.py`、`cc_sas_score.py`、
`cc_sas_ablation.py`、`cc_sas_kappa_sensitivity.py`、`cc_sas_e5_missingness.py`、
`cc_sas_r11_synthetic.py`、`cc_sas_r8_biased.py`、`cc_sas_v03_audit.py`、
`cc_context_tiers.py`、`cc_slope_direction.py`、`cc_ec_probe.py`、`cc_ec_s2_probe.py`、
`cc_ec_s2_fetch.py`、`cc_second_killtest.py`、`cc_make_figures.py`、`make_figures_vector.py`。

### 2.3 IEEE T-ITS 大修新增（本轮补齐，2026-12-23）

| 脚本 | 输出 | 手稿角色 |
|---|---|---|
| `cc_tits_imbalance.py` | `cc_tits_imbalance.json` | E-IMB 受控贡献集中度（v2 充分统计量加权） |
| `cc_tits_biasvariance.py` | `cc_tits_biasvariance.json`、`cc_tits_supportgain.json` | E-BV 恒等式分解 + Fig. 2 图数据 |
| `cc_tits_figures.py` | `cc_tits_tables.json` + 矢量图 PDF | Fig. 2 重绘、泛化表聚合 |
| `cc_tits_fig1_redraw.py` | `fig2_sas_participation.pdf` | Fig. 1 按最终栏宽重绘 |
| `cc_tits_historical.py` | `cc_tits_historical.json` | E-HIST 独立历史参考（weeks 1–20/21–30/31–54） |
| `cc_tits_external.py` | `cc_tits_external.json` | E-EXT 外部关联效度（energy_per_km 真值） |
| `cc_tits_external_powertrain.py` | `cc_tits_external_powertrain.json` | 动力类型分层 AUC / 关联 |
| `cc_tits_protocol2x2.py` | `cc_tits_protocol2x2.json` | E-2x2 信息协议因子（A/C/D/B） |
| `cc_tits_fallback_stats.py` | `cc_tits_fallback_stats.json` | E-FALLBACK 描述性支持统计 |
| `cc_tits_sash.py` | `cc_tits_sash.json` | E-SASH 历史条件收缩目标（SAS-H） |
| `cc_sas_generalization.py` / `cc_sas_generalization_partial.py` | 同名 JSON | 跨车辆/跨时间、泛化 × 部分参与 |
| `cc_sas_non_iid.py` | `cc_sas_non_iid.json` | 真实非 IID / 相关参与 |
| `cc_envirocar_full.py` | `cc_envirocar_full.json` | enviroCar 39.2% track 级缺失率（P0-4 口径来源） |
| `cc_sas_concentrated.py` | `cc_sas_concentrated.json` | C002 集中贡献子集 |
| `audit_c2_by_powertrain.py` | `audit_c2_by_powertrain*.json` | C2 能耗关联按动力类型复核 |

### 2.4 运行入口

- `run_all.sh`（`check`/`run`/`foundation`）：冻结主实验链。
- `tools/run_tits_all.sh`（`all`/`extension`/`round2`/`figures`）：TITS 大修统一入口，自定位路径。
- `tools/run_tits_experiments.sh`、`tools/run_tits_round2.sh`：原 4 阶段与 3 阶段入口，保留原作用域。
- 根目录 `run_cc_*.sh`：原仓库逐阶段入口。
- `setup_data.py`：共享原始数据软链管理。

## 3 完整性校验（2026-12-23 实测）

- `tools/` 40 个 `.py`，全部本地 import 模块在包内；路径均由 `__file__` 自定位。
- `results/` 36 个冻结 JSON、9 个运行日志（含 `cc_tits_imbalance_v1_defect.log` 缺陷留痕）、17 份判读报告。
- `data/metrics/` 8 个 CSV 实物副本（约 17 MB）；`data/{eved,envirocar,raw,eved_probe}` 为本地软链，已由 `.gitignore` 排除。
- `python setup_data.py --check` rc=0（4 软链 SYMLINK OK、8 缓存齐备）；`bash run_all.sh check` rc=0。
- 手稿在 `../paper_en/latex/` 独立编译通过：正文 10 页、附录 5 页、18 个 `\bibitem`、0 undefined。

## 4 已知复现边界（诚实披露）

1. `cc_ec_*` / `cc_second_killtest.py` / `cc_envirocar_full.py` 依赖 enviroCar 在线 API 或已下载 `tracks.csv`；不承诺网络可复现。
2. 能耗真值 `energy_per_km` 为 eVED `Energy_Consumption` 派生量，非车载实测标签，不能作为驾驶质量真值。
3. `cc_sas_v03_audit.json` 中 `n_mc=5000` 为历史字段，实际用闭式 `mse_for_lambda`，非 MC 采样。
4. 明文联邦仿真，未实现端到端安全聚合 / 密码协议。
5. 冻结脚本、缺陷版证据与全部阴性结果原样保留，未因分包做任何数值或逻辑修改。
6. `docs/` 内 `CC_FEDSCORE_PREREG_20261216.md`、`FROZEN_CRITERIA.md`、`V03_AUDIT_DISPOSITION_20261217.md`、
   `DUAL_TRACK_PLAN.md` 等为**历史过程文档**，口径停留在 ICIC 2027 / 中文双轨阶段，
   仅作预注册与整改留痕，不代表当前 TITS 稿的投稿口径。
7. 本轮可移植性修复（runbook 解释器与挂载点、setup_data 数据源推断）见 `docs/PORTABILITY_FIX_20261223.md`；
   仅涉及执行入口与数据链接脚本，未改动任何冻结实验脚本。
