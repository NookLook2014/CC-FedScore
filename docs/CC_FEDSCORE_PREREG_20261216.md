# CC-FedScore 预注册草案（P1 idea card + P3 problem spec）

> 生成：2026-12-16 20:09，R1 授权（英文轨投 ICIC 2027）。修订：2026-12-16 21:00（R1.2）、21:31（**R1.4 折中路线**，见 §9）。
> 状态：**G3 已冻结 — claim 层级 = LEVEL_B_GROUP**（kill-test 已执行，按 §4 决策表自动生效，见 §8）。本文件原作用是**在执行 kill-test 之前**把方法、分箱、判据与 claim 层级决策规则写死，防止事后挑阈值；现追加执行结果与解释留痕，**判据、阈值、箱数一律未改**。
> **R1.4（21:31）**：主人拍板「折中路线」= M1 情境箱硬门控专家 + 框架层中性符号 + 第二同构公开数据集（enviroCar）可迁移性验证。R1.4 在**判据层零改动**前提下扩展方法表述与数据范围；第二数据集须**独立重跑 K1/K2**，不得套用 eVED 的 LEVEL_B_GROUP。详见 §9。
> 唯一事实源：`D:/github/counterfactual-driving-fairness/`；查新依据：`LITERATURE_NOVELTY_CHECK_20261216.md`（R1 收敛版）。
> 判读报告：`results/CC_KILLTEST_VERDICT_REPORT.md`。

## 0. 核心纪律（先写死，再看数据）

1. **claim 层级由 kill-test 结果决定，不由作者意愿决定**（§4 决策表）。
2. 冻结诊断函数从 `tools/a1_synthetic_validation.py` **逐字导入**，禁止重实现、禁止改常量。
3. 情境定义与 `tools/a1_real_diagnostic.py` **完全一致**（grade/congestion/load、CONGESTION_SPEED_KMH、MIN_TRIPS、STANDARDIZE、trip key、p_ref），保证与已判 KILL 的 A1 结论可直接对照。
4. 任何阈值改动必须**重新预注册并留痕**，不得在看到 verdict 后调整。
5. 所有结果为脚本真实输出；未执行前一律 `—` 占位。

---

## 1. P1 Idea Card

| 项 | 内容 |
|---|---|
| 科学问题 | 车端数据不共享、且外部情境（坡度/载重/拥堵）与驾驶员行为**混杂**时，如何给出"同情境下"可比的联邦驾驶评分？ |
| 洞察 | FedDriveScore 的 CRITIC-DM 用**全局单一分布假设**：每个行为指标一个全局 CDF。但同一指标在不同情境下分布本就不同，全局 CDF 会把"情境造成的绩效差异"记到驾驶员头上。领域内（Zhu 2017 TRC、TRD 2026、中文不良驾驶行为谱 2020）已证明情境条件化显著改变评价，但**全是集中式**；联邦评分与情境条件化的交叉无占位（查新 §2.6）。 |
| 机制 | ① 把评分改为情境条件化分布混合 `y=Σ_j w_j f_j(x_j \| z)`；② 各客户端上传**按情境箱分组的充分统计量**，安全聚合得到全局条件分布参数；③ 用反事实标准化分 `ψ_d=∫E[y\|d,z']p_ref(z')dz'` 与原始分之差 `Δ_d` 构造**可证伪的情境公平判据**；④ 用 A1/ESS/support 诊断作为前置门禁。 |
| 单一可证伪 claim（待 G3 冻结，层级见 §4） | 情境条件化的联邦无监督评分在统计异构下与集中式效用一致；且其评分对外部情境的依赖性可被已冻结的支撑/重叠判据定量识别，从而给出"评分是否情境公平"的可复现结论。 |
| 证据计划 | K1/K2 kill-test → 主判据（一致性、公平判据、隐私-粒度）→ 消融（分箱数、情境维度、τ）。 |
| 诚信边界 | `VehId≠驾驶人`；坡度/载重为派生/代理字段；A1 PASS 只清重叠前提、不验证 claim；半合成注入不冒充自然改善。 |

---

## 2. P3 Problem Spec（冻结项）

### 2.1 数据与客户端
- eVED 54 周 CSV（5,832,911,693 B，逐文件 SHA-256 已校验）；客户端 = `VehId`（384 个，Non-IID）。
- 原始 VED 静态表仅作载荷/车型先验参考，不进入评分。

### 2.2 情境向量 z（**沿用 A1，不得改**）
| 维度 | 定义 |
|---|---|
| grade | `mean(|Gradient|)` per trip（原始 Gradient 83% 为零、std≈0.003，取幅值） |
| congestion | `frac(speed < 15.0 km/h)` per trip |
| load | `mean(Absolute Load[%])` over non-null timesteps（缺失约 20%，用 pooled median 插补） |

- Trip key = `(VehId, file, Trip)`；`MIN_TRIPS_PER_DRIVER=30`；pooled z-score 标准化（退化维置零并标记）。
- `p_ref` = 所有可评估驾驶员 trip 情境的 pooled bootstrap（N_REF=2000，SEED=20261215）。

### 2.3 情境分箱（**G3 已冻结，R1.2；数值未改**）
- `BIN_METHOD = pooled tertile`：每个 z 维度按全样本三分位切成 3 箱（低/中/高）。
- **主分析为逐维单独分箱**（3 个一维分层，各自独立报告），避免三维组合爆炸与聚类随机性。
- **多维组合（3×3×3=27 箱，或 3 维各取低/高=8 箱）仅作敏感性分析**，不改变主判据。
- 理由：tertile 无超参、可复现、与 A1 的标准化空间一致；不引入 K-means 的随机初始化。

### 2.4 冻结常量（逐字导入，禁止改）
`W_FLOOR=0.05, GPS_COVERAGE_MIN=0.60, ESS_MIN=100.0, SUPPORT_D2_CUTOFF=9.0, PASS_FRAC=0.80, COV_REG=1e-3, SEED=20261215, N_REF=2000`（来自 `a1_synthetic_validation.py`）；`CONGESTION_SPEED_KMH=15.0, MIN_TRIPS_PER_DRIVER=30, STANDARDIZE=True`（来自 `a1_real_diagnostic.py`）。

### 2.5 评分模型（**G3 已冻结，R1.2**）
```
y = Σ_j w_j · f_j(x_j | z)         f_j 为指标 j 在情境箱 z 下的条件 CDF 打分
w_j = 全局 CRITIC 权重（G3 定案：全局权重 + 箱内标准化）
联邦上传：每箱 {n, Σx, Σx², max, min}，Paillier/安全聚合（明文模拟须在 limitations 明示）
```
- **G3 二选一定案（R1.2）**：选「全局 CRITIC 权重 + 箱内标准化」，不选「按情境箱组内估计权重」。理由：① 层级 B 已封存个体公平判据，全局权重向量保证跨情境箱分数**同尺可比**，正是群体层情境标准化所需；② 27 组合箱最小仅 313 trip，箱内重估 CRITIC 权重噪声大且会混淆"情境造成的分布差异"与"指标重要性"；③ 与 FedDriveScore 的全局 CRITIC-DM 构成**受控对照**，novelty 落在"条件 CDF + 箱内标准化 + 按箱充分统计量聚合"，而非权重重估。**此为看到 kill-test 结果后的方法设计决策，不涉及任何判据/阈值改动，故不违反 §0.4。**
- 行为指标域：沿用 `DATA_DICTIONARY.md` 的 5 类行为指标（**评分/真值/情境三角色分离不变**）。
- 能耗真值 `energy_per_km` 仅用于**情境标准化之后**的有效性校验，不进入评分（防循环论证）。

---

## 3. Kill-test 设计（两级，先于任何 claim）

> 脚本：`tools/cc_support_killtest.py`（逐字导入 `diagnose_driver`）。输出 `results/cc_support_killtest_{pilot,full}.json`。

| 级 | 问题 | 度量 | 判据（草案，待 G3） |
|---|---|---|---|
| **K1 群体层** | 情境条件化评分**是否可估计**？ | 每个主分析箱的 `n_trips` / `n_drivers`；`ESS` 与 `support_coverage` 作**诊断报告，不硬判**（高斯密度比在箱级样本可估计性问题上不适用） | 所有主分析箱 `n_trips ≥ 200` 且 `n_drivers ≥ 10` → **PASS**，否则 KILL |
| **K2 个体层** | 个体**反事实公平判据是否可辨识**？ | 对每个驾驶员，用冻结 `diagnose_driver` 在**逐维离散化（tertile 箱中心替换）**的 z 上算 `gps_coverage / support_coverage / ess / passed` | 3 个逐维分层**各自** `pass_frac ≥ PASS_FRAC(0.80)`，**主 K2 = 三者全部 PASS**（保守），否则 KILL（与 A1 同规则，可直接对照） |

> **R1.1 修订留痕（执行前）**：K1 初稿曾要求 `ESS ≥ ESS_MIN` 且 `support_coverage ≥ 0.60`。复核后认为 K1 问的是"箱内能否估计 CDF/CRITIC 参数"（样本量与驾驶员覆盖问题），而非 positivity；高斯密度比在该场景下不具判据意义，故改为 `n_trips/n_drivers` 双阈值，ESS/support 降为诊断量。K2 仍逐字使用冻结 `diagnose_driver`，保证与 A1 可比。**此为看到任何 kill-test 输出之前的修订。**

**K2 与 A1 的关系（必须写进论文）**：A1 在连续 z 上判 KILL（pass_frac=0.5094）；K2 在**离散情境箱**上重算，若仍 KILL，则"同一驾驶员跨情境可比"这一前提在 eVED 上不成立，属**数据层面结论**，不是方法失败，须如实报告并触发 §4 降级。

**必报的诊断细节**（不得只报 ESS）：gps_coverage / support_coverage / ESS / 密度比 / MIN_TRIPS 敏感性（10–100）——沿用 `tools/README_A1_REAL.md` 的方法学教训。

---

## 4. Claim 层级决策表（**写死，禁止事后挑**）

| K1 | K2 | claim 层级 | 可写的内容 | 不可写的内容 |
|---|---|---|---|---|
| KILL | — | **KILL** | 如实报告"情境分箱支撑不足"，英文轨退回换数据/重新预注册或改投降级 claim（须主人裁决） | 不得宣称任何情境条件化结论 |
| PASS | KILL | **层级 B（群体层）** | 情境条件化的**联邦评分** + 群体层情境标准化 + 隐私-粒度权衡；明确"个体反事实公平不可辨识"为 negative result | 不得写 `ψ_d`/`Δ_d` 个体公平判据，不得称"对驾驶员可归因" |
| PASS | PASS | **层级 A（完整）** | 上述 + 反事实标准化分 `ψ_d` + `Δ_d` 分布检验（情境公平可证伪判据） | — |

> 决策表在**看到 kill-test 输出之前**生效。若结果与预期相反，按表执行，不改判据、不改箱数凑 PASS。
>
> **执行结果（2026-12-16 21:00）**：实际落在第二行 `PASS + KILL` → **层级 B（群体层）已自动生效**。第一、三行未触发，永久封存；层级 A 的 `ψ_d`/`Δ_d` 在本轮数据上不得写入论文。

## 5. 主判据（**G3 已冻结，R1.2；层级 B 适用**）

| 判据 | 度量 | 阈值（已冻结） | 状态 |
|---|---|---|---|
| P1 情境条件化联邦一致性 | 联邦 vs 集中评分 R² / MSE（τ=1.0 主判据，τ∈{0.1,0.5} 敏感性） | R² ≥ 0.99 且 MSE ≤ 1e-3 | **冻结·待执行** |
| P2 情境公平判据 | `Δ_d` 分布差异、标准化前后评分-情境相关性下降 | — | **封存（仅层级 A 适用；本轮不得执行、不得写入）** |
| P3 隐私-情境粒度 | 箱数 vs 通信开销 / 聚合精度曲线 | 报告曲线，不设硬阈值 | **冻结·待执行** |
| P4 有效性（顺序：先标准化后测） | 情境标准化后评分 vs `energy_per_km` 的 Spearman ρ | 不设正向阈值，**负结果照实报**（中文轨对照值 ρ=−0.060, p=0.328，不得冒充本轨结果） | **冻结·待执行** |

- 统计协议（已冻结）：≥5 个随机种子报均值±标准差；显著性 α=0.05，多重比较 Holm 校正。
- 阴性结果（K2 KILL）作为**独立必报章节**，不属于 P1–P4 任何一项，不得因主判据结果好而删减。

---

## 6. 与中文轨 Eco-FedScore 的边界

- 中文轨沿用 `FROZEN_CRITERIA.md`（C1/C2/C3 已冻结）与 `results/eco_*`，**不因本文件改动**。
- 英文轨新建 `tools/cc_*.py` / `results/cc_*`，**不覆盖** eco 脚本与结果（见 `DUAL_TRACK_PLAN.md` §3）。
- 两稿共享数据须互相引用、透明声明；任一时刻只一稿在投。

## 7. Gate 状态（2026-12-16 21:00 快照；**R1.4 后最新状态见 §9.6**）

| Gate | 状态 |
|---|---|
| G1 立项 | 已授权（R1） |
| G2 引用核验 | 未通过（B 级 5 条待核，TRD 2026 虽为 A 级但投稿前仍建议核原文全文） |
| G3 claim/阈值冻结 | **已冻结 = LEVEL_B_GROUP**（按 §4 决策表自动生效；§2.3 分箱、§3 判据、§5 阈值一并冻结，未改任何数值；§2.5 权重方案 R1.2 定案） |
| G4 设计冻结 | 未通过（主实验脚本 P1/P3/P4 未实现、结果未出） |
| kill-test | **已执行**：K1 PASS / K2 KILL → LEVEL_B_GROUP（产物与判读见 §8 及 `results/CC_KILLTEST_VERDICT_REPORT.md`） |

---

## 8. 执行结果与修订留痕（R1.2，2026-12-16 21:00）

### 8.1 执行记录
- CodeBuddy 在 WSL Ubuntu 用 `/home/lulin/anaconda3/envs/fedscore/bin/python`（numpy 1.24.4 / pandas 2.0.3）执行 `run_cc_killtest.sh full`；54 周文件、265 名可评估司机。
- 产物：`results/cc_support_killtest_full.json`、`results/cc_killtest_full.log`，另有 `results/CC_KILLTEST_VERDICT_REPORT.md`（Agent 判读报告）。
- pilot 冒烟 `exit 4 / no eligible drivers after collate`（单周 ≤5 trip/车 vs 冻结 `MIN_TRIPS_PER_DRIVER=30`），**已知设计缺陷，不作判读**；未擅自修改冻结配置。详见判读报告 §6。
- 环境注意：`/mnt/d/...` 路径只在 WSL 内有效；Git Bash 直连需经 `wsl` 调用，且 heredoc / MSYS 路径转换会出错，PowerShell 调用 WSL 可规避。

### 8.2 判读（决策表自动生效）
| 级 | 结果 | 关键数值 |
|---|---|---|
| K1 群体层 | **PASS** | 9 个主分析箱 n_trips 10406–10407、n_drivers 202–265；27 组合箱 `n_empty=0`、min 313（敏感性） |
| K2 个体层 | **KILL** | grade 0.5547(147/265)、congestion 0.6264(166/265)、load 0.5245(139/265)，均 < 0.80 |
| claim | **LEVEL_B_GROUP** | 群体层情境标准化；个体 `ψ_d`/`Δ_d` 不可辨识，作阴性结果报告 |

### 8.3 R1.2 修订留痕（**解释层 / 设计层，判据层零改动**）
1. **§3 预期收敛**：原写"若 K2 仍 KILL 则属数据层面结论，不是方法失败"。post-verdict 诊断显示 grade/congestion 分层为**完全相同的一批 59 名司机**（跨维集合 Jaccard=1.0）、`leverage_max_d2≈5.45e5`、`w_median=0`、全部判负，load 分层该集合为空，属逐维箱中心离散化后协方差近奇异的**估计伪影**；load 分层另有 65 名 `w_median=0` 且 `gps/sup` 低。故 K2 KILL 应表述为「**数据跨情境支撑不足 + 离散化估计伪影共同导致**」，不得单独归因数据本质，也不得据此反调箱数/阈值凑 PASS。
2. **§2.5 二选一定案**：全局 CRITIC 权重 + 箱内标准化（理由见该节）。
3. **§5 封存 P2**，冻结 P1/P3/P4 与统计协议；阴性结果设为独立必报章节。
4. **未改清单**：`N_BINS=3`、`K1_MIN_TRIPS=200`、`K1_MIN_DRIVERS=10`、`PASS_FRAC=0.80`、`MIN_TRIPS_PER_DRIVER=30`、全部 `a1_synthetic_validation` 冻结常量、`diagnose_driver`、A1/eco 脚本与结果 —— **逐字未动**。

> R1.2 发生在看到 verdict 之后，仅涉及**结论解释与设计选择**，不涉及任何判据/阈值，故不构成事后挑阈值；已在文档中显式留痕以便审稿与复现核查。

### 8.4 已裁决事项：通用化与 MoE（R1.3 提出 21:20 → **R1.4 拍板 21:31**）

主人两点提议：① CC-FedScore 不限定驾驶表现评分场景、做成相对通用评分方法以便用其他公开数据集；② 考虑混合专家（MoE），每个专家从不同角度评估。

按 Auto Research 纪律**先查新再定方法**，已完成 `NOVELTY_ADDENDUM_MOE_GENERAL_20261216.md`，要点：
- **MoE 不产生新 novelty**：FedDriveScore 的 CRITIC-DM 本身即"指标分布混合"（专家=`f_j`、静态全局权重=`w_j`）；驾驶领域内场景自适应专家/情境动态激活权重已多处占位。仅可作**方法表述/参数化升级**，推荐 M1「情境箱硬门控专家」（与冻结判据零冲突、无需梯度上传）。
- **彻底通用化风险高**：通用联邦评分（FedScore JBI 2023）、域条件化评分（ScoreLens）、通用 FL MoE 均占位，且与 R1「只在驾驶行为领域内论证」冲突、需重开 G2。推荐折中「框架通用表述 + 领域内证据 + 第二公开数据集可迁移性验证」。
- **换/加数据集 = 预注册 §4 备选②**：必须 R1.4 重新预注册并**独立重跑 K1/K2 kill-test**，不得把 eVED 上的 LEVEL_B_GROUP 结论套到新数据。

**裁决（21:31）**：主人选择**折中路线**（选项 1）= M1 情境箱硬门控专家 + 框架层中性符号 + 第二数据集可迁移性验证 + R1.4 重新预注册。彻底通用化（选项 2）与仅文档层 MoE 术语重述（选项 3）**均未采纳**。完整 R1.4 修订见 §9；G3 冻结的 LEVEL_B_GROUP、`ψ_d`/`Δ_d` 封存、§2.5 权重定案、§5 判据、K2 KILL 阴性结果**一律未改**。

---

## 9. R1.4 修订：折中路线（2026-12-16 21:31，主人拍板）

> 依据：`NOVELTY_ADDENDUM_MOE_GENERAL_20261216.md`（MoE/通用化查新）、`SECOND_DATASET_NOVELTY_CHECK_20261216.md`（第二数据集查新选型）。
> **性质**：方法**表述/参数化**升级 + 数据范围扩展；**判据层零改动**，不构成事后挑阈值（§0.4）。
> 授权边界：只批准折中路线；不批准彻底通用化、不批准把 MoE 写成新 novelty、不批准解锁 P2。

### 9.1 框架层中性符号（满足"相对通用、方便换数据集"）

方法定义改用中性记号，**不出现"驾驶/driver"字样**，但 novelty 论证仍锚定驾驶行为领域内空白（R1 范围收敛不变）：

| 符号 | 中性含义 | eVED 实例化 |
|---|---|---|
| `k ∈ K` | 客户端（数据不出本地） | `VehId`（384） |
| `i` | 评分单元 | trip `(VehId, file, Trip)` |
| `x_i ∈ R^d` | 行为指标域（无标签） | 5 类行为指标 |
| `z_i ∈ R^p` | **外部情境协变量**（非行为、不进评分） | (grade, congestion, load) |
| `b = B(z)` | 情境分箱指示（pooled tertile） | 3 维逐维分层 |
| `G_b` | 箱 b 的充分统计量 `{n, Σx, Σx², max, min}` | 按箱上载，安全聚合 |
| `w_j` | 全局客观权重（CRITIC） | G3 定案：全局权重 + 箱内标准化 |
| `t_i` | 外部绩效真值（仅用于标准化**之后**的有效性校验） | `energy_per_km` |

> 这一层只是**符号与接口**，不改变 §2.2–§2.5 的任何数值或估计量；换数据集时只需替换"实例化"一列，判据层逐字复用。**论文 Related Work 仍按 R1 只在驾驶行为领域内论证**，通用 FL/评分方法继续作为背景对照（`NOVELTY_ADDENDUM` §4）。

### 9.2 M1 情境箱硬门控专家（形式化，与冻结项等价）

```
y_i = Σ_b  1[ z_i ∈ b ] · f_b( x_i | z_i ∈ b )
f_b(·) = Σ_j w_j · f_{b,j}(x_{i,j})        # 箱 b 内的条件 CDF 打分器
gating  = 1[z ∈ b]                          # 硬门控：tertile 分箱指示，无参数、无梯度
```

- **专家** = 情境箱 `b` 内的条件 CDF 打分器 `f_b`；**门控** = 分箱指示函数；**权重** `w_j` 仍为 §2.5 冻结的全局 CRITIC 权重。
- 与 FedDriveScore 的区别（**仅表述层**）：其"专家"是**指标级** `f_j`、权重 `w_j` 静态全局；M1 把专家换到**情境箱级**、用硬门控激活。`w_j` 未改成 `w_j(z)`，故**不推翻 §2.5 G3 定案**。
- **等价性证明（零冲突的核心）**：`1[z∈b]` 恰好选出该箱的充分统计量 `G_b`；`f_b` 即按箱聚合后的条件 CDF + 箱内标准化。因此 M1 **逐字等价于** §2.5 已冻结的「按情境箱分组的充分统计量上传 + 全局 CRITIC 权重 + 箱内标准化」，聚合仍是 `G` 的安全求和，不引入梯度/参数上传、不改变 `diagnose_driver`、不改变任何判据或箱数。
- **novelty 声明**：M1 是**方法表述/参数化升级，不产生新空白点**（FedDriveScore 自身即分布混合/专家同构，驾驶领域内场景自适应专家已占位，见查新增补 §2/§3）。论文 contribution 仍为 §2.6 的「联邦 × 情境条件化 × 情境支撑可证伪判据」；MoE 术语只出现在 Method 形式化与 Related Work 对照，**禁止写成"首个 MoE 驾驶评分"**。
- 不采纳 M2（解析式软门控）与 M3（学习式稀疏 MoE）：M2 需重注册门控参数估计、M3 与 Paillier 充分统计量聚合不兼容且通用 FL MoE 已高度占位。

### 9.3 第二数据集预注册（enviroCar，独立 K1/K2）

选型依据与字段映射见 `SECOND_DATASET_NOVELTY_CHECK_20261216.md` §2–§4（官方 API/CSV 表头级【A】证据）。**冻结映射**：

| 项 | 冻结值 |
|---|---|
| 数据集 | enviroCar open XFCD（52°North，ODbL，官方 `https://envirocar.org/api/stable/`） |
| 客户端 `k` | `sensor.id`（匿名传感器/车辆；**≠驾驶人**） |
| 评分单元 `i` | `track.id`（一条 track = 一次行程，不再切 trip） |
| `z[0]` grade | `mean(|Δ GPS Altitude / Δ horizontal distance|)` per track —— **坡度代理**（eV ED 的 `Gradient` 是地图派生道路坡度，语义不同） |
| `z[1]` congestion | `frac(Speed(km/h) < 15.0)` per track —— 沿用冻结 `CONGESTION_SPEED_KMH=15.0`，完全同构 |
| `z[2]` load | `mean(Engine Load(%))` per track，缺失用 pooled median 插补 —— **代理**（与 eVED `Absolute Load[%]` 为不同 OBD PID） |
| 标准化 / `p_ref` | pooled z-score（退化维置零并标记）；`p_ref` = 可评估客户端 trip 情境的 pooled bootstrap（N_REF=2000, SEED=20261215），**逐字同 §2.2/§2.4** |
| 评分行为域 `x` | 由 `Speed(km/h)`、`Throttle Position(%)`、`Rpm(u/min)` 派生**同构 5 指标域**；enviroCar 无 `Speed Limit[km/h]`，`overspeed` 须用代理或显式剔除并在结果中报告，**不得**复用 eVED 指标名冒充同一指标域 |
| 真值 `t` | `Consumption(l/h)` → `consumption_per_km`（或 `CO2(kg/h)`）；`Consumption (GPS-based)` 作稳健性参考。覆盖率**不预设**，先探测 |
| 冻结阈值 | `MIN_TRIPS_PER_DRIVER=30`、`N_BINS=3`、`K1_MIN_TRIPS=200`、`K1_MIN_DRIVERS=10`、`PASS_FRAC=0.80` 及全部 `a1_synthetic_validation` 常量 —— **逐字沿用，不得为凑 PASS 调整** |

**三步执行门禁**（副作用边界写死）：

| 步 | 动作 | 产物 | 允许副作用 |
|---|---|---|---|
| S1 | 只读探测 `/sensors`、`/tracks` 元数据 + 单条 track CSV 表头/前若干行 | `results/cc_ec_probe.json` | 只读网络 + 写 1 个小 JSON；**不下载全量数据、不动任何既有产物** |
| S2 | 依据 S1 结果决定下载规模与校验方式，单独给指令 | `data/envirocar/`（待定） | 需先报告下载字节数；许可 ODbL，只引用不重分发第三方派生内容 |
| S3 | 独立重跑 K1/K2 kill-test | `results/cc_second_killtest.json` | 逐字导入 §3 冻结判据函数；不覆盖 `eco_*` / `cc_support_killtest_*` |

> **S1 未通过前不启动 S2/S3**；若 S1 显示字段/规模不满足 D1–D7，换数据集须重新查新 + 重新预注册，禁止静默替换。

### 9.4 跨数据集 claim 层级决策表（**写死，禁止用第二数据集反升级主结论**）

| 第二数据集 K1 | 第二数据集 K2 | 第二数据集独立层级 | 论文最终可写内容 |
|---|---|---|---|
| KILL | — | **KILL** | 如实报告"跨数据集可迁移性失败"；主稿仍为 eVED 的 LEVEL_B_GROUP，不升级、不降级 |
| PASS | KILL | **LEVEL_B_GROUP** | 与 eVED 结论一致 → 可写"两个独立数据集均显示个体反事实公平不可辨识"，**阴性结果被跨数据集复现**（这是折中路线的最大收益） |
| PASS | PASS | **LEVEL_A_FULL（仅该数据集）** | **禁止**据此把主稿升级为层级 A；`ψ_d`/`Δ_d` 仍封存，P2 仍不解锁。若主人要升级，须**另行裁决并重新预注册**，且须解释为何 eVED 上 K2 KILL |

**硬规则**：
1. 论文最终 claim 取**两数据集的下界**，且**主稿 claim 仍为 eVED 的 LEVEL_B_GROUP**（G3 冻结，不改）。
2. `ψ_d`/`Δ_d`、P2 情境公平判据**继续封存**；R1.4 **不解锁**层级 A。
3. 第二数据集任何 KILL 均记为**跨数据集可迁移性阴性结果**，独立章节报告，不调阈值、不改箱数、不删。
4. 两数据集共享代码/判据但**结果集独立命名**（`cc_second_*`），互相引用、透明声明，不得把一组结果冒充另一组。

### 9.5 未改清单（R1.4 判据层零改动，逐项确认）

- §4 决策表、§3 K1/K2 判据、§5 P1/P3/P4 阈值与统计协议（≥5 种子、α=0.05、Holm）——**未改**；P2 仍封存。
- §2.2 情境定义、§2.3 分箱、§2.4 冻结常量、§2.5 权重定案——**未改**。
- `N_BINS=3`、`K1_MIN_TRIPS=200`、`K1_MIN_DRIVERS=10`、`PASS_FRAC=0.80`、`MIN_TRIPS_PER_DRIVER=30`、全部 `a1_synthetic_validation` 冻结常量与 `diagnose_driver`——**逐字未动**。
- eVED 上已实测的 K1 PASS / K2 KILL / **LEVEL_B_GROUP**、`ψ_d`/`Δ_d` 封存、K2 KILL 阴性结果与机制分解结论——**未改、未重算**。
- 中文轨 Eco-FedScore 的 `FROZEN_CRITERIA.md`、`results/eco_*` 与双轨错开投稿规则——**未改**。

### 9.6 Gate 状态（R1.4 后）

| Gate | 状态 |
|---|---|
| G1 立项 | 已授权（R1）+ 折中路线已拍板（R1.4） |
| G2 引用核验 | **未通过**（原 5 条 B 级 + 增补报告 ≤10 条候选 + 第二数据集 6 条证据待销账；数量上升，未减） |
| G3 claim/阈值冻结 | **已冻结 = LEVEL_B_GROUP**（未改；R1.4 只在表述层与数据范围扩展） |
| G4 设计冻结 | 未通过（P1/P3/P4、S1、S2 下载、S3 独立 K1/K2 **全部已执行并判读**；余初稿撰写、消融与 B 级引用销账） |
| kill-test | eVED 已执行并判读；**第二数据集已独立重跑：K1 KILL / K2 KILL → 独立层级 KILL**（§9.9、`results/S3_CROSS_DATASET_VERDICT_REPORT.md`） |

> **立即推进**：实验链已全部跑完（指令 1/2/3/5/6/8/9/7 完成）；**无待执行实验指令**。下一步为论文层工作：把跨数据集阴性结果章节写入 LNCS 初稿、补消融、销账 B 级引用。见 `CODEBUDDY_INSTRUCTIONS_20261216.md` §11。

### 9.7 执行结果与解释留痕（2026-12-16 21:50，判据层零改动）

> 依据 `results/cc_m1_score_full.json`、`cc_m1_score.log`、`cc_ec_probe.json`、`cc_ec_probe.log`（WSL 执行，逐字段核对）。完整判读见 `results/M1_MAIN_VERDICT_REPORT.md`。**本节只记录结果与解释，不改 §3/§4/§5/§9.3/§9.4 任何判据、阈值或箱数。**

**M1 主实验**（`LEVEL_B_GROUP` 未变、`ψ_d`/`Δ_d` 与 P2 仍封存）：
- **P1 = PASS**（规则 `R²≥0.99 且 MSE≤1e-3`，3 个逐维分层保守全 PASS）：τ=1.0 三维 R²=1.0、MSE 6.2e-30 / 1.56e-29 / 4.11e-30。**诚实澄清**：τ=1.0 时 `k=ceil(1.0×265)=265` 即全体客户端，联邦充分统计量累加与集中式在数学上等价，`R²=1.0` 是**代数恒等 + 浮点求和顺序差异**，验证的是实现正确性，**不是经验精度收益**。带信息量的是 τ∈{0.1,0.5} 五种子敏感性（R² 0.971–0.983 / ≈0.997），属客户端抽样误差而非聚合失效。
- **P3 = 报告曲线，无硬阈值**：箱数 1/3/9/27 → 通信标量 25/75/225/675，`r2_vs_global` 1.0 / 0.9451 / 0.6060 / 0.5458；27 组合箱最小样本 313，与 K1 的 `combination_bins_sensitivity.min=313` 精确吻合。
- **P4 = 无正向阈值、不判 PASS/FAIL**：主设定 grade×`energy_per_km`，`n=31210`，`ρ_after=-0.1991`、`ρ_before=-0.1994`（**Δρ=+0.0003**）；`p` 打印为 0.0 是 n≈3.1e4 下 **scipy 浮点下溢**，须写作 `p<1e-300`，不得写成 "p=0" 或宣称极显著。ρ 为弱负相关、方向符合 `-rho` 约定但效应量小；9 组真值/分层组合 |Δρ| ≤ 0.0074。
- **组合发现（写入 Discussion）**：P3 表明情境条件化**实质改变分数**（非恒等变换），P4 表明该改变**未改善外部有效性**（Δρ≈0）→ "**可条件化 ≠ 更有效**"，支持把 claim 停留在 LEVEL_B_GROUP。

**S1 gate 裁决 = 有条件通过**（status=OK，3 个 200，wanted 12/13，只读保证成立；**不产生实验结论**）：
- `n_tracks=100`、`n_sensors=89` 是 `/tracks` 默认 `limit=100` 首页与字节上限子集，**非总量**。新增【A】级证据：`/api-docs` 的 `limit` 默认 100 / `page` 默认 1 / `Range` header / `Content-Range` 正则；API root `counts.tracks=38578`、`sensors=1026`、`measurements=11252179`。D1/D2 在规模层面可满足，**不换数据集**；是否满足 `MIN_TRIPS_PER_DRIVER=30`/`K1_MIN_TRIPS=200` 须由 S3 独立判定，不得预设。
- `Throttle Position(%)` 缺失属**逐 track 字段覆盖率**问题（官方表头有、该 track 无），`cc_second_killtest.py` 将其列为 `OPTIONAL` → **不阻塞 S3**；但 §9.3 冻结的"同构 5 指标域"无法逐字实例化，S2 之后须显式处理并报告，**不得复用 eVED 指标名**。
- `/tracks/{id}.csv` 实测 200 但 OpenAPI **未文档化** → 未文档化端点，稳定性风险写入 Limitations。
- **仍需 S2 前置只读探测**：S3 需要 `sensor_id`，而 `/tracks` 列表项与 CSV 表头均不含 → 先落 `tools/cc_ec_s2_probe.py` + `run_cc_ec_s2_probe.sh`（5 次小 GET，约 1.25 MB 上限，不持久化响应体），指令见指令文档 §9 指令 8；**S2 批量下载与 S3 仍未启动**。

**未改清单复核**：§9.4 决策表**未触发**（第二数据集 K1/K2 均未执行）；最终 claim 仍为 eVED 的 `LEVEL_B_GROUP`；§9.5 与 §9.4 硬规则逐项仍成立；未重算 K1/K2、未调阈值、未改箱数、未覆盖任何既有产物。

### 9.8 S2 预检判读与下载契约冻结（2026-12-16 22:08，判据层零改动）

> 依据 `results/cc_ec_s2_probe.{json,log}`（WSL，`exit=0`，逐字段核对）与 `results/S2_PREFLIGHT_VERDICT_REPORT.md`。本节**只**做结构判读与 S2 下载契约冻结；§3/§4/§5/§9.3/§9.4 的判据、阈值、箱数、冻结常量一律未改。

**预检结果**：5 次 GET 全 200，`errors=[]` / `decode_errors=[]`；`/tracks?limit=5&page=1/2` 的 `Content-Range` 为 `items 0-5/36848` / `items 5-10/36848`，`page2_differs_from_page1=True`，`Link rel=last page=7370`（36848/5≈7370，自洽）；`/sensors` 1026；`/tracks/{id}/measurements` 单 track 133 个 measurement。

**两处必须留痕的更正**：
1. **静态 caveat 被实测证伪**：`cc_ec_s2_probe.py` 的静态 caveat 与 §9.7 末段曾写「`/tracks` 列表项不含 sensor」；真实 `list_item_keys = begin/end/id/length/sensor(dict(2))/status` —— **列表项已内嵌 `sensor`**，S2 在索引阶段即可 join，**不需要**逐 track 拉 `/tracks/{id}`（实测单条 148,752 bytes / 133 features）。该更正不改变任何判据，只改变 S2 请求数与字节预算。
2. **两个"总数"口径不同**：`/tracks` 的 `Content-Range` = **36848** vs 上轮 API root `counts.tracks` = **38578**（差 1730）。不做因果猜测；**S2 以 Content-Range 为准**，root counts 仅作上界参考，差异与 "server-reported total may change" 写入 Limitations 与 `fetch_manifest.json`，不得混用。

**仍未确认项（禁止猜 API）**：`properties.sensor` 的 160 字符 preview 未显示 `id` 键，故 **sensor id 的确切键路径未确认**。S2 脚本已实现递归发现 24-hex id 值，零个或多个歧义即 `exit 4` 打印结构键，发现路径写入 manifest 供复现核查。

**S2 下载契约（冻结，选取规则与结果无关）**：
- 阶段 A 索引：`GET /tracks?limit=100&page=k` 至 `Content-Range` 覆盖完毕或 `MAX_INDEX_PAGES=400`，累计 ≤ `MAX_INDEX_BYTES=16 MB`；取 `id` + `sensor` 完成 join，写 `data/envirocar/track_index.json`。
- 选取（**把 S3 的 `collate` 前移以控字节，不是凑 PASS**）：仅保留 track 数 ≥ `MIN_TRIPS_PER_DRIVER=30` 的客户端 → 每客户端按 `track_id` 字典序取前 `CAP_TRACKS_PER_CLIENT=60` → 全体字典序取前 `MAX_TRACKS=1500`；`S3 仍独立重跑 collate 与 K1/K2`。
- 阶段 B：`GET /tracks/{id}.csv`（未文档化端点，S1 实测 200），单条 ≤ `MAX_CSV_BYTES=512 KB`、累计 ≤ `MAX_TOTAL_BYTES=192 MB`，`SLEEP=0.12 s`、`TIMEOUT=20 s`，失败记录不重试；输出统一长格式 `data/envirocar/tracks.csv`（S3 `REQUIRED` 5 列齐备，CSV 的 `id` 重命名 `measurement_id`），`Throttle Position(%)` 允许全空；写 `fetch_manifest.json`（GET 数/字节/sensor-id 路径/两口径差值/选取统计/失败/sha256）。`tracks.csv` 已存在则 `exit 6`，不覆盖。
- **副作用上界**：索引 ≤400 GET/16 MB + CSV ≤1500 GET/192 MB ≈ ≤1900 GET / ≤208 MB；只写 `data/envirocar/` 三个文件 + `results/cc_ec_s2_fetch.log`；不启动 S3、不动既有产物。ODbL：本地中间格式、署名 + Share-Alike、不重分发。

**未触发/未改复核**：§9.4 决策表仍未触发（第二数据集 K1/K2 未执行），最终 claim 仍为 eVED 的 `LEVEL_B_GROUP`，`ψ_d`/`Δ_d` 与 P2 继续封存；§9.5/§9.7 结论、M1 主实验、`eco_*`/`cc_*` 既有产物一律未动；S2 不判定任何判据。

### 9.9 跨数据集执行结果与判读留痕（2026-12-17 00:10，判据层零改动）

> 主人已放行 WSL 权限并授权自主执行；本轮 **S2 下载与 S3 独立 K1/K2 均由 WSL 直连完成，无人工中转摘要**。依据 `data/envirocar/fetch_manifest.json`、`data/envirocar/tracks.csv`、`results/cc_second_killtest.{json,log}`，完整判读见 `results/S3_CROSS_DATASET_VERDICT_REPORT.md`。**本节只记录结果与解释，不改 §3/§4/§5/§9.3/§9.4/§9.8 任何判据、阈值、箱数或选取规则。**

**S2 契约执行**：`dry` 预演与正式运行 Stage A 逐字段一致（369 GET / 12,329,309 B / 36848 tracks / `properties.id` 单候选无歧义 / 579→232→12661→1500）；Stage B 1500 GET / 137,275,705 B / 605,535 行 / 2 次网络失败（TLS EOF、handshake timeout，记录不重试）；`tracks.csv` 106,084,571 B、605,536 行，sha256 与 manifest 精确一致；`totals.delta=1730`。上轮登记的「sensor id 确切键路径未确认」由实测 `properties.id` 关闭。

**S3 独立判读**：`n_measurements=605535`、`n_tracks=1483`、`n_clients_total=52`、`n_clients_evaluated=27`、排除 25。
- **K1 = KILL**：grade/congestion 每箱 440 trips、23–27 drivers 全 PASS；**load 中间箱 `n_trips=0, n_drivers=0`** → FAIL。
- **K2 = KILL**：pass_frac `0.4815`(13/27) / `0.6667`(18/27) / `0.7778`(21/27)，**全部 < 0.80**；gps/sup/ess 均值普遍达标而个体判负率 22%–52%（第三次复证「均值掩盖个体」）。
- `independent_claim_level = KILL`；**§9.4 决策表已触发，命中第一行**（第二数据集 K1 KILL）。

**K1 失败根因（决定性方法学发现）**：`k1_group_level.load.edges = [-0.0399, -0.0399]` 两三分位切点**完全重合**，中间箱必空（组合箱 `n_empty=9/27`、`min=0` 同因）。成因：`Engine Load(%)` 55% 缺失 → 与 eVED 相同的 pooled-median 插补 → 中位数成为众数占据 >2/3 track → 标准化后形成**点质量（point mass）** → `np.quantile(1/3)` 与 `np.quantile(2/3)` 落在同一点 → tertile 退化。**不是联邦方法不适用，而是情境协变量支撑/缺失机制制约可迁移性。**

**契约后果（须写入 Limitations）**：冻结选取「字典序前 1500」把 232 个满足 ≥30 trips 的候选客户端截成 52 个（其中 28 个 ≥30、最终 27 个合格）；REQUIRED 列缺失率 `Speed` 22.14% / `GPS Altitude` 5.95% / `Engine Load` 55.00%。**禁止**为凑 PASS 放宽 `MAX_TRACKS`、改选取顺序或调阈值。

**对预期的诚实修正**：§9.4 第二行（K1 PASS + K2 KILL → 阴性结果被跨数据集复现）是**期望分支，实测未命中**；本轮收益由「复现」降级为「定位到具体失败机制 + 可迁移性边界的条件化描述」，**不得改述为复现**。§9.4 硬规则 1「取两数据集下界」按**具体裁决行优先**解释：用于禁止因第二数据集 PASS 而升级主稿；第二数据集 KILL 作为独立阴性结果章节，不改变主稿冻结 claim。

**未改清单复核**：G3 冻结的 `LEVEL_B_GROUP`、`ψ_d`/`Δ_d` 与 P2 封存、§2.5 权重定案、§5 判据、§9.8 选取规则与全部冻结常量**一律未改**；未重算 eVED verdict、未覆盖 `eco_*` / `cc_support_killtest_*`；中文轨不受影响；未投稿。
