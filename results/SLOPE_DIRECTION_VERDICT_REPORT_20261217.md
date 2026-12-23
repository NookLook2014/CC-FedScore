# 坡度方向分离判读报告

> 产物：`tools/cc_slope_direction.py` → `data/metrics/trip_slope_direction.csv` + `results/cc_slope_direction.json`
> 性质：**探索性增强**（新增列，不修改冻结的 `grade_abs_mean` / G3 / K1 / K2 / M1）
> 日期：2026-12-17

## 一、背景

情境变量分级（D4）指出：`grade_abs_mean = mean(|Gradient|)` 用绝对值混掉了上坡/下坡
方向，可能丢失情境信息。本实验将坡度拆成上坡/下坡方向分量，检验方向分离是否带来
实质信息增益。

## 二、方向分量构造

对每个行程（vid, trip）聚合带符号 `Gradient`：

- `grade_up_mean  = mean(max(Gradient, 0))` —— 上坡分量
- `grade_dn_mean  = mean(max(-Gradient, 0))` —— 下坡分量
- `grade_signed_mean = mean(Gradient)` —— 净坡度（带符号）

## 三、覆盖率（纠正前期判断）

前期在采样点级看到 Gradient 非零仅 17.8%（82% 零值），但**行程级聚合后**：

| 变量 | 非零率 | 说明 |
|---|---|---|
| grade_up_mean | 99.8% | 每个行程几乎都有上坡段 |
| grade_dn_mean | 99.7% | 每个行程几乎都有下坡段 |
| grade_signed_mean | 非零 99.98%（正 53.1% / 负 46.9%） | 净坡度方向均衡 |

→ 方向分离在行程级**不稀疏**，可用作情境协变量。

## 四、信息增益检验（核心结论）

行为分 vs 各坡度变量的行程级 Spearman：

| 变量 | ρ(y, ·) |
|---|---|
| grade_abs_mean（冻结，\|Gradient\|） | **+0.190** |
| grade_up_mean（上坡） | +0.160 |
| grade_dn_mean（下坡） | +0.146 |
| grade_signed_mean（净坡度） | +0.012 |

以及能耗维度：净上坡行程能耗 0.206 vs 净下坡 0.170（差 ≈21%，符合物理预期）。

## 五、结论

1. **方向分离作为"评分条件化"主情境的边际价值有限**：`|Gradient|` 的绝对值语义
   捕获的行为分相关信息（ρ=0.190）反而高于方向分量（0.146~0.160），带符号净坡度
   与行为分几乎正交（ρ=0.012）。这说明在"情境条件化评分"场景下，**坡度陡峭程度
   （绝对值）比方向更重要**，冻结的 `grade_abs_mean` 选择是合理的。

2. **方向变量的独立价值在能耗效度维度**：`grade_signed_mean` 能区分上坡/下坡行程的
   能耗差异（21%），适合作为中文轨"车辆内外能耗机制"分析中的情境控制变量（P2），
   而非英文稿的情境条件化主变量。

3. **决策建议**：坡度方向分离**保留为 P2 增强项**，产物已落地
   `trip_slope_direction.csv` 供后续能耗机制分析复用；不将其作为英文稿 A 级主情境
   （主情境仍以 Speed Limit + grade_abs_mean 为准）。

## 六、边界

- 冻结的 `grade_abs_mean` 未被修改，原 `trip_metrics_full.csv` 未被覆盖；
  方向分量写入独立新文件 `trip_slope_direction.csv`。
- 本报告为探索性，不改变任何冻结判据/阈值/决策表/阴性结果。
