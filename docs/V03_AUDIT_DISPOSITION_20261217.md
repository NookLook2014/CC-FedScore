# ICIC 2027 英文稿 v0.2 专项审计 → v0.3 整改处置与证据台账

> 日期：2026-12-17
> 审计对象：`paper_en/latex/main.tex`（v0.2）、`references.bib`（12 条）
> 交付：`DRAFT_ICIC2027_v0.3_SubmissionCandidate.md` + `latex/main.tex` + `latex/references.bib`（17 条）+ `latex/main.pdf`（已编译）
> 新实验产物：`tools/cc_sas_v03_audit.py` → `results/cc_sas_v03_audit.json` / `cc_sas_v03_audit.log`（独立命名，**不覆盖**任何冻结或既有结果）
> 处置原则：不改研究方向、不加复杂新算法、不事后调阈值、不利结果如实保留。

---

## 一、总体结论：审计核心质疑成立，且最重要的新结果是"阴性"的

审计判断"核心技术方向可确定、不建议推倒重做"予以采纳。本轮不做算法扩展，只做**实验核验、证据闭环与论述收窄**。

**本轮最重要的科学发现（必须写进论文）**：审计 P0-02 关于"全参与全局参考可能给 SAS 带来信息优势"的质疑**被实验证实**。新增 Protocol B（严格部分参与，全局参考与全局权重也只由本轮参与客户端重建）后，SAS 相对 Hard 的收益基本消失：

| 情境 | τ | Hard | SAS-A（全参与全局参考） | SAS-B（严格部分参与） | B vs Hard p |
|---|---|---:|---:|---:|---:|
| Load | 0.05 | 13.28 | 6.42 | 11.28 | 0.67 |
| Load | 0.10 | 7.95 | 5.12 | 8.37 | 0.109 |
| Grade | 0.05 | 9.05 | 5.47 | 9.72 | 0.213 |
| Grade | 0.10 | 3.85 | 2.81 | 3.84 | 0.262 |

（单位 MSE×10⁴，30 次配对抽样，κ=5。）所有低参与单元格 SAS-A 显著优于 SAS-B（$p\le1.9\times10^{-9}$）。

因此 v0.3 把适用范围**收窄**为：**已有稳定全车队全局参考时的条件模型持续联邦更新**，明确不主张"仅用 5% 客户端从零构建可靠联邦评分模型"。这与审计"后者仍能够形成论文，但必须收窄摘要与结论中的应用范围"一致，且比一味宣称算法普遍占优更可信。

---

## 二、改进任务清单与状态

| # | 任务 | 状态 | 主要产物 |
|---|---|---|---|
| 84 | 全参与一致性核验与 τ=1.0 口径修正 | ✅ | `cc_sas_v03_audit.json` P1；§6.3 |
| 85 | Protocol B 严格部分参与实验 | ✅（阴性结果） | 同上 P2；§6.4 + Table 2 |
| 86 | 完整主结果表 + 尺度匹配公平调参 | ✅ | `cc_sas_ablation.json` + 新 P3；Table 1、§6.5 |
| 87 | 合成实验参数对账与符号统一 | ✅ | Table 4；全文 τ / σ_u² 分离 |
| 88 | 通信/IPW/K2/量纲/缺失层级证据对账 | ✅ | §4.3、§5、§6.8、§6.11 |
| 89 | 偏差—方差推导与理论限定补全 | ✅ | §4.1 λ_opt 闭式 + κ≈σ_u²/(V₀+δ²)；§6.10 限定 |
| 90 | 摘要/Introduction/结论与措辞大修 | ✅ | v0.3 全文 |
| 91 | 统计口径、κ 与目标A澄清 | ✅ | §5、§6.2 Holm、§7 |
| 92 | 参考文献补充与 BibTeX 修正 | ✅ | 12 → 17 条；0 个 BibTeX 警告 |
| 93 | LaTeX 排版、编译验证与 v0.3 交付 | ✅（页数事项见 §五） | 17 页 PDF 编译通过 |

---

## 三、六项投稿阻断性问题的逐项处置

### P0-01 全参与 τ=1 的数学矛盾 → 已消除

新核验（`cc_sas_v03_audit.json` → `parts.P1_full_participation_check`）：

| 情境 | Hard MSE vs C_H | max\|dev\| | SAS MSE vs C_H | mean λ |
|---|---:|---:|---:|---:|
| grade | 0.000e+00 | 0.00e+00 | 1.89e-06 | 0.965 |
| congestion | 0.000e+00 | 0.00e+00 | 4.10e-05 | 0.968 |
| load | 0.000e+00 | 0.00e+00 | 3.62e-06 | 0.948 |

- Hard 浮点零完全复现 C_H，与审计推导一致；SAS 有非零收缩诱导偏差，已量化。
- **额外发现（审计未指出）**：审计假设 $S^{SAS}=\lambda S^{Hard}+(1-\lambda)S^{Global}$ 的评分层凸组合在本文实现中**不严格成立**——收缩作用在 $(\mu,\sigma)$ 参数层，再经非线性 CDF 映射。用评分层公式算出的"理论 MSE"（grade 1.49e-06、congestion 8.44e-06、load 3.23e-06）与实测仅同量级、不相等。v0.3 已删除"At the score level the estimator is a convex combination"的强声称，改为"approximately"，并在 Limitations 明示。
- τ=1.0 降级为**单次确定性一致性检查**，明确排除在 30 次抽样显著性检验之外；§5 的 τ 网格改为 $\{0.05,0.1,0.2,0.5\}$（与实际消融 `taus` 一致），1.0 单独说明。

### P0-02 全参与全局参考的信息优势 → 已用 Protocol A/B 分离

见 §一。§5 明确定义两协议；§6.4 报告阴性结果；摘要、结论、Limitations 均收窄适用范围。Protocol B 只对**分布估计阶段**严格（分箱边界与权重仍集中冻结），未宣称端到端部分参与。

### P0-03 合成实验参数与数字对账 → 已补全

审计的数学推断**完全正确**，已确认是"不同 δ_b 配置"而非计算错误：

| 正文数字 | 实际配置 |
|---|---|
| ratio = 3.75（SAS vs Client-count） | σ_u²=1, K_eff=1.2, **δ_b=0.25**；MSE 0.0582 vs 0.2184 |
| SAS MSE 0.193 / Fixed 0.265 | σ_u²=1, K_eff=1.2, **δ_b=0.5**（κ=5 / λ=0.5） |
| SAS MSE 0.011 / Fixed 0.065 | σ_u²=1, K_eff=100, **δ_b=0.5** |

Table 4 给出完整参数表：$N_b=1000$, $K_b=100$, $\sigma_e^2=1$, $p_{\max}\in\{0.01..0.9\}$ → $K_{\mathrm{eff}}\in\{100,96,85.9,55,21.5,7.9,3.3,1.8,1.2\}$, $\delta_b\in\{0,0.25,0.5,1,2\}$, $\sigma_u^2\in\{0,0.5,1\}$, κ 网格 8 值, 固定 λ 3 值, 解析闭式（**未使用 MC 采样**；JSON 里 `n_mc=5000` 是历史字段，实际计算为 `mse_for_lambda` 闭式），随机种子 20261217 保留。
符号统一：τ = 参与率，σ_u² = 车辆间随机效应方差，σ_e² = 残差方差；$\tau^2$ 不再表示随机效应。区分 $K_{\mathrm{eff}}^{\mathrm{full}}$ 与 $K_{\mathrm{eff}}^{(\tau,r)}$（§3、Table 3）。

### P0-04 基线未形成完整对照证据 / κ 尺度不公 → 已补

Table 1 给出真实数据主结果表（8 方法 × 4 关键单元格，MSE×10⁴，数值全部来自 `cc_sas_ablation.json`，未做任何估计填充）。SAS 并非全胜：Load 5% 最优是 Fixed 0.5（5.76 vs SAS 6.42），Congestion 5% 最优是 Hard（9.70）。符合审计"不要求 SAS 在所有单元格都获胜"。

尺度匹配公平调参（新 P3）：$\kappa_m=c\cdot\mathrm{median}_{\mathrm{full}}(Q_{m,b})$，$c\in\{0.01,0.05,0.1,0.25,0.5,1,2,5\}$，各方法 oracle 最优 MSE：

| 情境 / τ | Trip-count | Client-count | SAS |
|---|---:|---:|---:|
| load / 0.05 | 0.00055 | 0.00055 | 0.00061 |
| grade / 0.05 | 0.00056 | 0.00054 | 0.00055 |
| congestion / 0.05 | 0.00139 | 0.00133 | 0.00139 |

→ 公平调参后三者几乎等价，证实"统一 κ 网格让 trip-count 吃亏"的质疑成立，也再次说明 eVED 上贡献均衡、$K_{\mathrm{eff}}$ 的额外价值须由合成实验确立。已写入 §6.5 与 Limitations。

### P0-05 κ 与训练/测试划分 → 已澄清

- κ=5 **固定为主参数**，敏感性在指定网格报告；删除 "chosen on held-out data"（不实）。
- 明确主实验为**目标A：有限总体参考重建**（固定 C_H，同一批 eVED 行程），**不主张新车队泛化**；30 次区间的解释范围限定为"客户端参与引入的不稳定性"。
- 不新增独立车辆验证实验（按审计允许"明确论文不主张新车辆泛化"的最低成本路径）。

### P0-06 声称已报告但正文无证据 → 逐条处置

| 审计指出的声明 | 处置 |
|---|---|
| Gaussian CDF gap is reported | **删除**声称，改为明确 limitation；§3、§7 |
| Full sensitivity reported | 改为指向具体补充产物 `cc_sas_kappa_sensitivity.json`，不再笼统声称 |
| 95% bootstrap CI | 明确为 30 次客户端参与抽样的 percentile 区间，并说明解释范围 |
| Energy correlation CI is wide | 降级为边界结果，保留"区间相对效应宽"但不再作为主实验 |
| Seeds, configs, scripts disclosed | §9 给出真实脚本清单、JSON 清单与 30 次抽样种子公式 |
| Communication cost explicit | §4.3 + §6.6 拆成两个账本（见 §四） |
| Missingness-aware binning 解决问题 | 降级：只在受控注入实验验证，**明确未在真实 enviroCar 上验证** |
| Formally held-out κ selection | 删除，见 P0-05 |

---

## 四、方法学/统计/数据/协议类逐项对账

- **4.1 偏差—方差推导**：补 $\lambda_{\mathrm{opt}}=\Pi_{[0,1]}((V_0+\delta_b^2-C_{b0})/(V_b+V_0+\delta_b^2-2C_{b0}))$，及在 $C_{b0}\approx0$、$\sigma_e^2/N_b$ 可忽略下 $\kappa\approx\sigma_u^2/(V_0+\delta_b^2)$；明确单一 κ 是工程近似。
- **4.2 合成实验限定**：采用"方式一"，§6.10 明确只隔离**均值估计分量**，不宣称完整非线性评分管线最优（未做 ISE 增强，列为待办）。
- **4.3 单调性**：Figure 3 图注改为 descriptive；Table 3 给出实测 $K_{\mathrm{eff}}^{(\tau,r)}$，τ=0.05 时仅 14 个参与客户端、中位数 5.7–8.7，远低于 $K_{\mathrm{eff}}^{\mathrm{full}}$ 最小值 69.7–140.4，正面回应审计"69.7 不可能是本轮实际有效客户端数"。
- **5.1 配对**：§5 明确"同一参与客户端集合、同一参考目标、同一评价行程下所有估计器一起评估"，并披露种子公式。
- **5.2 多重检验**：主假设族 = SAS-A vs Hard × 3 情境 × 4 参与率 = 12 次，Holm 校正；明确 $p=0.016$ 与 $p=0.012$ 校正后不再显著，降级为探索性趋势。其余比较标为 exploratory。双侧 Wilcoxon、配对 ΔMSE 与配对 bootstrap 区间一并说明。
- **5.4 等效性**："indistinguishable" 全部改为 "did not detect a statistically significant difference"，并注明未预设等效区间。
- **5.5 Bootstrap 范围**：§5、§7 明确为客户端参与重复抽样，不代表新车队/未来车辆泛化不确定性。
- **6.2 IPW π_k**：**核查结论是现有实现已正确处理**，属正文披露不足。`cc_sas_r8_biased.py` 用独立 Bernoulli $I_k\sim\mathrm{Bernoulli}(\pi_k)$，$\pi_k$ 归一化到均值 τ 并 clip 0.95，故是真正一阶包含概率；$1/\pi_k$ 作用于客户端级充分统计量（n, Σx, Σx², cross），非最终分数。§6.11 已写明。
- **6.3 数量偏置机制**：改为"consistent with increased contribution concentration"，不宣称因果确认（未做 $K_{\mathrm{eff}}$/最大贡献占比实测分解，列为待办）。
- **7.1 真实 enviroCar 新分箱**：**未完成**，按诚信原则降级主张（§6.9 明确"did not validate"），不伪造结果。列为 P1 待办。
- **7.2 量纲统一**：查明来源为 `CONTEXT_TIERS_VERDICT_REPORT_20261217.md` 与 `cc_context_tiers.json`。`[-0.1713,-0.1713]` 是**标准化后**的 Speed Limit 切点（对应原始 56 km/h 点质量），`[56,64]` 是**原始 km/h** 量纲。§6.8 已统一用原始量纲 56 / [56,64] km/h 并括注标准化值；E5 的 50% 注入网格点 $[-0.0032,-0.0032]$ 单独说明量纲，不再与 eVED 原始量纲混排。
- **7.3 缺失层级**：§5 明确 55% 是 **measurement 级** `Engine Load(%)` 缺失，eVED 注入是"calibrated to observed marginal missingness rate"的压力测试，不称机制复现。
- **7.4 K2 诊断**：§5 给出 GPS 全称（Generalized Propensity Score）、support coverage、Kish ESS 公式 $(\sum w)^2/\sum w^2$、0.80 pass_frac 阈值、协方差正则；"mechanism decomposition" 降为 "Additional diagnostics suggest ..."。
- **7.5 能耗**："truth×stratification" → "energy-proxy and stratification"；降为次要边界结果，注明 derived proxy、单位未文档化（沿用 G2 核验结论）。
- **8.2 通信账本**：查明来源 `cc_m1_score.py` 的 `N_STAT_SCALARS_PER_BIN=5`，即 $\{n,\sum x,\sum x^2,\max,\min\}$，故 1/3/9/27 bins × d=5 × 5 = **25/75/225/675**。SAS 理论最小账本 = $1+2d=11$（安全聚合 $2+2d=12$）。§4.3 与 §6.6 明确"两个账本分别报告、不混用"，未擅改冻结历史数字。

---

## 五、参考文献、排版与投稿材料

### 9.2 / 9.3 / 9.4 参考文献
12 → **17 条**，新增 5 条均已题录级核验：

| 新增 key | 文献 | 核验来源 |
|---|---|---|
| `oh2022ved` | Oh, Leblanc, Peng, IEEE T-ITS 23(4):3302–3312, 2022, DOI 10.1109/TITS.2020.3035596 | OSTI / ACM DL / Google Scholar |
| `broering2015envirocar` | Bröring et al., "enviroCar: A Citizen Science Platform...", Transactions in GIS 19(3), DOI 10.1111/tgis.12155 | Wiley / CNKI |
| `horvitz1952generalization` | Horvitz & Thompson, JASA 47(260):663–685, 1952 | CMU 原文 PDF / DOI 10.1080/01621459.1952.10483446 |
| `cormode2022histograms` | Cormode & Bharadwaj, AISTATS 2022, PMLR 151:1420–1431 | PMLR 官方页 |
| `rosenbaum1983propensity` | Rosenbaum & Rubin, Biometrika 70(1):41–55, 1983 | 标准题录 |

**Zhu 文献（9.3）**：保留具体数字。理由：项目内部 `G2_CITATION_VERIFICATION_20261217.md` §2.2 已完成**原文级核验**（Penn State 机构库原文 "The correlation with drivers' crash records was 0.576 with context versus 0.143 without"，样本 307,204 trips、521 司机）。v0.3 措辞精确化为"correlates with drivers' self-reported crash records ... correlations of model-estimated risk with crash records, not crash rates"。
BibTeX 修正：`james1961estimation` 补 publisher/address；`zhang2022eved` 改 `@misc` 并加 `note={arXiv:2203.08630}`（消除 splncs04 的 empty-journal 警告）；`mase2022contextual` 加 note；`{IEEE}`/`{eVED}`/`{Bayesian}`/`{PMLR}` 等专有名词大小写保护。

### 10.3–10.5 排版与编译
- 五张图从文末集中浮动改为**移到首次引用章节附近**，全部 `\begin{figure}[tb]`。
- 新增 4 张表（`table*` 用于宽表），用 `booktabs`。
- **实际编译通过**：TeX Live 2024 `latexmk -pdf`，产出 `latex/main.pdf`，17 页，17 `\bibitem`，`main.blg` 警告数 0；仅有若干 Underfull/Overfull hbox（最大 30.8pt，为宽表/公式行，不影响可读性）。
- 作者占位符：保留但在 `main.tex` 抬头加 **SUBMISSION NOTE**，明确实名/双盲两种处理路径与 `our prior work` 的匿名化风险；不虚构 ORCID。
- **页数风险（未解决）**：官网 `ic-icc.cn` 首页仅说明 Oral paper 由 Springer LNCS/LNAI/LNBI 出版、截稿 2027-03-15 AoE（与 G2 核验一致），**未公布可可靠核实的 2027 页数上限与超页规则**。当前 17 页；若适用 LNCS 常规 12–15 页限制，需压缩（建议把 Table 1/3/4 移入补充材料或合并、把部分 Limitations 条目压缩）。此项与审计 10.1 的判断一致，列为提交前必须核实项。
- 图片仍为 PNG（审计建议优先矢量 PDF）：现有 5 张 PNG 已随稿提供并可编译，矢量化为后续优化项，不影响本轮证据闭环。

---

## 六、仍未解决 / 提交前待办（诚实清单）

| 优先级 | 事项 |
|---|---|
| P0 | 核实 ICIC 2027 页数上限/超页规则；若 ≤15 页需压缩至合规 |
| P0 | 按会议双盲规则处理作者块与 `our prior work` 自引表述（或实名投稿填真实 ORCID） |
| P1 | 真实 enviroCar 上用 missingness-aware binning 重跑，报告观测箱/缺失箱/最低车辆数/支撑结果（审计 7.1 要求的表格） |
| P1 | 合成实验"方式二"增强：估计条件 σ、CDF、最终评分并计算 ISE（本轮采用方式一限定） |
| P1 | 有偏参与机制实测表：参与数、$K_{\mathrm{eff}}$、最大客户端贡献占比、SAS 权重（审计 6.3） |
| P2 | 图片矢量化为 PDF；Overfull hbox 微调；灰度印刷可读性检查 |
| P2 | 若目标为 Oral/Springer 收录，确认注册与出版条件（官网明确 Oral 与 Poster 出版形式不同） |

---

## 七、本轮文件清单

**新增**
- `paper_en/DRAFT_ICIC2027_v0.3_SubmissionCandidate.md`
- `V03_AUDIT_DISPOSITION_20261217.md`（本文）
- `D:/github/counterfactual-driving-fairness/tools/cc_sas_v03_audit.py`
- `D:/github/counterfactual-driving-fairness/results/cc_sas_v03_audit.json`、`cc_sas_v03_audit.log`
- `paper_en/latex/main.pdf`（及 aux/bbl/blg/log 编译产物）

**重写**
- `paper_en/latex/main.tex`（v0.3）
- `paper_en/latex/references.bib`（17 条）

**未改动（保留为冻结/缺陷版证据）**
- `paper_en/DRAFT_ICIC2027_v0.1.md`、v0.2、`OUTLINE_ICIC2027.md`
- `results/cc_sas_ablation.json`、`cc_sas_r11_synthetic.json`、`cc_sas_r8_biased.json`、`cc_sas_e5_missingness.json`、`cc_sas_kappa_sensitivity.json`、`cc_m1_score_full.json`、`cc_support_killtest_full.json`
- `G2_CITATION_VERIFICATION_20261217.md`、`FROZEN_CRITERIA.md` 及全部判读报告
