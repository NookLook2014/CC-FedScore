# 可移植性修复留痕（2026-12-23）

背景：本包原为本地复现包，`CODE_CC_FEDSCORE` 需发布到 github。三处执行入口含
本机专属路径，发布后在他人环境不可用。按「缺陷→修复」留痕，仅改执行入口与
数据链接脚本，**未改动任何冻结实验脚本、未重算或覆盖任何结果**。

| 编号 | 缺陷 | 修复 | 验证 |
|---|---|---|---|
| P-1 | `tools/run_tits_experiments.sh` 硬编码 WSL 解释器 `/home/lulin/anaconda3/envs/fedscore/bin/python` | 改为 `${PYTHON:-python}`，文件头留痕；保留原 4 阶段作用域 | `bash -n` 通过 |
| P-2 | `tools/run_tits_round2.sh` 硬编码 `cd /mnt/d/github/counterfactual-driving-fairness` 与同一 WSL 解释器 | 改为从脚本自身路径推断 `ROOT`，解释器同上 | `bash -n` 通过 |
| P-3 | `setup_data.py` 默认源硬编码 `D:\github\counterfactual-driving-fairness\data` | 新增 `infer_source()`：`CDF_DATA` 环境变量优先 → 现有 `data/eved` 软链目标的父目录 → 包内 `data/`；`--source` 显式覆盖 | `python setup_data.py --check` rc=0，4 软链 SYMLINK OK |
| P-4 | `--check` 模式在原始数据缺失时判失败，导致 `run_all.sh check` 在仅有 `data/metrics/` 缓存的 clone 上必然失败 | `SOURCE MISSING` 在 `--check` 下降为告警；未显式指定数据源时源目录不存在也仅告警 | `bash run_all.sh check` rc=0 |
| P-5 | 缺少统一 TITS 大修入口 | 新建 `tools/run_tits_all.sh`（`all`/`extension`/`round2`/`figures`），自定位路径、解释器可覆盖 | `bash -n` 通过 |
| P-6 | 无 `.gitignore`，本地软链/`__pycache__`/编译中间件会被误推 | 新增 `.gitignore`；`requirements.txt` 记录依赖与实测版本 | — |
| P-7 | 7 个 `run_cc_*.sh` 与 3 个 `fetch/probe_eved*.sh` 默认解释器硬编码为 WSL 路径，且用 `[ ! -x "$PYTHON" ]` 检查（对 `python` 命令恒为假），并附 `/mnt/d/...` 用法示例 | 默认值统一为 `${PYTHON:-python}` / `${PY:-python}`，检查改为 `command -v`，用法示例改相对路径，`(EN track, ICIC 2027)` 标注改为 `(IEEE T-ITS manuscript)` | `bash -n` 全部通过；`bash run_cc_killtest.sh badmode` rc=2（参数校验正常） |

配套文档：`README.md` 与 `MANIFEST.md` 由 ICIC 2027 / Springer LNCS / v0.3 口径
重写为 IEEE T-ITS 口径；`../paper_en/latex/README.md`、
`../paper_en/SUBMISSION_GUIDE.md` 为投稿侧说明。

历史文件（旧 LNCS 工程、草稿、编译中间件、未引用图）保留在
`../paper_en/_archive/`，未删除。
