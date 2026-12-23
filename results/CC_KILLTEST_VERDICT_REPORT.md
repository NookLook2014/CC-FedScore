# CC-FedScore K1/K2 支撑 kill-test — 判读报告（2026-12-16）

> 依据：`ccfa-workfiles/federated-driving-score-20261216/CC_FEDSCORE_PREREG_20261216.md` §4 决策表（**执行前写死**）。
> 事实源：`results/cc_support_killtest_full.json`、`results/cc_killtest_full.log`（WSL `/home/lulin/anaconda3/envs/fedscore/bin/python` 执行，54 周 eVED）。
> 协作模式：Agent 备脚本/指令 → CodeBuddy 在 WSL 执行 → Agent 核对产物并判读。
> 本报告只做**判读与解释**，不改任何判据、阈值、箱数，不重算 verdict。

---

## 1. 产物核对（先核后判）

| 项 | 核对结果 |
|---|---|
| 日志与 JSON 一致性 | 一致：`k1_verdict=PASS`、`k2_verdict=KILL`、`claim_level=LEVEL_B_GROUP` |
| 文件/司机 | 54 周文件；`n_drivers_total=384`、评估 265、低 trip 排除 119（与 A1 full / eco full 的 265 完全同量级，情境定义相同，可比） |
| trip 数 | 全体 384 车 32,552 trip；评估 265 车池化 31,219 trip（差额 1,333 属被排除的 119 名低 trip 司机，**不是数据丢失**）；与 eco 的 31,219 trip 一致 |
| pass_frac 自洽 | grade 147/265=0.5547、congestion 166/265=0.6264、load 139/265=0.5245，与 JSON 报告值精确一致（误差 <1e-4） |
| 回传摘要 | 与真实产物一致，无夸大、无遗漏 |

**结论：产物可信，可进入判读。**

## 2. 决策表判定（PR §4）

| Gate | 结果 | 判据 |
|---|---|---|
| K1 群体层 | **PASS** | 9 个主分析箱 `n_trips` 均为 10406–10407（阈值 200）、`n_drivers` 202–265（阈值 10） |
| K2 个体层 | **KILL** | 3 个逐维分层 pass_frac 0.5547 / 0.6264 / 0.5245，均 < PASS_FRAC(0.80)；保守主判据要求三者全 PASS |
| **claim 层级** | **LEVEL_B_GROUP** | 决策表 `PASS + KILL` 行，自动生效，非事后挑选 |

→ **英文轨 claim 冻结为层级 B（群体层）**：情境条件化的联邦评分 + 群体层情境标准化 + 隐私-粒度权衡；**个体反事实公平判据 `ψ_d`/`Δ_d` 不可辨识，须作为阴性结果报告**。

补充（敏感性，不改主判据）：3×3×3=27 个组合箱 `n_empty=0`、最小 313 trip、最大 2079 trip —— 说明**群体层**情境条件化在全维度组合上也是可估计的，进一步支撑 K1 PASS。K1 的 `ess_diagnostic_only` 在 1.0–660.16 间剧烈波动，恰好佐证 R1.1（执行前）把 ESS/support 从硬判降为诊断量的决定是对的：高斯密度比不回答"箱内能否估计 CDF/CRITIC 参数"。

## 3. K2 失败机制分解（post-verdict 诊断，不改变 verdict）

| 分层 | 判负人数 | `leverage_max_d2 > 1e5`（≈5.45e5） | 其余判负中 `ess<100` | `gps<0.60` | `sup<0.60` | `w_median=0` |
|---|---|---|---|---|---|---|
| grade | 118 | **59**（全部判负） | 40 | 28 | 30 | 0 |
| congestion | 99 | **59**（全部判负） | 24 | 20 | 20 | 0 |
| load | 126 | 0 | 55 | 88 | 89 | **65** |

关键观察：
1. grade 与 congestion 分层中**完全相同的一批 59 名司机**（跨维集合 Jaccard = **1.0**，可经 `tools/cc_verdict_diagnostic.py` 复现）出现 `leverage_max_d2 ≈ 5.45e5` 且 `w_median=0.0`，全部判负；load 分层该集合为空（Jaccard=0）。同一批司机在**不同离散化维度**上产生同样的爆炸，说明这是**逐维离散化（箱中心替换）后 z 协方差近奇异**导致的马氏距离爆炸与权重被 `W_FLOOR` 截断，属**估计设计伪影**，不是纯粹的数据支撑缺失。（注：三者全同标记 `identical_sets=False` 仅因 load 为空，不影响 grade≡congestion 的结论。）
2. load 分层无该爆炸，但有 65 名 `w_median=0`，另有大量 `gps<0.60`/`sup<0.60`/`ess<100` —— 更接近真实的个体跨情境支撑不足。
3. 三维 `gps_coverage` 均值 0.680/0.689/0.680、`support_coverage` 均值 0.610/0.628/0.641、`ess` 均值 565/671/568 **均达标**，但个体判负率 37%–48% —— 再次复证 A1 的方法学教训：**均值达标会掩盖个体不可辨识，必须逐司机报判据**。

### 3.0 回传摘要勘误（2026-12-16 21:20，CodeBuddy 自行归纳的三处误读）

指令 3 执行后的**文字摘要**与真实产物 `results/cc_verdict_diagnostic.{json,log}` 不符；脚本与产物本身无误，以下以 JSON/日志为准：

| 项 | 回传摘要 | 真实产物 | 说明 |
|---|---|---|---|
| `ess<100` 三维度 | 40 / 24 / **0** | **40 / 24 / 55** | 摘要把 load 分层的 `boom=0` 误当成 `ess<100=0`；load 的 `rest` 分区 `ess_lt_100=55`（日志第 13 行） |
| boom 集合重叠 | "三个维度集合不一致、配对 Jaccard=0.0、失败司机不重叠" | **`grade__congestion` Jaccard = 1.0**；`grade__load`/`congestion__load` = 0.0；`n_common_all_dims=0` | `identical_sets=False` 仅因 load 无 boom 司机；grade 与 congestion **完全同一批 59 人**，这正是"离散化伪影"的核心证据，不可丢弃 |
| A1 基线 | `pass_frac=0.4636` | **0.5094**（`a1_real_diagnostic_full.json` 的 `diagnostic.pass_fraction`，日志第 16 行明确打印） | 0.4636 在仓库中只作为 `data/metrics/central_scores_full.csv` 某一行的分数值出现（`0.4636287…`），**不是 A1 基线**；且从未有人主张"离散化后低于基线"，真实关系是 K2（0.5245–0.6264）**高于** A1 但仍 < 0.80，即"部分缓解未达标" |

**影响**：§3.1 的"数据支撑不足 + 离散化伪影共同导致"这一解释**依然成立且被 Jaccard=1.0 加强**；若误采摘要则会把伪影证据抹掉、并把 A1 基线写错，属必须纠正的诚信问题。后续回传请**直接附完整日志**，避免二次归纳。

### 3.1 对预注册预期的诚实修正（重要）

PR §3 曾预期"若 K2 仍 KILL，则属**数据层面结论**，不是方法失败"。实际诊断显示该表述**过强**，须收敛为：

> K2 KILL 是**数据层面跨情境支撑不足**与**离散化估计伪影**共同导致；在 eVED 上，用本预注册的逐维箱中心离散化方案，**个体反事实公平判据不可辨识**这一结论成立且须报告，但**不得**把它单独归因为"数据本质如此"，也**不得**据此反向调整箱数/阈值/离散化方式去凑 PASS（PR §0.4、§4 禁止）。

这条修正写进论文 Discussion/Limitations，并作为 R1.2 留痕。**决策表不改、verdict 不重算**。

## 4. 与 A1 的对照

| | A1（连续 z） | K2（逐维 tertile 离散 z） |
|---|---|---|
| pass_frac | 0.5094（KILL） | 0.5245–0.6264（KILL） |
| 结论 | 连续情境下个体公平排名不可辨识 | 离散化**部分缓解**（congestion 提升约 0.12），但远不足以达 0.80 |

即：把情境从连续空间降到 3 箱只改善了重叠的一小部分，**没有**改变"同一驾驶员跨情境可比"这一前提在 eVED 上不成立的事实。这与 PR §3 对 K2–A1 关系的设定一致，只是解释须按 §3.1 收敛。

## 5. LEVEL_B 的可写 / 不可写边界（投稿红线）

**可写**
- 情境条件化联邦评分模型 `y=Σ_j w_j f_j(x_j|z)` 与按情境箱分组的充分统计量安全聚合；
- 群体层情境标准化（`p_ref` 池化情境分布下的分箱标准化）与隐私-情境粒度权衡曲线；
- K1 PASS 的箱级可估计性证据（含 27 组合箱敏感性）；
- K2 KILL 作为**阴性结果**：个体反事实公平判据不可辨识，并给出 §3 的机制分解；
- P4 有效性在**情境标准化之后**测，负结果照实报（中文轨已实测 ρ=−0.060, p=0.328，可供对照但不得冒充本轨结果）。

**不可写**
- `ψ_d` / `Δ_d` 个体反事实公平判据、"评分对驾驶员可归因"、"同情境下公平比较已实现"；
- 任何把 K2 KILL 粉饰为 PASS、或删去阴性结果的表述；
- 用 venue 叙事掩盖 C2 或 K2 阴性发现。

## 6. pilot 裁决（不改冻结配置）

**现状**：`run_cc_killtest.sh pilot` 固定 exit 4 / `ERROR: no eligible drivers after collate` / `RESULT MISSING`。根因已由 CodeBuddy 定位：pilot 只读 `eVED_181107_week.csv`，单周每车 ≤5 trip，而 `MIN_TRIPS_PER_DRIVER=30`（A1 冻结导入项）把全部司机过滤掉。

**裁决：维持冻结配置不变，pilot 本次失败按"已知设计缺陷"记录，不作为判读结论、不影响 full verdict。** 理由：
1. `MIN_TRIPS_PER_DRIVER=30` 是 `a1_real_diagnostic.py` 的冻结导入项，改它会破坏 K2 与 A1（0.5094）的可对照性，并违反 PR §0.4；
2. pilot 定位为 SMOKE-ONLY（`PILOT_SMOKE_ONLY`），其职责是验证工具链。本次已跑通文件列表、CSV 读取、情境构建，失败发生在 `collate` 资格过滤；**full 成功本身是更强的工具链验证**；
3. 任何"让 pilot 出 verdict"的修改都必须**新增仅 pilot 生效的冒烟分支**，且结果标 `PILOT_SMOKE_ONLY`、不参与 claim。这属于新的预注册修订（R1.3），**需要主人批准**，不擅自执行。

可选方案（待主人拍板，默认不做）：
- **A（零改动）**：把 pilot 重新定义为"数据规模前提检查"，`exit 4` 记为预期行为，仅在文档中说明；
- **B（推荐，一次小改）**：新增 `CC_SMOKE_MIN_TRIPS` 仅 pilot 生效的运行时覆盖（如 5），full 路径与所有冻结常量逐字不变，输出仍标 `PILOT_SMOKE_ONLY`。

## 7. 与中文轨的边界

中文轨 `FROZEN_CRITERIA.md`（C1 PASS / C2 FAIL / C3 PASS）与 `results/eco_*` **不受本报告任何影响**；英文轨新增 `results/cc_*`，互不覆盖。两稿共享 eVED 数据须互相引用、透明声明，任一时刻只一稿在投（见 `DUAL_TRACK_PLAN.md` §0）。

## 8. 下一步（不依赖主人裁决即可推进）

1. G3 冻结：本判读 + PR §8 的 R1.2 留痕，冻结 LEVEL_B 的 claim、§2.5 权重方案与 §5 判据（P2 封存）。
2. 重写 `paper_en/OUTLINE_ICIC2027.md` 为 LEVEL_B 骨架。
3. 写 `tools/cc_*.py` 主实验脚本（P1 情境条件化联邦一致性、P3 隐私-粒度曲线、P4 标准化后有效性），再给 CodeBuddy 下一批指令。
4. G2 未通过：5 条 B 级引用待核原文，投稿前必须销账。
