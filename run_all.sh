#!/usr/bin/env bash
# CC-FedScore（英文 IEEE T-ITS 稿）冻结主实验复现入口
# TITS 大修新增实验另见 tools/run_tits_all.sh；本脚本作用域保持冻结链不变。
#   bash run_all.sh check            仅检查环境与数据（默认）
#   bash run_all.sh run              按依赖顺序重跑全部本地实验
#   bash run_all.sh foundation       仅重建共享指标缓存（重型，需 5.5 GB eVED）
#   PYTHON=/path/to/python bash run_all.sh run
#
# 说明：enviroCar 网络阶段（S1/S2/S3）不纳入 run，需单独执行：
#   python tools/cc_ec_probe.py --out results/cc_ec_probe.json
#   python tools/cc_ec_s2_probe.py
#   python tools/cc_ec_s2_fetch.py
#   python tools/cc_second_killtest.py
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python}"
MODE="${1:-check}"
cd "$HERE"

echo "==== CC-FedScore code package ===="
echo "root   : $HERE"
echo "python : $PYTHON"
echo "mode   : $MODE"

"$PYTHON" setup_data.py --check || { echo "[err] 数据链接未就绪"; exit 3; }
"$PYTHON" - <<'PY'
import importlib
for m in ("numpy", "pandas", "scipy", "matplotlib"):
    try:
        mod = importlib.import_module(m); print("  %-12s %s" % (m, getattr(mod, "__version__", "ok")))
    except Exception as e:
        print("  %-12s MISSING (%s)" % (m, e)); raise SystemExit(4)
PY
[ $? -ne 0 ] && exit 4

if [ "$MODE" = "check" ]; then
  echo "[done] 环境检查通过。未执行任何实验，冻结结果保持不变。"
  exit 0
fi

if [ "$MODE" = "foundation" ]; then
  for s in "eco_build_metrics.py full" "eco_score_model.py full"; do
    echo "----- $s -----"; $PYTHON tools/$s || exit $?
  done
  echo "[done] 共享指标缓存已重建。"
  exit 0
fi

# 按依赖顺序：kill-test → M1 → SAS 主实验 → 增补/敏感性 → v0.3 核验 → 图表
STAGES=(
  "cc_support_killtest.py full"
  "cc_verdict_diagnostic.py"
  "cc_m1_score.py"
  "cc_sas_score.py"
  "cc_sas_ablation.py"
  "cc_sas_kappa_sensitivity.py"
  "cc_sas_e5_missingness.py"
  "cc_sas_r11_synthetic.py"
  "cc_sas_r8_biased.py"
  "cc_sas_v03_audit.py"
  "cc_context_tiers.py"
  "cc_slope_direction.py"
  "cc_make_figures.py"
)
mkdir -p results
RC=0
for s in "${STAGES[@]}"; do
  name="${s%% *}"
  echo "----- $s -----"
  $PYTHON tools/$s 2>&1 | tee "results/${name%.py}.repro.log"
  r=${PIPESTATUS[0]}
  if [ "$r" -ne 0 ]; then echo "[err] $name exit=$r"; RC=$r; break; fi
done
echo "[done] mode=$MODE exit=$RC"
exit "$RC"
