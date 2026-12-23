# TITS 大修：新增实验判读报告 + P0 事实核查（2026-12-22）

依据外部模拟审稿意见（"增加实验，然后重构改写论文"）执行。所有数字直接来自
`results/*.json`，未做任何估计填充；负向与不利结果如实保留。脚本位于 `tools/cc_tits_*.py`，
统一入口 `tools/run_tits_experiments.sh`（WSL `/home/lulin/anaconda3/envs/fedscore/bin/python`）。

## 一、P0 事实核查（代码级，决定论文如何改写）

| 编号 | 核查结论 | 依据 |
|---|---|---|
| P0-1 Protocol B global weights | **确实重算**。`g_p_B=global_params(X[mask_client])`、`w_B=critic_w(g_p_B)`；仅 bin boundaries 冻结。现正文 "Bin boundaries and global weights remain centrally frozen" 与之矛盾，须改为「bin boundaries 冻结、CRITIC 权重在 B 下由参与子集重算」 | `cc_sas_v03_audit.py` L185–192 |
| P0-2/3 诊断是否进入主实验评分 | **完全没有**。主实验 `cc_sas_ablation.py` 只用参与子集条件参数 + λ，无 group/individual check、无 fallback。Algorithm 1 声称执行 two-level diagnostic 不成立。须分离：Level 1 distribution-estimation support（影响估计器）/ Level 2 within-vehicle coverage（解释性诊断，不改变每次行程评分） | `cc_sas_ablation.py` L114–176 |
| P0-4 缺失率 | **39.2% 是 track 级**（581/1483 tracks，`cc_envirocar_full.json`）；**55% 是 eVED 注入压力测试的校准率**（`cc_sas_e5_missingness.py` 注释）。两者不同层面、不同阶段。论文统一为 39.2% track 级，55% 明确称 injected missingness rate | 两 JSON + 脚本注释 |
| P0-5 Holm | 12 个主检验 Holm 后：**显著** load τ=0.05(5.53e-6)/τ=0.1(2.98e-4)、grade τ=0.05(2.13e-4)；**不显著** grade τ=0.1(0.0602)、load τ=0.2(0.0657)、τ=0.5 两项；congestion 四项显著但方向为 SAS 变差。摘要「更高参与率 Holm 后不显著」过于笼统，须改 | 由 `cc_sas_v03_audit.json` P2 重算 |
| P0-6 理论层级 | 实际估计的是参数层 (μ,σ)，理论却以 θ=F_b(x) 起手并用条件均值方差，层级错位。须改从随机效应模型 X_ki=μ_b+u_k+ε_ki 出发，θ→μ_b | `cc_sas_score.py` L120–133 |
| P0-7 重构保真度 vs 行为效度 | 主实验目标恒为 C_H（集中式条件评分），属 estimation fidelity；行为效度此前无实验。见下方 E-EXT | `cc_sas_ablation.py` L85–99 |
| P0-8 阈值 | 可补齐：N_min=200 trips/bin、K_min=10 clients/bin、GPS_COVERAGE_MIN=0.60、ESS_MIN=100、PASS_FRAC=0.80、W_FLOOR=0.05、COV_REG=1e-3、κ=5（主）、τ∈{0.05,0.1,0.2,0.5}×30 reps | `a1_synthetic_validation.py`, `a1_real_diagnostic.py` |
| P0-9 单/联合情境 | **三个独立的一维条件化实验**：`bin_labels(Z,[dim])`，每维 3 个 pooled tertile bins；非 3×3×3=27 联合分箱 | `cc_sas_ablation.py` L91–92, `cc_support_killtest.py` DIMS |
| P0-10 通信量 | `1+2d`、`2+2d` 仅适用于**条件 location/scale 与有效车辆数阶段**（n、Σx、Σx²，安全聚合下再加 Σn_k²）。Stage 1 的 CRITIC 权重需交叉积 XᵀX（d(d+1)/2），另有直方图与分箱边界广播，不能并入该 ledger | `cc_sas_score.py` L88–92, `eco_score_model.py` L49–58 |

## 二、E-IMB：车辆贡献不均衡压力测试（`cc_tits_imbalance.json`）

**设计 v2**：固定 K=40 参与车辆、固定有效行程数 N_eff=4000、每 (context, level) 20 次重复；
Dirichlet(alpha) 控制集中度，权重作用于**客户端充分统计量**（w_k = N_TARGET·dirichlet_k/N_k，
故 Σ_k w_k N_k ≡ 4000）；κ=5 主参数 + 尺度匹配 κ=0.05×median(full measure) 复核。

| Context | level | K_eff/K | max client share | hard | fixed 0.5 | trip | client | **SAS** |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| grade | balanced | 0.746 | 0.059 | 2.600 | 3.450 | 2.580 | 2.167 | **2.146** |
| grade | dominant | 0.071 | 0.556 | 34.985 | 11.836 | 34.713 | 27.893 | **9.464** |
| load | balanced | 0.615 | 0.081 | 3.655 | 4.334 | 3.646 | 3.402 | 3.565 |
| load | dominant | 0.086 | 0.546 | 44.627 | 17.006 | 44.212 | 35.381 | **12.679** |
| congestion | balanced | 0.794 | 0.055 | 2.691 | 36.902 | 2.684 | 5.923 | 8.008 |
| congestion | dominant | 0.082 | 0.493 | 27.170 | 43.363 | 26.913 | 24.063 | 52.161 |

（MSE×10⁴，相对 C_H。）

**判读**：
1. grade/load 上 SAS 相对 client-count、trip-count 的优势随 K_eff/K 下降**单调扩大**：
   dominant 档 SAS/client-count 比 0.339(grade)/0.358(load)，balanced 档 0.990/1.048。
   这是「为什么用有效车辆数而不是普通客户端数」的直接证据，回应了审稿人认为「eVED 贡献均衡导致动机削弱」的质疑。
2. trip-count 在集中条件下几乎退化为 hard（dominant: 34.713 vs 34.985），与 C002 结论一致。
3. **congestion 反向**：SAS 在 dominant 档达 52.161，远差于 hard 27.170；与 discrepancy 大导致收缩加偏的主线边界一致，不隐藏。
4. 尺度匹配 κ 结论方向一致（见 JSON `mse_x1e4_scale_matched_kappa`）。
5. 边界：这是**对真实客户端充分统计量的受控加权**，不是自然发生的失衡，也不是新行程/新客户端抽样。

**缺陷→修复留痕**：v1 用「按 Dirichlet 目标从每车无放回抽行程」，受每车可用行程上限约束，
实际总行程从 3975 漂移到 767，违背「固定总行程」前提；v1 输出保存在
`results/cc_tits_imbalance_v1_defect.log`，v2 改为充分统计量加权后 N_eff 恒为 4000。

## 三、E-BV：偏差—方差实证分解（`cc_tits_biasvariance.json`，图数据 `cc_tits_supportgain.json`）

Bias²=mean_i(mean_r Ŝ_i^r − C_H,i)²；Variance=mean_{i,r}(Ŝ_i^r−mean_r Ŝ_i^r)²；恒等式误差 ≤1e-18（已核对）。
`cc_tits_supportgain.json` 含 1080 条 (context, τ, rep, bin) 记录：当前轮 K_eff、λ、分箱 ΔMSE、
全舰队 computed 的 conditional–global discrepancy（仅描述，不用于调参）。

τ=0.05 关键行（MSE×10⁴）：

| Context | hard Bias²/Var/MSE | SAS Bias²/Var/MSE | fixed 0.5 Bias² | global Bias² | discrepancy (bins) |
|---|---|---|---|---|---|
| grade | 0.096 / 8.950 / 9.046 | 2.118 / 3.352 / **5.470** | 3.206 | 11.346 | 0.034–0.242 |
| load | 0.802 / 12.480 / 13.281 | 2.795 / 3.626 / **6.421** | 2.656 | 9.094 | 0.142–0.187 |
| congestion | 0.081 / 9.620 / 9.701 | 25.477 / 3.729 / **29.206** | 36.753 | 79.264 | 0.101–**0.512** |

**判读（本轮最重要的科学结论）**：
- grade/load 的收益确实是**方差降低超过偏差增加**：方差分别降 5.598 / 8.854，偏差仅增 2.022 / 1.993。
- congestion 的损失是**偏差增加远超方差降低**：偏差 +25.396，方差仅 −5.891；其 discrepancy 最大（最高 0.512）。
  这直接实证了 Eq.(8) 中 `κ≈σ_u²/(V_0+δ_b²)` 的 δ_b 项：**收缩效果同时取决于统计支持与情境—全局差异**。
- τ=0.5 时 hard 方差已降至 0.36–0.71，方差收益空间消失，解释主实验收益随参与率衰减。
- fixed 0.5 持续高偏差，说明自适应权重相对固定收缩的价值在偏差侧。

## 四、E-HIST：独立历史参考 + 冻结条件模型（`cc_tits_historical.json`）

时间划分：weeks 1–20 历史（13,297 trips/264 clients）→ weeks 21–30 部分参与更新（6,082 trips/254 clients）
→ weeks 31–54 独立测试（11,840 trips/234 clients）。分箱边界、CRITIC 权重、历史参数均在历史期估计并冻结；
目标为测试期自身全参与条件硬分箱 C_H(eval)。

| Context | frozen global | frozen historical conditional | SAS(历史参考) τ=0.05 / 0.2 / 0.5 | SAS vs frozen-cond p (0.05/0.2/0.5) |
|---|---:|---:|---|---|
| grade | 10.111 | 4.408 | 6.119 / 3.028 / 0.913 | 0.077 / 2.6e-4 / 1.9e-9 |
| load | 9.480 | 2.233 | 7.548 / 3.524 / 1.347 | 3.5e-8 / 0.031 / 6.3e-5 |
| congestion | 80.414 | 2.822 | 39.320 / 8.378 / 2.187 | 1.9e-9 / 1.9e-9 / 2.3e-4 |

**判读（诚实回答「为何不直接保留历史条件模型」）**：
1. SAS 相对 current hard 在低参与率仍显著更优（grade/load τ=0.05 p≤1e-7），
   说明**独立历史全局参考**下收缩机制依然有效，Protocol A 的"historical"解释基本成立
   （current_sas_fullref 与 sas_histref 差距很小，如 grade τ=0.05 为 5.768 vs 6.119）。
2. 但**在低参与率下，直接冻结历史条件模型往往更好**：grade τ=0.05 SAS 6.119 > frozen 4.408，
   load τ=0.05 SAS 7.548 > frozen 2.233（显著更差）。只有当参与率升到 0.2–0.5，
   稀疏条件更新才显著优于冻结模型。这给出明确的部署准则，也限定了方法适用范围，不得隐去。
3. congestion 再次全部方向为负，与主线边界一致。

## 五、E-EXT：外部关联效度（`cc_tits_external.json`）

真值 `energy_per_km`（31,210 条有限值），**不是评分特征**。指标：trip/vehicle Spearman、
车辆固定效应回归（控制 3 个情境协变量）、识别 top-10% 高能耗车辆的 rank AUC。

| Score (以 grade 分层为例) | ρ_trip | ρ_vehicle | FE β | FE p | AUC |
|---|---:|---:|---:|---:|---:|
| global | −0.2060 | −0.4457 | −0.0277 | 3.8e-8 | 0.613 |
| hard | −0.1994 | −0.4450 | −0.0303 | 3.4e-10 | 0.597 |
| SAS | −0.2000 | −0.4464 | −0.0304 | 3.5e-10 | 0.598 |
| SAS τ=0.05 | −0.2025 | −0.4410 | −0.0277 | 5.5e-9 | 0.611 |

congestion/load 分层结论同向（ρ_trip −0.184～−0.209，ρ_vehicle −0.406～−0.479，AUC 0.597–0.630）。

**判读**：评分与单位距离能耗存在**统计显著但效应有限的负关联**（trip 级约 −0.20，
车辆级约 −0.45，AUC≈0.60），且 global/hard/SAS 三种评分的关联强度几乎不可区分。
因此：
- 当前证据支持的是 **estimation fidelity 与 generalization**，**不足以建立 behavioral validity**；
- 论文须明确把三层评价分开，不得把「更接近 C_H」写成「更准确/更公平地评价驾驶行为」；
- 能耗不能作为驾驶质量的真实标签（受车型、动力系统、道路条件影响），只作外部关联效度。

## 六、对论文改写的直接约束

1. 新叙事核心 = 「情境特异性与估计稳定性的权衡」，方法贡献 = 有效车辆数驱动的条件分布估计；
   诊断降为配套机制（Level 1 影响估计器，Level 2 为解释性标志）。
2. 摘要/引言/贡献/结论按三层贡献重写，删除 trustworthiness/falsifiable/pre-specified 高频元叙事。
3. 理论从随机效应模型出发，θ→μ_b；删除「denominator must count clients rather than trips」
   与「necessary condition for sparse scoring」等超出推导范围的强制结论；
   σ_u²=0 时改为「不确定性主要由行程数决定」。
4. 正文可新增：E-IMB 表（贡献集中度）、E-BV 表（偏差/方差）、E-HIST 表（历史参考）、
   E-EXT 一段（外部效度边界）、泛化主表（由 `cc_sas_generalization*.json` 汇总）；
   Fig. 2 用 `cc_tits_supportgain.json` 重绘为当前轮 K_eff × 分箱 ΔMSE（按 discrepancy 着色）。
5. 修正：Protocol B 权重表述、Holm 结论、Table III p 值范围描述、39.2%/55% 口径、
   「一个数量级」→具体百分比、「SAS 退化为 hard」→权重趋近 1、通信量范围、单情境分箱说明。
6. 诚信边界不得删：congestion 加偏、Protocol B 收益消失、τ=0.05 精确主张、个体级不支持、
   明文仿真未端到端、能耗仅作关联效度、E-HIST 低参与率下冻结模型更优。

## 七、缺陷→修复留痕（本轮全部）

| 缺陷 | 修复 | 证据 |
|---|---|---|
| WSL 内联 `for s in ...; do $PY tools/$s.py` 中 `$s` 被外层解析为空 | 改为自包含 `tools/run_tits_experiments.sh`，再由 `wsl.exe -- bash <脚本>` 调用 | 首次运行输出 `tools/.py: No such file or directory`，之后四脚本 RC=0 |
| `cc_tits_external.py` 行对齐断言用原始 CSV 值，未复现 `load_data()` 的 `nan_to_num` | 改为复现 nan 填充并同时核对 `vid` 数组 | 首轮 AssertionError，修复后 RC=0 |
| E-IMB v1 按 Dirichlet 目标从每车无放回抽行程，受每车可用行程上限约束，实际总行程 3975→767 漂移，违背「固定总行程」 | v2 改为对客户端充分统计量施加受控权重 `w_k=N_TARGET·dirichlet_k/N_k`，使 `Σ_k w_k N_k≡4000` 精确恒定 | `results/cc_tits_imbalance_v1_defect.log` 保留 v1 输出；v2 JSON 中 `effective_trips` 恒 4000 |
| 重绘的 support-gain 图为 7 inch 宽三子图，初版以 `figure`+`width=\columnwidth` 插入单栏，压缩后坐标轴文字不可读 | 改为 `figure*` 跨栏 + `width=0.92\textwidth` | 第 5 页初版截图不可读；修复后第 6 页跨栏图清晰，且 overfull 由 2 处降为 0 |

最终稿件：`D:/vibe_research/ccfa-workfiles/federated-driving-score-20261216/paper_en/latex/main_tits.tex`
（973 行、9 页、摘要 242 词、18 条参考文献、0 错误 / 0 未定义引用 / 0 overfull）。

---

# 八、第二轮再审：P0 事实核查 + 三项新增实验（2026-12-22 晚）

依据第二轮外部模拟审稿意见（"设计并运行建议的实验，替换推荐的段落描述以及其他文本、表格和图片修改"）执行。
统一入口 `tools/run_tits_round2.sh`；脚本 `cc_tits_protocol2x2.py` / `cc_tits_fallback_stats.py` / `cc_tits_sash.py`。

## 8.1 第二轮 P0 事实核查结论（代码级）

| 编号 | 结论 | 依据 |
|---|---|---|
| R2-1 Protocol B / Hard 列 | **Protocol B 确实重算 CRITIC 权重**（`g_p_B=global_params(X[mask_client])`、`w_B=g_p_B[2]`）；现有表格的 `Hard` 列使用 `w_full`，即 **Hard-A**；故 "Prop.-B vs Hard" 实为 SAS-B vs Hard-A。A/B 同时改变全局分布与权重，不能单独归因 | `cc_sas_v03_audit.py` L185–206 |
| R2-2 Level 1 fallback | **主实验完全未执行** N_min=200 / K_min=10 的回退；`score_by_params` 对 `params` 缺失的 bin 保留 NaN，`r2_mse` 自动过滤；所有方法共享同一 `fed_params`，**无方法特异的 fallback 规则**。故 §IV-C / Algorithm 1 / §IV-F 三处描述必须统一降级为 descriptive diagnostics + empty/degenerate 回退 | `cc_sas_ablation.py` L114–176、`cc_sas_score.py` L136–153 |
| R2-3 个体 ESS | ESS 在 **N_REF=2000 个 pooled reference draws** 的密度比权重上计算（Kish ESS ≤ 2000），**不是**在 context bins 或 tracks 上；阈值 100 可实现，enviroCar 0.78 通过率无矛盾。但正文 "computed across context bins" 描述有误 | `a1_synthetic_validation.py` L48/L114–137；`cc_second_killtest.json` |
| R2-4 95% 区间 | `mse_ci95` = **30 次抽样 MSE 的 2.5/97.5 percentile**（不是 bootstrap mean CI）；图注 "95% bootstrap intervals" 与正文冲突，统一为 percentile intervals | `cc_sas_ablation.py` L186–190、`cc_make_figures.py` L59 |
| R2-5 集中度实现 | 5 档 Dirichlet alpha = 100/2/0.6/0.2/0.05；表格展示 3 档（balanced/moderate/dominant = 100/0.6/0.05）；**每车一个共同权重 w_k 作用于其所有 bin 的 (n, Σx, Σx², XᵀX)**；允许非整数行程权重；4000 是**总行程权重**而非重新抽出的行程；K_eff 由加权 m_kb 计算；C_H 固定；全局参考未重估 | `cc_tits_imbalance.py` L48–59, L143–210 |
| R2-6 历史实验 evaluation target | 分箱边界 = 历史期各维 tertiles（冻结）；CRITIC 权重 = 历史期全局权重（冻结，所有方法与目标共用）；**仅条件矩由测试期全参与数据计算**。故误差只隔离条件参数估计，不含边界/权重漂移 | `cc_tits_historical.py` L102–127 |
| R2-7 CRITIC 实现 | 是 **CRITIC-DM 变体**（FedDriveScore）：`c_j = Σ_l (1−|ρ_jl|)`，contrast 恒为 1（Phi 变换后等对比度），`w_j = c_j/Σc_m`；**不是**标准 `c_j=s_j Σ(1−ρ_jl)`。正文公式必须按实际实现写 | `eco_score_model.py` L41–58 |
| R2-8 历史表缺失行 / 能耗明细 | τ=0.1 全部三情境、congestion τ=0.2 **已在** `cc_tits_historical.json`；能耗 12 个分方法评分明细**已在** `cc_tits_external.json`。无需重跑，直接补表 | 两 JSON |

## 8.2 E-2x2：信息协议 2×2 因子（`cc_tits_protocol2x2.json`）

固定 context boundaries；因子 1 = 全局分布参数来源（full/subset），因子 2 = CRITIC 权重来源（full/subset）；
A=(full,full)、C=(subset,full)、D=(full,subset)、B=(subset,subset)；λ 恒为 K_eff/(K_eff+5)；种子与冻结审计一致。

τ=0.05 的 MSE×10⁴：

| Context | Hard-A | Hard-B | SAS-A | SAS-C | SAS-D | SAS-B |
|---|---:|---:|---:|---:|---:|---:|
| grade | 9.046 | 9.261 | 5.470 | 9.512 | 5.672 | 9.716 |
| load | 13.281 | 13.533 | 6.421 | 10.957 | 6.661 | 11.279 |
| congestion | 9.701 | 9.769 | 29.206 | 35.021 | 29.336 | 35.091 |

**判读（直接回答 4.1）**：
1. 主效应来自**全局分布参数的来源**：A→C（权重固定 full）ΔMSE = 4.042 / 4.537 / 5.815（grade/load/congestion，p≤2.6e-4）；D→B（权重固定 subset）ΔMSE = 4.044 / 4.619 / 5.755（p≤2.6e-4）。
2. **CRITIC 权重来源效应小一个量级**：A→D（全局固定 full）仅 0.202 / 0.240 / 0.130；C→B 仅 0.203 / 0.322 / 0.070。
3. Hard-A 与 Hard-B 确有差异但很小（load: 13.281 vs 13.533），故必须区分但不会改变定性结论；SAS-B vs Hard-A（p=0.213/0.67）与 vs Hard-B（p=0.371/0.393）均不显著，与原表一致。
4. 结论写法：**"combined effect, dominated by the global-distribution source"**，不得写成 "requires an established fleet-wide reference"（必要性未被证明）。

## 8.3 E-FALLBACK：描述性支持统计（`cc_tits_fallback_stats.json`）

| Context | τ | bin pass rate (N≥200,K≥10) | empty bin rate | trig N<200 | trig K<10 | 排除行程比例 |
|---|---|---:|---:|---:|---:|---:|
| grade | 0.05–0.5 | 1.000 | 0 | 0 | 0 | 0 |
| congestion | 0.05–0.5 | 1.000 | 0 | 0 | 0 | 0 |
| load | 0.05 | **0.844** | 0 | 0.022 | **0.133** | 0 |
| load | 0.1–0.5 | 1.000 | 0 | 0 | 0 | 0 |

**判读（直接回答 4.2 第 5 问）**：主实验中**没有任何 bin 为空、估计器从未触发回退**，所有方法与目标在完全相同的行程集上评估；即使在 τ=0.05（14 车），阈值也只在 load 的 13.3% 个 bin-round 上会被"假设性"触发，且实际未进入估计器。因此 N_min/K_min 明确降级为 descriptive，不影响任何报告数字。

## 8.4 E-SASH：历史条件收缩目标（`cc_tits_sash.json`）——本轮最重要结果

保持 λ_b=K_eff,b,t/(K_eff,b,t+5) 不变，只把收缩目标由历史全局改为**同 bin 的冻结历史条件参数**；
方法：Frozen cond. / Current hard / SAS-G（历史全局）/ SAS-H（历史条件）/ SAS-fullref（全舰队全局，对照）。

MSE×10⁴（SAS-G → SAS-H；括号内为 H vs G 的配对 p）：

| Context | τ=0.05 | τ=0.1 | τ=0.2 | τ=0.5 |
|---|---|---|---|---|
| grade | 6.119 → 4.837 (0.073) | 4.713 → 3.712 (0.023) | 3.028 → 3.002 (0.670) | 0.913 → 0.940 (0.641) |
| load | 7.548 → 4.790 (1.0e-6) | 5.359 → 4.181 (0.006) | 3.524 → 2.699 (1.2e-4) | 1.347 → 1.178 (0.015) |
| congestion | **39.320 → 5.484 (1.9e-9)** | 19.569 → 3.282 (1.9e-9) | 8.378 → 2.548 (5.6e-9) | 2.187 → 0.956 (2.1e-7) |

**判读**：
1. **congestion 的负向结果主要源于收缩目标（全局 vs 历史条件），而非收缩机制本身**：τ=0.05 由 39.320 降至 5.484，且显著优于 Current hard 15.424（p=1.9e-9）；τ=0.5 的 SAS-H 0.956 甚至优于冻结历史条件模型 2.822（p=1.9e-9）。这直接回答评审 16.1 的问题，并支持"support-aware contextual reference updating"方向。
2. grade/load 也有改善（load 四档全显著；grade 仅 τ=0.1 显著，高参与率下两目标等价）。
3. 相对冻结历史条件模型：低参与率（τ=0.05）仍不占优（grade p=0.871 无显著差异；load、congestion p≤3.9e-4 为显著更差）；从 τ=0.2–0.5 起 SAS-H 才显著更优。故"是否更新"与"用何目标"是两个独立决策，结论不得越界。
4. 边界：SAS-H 是**低成本对照实验**（改变参考目标、不改权重与 κ），不是本轮主方法升级；论文仍以 SAS 为主估计器，SAS-H 作为机制验证与未来方向。

## 8.5 对第二轮改写的直接约束

1. 摘要改为评审 6.2 候选（含 64.2%/66.1% 相对 vehicle-count 的数字）；贡献改为 3.1 三条；引言加"相同车辆数/行程数但集中度不同"段。
2. 理论：补齐随机效应假设；新增 eq:riskgain / eq:benefitcondition；Conclusion 不得写 "two determinants of the shrinkage weight"。
3. 经验分解改术语 Emp.\ Bias²，删 `<10^{-18}`；CRITIC 按 CRITIC-DM 变体写公式；通信量表改 `3+2d=13`，复杂度 `O(K_rBd)` → `O(Bd)`。
4. 表格：主表/浓度表/历史表按"每列/每比较最低 MSE"修正加粗；历史表补 τ=0.1 与 congestion τ=0.2；2×2 因子表替换原 protocol 表并区分 Hard-A/Hard-B；新增 SAS-H 表与能耗分方法表；统一 SAS 命名。
5. 删版本痕迹（源码顶部注释、redesigned、genuinely independent、replaces the same-data 等）；删 Level 2 因果推断术语细节；统一 empty/degenerate 回退描述。
6. 诚信边界全部保留：congestion 加偏、Protocol B 收益消失、τ=0.05 精确主张、个体级不支持、明文仿真未端到端、能耗仅关联效度、低参与率冻结模型更优、SAS-H 低参与率不占优。
7. 图片：fig3 图注去 "Redesigned"、fig2 图注改 percentile intervals；图文件本身不变（上一轮已重绘为当前轮 K_eff × 分箱 ΔMSE）。
