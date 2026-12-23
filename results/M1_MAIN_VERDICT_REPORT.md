# CC-FedScore M1 主实验 + 第二数据集 S1 gate 判读报告

> 判读时间：2026-12-16 21:50。执行环境：WSL Ubuntu，`/home/lulin/anaconda3/envs/fedscore/bin/python`（numpy 1.24.4 / pandas 2.0.3）。
> 判读依据：`CC_FEDSCORE_PREREG_20261216.md` §5（P1/P3/P4）、§9.3（S1→S2 门禁）、§9.4（跨数据集 claim 决策表）；`SECOND_DATASET_NOVELTY_CHECK_20261216.md` D1–D7。
> **纪律**：判据、阈值、箱数、冻结常量一律未改；本节只做产物核对、数值自洽复核与解释。

---

## 0. 产物核对（先核产物，再采信回传）

| 产物 | 核对结果 |
|---|---|
| `results/cc_m1_score_full.json` | 370 行，逐字段核过；与日志一致 |
| `results/cc_m1_score.log` | 27 行，`[done] exit=0`；P1/P3/P4 三节数值与 JSON 一致 |
| `results/cc_ec_probe.json` | 118 行，逐字段核过；与日志一致 |
| `results/cc_ec_probe.log` | 20 行，`[done] S1 probe exit=0` |

本轮回传摘要与真实产物**一致**（无 21:20 那轮的三处误读）。数值自洽复核：
- 三个逐维分层 `bin_sizes=[10407,10406,10406]`，和均为 `31219 = n_trips`，无丢样。
- `n_clients=265`、`nan_imputation.n_nan_cells=9`（修复留痕）、`global_critic_weights` 和为 1.0。
- P3 `n_stat_scalars_comm_proxy` = `25 × n_bins`，与箱数线性一致（1/3/9/27 → 25/75/225/675）。
- P4 各真值 n 一致：`energy_per_km`/`fuel_per_km` 31210（覆盖 0.9997）、`energy_mean` 23173（覆盖 0.7423），与缓存缺失结构相符。

---

## 1. M1 主实验判读（P1/P3/P4）

### 1.1 P1 = PASS，但必须澄清 R²=1.0 的性质

| 分层 | τ=1.0 R² | τ=1.0 MSE | τ=0.5 R² (5 seeds) | τ=0.1 R² (5 seeds) | 经验 CDF vs 正态近似 R² |
|---|---|---|---|---|---|
| grade | 1.0 | 6.20e-30 | 0.997109 ± 0.001228 | 0.979887 ± 0.007044 | 0.9671 |
| congestion | 1.0 | 1.56e-29 | 0.997432 ± 0.001700 | 0.983204 ± 0.010665 | 0.9751 |
| load | 1.0 | 4.11e-30 | 0.997126 ± 0.000354 | 0.970969 ± 0.013835 | 0.9582 |

- 主判据规则 `R² ≥ 0.99 且 MSE ≤ 1e-3`，保守要求 3 个逐维分层**全 PASS** → **PASS**。
- **必须写进论文的诚实澄清（否则审稿人会合理质疑"too good to be true"）**：τ=1.0 时 `k = ceil(1.0 × 265) = 265`，`federated_bin_params` 选中**全部客户端**，逐客户端累加充分统计量 `add_stats`；它与 `central_bin_params` 的 `stats_for_mask(X, labels==b)` 在数学上是**同一批样本的同一组充分统计量**，仅浮点求和顺序不同。因此 `R²=1.0` 与 `MSE≈1e-29…1e-30` 是**代数恒等式 + 浮点舍入**，不是经验精度收益。P1 在 τ=1.0 上验证的是**实现正确性**（联邦聚合未引入系统性偏差），而非"联邦比集中更准"。
- 真正带信息量的经验结果是 **τ∈{0.1,0.5} 的客户端抽样敏感性**：R² 从 0.971–0.983（τ=0.1）回升到 ≈0.997（τ=0.5），MSE 随之下降，与 eco 轨 C1 的既有教训一致——**属客户端抽样误差，不是聚合失效**。
- `m1_empirical_cdf_vs_normal_approx` R²=0.958–0.975 是稳健性诊断：正态 CDF 近似与经验箱内在 CDF 存在 2–4% 差异，须在 Limitations 明示（P1 主估计量是正态 CDF 近似，因它才能由充分统计量重建）。

### 1.2 P3 = 报告曲线，无硬阈值

| 粒度 | 箱数 | 通信标量代理 | 最小箱样本 | R² vs 全局集中 | MSE vs 全局集中 |
|---|---|---|---|---|---|
| global | 1 | 25 | 31219 | 1.000 | 0.0 |
| 1dim | 3 | 75 | 10406 | 0.9451 | 0.00113 |
| 2dim | 9 | 225 | 1758 | 0.6060 | 0.00814 |
| 3dim | 27 | 675 | 313 | 0.5458 | 0.00938 |

- 无硬阈值、不改主判据（§5 已写死）。
- **关键解释**：粒度越细，分数与全局集中式分数偏离越大（R² 1.0→0.546），说明**情境条件化确实实质性改变了评分**，不是恒等变换；通信开销随箱数线性增长（25→675），27 个组合箱最小样本 313，与 K1 的 `combination_bins_sensitivity.min=313` 精确吻合（同一分箱定义，交叉验证）。

### 1.3 P4 = 弱负相关、无正向阈值，**不是"阴性结果"**

主设定（grade 分层 × `energy_per_km`）：`n=31210`，`ρ_after=-0.1991`，`ρ_before=-0.1994`，**Δρ = +0.0003**；`p` 打印为 `0.0` 是 **scipy Spearman 在 n≈3.1e4 下的浮点下溢**，应写作 `p < 1e-300`（数值下溢），**不得**写成"p=0"或据此宣称"极显著有效"。

- §5 冻结规则为 `NO positive threshold; negative result reported as-is` → **本项不判 PASS/FAIL**，只如实报告。回传摘要称"阴性结果按原样报告"措辞不精确：按 `caveats` 的 `-rho` 约定（`rho(score, better ecology)` 应为负），ρ=-0.1991 方向**符合**约定，但效应量弱（|ρ|≈0.20）。
- 全部 9 组 `ρ_after` 与 `ρ_before` 的 |Δρ| ≤ 0.0074（最大为 congestion/energy_per_km 的 −0.0074），**群体层情境标准化对评分-能耗相关性几乎没有影响**。

### 1.4 三项合读：本轮最重要的方法学发现

> P3 证明情境条件化**显著改变**了分数（R² 1.0→0.546）；P4 证明这个改变**没有带来外部有效性的提升**（Δρ≈0.0003，主设定）。即"**可条件化 / 可迁移 ≠ 更有效**"。

这条组合证据正好支持把 claim 停留在 **LEVEL_B_GROUP**：方法在联邦一致性、隐私-粒度权衡上是自洽且可证的，但**不能**宣称情境标准化改善了绩效效度。它应成为英文稿 Discussion 的核心段落，并明确写入 Limitations；同时与中文轨 C2 负结果（ρ=−0.060, p=0.328 → **已修正为 ρ=−0.445, p<0.001，见 2026-12-17 C2 对齐 bug 修正**）构成跨轨一致的警示，但**两轨数值不得互相冒充**（`cn_track_reference_only` 已写死）。

---

## 2. S1 gate 裁决：**有条件通过**（S2 前置探测仍必需）

### 2.1 直接判据

| 项 | S1 实测 | 裁决 |
|---|---|---|
| 3 个端点 HTTP | `/sensors` 200、`/tracks` 200、单条 CSV 200 | ✅ |
| 字段 | 21 列、分隔符 `;`；wanted 12/13 齐备 | ✅（见 2.3） |
| S3 `REQUIRED` 5 列 | `track_id`,`sensor_id`,`Speed(km/h)`,`GPS Altitude(m)`,`Engine Load(%)` 中除 `sensor_id` 外均由 CSV/`track.id` 可得；`sensor_id` 关联路径待探测 | ⚠️ 见 2.4 |
| 只读保证 | 2 次元数据 GET + 1 次 64 KB CSV GET；未批量下载；未动既有产物 | ✅ |

**status=OK 成立，S1 判"可以做"**，但**不产生任何实验结论**；S3 仍未执行。

### 2.2 `n_tracks=100` 不是数据规模上限（本轮新增【A】级证据）

S1 的 `caveats` 写"counts are LOWER BOUNDS"，现已在**原文级**核到确切原因：

- `https://envirocar.org/api/stable/api-docs`（OpenAPI）【A】：`GET /tracks` 的 `limit` 参数 `"The number of entities per page."`，`"default": 100`；`page` `"default": 1`；另有 `Range` **header** 与 `Content-Range` 响应头（格式 `^items\s+\d+-\d+/(\d+|\*)$`）。`size` / `offset` / `scroll` / 最大页大小**均未文档化**。
- `https://envirocar.org/api/stable/`（API root index）【A】：`counts.tracks=38578`、`counts.sensors=1026`、`counts.measurements=11252179`、`counts.users=1333`。

因此 `n_tracks=100`、`n_sensors=89` 分别是**默认首页 100 条**与字节上限下的子集，**不是总量**；规模与 eVED 主数据集（31219 trips / 265 eligible clients）同量级甚至更大，**D1（多客户端）、D2（每客户端多 trip）在规模层面可满足**，不构成换数据集的理由。是否真的满足 `MIN_TRIPS_PER_DRIVER=30` 与 `K1_MIN_TRIPS=200` 须由 S3 独立判定，**不得预设**。

### 2.3 `Throttle Position(%)` 缺失是字段覆盖率问题，不阻塞 S3

- 官方 `additional-encodings` CSV 表头【A】**包含** `Throttle Position(%)`；S1 实测的这一条 track 不含 → 印证 `envirocar-py`"not all variables are available for all tracks"，属**逐 track 字段覆盖率未知**，而非端点不提供该变量。
- `cc_second_killtest.py` 的 `REQUIRED` 只有 5 列，`Throttle Position(%)` 在 `OPTIONAL` 里；S3 只测情境支撑/重叠，**不构造行为域 `x`** → 不阻塞 S3。
- **但必须留痕**：§9.3 冻结的"由 `Speed`/`Throttle Position`/`Rpm` 派生同构 5 指标域"**无法逐字实例化**。S2 及后续须显式处理（用 `Rpm`、`Maximum Acceleration` 等替代或显式剔除并在结果中报告），且**不得复用 eVED 的 5 个指标名冒充同一指标域**（§9.3 / 查新 §4 红线）。此项属 S2 之后的评分域设计，**不属于 S3 kill-test 的前置条件**。

### 2.4 仍需一次 S2 前置只读探测（不能跳过）

`cc_second_killtest.py` 的 `REQUIRED` 含 `sensor_id`，而：
- `/tracks` 列表对象（查新报告记录为 `{id, modified, name}`）不含 sensor 引用；
- S1 实测 CSV 21 列表头也不含 sensor 列；
- 官方 OpenAPI **未文档化** `/tracks/{id}.csv`（实测 HTTP 200，属未文档化端点，有稳定性风险，须写入 Limitations）。

因此 **track→sensor 的关联路径必须先探测**（候选：`GET /tracks/{trackId}` 的 JSON 属性、`GET /tracks/{trackId}/measurements` 的 measurement 内 sensor 字段），并同时核实 `Content-Range` 实际返回值，才能确定 S2 下载规模与统一格式。已落 `tools/cc_ec_s2_probe.py` + `run_cc_ec_s2_probe.sh` 为**只读探测**（5 次小 GET，总上限约 1 MB），指令见 `CODEBUDDY_INSTRUCTIONS_20261216.md` §9 指令 8。**S2 批量下载与 S3 仍未启动。**

---

## 3. 与预注册决策表的对照（未改任何判据）

- §9.4 跨数据集 claim 决策表**未触发**：第二数据集 K1/K2 均未执行 → 论文最终 claim 仍为 **eVED 的 LEVEL_B_GROUP**（G3 冻结）。
- `ψ_d`/`Δ_d`、P2 情境公平判据**继续封存**；M1 主实验 PASS **不**升级 claim 层级。
- §9.5 未改清单逐项仍成立；本轮未重算 K1/K2、未调阈值、未改箱数、未覆盖 `eco_*` / `cc_support_killtest_*` / `cc_verdict_diagnostic_*` 产物。
- §9.3 的 S1→S2 门禁：S1 已判"有条件通过"，**S2 批量下载仍须待前置探测结果**；换数据集未发生、无需重新查新。

---

## 4. 诚信红线（写稿时须逐条落实）

1. P1 的 `R²=1.0` 必须注明是 τ=1.0 的**代数恒等 + 浮点舍入**，不得当作经验精度提升或"联邦优于集中"的证据。
2. P4 的 `p=0.0` 写作 `p < 1e-300 (numerical underflow)`；ρ=-0.1991 弱负相关、方向符合 `-rho` 约定但效应量小；P4 **无正向阈值、不判 PASS/FAIL**。
3. 标准化前后 Δρ≈0 + P3 粒度曲线 → 必须报告"条件化改变分数但未改善外部有效性"。
4. 正态 CDF 近似与经验 CDF 的 2–4% 差异、未文档化的 `.csv` 端点、三处语义代理差异（GPS 高程 vs 地图派生 Gradient、Engine Load vs Absolute Load、无 Speed Limit）一律进 Limitations。
5. `Throttle Position(%)` 未实例化需在方法/限制中显式说明；行为域 `x` 不得冒充 eVED 指标域。
6. ODbL：署名 + Share-Alike，只引用不重分发第三方派生内容；`VehId`/`sensor.id` ≠ 驾驶人。
7. 中文轨 C2（ρ=−0.060, p=0.328 → **已修正为 ρ=−0.445, p<0.001，见 2026-12-17 C2 对齐 bug 修正**）仅作跨轨警示，不得与 P4 数值混用。

---

## 5. 当前 Gate 状态

| Gate | 状态 |
|---|---|
| G1 立项 | 已授权（R1 + R1.4 折中路线） |
| G2 引用核验 | **未通过**（原 5 条 B 级 + 增补 ≤10 条候选 + 数据源 6 条证据；本轮新增 api-docs/api-root 2 条【A】级证据，数量上升未减） |
| G3 claim/阈值冻结 | **已冻结 = LEVEL_B_GROUP**（未改） |
| G4 设计冻结 | **仍未通过**：P1/P3/P4 主实验已执行并判读；第二数据集 S1 有条件通过、S2 前置探测/S2/S3 未执行 |
| 第二数据集 kill-test | **未执行**（独立 K1/K2 须重跑，不套用 eVED 结论） |
| 投稿 | 未启动；中文轨 Eco-FedScore 不受影响，可同步进入写作 |
