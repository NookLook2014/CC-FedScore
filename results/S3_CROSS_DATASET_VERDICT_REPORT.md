# S3 跨数据集独立 K1/K2 判读报告（enviroCar）

> 生成：2026-12-17 00:10（WSL 直连执行，主人已放行 WSL 权限并授权自主执行）。
> 唯一事实源：`results/cc_ec_s2_probe.json`、`data/envirocar/fetch_manifest.json`、
> `data/envirocar/tracks.csv`、`results/cc_second_killtest.json` 及其同名 `.log`。
> 判读依据（**执行前已冻结**）：`CC_FEDSCORE_PREREG_20261216.md` §9.3 / §9.4 / §9.8，
> `results/S2_PREFLIGHT_VERDICT_REPORT.md` §2 下载契约。
> **判据层零改动**：未调阈值、未改箱数、未改选取规则、未重算 eVED verdict、未覆盖任何既有产物。

---

## 1. 执行链与产物核对

| 步骤 | 指令 | 结果 | 产物 |
|---|---|---|---|
| S2 `dry` 索引预演 | `run_cc_ec_s2_fetch.sh dry` | exit 0，369 GET / 12,329,309 B / 36848 tracks，`sensor_id_path=properties.id` | `data/envirocar/{track_index.json,fetch_manifest.json}`（后被正式运行覆盖） |
| S2 正式下载 | `run_cc_ec_s2_fetch.sh` | exit 0，历时 1h34m31s | `data/envirocar/{track_index.json,tracks.csv,fetch_manifest.json}`、`results/cc_ec_s2_fetch.log` |
| S3 独立 K1/K2 | `run_cc_second_killtest.sh` | exit 0 | `results/cc_second_killtest.json`、`results/cc_second_killtest.log` |

### 1.1 S2 契约核对（§9.8 逐项）

- **Stage A**：`index_gets=369`（≤400）、`pages=369`、`index_bytes=12,329,309`（≤16 MiB）、
  `content_range_total=36848`、`stop_reason="Content-Range covered"`、`failures=[]`。
  与 `dry` 预演**逐字段一致** → 索引可复现。
- **sensor-id 发现**：`sensor_id_discovery = {"mode":"nested","candidates":["properties.id"],
  "structure":{"type":"car","properties":"dict(9)"}}` → **单候选、无歧义**，
  上轮登记的关键未知「sensor id 确切键路径」已由实测关闭，未猜 API。
- **选取（与结果无关，冻结）**：`n_clients_total=579` → `n_clients_kept_min_trips=232`
  → `n_candidate_tracks_after_cap=12661` → `n_selected_tracks=1500`；顺序为 `track_id` 字典序。
- **Stage B**：`csv_gets=1500`、`csv_bytes=137,275,705`（≤192 MiB）、`rows_written=605535`、
  `failures=2`（`53ad0b1b...` TLS EOF、`53fb5f88...` handshake timeout；按契约记录不重试）。
- **产物自洽**：`tracks.csv` 106,084,571 B / 605,536 行（含表头）/ 605,535 数据行；
  `sha256=33f7ebe6...d8ed2528f6a8d2a91332` 与 manifest 记录**精确一致**，`n_lines=605536` 一致。
- **两口径差异**：`totals.delta = 38578 − 36848 = 1730`，`corpus_size_basis="Content-Range total ONLY"`，
  root counts 仅上界参考、未混入 S2 语料规模。

### 1.2 统一 CSV 数据质量（S3 前置事实，非判据）

605,535 行 × 13 列；1498 tracks（= 1500 − 2 次网络失败）、52 clients。
REQUIRED 列空值率：`Speed(km/h)` 22.14%、`GPS Altitude(m)` 5.95%、
`Engine Load(%)` **55.00%**；OPTIONAL 中 `Consumption(l/h)`/`CO2(kg/h)` 60.10%、
`Throttle Position(%)` 55.99%。每 track 点数中位数 214、最小 1。
`time` 样例 `2013-06-28T07:26:16Z`（ISO 字符串，字典序等价时间序）。

> **预检风险已排除**：曾怀疑固定表头 + 空单元格会使 S3 的 `to_numpy(dtype=float)` 崩溃；
> 用与 `parse_track_csv` 一致的写出格式验证，`pd.read_csv` 自动将空字段推断为 NaN（float64），
> 且 `track_contexts` 已有 `np.isfinite` 过滤 → **不成立，S3 脚本零改动**。

---

## 2. S3 判读裁决：K1 KILL / K2 KILL / 独立层级 KILL

`cc_second_killtest.json` 与 `.log` 逐字段一致，`pass_frac` 三值经逐司机重算精确自洽。

| 级别 | 结果 | 关键数值 |
|---|---|---|
| 样本 | — | `n_measurements=605535`、`n_tracks=1483`（`n<2` 的 track 被 `track_contexts` 跳过）、`n_clients_total=52`、`n_clients_evaluated=27`、`n_clients_excluded_low_trips=25` |
| **K1 群体层** | **KILL** | grade/congestion 每箱 440 trips、23–27 drivers 全 PASS；**load 中间箱 `n_trips=0, n_drivers=0` → FAIL** |
| **K2 个体层** | **KILL** | grade `0.4815`(13/27)、congestion `0.6667`(18/27)、load `0.7778`(21/27)，**全部 < 0.80** |
| 独立 claim | **KILL** | `claim_level()` 按冻结 §4 输出 `KILL (no conditional-scoring claim; change data or re-preregister)` |

K2 诊断均值：`gps_coverage` 0.649/0.748/0.799，`support_coverage` 0.599/0.647/0.755，
`ess` 505.8/697.1/788.9 —— **均值普遍达标（ESS 远超 100）而个体判负率 22%–52%**，
第三次复证「组均值掩盖个体不可辨识」，也再次佐证 R1.1 把 ESS 降为诊断量是正确的。

### 2.1 K1 失败根因（决定性方法学发现）

`k1_group_level.load.edges = [-0.0399, -0.0399]`：**两个三分位切点完全重合**，
中间箱定义为 `(-0.0399, -0.0399]` 故必为空；组合箱敏感性 `n_empty=9 / 27`、`min=0` 同因。

成因链：`Engine Load(%)` 55% 缺失 → `build_eligible` 按**与 eVED 相同**的 pooled-median 插补
→ 中位数成为众数并占据 >2/3 的 track → 标准化后该维度形成**点质量（point mass）**
→ `np.quantile(values, 1/3)` 与 `np.quantile(values, 2/3)` 落在同一点 → tertile 退化。

> 这不是"联邦方法不适用"，而是**情境协变量在第二个数据集上因缺失插补产生点质量，
> 使冻结的 pooled-tertile 分箱退化**。它同时解释了 grade 维度 `edges=[-0.091,-0.0832]`
> 极度集中、以及 `ess_diagnostic_only` 在 2.27–1510.31 间剧烈波动（纯诊断量，不参与判据）。

### 2.2 客户端收缩链（契约后果，必须如实写进 Limitations）

`579` 全体客户端 → S2 冻结选取（每客户端字典序前 60、全体前 1500）→ **52** 个客户端进入 CSV
→ `track_contexts` 跳过 `n<2` 的 track 且 `build_eligible` 施加 `MIN_TRIPS_PER_DRIVER=30`
→ **27** 个客户端进入 K1/K2。

即：**字典序前 1500 的字节预算控制把 232 个满足 ≥30 trips 的候选客户端截成 52 个**
（其中 28 个 ≥30 trips、最终 27 个合格）。选取规则冻结且与结果无关（§9.8），
**禁止**事后为提高 K1/K2 通过率而放宽 `MAX_TRACKS`、改选取顺序或调阈值凑 PASS；
此收缩与第二数据集的字段缺失率共同构成可迁移性失败的外部条件，须在论文中显式声明。

---

## 3. 按 §9.4 决策表的最终裁决

命中**第一行**（第二数据集 K1 = KILL）：

| 项 | 裁决 |
|---|---|
| 第二数据集独立层级 | **KILL** |
| 论文可写内容 | 如实报告「**跨数据集可迁移性失败**」，独立章节呈现 K1/K2 与根因 |
| 主稿 claim | **仍为 eVED 的 `LEVEL_B_GROUP`，不升级、不降级**（G3 冻结） |
| `ψ_d` / `Δ_d` / P2 | **继续封存**，R1.4 不解锁 |
| 阴性结果处理 | 记为跨数据集可迁移性阴性结果，不调阈值、不改箱数、不删 |

**关于 §9.4 硬规则 1 的解释留痕**：硬规则写「最终 claim 取两数据集的下界」，
而决策表第一行明确「主稿仍为 eVED 的 `LEVEL_B_GROUP`，不升级、不降级」。
按**具体裁决行优先**执行：下界规则用于禁止因第二数据集 PASS 而升级主稿，
第二数据集的 KILL 作为**独立的阴性结果章节**报告，不改变主稿冻结 claim。
此处不做任何自我放宽。

### 3.1 与 eVED 基线对照（仅比较，不冒充彼此结果）

| | eVED（`cc_support_killtest_full.json`） | enviroCar（本轮） |
|---|---|---|
| K1 | PASS（9 主分析箱 10406–10407 trips、202–265 drivers） | **KILL**（load 中间箱空） |
| K2 pass_frac | 0.5547 / 0.6264 / 0.5245 | 0.4815 / 0.6667 / 0.7778 |
| claim | `LEVEL_B_GROUP` | **KILL**（独立） |

二维度 K2 略高于 eVED、load 明显更高（0.7778 接近但未达 0.80），
但**均未达 0.80**，且 K1 已 KILL → 整体 KILL。折中路线预期的最大收益
「阴性结果被跨数据集复现」（§9.4 第二行）**未实现**；实测落在第一行，
必须照实报告，不得改述为"复现"。

### 3.2 对预注册预期的诚实修正

- §9.4 第二行（K1 PASS + K2 KILL → 阴性结果跨数据集复现）是**期望分支**，
  实测未命中；本轮收益从"复现"降级为"**定位到具体失败机制**"（点质量 → tertile 退化）
  与"可迁移性边界的条件化描述"。
- §9.3 曾声明「同构 5 指标域」无法逐字实例化、不得复用 eVED 指标名；本轮进一步证实
  第二数据集 REQUIRED 情境列的缺失率高达 55%，**S3 只测支撑/重叠、不构造评分指标域**，
  该边界未被突破。

---

## 4. 论文可写 / 不可写清单

**可写**：
1. CC-FedScore 框架中性符号 + M1 情境箱硬门控专家 + eVED 上的 `LEVEL_B_GROUP` 主结果
   （P1 PASS 恒等式澄清、P3 粒度曲线、P4 `ρ=-0.1991`、「可条件化 ≠ 更有效」）。
2. **独立章节**：enviroCar 上 K1/K2 独立重跑 → KILL，作为跨数据集可迁移性阴性结果；
   报告点质量导致 tertile 退化、字段缺失率、客户端收缩链、两口径差值 1730、2 次网络失败。
3. 由两者共同支撑的方法学结论：**情境条件化评分的可迁移性受情境协变量支撑与缺失机制制约**，
   需前置 positivity/支撑 kill-test。

**不可写**：
- 不得声称"两个数据集均显示个体反事实公平不可辨识"（§9.4 第二行未命中，K1 已 KILL）。
- 不得升级 `LEVEL_A_FULL`、不得解锁 `ψ_d`/`Δ_d`/P2、不得把主稿降/改 claim。
- 不得把 enviroCar 结果冒充 eVED 结果，或反之（结果集独立命名 `cc_second_*`）。
- 不得为凑 PASS 调 `MAX_TRACKS`/`MIN_TRIPS_PER_DRIVER`/箱数/`PASS_FRAC`/分箱方法。

---

## 5. 诚信边界与状态

- 判据、阈值、箱数、选取规则、冻结常量**零改动**；未重算 eVED verdict；未覆盖 `eco_*` 或 `cc_support_killtest_*`。
- 2 次网络失败按契约记录不重试；未文档化端点 `/tracks/{id}.csv` 的稳定性风险、ODbL 引用义务、
  `sensor.id ≠ driver`、三个语义代理差异（坡度代理 / Engine Load PID / 无 Speed Limit）继续在 Limitations 明示。
- **G3 已冻结且未改**（`LEVEL_B_GROUP`）；**§9.4 决策表已触发（第一行）**；
  **G4 未通过**（跨数据集阴性结果章节需写入初稿并完成消融与 B 级引用销账）；
  **G2 未通过**；中文轨 Eco-FedScore 不受影响；**未投稿**。

> 主人已授权自主执行，本轮全部命令由 WSL 直连完成，无人工中转摘要；
> 所有判读均直接基于本机产物原文。
