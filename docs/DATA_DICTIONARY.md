# Eco-FedScore 指标数据字典（eV ED，字段逐列核对真实表头）

> 生成：2026-12-16。字段来源：`data/eved_probe/EVED_head.bin`（真实 35 列）与 `data/eved/eVED_181107_week.csv` 前 5 行 dtype 实测。
> 原则：只使用真实存在的列；派生量标注公式；代理量不冒充真值；`VehId` = 车辆标识（作驾驶人代理，limitation 明示）。

## 1. 评分指标（驾驶员可控行为域，d=5，进评分）

| 符号 | 中文名 | 构造字段 | 公式（trip 级） | 方向（高分=生态） |
|---|---|---|---|---|
| `x1` | 急加速频率 | `Vehicle Speed[km/h]`, `Timestamp(ms)` | dv/dt > 2.0 m/s² 的采样占比 | 越低越好 → f=1−CDF |
| `x2` | 急刹频率 | 同上 | dv/dt < −2.5 m/s² 的采样占比 | 越低越好 → f=1−CDF |
| `x3` | 超速占比 | `Vehicle Speed[km/h]`, `Speed Limit[km/h]` | speed > limit×1.05 的采样占比 | 越低越好 → f=1−CDF |
| `x4` | 怠速占比 | `Vehicle Speed[km/h]`, `Engine RPM[RPM]` | speed<5 且 rpm<1000 的采样占比 | 越低越好 → f=1−CDF |
| `x5` | 速度波动 | `Vehicle Speed[km/h]` | 速度标准差 / 均值（CV），仅有效行程 | 越低越好 → f=1−CDF |

> dv/dt 单位换算：speed 为 km/h，差分后 ÷3.6 → m/s；`Timestamp(ms)` 差分 → 秒；异常 dt（≤0 或 >5s）跳过。

## 2. 外部校验真值（仅 C2 使用，不进评分）

| 符号 | 中文名 | 构造字段 | 公式（trip 级） | 备注 |
|---|---|---|---|---|
| `e1` | 里程归一化油耗 | `Fuel Rate[L/hr]`, speed, timestamp | Σ(fuel_rate·dt/3600) / Σ(speed·dt/3600) → L/km | 真值强度受车型影响，按 `VehId` 内标准化后聚合 |
| `e2` | 能耗代理 | `Energy_Consumption` | trip 均值（该列为 eVED 增强字段，单位未标注） | 作为第二真值做稳健性；不作为主判据 |

## 3. 情境协变量（外部情境，非可控，分层/消融用，不进评分）

| 符号 | 字段 | 公式 |
|---|---|---|
| `z1` 坡度 | `Gradient` | mean(\|Gradient\|) per trip（有符号值 83% 为 0，取绝对值） |
| `z2` 拥堵 | `Vehicle Speed[km/h]` | frac(speed < 15 km/h) |
| `z3` 载重代理 | `Absolute Load[%]` | mean over non-null |

## 4. 联邦划分与客户端

- 客户端 = `VehId` 唯一值（实测单周 95 车，全量 384 车），天然 Non-IID（样本量倾斜 + 行为分布倾斜）。
- trip 键 `(VehId, file, Trip)`：Trip 编号跨车/跨周复用，必须复合键。

## 5. 诚信告诫（写入所有输出 JSON 的 caveats）

- `Energy_Consumption`/`Gradient` 为 eVED 外部地图匹配派生字段，非车载实测；坡度属外部派生真值。
- 油耗/能耗是「生态性代理」，非实测排放；e1 按车型标准化仅为减弱车型混淆，不消除。
- `VehId` 是车辆，驾驶人身份未知，作 driver proxy 是近似。
- 改善注入是半合成对照，不冒充自然改善。
-  acute 指标阈值（2.0/−2.5 m/s²、speed limit×1.05、CV）为本方案预注册定义，非社区金标准，须在论文 methods 明示。
