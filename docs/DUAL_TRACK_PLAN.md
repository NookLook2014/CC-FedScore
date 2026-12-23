# 中英文双轨并行规划（R1：双方法线 · 双底座）

> 修订：2026-12-16 20:09，主人指令「转向 CC-FedScore 投英文会议，保留 Eco-FedScore 投中核」。
> 依据：`LITERATURE_NOVELTY_CHECK_20261216.md`（R1 收敛版）。
> 代码/数据/结果唯一事实源：`D:/github/counterfactual-driving-fairness/`。
> **本版取代 R0「共享底座双叙事」**：两轨现在是**两条方法线、两套判据、两套结果集**，实质性差异远强于叙事差异。

## 0. 首要红线：并行 ≠ 一稿多投

**禁止把同一篇论文的中文版与英文版同时投递或在投。** 本版两稿方法/claim/判据/结果均不同，一稿多投风险已结构性降低，但以下硬规则不变：

1. 任一时刻，两稿不得同时处于 under review；
2. 两稿必须有**实质性差异**（R1 已由方法线本身保证，见 §2）；
3. 若一稿已被拒/录用，另一稿投稿时须在 cover letter 声明"相关工作中相关手稿"并说明差异；
4. 中文核心与英文会议的版权/重复发表政策各自遵守，绝不隐瞒并行事实；
5. 两稿共享数据时须互相引用对方（若已公开/在投），不得隐瞒同源数据。

## 1. 双轨目标与硬约束

| 轨道 | 目标 venue | 方法线 | 叙事重心 | 状态 |
|---|---|---|---|---|
| **英文轨** | **ICIC 2027**（CCF-C 交叉/综合，Springer LNCS，截稿 2027-03-16 AoE，官网核） | **CC-FedScore（层级 B）**：情境条件化联邦评分 + 群体层情境标准化；个体反事实公平判据**不可辨识**作阴性结果 | 方法学：联邦×情境条件化×群体层标准化；显式区别 FedDriveScore（无情境）与 TRD 2026（集中式），并如实报告 K2 KILL | **G3 已冻结 = LEVEL_B_GROUP**（kill-test 已判）；**R1.4 折中路线已拍板**（M1 硬门控专家 + 中性符号 + 第二数据集可迁移性验证，判据层零改动） |
| **中文轨** | 《中国公路学报》/《交通运输工程学报》（北大核心/EI 源刊） | **Eco-FedScore**（降级 claim） | 工程应用闭环：联邦一致性 → 可解释短板诊断 → 注入自洽；能耗负结果如实报告 | **底座齐全、结果已实测**，可进入写作 |

> 中文轨**不**宣称方法学 novelty：明确与 FedDriveScore 一脉相承、定位工程实现与诊断闭环 + 负面发现的方法学警示。中文核心对此类应用闭环与诚实负结果包容度高于 C 会。

## 2. 两稿实质性差异设计（R1 重排）

| 维度 | 中文稿（Eco-FedScore） | 英文稿（CC-FedScore） |
|---|---|---|
| 核心科学问题 | 车端数据不共享下如何做客观、可解释评分并给改善诊断 | 情境与行为混杂下，如何让联邦评分对外部情境公平、对驾驶员可归因 |
| 评分模型 | 全局 CRITIC-DM 分布混合（y=Σw_j f_j(x_j)） | 情境条件化分布混合（y=Σw_j f_j(x_j \| z)） |
| 主 claim | C1 联邦一致性 + L3 短板诊断 + C3 注入自洽（C2 负结果） | **层级 B**：情境条件化联邦一致性 + 群体层情境标准化 + 隐私-粒度权衡（P1/P3/P4 **已执行并判读**）；`ψ_d`/`Δ_d` **封存**，另加**跨数据集可迁移性阴性结果**独立章节 |
| 预注册判据 | `FROZEN_CRITERIA.md` C1/C2/C3（已冻结） | `CC_FEDSCORE_PREREG_20261216.md`（**G3 已冻结**，R1.2；K1/K2 决策表自动生效） |
| 结果集 | `results/eco_*_{pilot,full}.json` | `results/cc_support_killtest_full.json` + `CC_KILLTEST_VERDICT_REPORT.md` + `cc_verdict_diagnostic.json` + `cc_m1_score_full.json` / `cc_ec_probe.json` / `M1_MAIN_VERDICT_REPORT.md` / `cc_ec_s2_probe.json` / `S2_PREFLIGHT_VERDICT_REPORT.md`；**第二数据集 `cc_second_killtest.json` + `S3_CROSS_DATASET_VERDICT_REPORT.md`（已 WSL 直连执行并判读，K1/K2 均 KILL）** + `data/envirocar/{tracks.csv,track_index.json,fetch_manifest.json}` |
| 实验重点 | 联邦聚合 τ 敏感性、短板分布、注入提升、能耗负结果 | 情境分箱支撑、M1 硬门控专家 P1/P3/P4、隐私-情境粒度曲线、标准化后有效性、**enviroCar 独立 K1/K2 可迁移性验证** |
| 引用侧重 | 中文交通工程 + 驾驶行为评分/熵权/CRITIC + 生态驾驶 | FedDriveScore、Zhu 2017 TRC、TRD 2026、Özgül/Bejani、联邦聚合 |
| 负面结果 | C2 能耗校准失败（ρ=−0.060, p=0.328） | **K2 KILL 已实测**：个体反事实公平不可辨识（pass_frac 0.5245–0.6264 < 0.80），降级为群体层标准化；**P4 ρ=−0.1991（标准化几乎无效）**；**enviroCar 独立 K1/K2 双 KILL → 跨数据集可迁移性失败**（未实现期望的"阴性结果复现"），三者均作独立章节照实报告 |

> **关键**：差异在**方法与结果**，不在叙事包装。任一稿不得因 venue 不同而改数、改判据、隐瞒另一稿的存在。

## 3. 资产边界：共享 vs 独立（禁止分叉）

**共享（只读复用，不得改写）**
- 数据：eVED 54 周 / 384 车（Apache-2.0，逐文件 SHA-256 已校验）、原始 VED。
- 冻结诊断函数：`tools/a1_synthetic_validation.py` 的 `diagnose_driver` 与常量（W_FLOOR/GPS_MIN/ESS_MIN/D2/PASS_FRAC/COV_REG/SEED/N_REF）——英文轨 kill-test **逐字导入**，不得重实现。
- 数据字典 `DATA_DICTIONARY.md`（评分/真值/情境三角色分离）——两轨共同遵守，防止循环论证。
- 诚信红线、引用核验清单、错开投稿规则（本文件 §0）。

**独立（各自维护，互不覆盖）**
| 资产 | 中文轨 | 英文轨 |
|---|---|---|
| 判据 | `FROZEN_CRITERIA.md`（已冻结） | `CC_FEDSCORE_PREREG_20261216.md`（**已冻结**，R1.2） |
| 脚本 | `tools/eco_{build_metrics,score_model,validate,explain}.py`、`run_eco.sh` | `tools/cc_support_killtest.py`、`cc_verdict_diagnostic.py`、`cc_m1_score.py`（M1 主实验）、`cc_ec_probe.py`（S1）、`cc_ec_s2_probe.py`（S2 预检）、`cc_ec_s2_fetch.py`（S2 下载）、`cc_second_killtest.py`（S3）；对应 `run_cc_*.sh` 全部已落位 |
| 结果 | `results/eco_*` + `ECO_FULL_RESULT_REPORT.md` | `results/cc_support_killtest_full.json`、`cc_killtest_{pilot,full}.log`、`cc_verdict_diagnostic.json`、`CC_KILLTEST_VERDICT_REPORT.md`、`cc_m1_score_full.json`、`cc_m1_score.log`、`cc_ec_probe.json`、`cc_ec_probe.log`、`M1_MAIN_VERDICT_REPORT.md`、`cc_ec_s2_probe.json`/`.log`、`S2_PREFLIGHT_VERDICT_REPORT.md`、`cc_ec_s2_fetch.log`、`cc_second_killtest.json`/`.log`、`S3_CROSS_DATASET_VERDICT_REPORT.md`；`data/envirocar/{tracks.csv,track_index.json,fetch_manifest.json}`（**实验链已全部执行完毕**） |
| 论文骨架 | `paper_zh/OUTLINE_CN_CORE.md`（保留不动） | `paper_en/OUTLINE_ICIC2027.md`（**已重写为 LEVEL_B 骨架**） |

## 4. 时间线与错开投稿节奏

```
2026-12-16  R1 定案；查新收敛；本版双轨重排
2026-12-16 晚 [英文轨] kill-test 已由 CodeBuddy 执行并判读：K1 PASS / K2 KILL → LEVEL_B_GROUP；**G3 已冻结**（R1.2）
              [中文轨] 补消融与图表，进入初稿撰写（底座齐全，不等待英文轨）
2026-12-16 21:31 R1.4 折中路线定案：M1 硬门控专家 + 中性符号 + 第二数据集（enviroCar）
              [英文轨] M1 主实验脚本 + S1 只读探测脚本已落位，下一批指令交 CodeBuddy（指令 5/6）
2026-12-16 21:50 [英文轨] 指令 5/6 执行并判读：P1 PASS / P3 曲线 / P4 ρ=-0.1991；S1 有条件通过（`M1_MAIN_VERDICT_REPORT.md`、PR §9.7）
              [英文轨] API 原文级补证（api-docs 分页、root counts），确认 38578 tracks / 1026 sensors 规模充足；S2 前置只读探测脚本已落位（指令 8）
2026-12-16 22:08 [英文轨] 指令 8 执行并判读：分页 36848 tracks、列表项内嵌 sensor 可索引级 join、Content-Range 与 root counts 差 1730；S2 下载契约已冻结（`S2_PREFLIGHT_VERDICT_REPORT.md`、PR §9.8），指令 9 已备
2026-12-17 00:10 [英文轨] **WSL 权限放行后自主直连执行完毕**：指令 9（S2 下载，1h34m，1500 GET / 605535 行 / 2 次网络失败）→ 指令 7（S3 独立 K1/K2）均 exit 0；判读 **K1 KILL / K2 KILL → 独立层级 KILL**，§9.4 决策表命中第一行「跨数据集可迁移性失败」（`S3_CROSS_DATASET_VERDICT_REPORT.md`、PR §9.9）。**实验链全部跑完，无待执行实验指令**；余 LNCS 初稿撰写、消融、B 级引用销账 → G4 冻结
2027-01      [英文轨] 方法实现 + 实验 + LNCS 初稿；[中文轨] 初稿完成、按目标刊格式微调
2027-02      英文稿内部评审 + LNCS 格式合规；中文稿定稿待投
2027-03-05   英文稿内部评审截止；2027-03-16 AoE 前投 ICIC 2027（留 ≥1 周缓冲）
ICIC 出结果后  中文稿再投中文核心（确保不同时 under review）
```

> **顺序硬约束**：中文核心审稿周期通常长于会议（可达 6–12 个月）。若中文稿先投，英文稿 3 月投 ICIC 时中文几乎必然仍在 under review → 违反 §0.1。因此**中文轨"先写好、后投"，英文轨先投**，除非主人明确改为"中文优先"并顺延 ICIC 到其他 CCF-C。

## 5. Gate 状态

| Gate | 中文轨 | 英文轨 |
|---|---|---|
| G1 立项 | 已授权 | **已授权（R1）** |
| G2 引用核验 | 未通过（B 级待核） | 未通过（原 5 条 B 级 + 增补 ≤10 条候选 + 第二数据集 6 条证据 + 本轮 2 条【A】API 证据待销账） |
| G3 claim/阈值冻结 | **已冻结**（`FROZEN_CRITERIA.md`） | **已冻结 = LEVEL_B_GROUP**（`CC_FEDSCORE_PREREG` R1.2；R1.4/§9.7 判据层零改动） |
| G4 设计冻结 | 部分（结果已出、消融待补） | 未通过（**实验链全部已执行并判读**：P1/P3/P4、S1、S2 预检/下载、S3 独立 K1/K2；余初稿、消融与 B 级引用销账） |
| 执行 | full 完成，C1 PASS / C2 FAIL / C3 PASS | kill-test full：K1 PASS / K2 KILL；诊断表、M1 主实验（P1 PASS/P3 曲线/P4 ρ=-0.1991）、S1（OK）、S2 预检（OK）、**S2 下载（1500 GET / 605535 行）、S3（K1 KILL / K2 KILL → 独立层级 KILL）全部完成** |
| 投稿 | 未启动（待英文轨结果） | 未启动 |

## 6. 风险与失败传导

- **英文轨 kill-test 已触发降级退路**（K1 PASS / K2 KILL，继承 A1 结论 pass_frac≈0.51）：已按预注册决策表**自动降级为层级 B「群体层情境标准化」**，放弃 `ψ_d`/`Δ_d` 个体反事实公平判据，保留情境条件化联邦评分 novelty；禁止事后挑阈值凑 PASS。备选②（换更细粒度/更长跨度公开数据并重新预注册）与"退回 Eco-FedScore 降级 claim"**未启用**，仍为备案。新增风险：K2 失败机制含**离散化估计伪影**（59 名司机 `leverage_max_d2≈5.45e5`、`w_median=0`），论文须如实区分数据支撑不足与设计伪影，不得把阴性结果单独归因数据本质（见判读报告 §3.1）。
- **C2 负结果**：中文轨已按预注册失败退路降级并如实报告；英文轨须在**情境标准化之后**测有效性，负结果照实报，不得删、不得用 venue 叙事掩盖。
- **【21:50 新增】"可条件化 ≠ 更有效"**：P3 显示情境条件化实质改变分数（`r2_vs_global` 1.0→0.546），P4 显示标准化后 ρ 几乎不变（主设定 Δρ=+0.0003）、ρ=-0.1991 仅弱负相关且 `p` 为数值下溢。论文 Discussion 必须报告这一组合，`LEVEL_B_GROUP` 不得借 P1 PASS 升级；P1 的 R²=1.0 须注明是 τ=1.0 的**代数恒等 + 浮点舍入**，不是经验精度收益。详见 `results/M1_MAIN_VERDICT_REPORT.md` §1.4 / §4。
- **两稿重复性质疑**：以本文件 §2 方法线差异 + §3 资产边界 + §0 错开投稿记录为证；两稿互相引用、共享数据透明声明。
- **诚信边界**：`VehId≠驾驶人`、坡度/载重为派生/代理字段、半合成注入不冒充自然改善、判 Gate 前做代码级方法学复核——两轨共同遵守。
- **【R1.4 已定案 21:31】折中路线**：主人从三选项中拍板「折中路线」。查新（`NOVELTY_ADDENDUM_MOE_GENERAL_20261216.md`、`SECOND_DATASET_NOVELTY_CHECK_20261216.md`）确认 MoE **不是新 novelty**（FedDriveScore 的 CRITIC-DM 已与 MoE 同构；驾驶领域内场景自适应专家已占位），彻底通用化与 R1 领域收敛冲突且需重开 G2。落地内容：① **M1 情境箱硬门控专家**（`y=Σ_b 1[z∈b]·f_b(x|z)`，tertile 分箱指示，无参数/无梯度上传，**逐字等价于已冻结的按箱充分统计量聚合 + 箱内标准化**，与判据零冲突）；② 框架层中性符号（方便换数据集），novelty 论证仍锚定驾驶行为领域内空白；③ **第二数据集 enviroCar**（唯一满足多客户端/多 trip/无标签/情境/能耗真值/ODbL/独立来源的公开源）做可迁移性验证，须 **S1 只读探测 → S2 下载 → S3 独立重跑 K1/K2**。预注册 §9 已写死跨数据集决策表：**最终 claim 取两数据集下界，主稿仍为 eVED LEVEL_B_GROUP，`ψ_d`/`Δ_d` 与 P2 继续封存，第二数据集 PASS 绝不反升级主稿**。**G3 冻结内容、两稿差异设计、中文轨边界一律未改。** **执行结果（2026-12-17 00:10）**：S1/S2/S3 全部跑完，跨数据集决策表命中**第一行（K1 KILL → 独立层级 KILL）**，期望的"阴性结果跨数据集复现"（第二行）**未实现**，改述为"定位到具体失败机制 + 可迁移性边界条件化描述"，不得美化。
- **【00:10 新增】跨数据集可迁移性失败的具体机制与契约后果**：enviroCar `Engine Load(%)` 55% 缺失 → pooled-median 插补形成**点质量** → `load` 两三分位切点重合 `[-0.0399,-0.0399]` → 中间箱空 → K1 KILL；K2 三维 0.4815/0.6667/0.7778 全 <0.80。冻结选取「字典序前 1500」把 232 个候选客户端截成 52（最终 27 合格），**禁止**为凑 PASS 放宽 `MAX_TRACKS` 或调阈值。论文须把"情境条件化评分的可迁移性受情境协变量支撑与缺失机制制约"写进 Discussion/Limitations，并保留两口径差值 1730、2 次网络失败、ODbL 与未文档化端点等披露。详见 `results/S3_CROSS_DATASET_VERDICT_REPORT.md`。
