# A1 半合成诊断 — 工具验证报告

> **状态：PIPELINE VALIDATED = true（工具链验证通过）**。
> **性质边界**：本报告只验证 A1 诊断器能否区分两种半合成极端；**不是任何真实数据集上的 A1 结论**，不得作为论文实证结果，也不得替代真实 VED 上的 A1 kill-test。

## 1. 执行信息

| 项 | 值 |
|---|---|
| 执行日期 | 2026-12-16 |
| 执行方式 | 主人在自有 WSL 终端执行并回传控制台输出；WorkBuddy 侧核对结果 JSON |
| 解释器 | `/home/lulin/anaconda3/envs/fedscore/bin/python` |
| 脚本 | `tools/a1_synthetic_validation.py` |
| 结果 JSON | `results/a1_synthetic_validation.json` |
| 随机种子 | 20261215 |
| 配置 | 40 司机 × 500 trip/司机；情境维度 p=3；参考抽样 n_ref=2000 |

冻结判据：司机通过 iff `gps_coverage ≥ 0.60` 且 `ess ≥ 100`；场景通过 iff 司机通过比例 `≥ 0.80`。本轮**未修改任何阈值或种子**。

## 2. 场景结果

| 场景 | pass_frac | verdict | expected | gps_coverage (mean/min/max) | support_coverage (mean/min/max) | ESS (mean/min/max) |
|---|---:|---|---|---|---|---|
| `shared_support` | 1.000 | **PASS** | PASS | 1.000 / 1.000 / 1.000 | 0.963 / 0.930 / 0.986 | 1826.6 / 1527.0 / 1970.5 |
| `segregated_support` | 0.000 | **KILL** | KILL | 0.250 / 0.240 / 0.261 | 0.238 / 0.216 / 0.258 | 315.9 / 254.0 / 402.5 |

**工具判读**：共享场景全部 40 名司机通过；隔离场景 0 名司机通过；`pipeline_validated = true`，脚本退出码 0。诊断器在两个预设极端上具有正确区分力。

## 3. 方法学解读

1. **联合判据有效**：共享场景 `gps_coverage=1.0`、`support_coverage≈0.963`、ESS 高，正确 PASS；隔离场景 `gps_coverage≈0.25`、`support_coverage≈0.238`，正确 KILL。
2. **支持域与密度比诊断一致**：两场景中 `support_coverage` 与 `gps_coverage` 的排序和大小关系一致，说明 Mahalanobis 支持域与密度比两个信号在半合成极端上相互印证。
3. **ESS 单独不敏感（重要边界）**：隔离场景 ESS 均值仍达 315.9，最小值 254.0，全部高于 `ESS_MIN=100`。也就是说，**若只看 ESS，隔离场景不会被 KILL**；正确判负主要依赖 `gps_coverage < 0.60`。因此真实数据诊断必须联合报告三项指标，不得用 ESS 单独代替 positivity 判断。
4. **不得事后调阈值**：本轮阈值下工具已通过，无调整必要。上述 ESS 边界作为预注册后的观察记录保留，不用于事后放宽或收紧判据。

## 4. 对 Gate 的影响

| 事项 | 状态 |
|---|---|
| A1 诊断工具链验证 | **通过**（半合成对照） |
| 真实 VED 上的 A1 kill-test | **未执行**：VED 未落位，坡度需 DEM 反演、载荷仅有代理 |
| G4 协议冻结 | **仍未通过**：真实 A1 未完成，结果表主实验格仍为 `—` |
| claim 三判据（恢复性/不变性/零效应对照） | **均未执行**，本报告不提供任何证据 |

## 5. 下一步

1. 获取公开 VED 数据并确认 trip / VehId / GPS / 油耗 / RPM / engine load 字段结构。
2. 坡度用 DEM 按 GPS 反演、载荷用代理，明确标注半合成与代理性质。
3. 在真实数据上运行同一 A1 诊断，按冻结门槛判 pass/kill；不达标即 kill，不进入 P4。
4. 在真实诊断中同时报告 `gps_coverage`、`support_coverage`、ESS 与逐司机明细，防止只看 ESS 造成误判。
