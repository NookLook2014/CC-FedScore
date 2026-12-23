# VED 数据获取与情境变量可得性 — 2026-12-16

> 事实来源：GitHub `gsoh/VED` 官方仓库与 GitHub Contents API（2026-12-16 实测）、
> `zhangsl2013/eVED` 官方仓库、arXiv:2203.08630。[文献/事实] 均非本文实验结果。
> 执行记录：2026-12-16 由 CodeBuddy 在主人侧 WSL 执行 `fetch_data.sh`（退出码 0），
> 本侧已核对真实产物、四份归档 SHA-256 与结构报告。**数据落位不等于 A1 结论成立。**

## 1. 结论（先给判断）

1. **VED 全部数据已落位并通过完整性校验**：两个动态 7z（82,723,769 B / 93,662,910 B）经 GitHub blob SHA-1 校验通过，两份静态 xlsx 经本地 SHA-256 复核与 MANIFEST 完全一致；54 个周度 CSV 解压成功。
2. **实测规模**：54 周 CSV、合计 **22,436,808 行**（约 2,244 万条 1 Hz 记录）、**384 个唯一 VehId**；静态表 357（ICE&HEV）+ 27（PHEV&EV）= 384，与车辆 ID 一一对应。样本量对 A1 诊断充足。
3. **原始 VED 确认无坡度/高程列**：真实表头 22 列（本地 `head -1` 实测）与探针 `grade_or_elevation: []` 双重确认。因此原始 VED 单独不足以支撑"坡度"情境维度，必须走 eVED 或 DEM 反演。
4. **关键发现：eVED 原生附带 1,261 万条道路高程记录**，直接补上坡度环节，显著削弱 A4 测量充分性假设。eVED 应为首选增强源；原始 VED 作基础层。
5. **eVED 端点已由主人侧实测可达**（2026-12-16，推翻本沙箱旧结论）：Bitbucket `git ls-remote HEAD` 返回真实提交 `549403600cf53c749cef57dff40ca8ed0622f2ec`，HF tree API HTTP 200 / 34,919 B。先前"本沙箱 502 不可达"仅是 WorkBuddy 工具环境的代理隧道限制，非链接失效。eVED 高程增强路径技术上可取；具体文件树与许可义务待只读探测确认（见 §5.3）。
6. **eVED 已确认携带高程/坡度真值列**（2026-12-16 只读表头探测，HTTP Range 仅取 64 KB）：eVED 周文件 35 列，原始 VED 22 列，**前 22 列逐列完全一致** → **eV ED 是原始集的超集，直接用 eVED 文件即可，无需与原始 VED 做 join**。新增地形列：`Elevation Raw[m]`、`Elevation Smoothed[m]`、`Gradient`（坡度）；另有 `Energy_Consumption` 与地图匹配列（matched 经纬度 / 限速 / 路口 / 公交站 / 焦点）。坡度可用真值（外部派生，非车载实测），不必用代理冒充。
7. **载荷代理可用但非真值**：`Absolute Load[%]` 为车载瞬时负载，`Generalized_Weight`（磅）为车型重量代理；均不得冒充 payload 真值。
8. **A1 状态**：坡度真值来源已确认（eVED `Gradient`），数据规模充足；**但 eVED 数据本体尚未下载、完整 Z 上的真实 A1 判负仍未执行**。在高程数据落位并跑完诊断前，任何结论只能标注为工具/部分情境空间应用，不得替代 P3 定义的完整 A1 判负。

## 2. 数据源清单（实测）

| 数据源 | URL | 许可 | 关键内容 | 状态 |
|---|---|---|---|---|
| VED 官方 | `https://github.com/gsoh/VED` | Apache-2.0 | 383 车 / 374k 英里 / 1s GPS+OBD | 可达（HTTP 200） |
| VED 动态 Part1 | `.../VED_DynamicData_Part1.7z` | Apache-2.0 | 82,723,769 B | **已下载、blob-SHA1 校验通过、已解压** |
| VED 动态 Part2 | `.../VED_DynamicData_Part2.7z` | Apache-2.0 | 93,662,910 B | **已下载、blob-SHA1 校验通过、已解压** |
| VED 静态 xlsx ×2 | `.../VED_Static_Data_*.xlsx` | Apache-2.0 | 21,193 B / 9,763 B | **已落位、SHA-256 复核一致** |
| eVED 扩展版 | `https://github.com/zhangsl2013/eVED` | GitHub 页标 Apache-2.0；HF 镜像 README 明确 `apache-2.0`（底层第三方许可见 §6 风险） | +12,609,170 高程 +1,220 万限速 +19.6 万信号灯等 | 仓库页可达；数据端点主人侧实测可达（Bitbucket/HF），本沙箱 502 仅代理限制 |
| eVED 数据（Bitbucket） | `git clone https://Datarepo@bitbucket.org/datarepo/eved-dataset.git` | 仓库标 Apache-2.0 | 完整扩展数据+生成代码 | **主人侧实测可达**（HEAD `5494036…`，rc=0）；本沙箱 502 仅代理限制 |
| eVED 镜像（HF） | `https://huggingface.co/datasets/jwsouza13/ved` | **README frontmatter 明确 `license: apache-2.0`**，正文声明"许可同原 VED" | 121 条目 / 117 文件，四组 | **主人侧实测可达**（tree API HTTP 200 / 34,919 B）；本沙箱 502 仅代理限制 |

**HF 文件树实测（`data/eved_probe/hf_tree.json`）**：

| 组 | 文件数 | 体量 | 说明 |
|---|---:|---:|---|
| `eVED/` | 54 | 5.83 GB（单文件 30.5–175.2 MB） | 高程增强版周文件 `eVED_YYMMDD_week.csv` |
| `ved_1/` | 22 | 1.46 GB | 原始 VED 第一部分（=本地 Part1 解压内容） |
| `ved_2/` | 32 | 1.74 GB | 原始 VED 第二部分（=本地 Part2 解压内容） |
| `code/` | 5 | 0.03 GB | notebook（含 `spatial-join`/`export-processed-data`）+ 顶层 2 个静态 xlsx |

> **许可澄清（2026-12-16）**：先前"eV ED 数据许可未单独声明"的担忧被 HF README 部分缓解——frontmatter 明确 `apache-2.0`，正文第 134 行写明"Licença: Igual à do conjunto de dados original VED"。但 eVED 新增属性派生自 QGIS/Overpass/OSM/Google Maps，**底层第三方许可（ODbL / Google Maps ToS）未在 README 逐项声明**；保守策略不变：论文只引用、不重分发原始高程数据，必要时向作者核实。

## 3. 列结构（本地实测，以实测为准）

### 3.1 动态 CSV 真实表头（22 列，`head -1` 实测）

```
DayNum, VehId, Trip, Timestamp(ms), Latitude[deg], Longitude[deg],
Vehicle Speed[km/h], MAF[g/sec], Engine RPM[RPM], Absolute Load[%],
OAT[DegC], Fuel Rate[L/hr], Air Conditioning Power[kW],
Air Conditioning Power[Watts], Heater Power[Watts], HV Battery Current[A],
HV Battery SOC[%], HV Battery Voltage[V], Short Term Fuel Trim Bank 1[%],
Short Term Fuel Trim Bank 2[%], Long Term Fuel Trim Bank 1[%],
Long Term Fuel Trim Bank 2[%]
```

> 注意：真实表头用缩写 `OAT[DegC]`，而仓库 README 文字写作 `Outside Air Temperature[DegC]`；`Air Conditioning Power` 而非 `A/C Power`。脚本须以实测表头为准。
> **无高程、无坡度、无 payload 列**——21/22 列之外不存在任何地形量。

### 3.2 探针输出的列是"关注子集"，不是完整表头

`results/ved_structure_probe.json` 中每份 CSV 的 `columns` 字段经 `usecols` 过滤，仅保留 11 个关注列：
`DayNum, VehId, Trip, Timestamp(ms), Latitude[deg], Longitude[deg], Vehicle Speed[km/h], MAF[g/sec], Engine RPM[RPM], Absolute Load[%], Fuel Rate[L/hr]`。
`rows` 统计（合计 22,436,808）不受 `usecols` 影响，为真实行数。**不得把 11 列误读为数据完整列结构。**

### 3.3 静态 xlsx（pandas 实测）

- ICE&HEV（357 行 / 357 VehId）：`VehId, Vehicle Type, Vehicle Class, Engine Configuration & Displacement, Transmission, Drive Wheels, Generalized_Weight`
- PHEV&EV（27 行 / 27 VehId）：`VehId, EngineType, Vehicle Class, Engine Configuration & Displacement, Transmission, Drive Wheels, Generalized_Weight`
- **差异**：ICE&HEV 用 `Vehicle Type`，PHEV&EV 用 `EngineType`；脚本已兼容。
- `Generalized_Weight`（磅）为车型重量代理，非实测载荷。

## 4. 情境向量 Z 的可得性映射（对应 P3 的 A1–A4）

| 情境维度 | 原始 VED | eVED | 处理方式 | 真值性质 |
|---|---|---|---|---|
| 坡度 grade | ✗ 无列（实测确认） | ✓ 1,261 万条高程记录 | 由高程差计算坡度；或原始 VED 走 DEM 反演 | 外部派生，非车载实测 |
| 拥堵 congestion | ✓ 速度（`Vehicle Speed[km/h]`） | ✓ +信号灯/交叉口/限速 | 低速占比 + 停车时间占比 | 代理 |
| 载重 load | ✓ `Absolute Load[%]` + `Generalized_Weight` | 同左 | 双代理，消融互换 | 代理，非 payload 真值 |
| 结果 Y | ✓ `Fuel Rate[L/hr]` / MAF 推能耗 | 同左 | kWh/100km 或 L/100km 统一量纲 | 车载实测 |

**A4 影响**：原始 VED 路径下坡度须 DEM 反演（误差需报告）；eVED 路径下坡度由附带高程计算，测量充分性显著改善，但高程来源为 OSM/QGIS/Google Maps，仍非车载实测，须如实标注。

## 5. 获取执行记录（2026-12-16）

### 5.1 已执行（CodeBuddy 侧，退出码 0）

```bash
bash /mnt/d/github/counterfactual-driving-fairness/fetch_data.sh
```

- 两个 7z 下载并校验：Part1 blob-SHA1 `047f71f8…c2b15`、Part2 `100798b2…6f91` 通过。
- 7z 解压 `Everything is Ok`：Part1 解出 22 文件、Part2 解出 32 文件，合计 54 个周度 CSV。
- 结构探测写入 `results/ved_structure_probe.json`；SHA-256 清单写入 `data/raw/MANIFEST.sha256`。
- 本侧复核：四份归档 SHA-256 与 MANIFEST 全部一致；报告 `vehid_nunique=384`、`total_rows=22,436,808`。

### 5.2 修复留痕（缺陷版本 → fixed）

首轮执行报哈希失败且只产生 512 字节残留文件。根因：`fetch_data.sh` 原第 44 行
`local name="$1" blob="$2" out="$RAW/$name"` 触发 bash 陷阱——`local` 先展开全部参数再赋值，
同行的 `$name` 取到旧值（空），`out` 退化为目录 `data/raw/`；目录 `stat` 恰为 512 B，被误判为"文件已存在"，
`git hash-object` 对目录报错，下载逻辑从未执行。
**修复**：拆成两行（`local name="$1" blob="$2"` / `local out="$RAW/$name"`）。未改动任何阈值或种子。修复后重跑一次通过。
此项按工作区诚信约定保留为缺陷→修复的可追溯记录。

### 5.3 eVED 可达性判定结果（2026-12-16，已闭环）

主人侧 WSL 只读探测：**Bitbucket 与 HuggingFace 两端均可达**。Bitbucket `git ls-remote HEAD` 返回真实提交 `549403600cf53c749cef57dff40ca8ed0622f2ec`；HF tree API 返回 HTTP 200 / 34,919 B。eV ED 高程增强路径技术上可取。

**指令瑕疵留痕（缺陷→修复）**：首版探测指令把 `rc_bb`/`rc_hf` 取为管道尾命令 `head` 的退出码，不能作为端点判据。本次结论不依赖该 rc——真实 HEAD hash 与 HTTP 200 负载已直接佐证可达。已在后续脚本 `probe_eved.sh` 中用 `PIPESTATUS[0]`（git）与裸 `$?`（curl，不经管道）修正，并按诚信约定保留此缺陷记录。

### 5.4 下一步需 CodeBuddy 执行的指令（eVED 只读探测：文件树 + 许可）

```bash
bash /mnt/d/github/counterfactual-driving-fairness/probe_eved.sh
```

`probe_eved.sh` 为**只读探测、不下载 eVED 数据本体**：复核 Bitbucket HEAD（修正退出码取值）、保存并解析 HF 文件树、探测 HF 上 README/LICENSE 的存在与体量。产物写入 `data/eved_probe/`。脚本已本地校验：`bash -n` 通过、LF-only、无数据下载/安装、退出码逻辑正确（含 `PIPESTATUS[0]`）。

**执行结果（2026-12-16，退出码 0）**：`bitbucket_rc=0`、`hf_rc=0`、`parse_rc=0`。HEAD `5494036…`；文件树 121 条 / 117 文件（见 §2）；README.md 5358 B 存在且明确 apache-2.0；`LICENSE`/`LICENSE.txt`/`LICENSE.md` 均 404（许可信息在 README frontmatter，不在独立文件）。产物：`data/eved_probe/{bb_head.txt,hf_tree.json,README.md,*LICENSE*}`。

**ELEV 标记全空的正确解读**：`probe_eved.sh` 的 ELEV 仅匹配文件名子串 `elev/grade/height/dem`；eV ED 周文件名为 `eVED_*.csv`（`eved` 不含 `elev`），故标记为空。**这不表示 eVED 无高程列**——脚本只读探测、未检查任何文件列。README §"Novos atributos"明确列出"Elevação da via: 12,609,170"条记录。是否真有高程列须看实际表头（见 §5.5）。

### 5.5 下一步需 CodeBuddy 执行的指令（eV ED 列确认：只取头部，不下载整周）

```bash
bash /mnt/d/github/counterfactual-driving-fairness/probe_eved_columns.sh
```

`probe_eved_columns.sh` 用 **HTTP Range 只取前 64 KB**（非整周下载），分别读取最小增强文件 `eVED/eVED_181107_week.csv`（30.5 MB）与对应原始 `ved_2/VED_181107_week.csv`（16.7 MB）的 CSV 表头，打印列清单并标记高程相关列。目的：以最小成本确认 eVED 是否含 elevation/grade 列、相对原始 VED 新增哪些列。产物为两个 ≤64 KB 的头部样本 `data/eved_probe/{EVED,VED}_head.bin`。脚本已校验：`bash -n` 通过、LF-only、Range 约束明确。

**判读规则**：若增强文件表头含高程列 → 确认高程路径可行；若无 → 转 DEM 反演。

**执行结果（2026-12-16，退出码 0）**：两文件均以 HTTP Range 取前 64 KB（206 Partial Content，各 65,536 B），未下载整周。eV ED `ncols=35`，原始 VED `ncols=22`，**前 22 列逐列完全一致** → eV ED 是原始集超集，无需 join。eV ED 新增地形列：`Elevation Raw[m]`、`Elevation Smoothed[m]`、`Gradient`（坡度真值）；另含 `Energy_Consumption`、`Matchted Latitude[deg]`（原文拼写）、`Matched Longitude[deg]`、`Match Type`、限速/路口/公交站/焦点等地图匹配列。**坡度真值路径确认可行**。

**探测脚本缺陷→修复留痕**：`probe_eved_columns.sh` 原第 58 行高程关键词含 `"deg"`，把 `Latitude[deg]`、`Longitude[deg]`、`OAT[DegC]` 误标为高程列（假阳性），不影响数据本身。已改为精确匹配 `elevation/gradient/grade/slope/altitude` 并输出键更名 `terrain_cols`。按诚信约定保留此缺陷记录。

### 5.6 下一步需 CodeBuddy 执行的指令（eV ED 数据获取：先 pilot 后 full）

建议先跑 pilot 验证下载+校验链路，再决定是否 full：

```bash
# Step 1 — pilot：只下最小文件 eVED_181107（30.5 MB），验证链路
bash /mnt/d/github/counterfactual-driving-fairness/fetch_eved.sh pilot
```

pilot 成功后（sha256 校验通过、表头含坡度列）再执行 full：

```bash
# Step 2 — full：下全部 54 个 eVED 周文件（5.83 GB），逐文件 sha256 校验
bash /mnt/d/github/counterfactual-driving-fairness/fetch_eved.sh full
```

`fetch_eved.sh` 用 HF LFS `oid`（= 文件内容 sha256，已确认 54 文件均有 64 位 hash）逐文件校验；已存在且校验通过则跳过（断点续跑安全）；产物写入 `data/eved/`，清单 `data/eved/manifest.tsv`。脚本已校验：`bash -n`、LF-only、manifest 干跑（full=54 文件 / 5.83 GB、pilot 文件 sha256 已存在）。

**判读规则**：pilot 用于确认下载与校验链路；full 完成后，在 eVED 上按 `VehId` 汇总 trip 级情境（坡度用 `Gradient` 真值、拥堵用速度代理、载重用 `Absolute Load[%]`，结果 Y 用 `Energy_Consumption`），运行与半合成同一套诊断并联合报告支持域/gps_coverage/ESS，按冻结门槛做**真实 A1 判负**。在此之前 G4 不冻结、主结果保持 `—`。

## 6. 风险与义务

1. **许可义务**：VED Apache-2.0 允许使用与再分发，须保留版权与许可声明；论文数据章节致谢 Oh et al. (T-ITS 2020) 并注明 Apache-2.0。
2. **eVED 底层第三方许可未逐项声明**：仓库与 HF README 均声明 Apache-2.0（2026-12-16 核实），但新增属性派生自 OSM（ODbL）/Google Maps（受限）等来源，其第三方许可未在 README 逐项声明，**合并数据再分发仍有潜在许可冲突风险**。使用方式：只引用、不重分发原始高程数据；必要时向作者核实。
3. **VehId 是车辆而非司机**：把 `VehId` 作司机代理是近似（车队中一人多车/一车多人未知），须在 limitations 明示。
4. **半合成协议不变**：注入司机效应/零效应对照的半合成性质须如实标注，不冒充自然情境基准。
5. **数据落位 ≠ A1 通过**：本报告只确认数据与列结构；真实 A1 判负须在完整 Z（含坡度）上按冻结门槛执行。

## 7. references（须回原文核验，属 P2 T1 升级对象）

- Oh, LeBlanc, Peng. *Vehicle Energy Dataset (VED)*. IEEE T-ITS, 2020/2022, doi:10.1109/TITS.2020.3035596. arXiv:1905.02081.
- Zhang, Fatih, Abdulqadir, Schwarz, Ma. *Extended Vehicle Energy Dataset (eVED)*. IEEE VTC2025-Spring, doi:10.1109/VTC2025-Spring65109.2025.11174415. arXiv:2203.08630.
