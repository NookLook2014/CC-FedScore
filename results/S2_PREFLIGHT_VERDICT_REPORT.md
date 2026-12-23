# CC-FedScore 第二数据集 S2 预检判读 + 下载契约裁决

> 判读时间：2026-12-16 22:08。执行环境：WSL Ubuntu / `fedscore` conda Python。
> 依据：`CC_FEDSCORE_PREREG_20261216.md` §9.3（S2 gate）、§9.4（跨数据集决策表）、`SECOND_DATASET_NOVELTY_CHECK_20261216.md` D1–D7；上轮 `results/M1_MAIN_VERDICT_REPORT.md` §2.4。
> **纪律**：判据、阈值、箱数、冻结常量一律未改；本节只做产物核对、结构判读与 S2 下载契约冻结。

---

## 0. 产物核对

| 产物 | 核对结果 |
|---|---|
| `results/cc_ec_s2_probe.json` | 201 行，逐字段核过；与日志一致 |
| `results/cc_ec_s2_probe.log` | 23 行，`exit=0`；status/GET 数/Content-Range/路径与 JSON 一致 |

`errors=[]`、`decode_errors=[]`，5 次 GET 全 200，只读保证成立（未创建 `data/envirocar/`、未批量下载、S2/S3 未启动）。**回传摘要的主要事实准确**，但有一处**决定性遗漏**（§1.1）与一处口径需澄清（§1.3）。

---

## 1. 结构判读

### 1.1 决定性遗漏：`/tracks` 列表项本身就有 `sensor`，不需要逐 track 拉 detail

真实产物 `track_object.list_item_keys`：
```
begin / end / id / length / sensor(dict(2)) / status
```

即 **`GET /tracks` 的列表项已内嵌 `sensor` 对象**，S2 在**索引阶段**即可完成 track→sensor join，**无需**对每条 track 再请求 `/tracks/{id}`（实测单条 148,752 bytes / 133 features）或 `/tracks/{id}/measurements`。这把 S2 的请求数从"每 track 一次 detail + 一次 CSV"压到"索引分页 + 每选中 track 一次 CSV"，是本次探测对下载契约最实质的贡献。

回传摘要写"传感器元数据在 track detail 与 measurements 中可通过 `properties.sensor` 解析到"，虽不算错，但**把更省事的索引级 join 漏掉了**，容易误导下一阶段去逐条拉 detail。

> **同时须留痕一处自我纠错**：我上一轮写 `cc_ec_s2_probe.py` 时把 caveat 写死为「S3 needs sensor_id; **neither `/tracks` list items nor the CSV header contain it** → join path must be established here」。本轮实测**证伪了前半句**：list item 含 `sensor`（仅 CSV header 不含）。该 caveat 属静态预设、被实测推翻，已在本文与 S2 脚本中更正，**不得**继续引用它作为"必须逐 track detail"的理由。

### 1.2 sensor id 的确切键路径仍未确认 → S2 脚本必须 fail-fast 自动发现

`track_object.sensor_key_paths` 只有 `properties.sensor`（`dict`），其 `value_preview` 为
`{'type': 'car', 'properties': {'fuelType': 'gas', 'constructionYear': 2013, 'emissionClass': 'Euro 4', 'engineDisplacement': 1598, 'weight': 1758, 'model': 'Zaf...`
—— **160 字符截断，未显示 `id`**；measurements 的三条路径同为 `properties.sensor`，preview 相同。

因此"含 fuelType / constructionYear / emissionClass / engineDisplacement / weight / model"只能证明**传感器元数据对象存在**，**不能**证明 `sensor.id` 的键名与层级。S2 脚本不得猜 `sensor['id']` 或 `sensor['properties']['id']`：已实现**递归发现值为 24 位十六进制 id 的键路径**，零个或多个歧义即 `exit 4` 并打印结构键，不静默降级。发现到的路径写入 `fetch_manifest.json` 供复现核查。

### 1.3 分页契约确认，但两个"总数"口径不同

| 来源 | 值 | 性质 |
|---|---|---|
| `/tracks?limit=5&page=1` 的 `Content-Range` | `items 0-5/36848` | **本次 S2 口径**：可分页列出的 track 总数 36848 |
| `/tracks?limit=5&page=2` | `items 5-10/36848` | 一致；`page2_differs_from_page1=True` |
| `Link rel=last` | `page=7370`（limit=5） | 36848/5≈7370，自洽 |
| `/sensors?limit=3&page=1` | `items 0-3/1026` | 1026 传感器 |
| `/tracks/{id}/measurements?limit=3` | `items 0-3/133` | 该 track 133 个 measurement |
| **上轮** API root `counts.tracks` | **38578** | 服务端资源计数（另一口径/另一时刻） |

**差 1730 条**。不做因果猜测；处理规则写死：S2 **以 `/tracks` 分页返回的 `Content-Range` 总数 36848 为准**，root counts 38578 仅作上界参考，两者差异与"server-reported total may change between requests"一并写入 Limitations 与 `fetch_manifest.json`，**不得混用或互相代替**。`caveats` 里该条已在实际产物中出现，判读予以确认。

### 1.4 CSV 端点与格式

`/tracks/{id}.csv` 实测 200（S1：21 列、`;` 分隔、43,289 bytes / 单条 track），但 OpenAPI **未文档化** → 未文档化端点，稳定性风险已在 Limitations 登记。S2 选用 CSV 而非 detail JSON（前者更紧凑、已是 S1 实测格式）；`csv` 表头无 sensor 列，故 `sensor_id` 由索引 join 补上。CSV 的 `id` 列是 **measurement id**，须重命名为 `measurement_id`，避免与 `track_id` 混淆。

---

## 2. S2 下载契约（**预注册写死，判据层零改动**）

> 该契约对应 PR §9.3 的"S2 依据 S1 结果决定下载规模与校验方式，单独给指令"，并在 PR §9.8 留痕。**选取规则全部与实验结果无关**，禁止据 S3 结果回头改样本。

### 2.1 阶段 A：索引（只读分页 + 自动发现）

- `GET /tracks?limit=100&page=k`，从 `k=1` 递增至 `Content-Range` 覆盖完毕或 `MAX_INDEX_PAGES=400`；累计索引字节上限 `MAX_INDEX_BYTES=16 MB`。
- 每个 list item 取 `id` 与 `sensor`；**fail-fast 发现 sensor id 键路径**（24-hex `id` 值），路径写入 manifest。
- 按 `sensor_id` 分组统计每客户端 track 数，写 `data/envirocar/track_index.json`（本地中间元数据，不重分发）。

### 2.2 有界选取规则（与结果无关，冻结）

1. 仅保留 track 数 `>= MIN_TRIPS_PER_DRIVER=30` 的客户端（**这是把 S3 的 `collate` 前移到下载阶段以控制字节预算，不是凑 PASS**；阈值沿用冻结值，S3 仍会独立重跑 collate 与 K1/K2）。
2. 每个客户端按 `track_id` 字典序取前 `CAP_TRACKS_PER_CLIENT=60`。
3. 全体按 `track_id` 字典序取前 `MAX_TRACKS=1500`。

### 2.3 阶段 B：下载与统一格式

- 对选中 track 逐条 `GET /tracks/{id}.csv`，单条硬上限 `MAX_CSV_BYTES=512 KB`，累计硬上限 `MAX_TOTAL_BYTES=192 MB`，`SLEEP=0.12 s`、`TIMEOUT=20 s`，失败记录后继续（不重试、不卡死）。
- 输出统一长格式 `data/envirocar/tracks.csv`（S3 直接 `pd.read_csv`），列：
  `track_id, sensor_id, time, longitude, latitude, Speed(km/h), GPS Altitude(m), Engine Load(%), Consumption(l/h), CO2(kg/h), Rpm(u/min), Throttle Position(%), measurement_id`。
  列名与值均 strip；`Throttle Position(%)` 允许全空（S1 已发现该 track 缺失，属逐 track 覆盖率问题，S3 列其为 OPTIONAL）。
- 写 `data/envirocar/fetch_manifest.json`：GET 次数、总字节、sensor id 路径、两口径总数与差值、选取规则与生效值、客户端分布统计、失败清单、`tracks.csv` 的 sha256 与行数。
- **不覆盖**任何既有产物；若 `tracks.csv` 已存在则 `exit 6`，防止重复下载。ODbL：只作本地中间格式，署名 + Share-Alike，不重分发第三方派生内容。

### 2.4 副作用上界（给 CodeBuddy 的执行前须知）

| 项 | 上界 |
|---|---|
| 索引 GET | ≤ 400 次，≤ 16 MB |
| CSV GET | ≤ 1500 次，≤ 192 MB |
| 合计网络 | ≤ 1900 次 GET、≤ 208 MB |
| 磁盘 | `data/envirocar/{track_index.json, tracks.csv, fetch_manifest.json}` + `results/cc_ec_s2_fetch.log` |
| 覆盖既有产物 | 否 |

---

## 3. 与预注册决策表的对照（未触发）

- §9.4 跨数据集 claim 决策表**仍未触发**：第二数据集 K1/K2 均未执行；论文最终 claim 仍为 eVED 的 **LEVEL_B_GROUP**，`ψ_d`/`Δ_d` 与 P2 继续封存。
- §9.5 / §9.7 未改清单逐项仍成立；M1 主实验结论、`cc_support_killtest_*`、`cc_verdict_diagnostic_*`、`eco_*` 一律未动。
- S3 的 `MIN_TRIPS_PER_DRIVER=30`、`K1_MIN_TRIPS=200`、`K1_MIN_DRIVERS=10`、`PASS_FRAC=0.80`、`N_BINS=3` 及全部 `a1_synthetic_validation` 常量**逐字沿用**；S2 只做数据准备，不判定任何判据。
- 若 S2 因规模/字段覆盖率不足导致 S3 KILL，按 §9.4 记为**跨数据集可迁移性阴性结果**，不调阈值、不改箱数、不删。

---

## 4. 当前 Gate 状态

| Gate | 状态 |
|---|---|
| G1 立项 | 已授权（R1 + R1.4 折中路线） |
| G2 引用核验 | **未通过**（待销账清单不减反增；本轮新增 1 条未文档化端点风险说明） |
| G3 claim/阈值冻结 | **已冻结 = LEVEL_B_GROUP**（未改） |
| G4 设计冻结 | 未通过（P1/P3/P4 已判读；S2 预检已判读；**S2 下载、S3 独立 K1/K2 未执行**） |
| 第二数据集 kill-test | **未执行** |
| 投稿 | 未启动；中文轨 Eco-FedScore 不受影响，可同步进入写作 |
