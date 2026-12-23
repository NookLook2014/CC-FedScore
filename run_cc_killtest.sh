#!/usr/bin/env bash
# CC-FedScore K1/K2 kill-test one-shot runner (IEEE T-ITS manuscript).
# Usage:
#   bash run_cc_killtest.sh pilot
#   bash run_cc_killtest.sh full
# Optional: PYTHON=/path/to/python bash run_cc_killtest.sh {pilot|full}
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python}"   # PORTABILITY FIX 2026-12-23
MODE="${1:-pilot}"

if [ "$MODE" != "pilot" ] && [ "$MODE" != "full" ]; then
  echo "[err] usage: run_cc_killtest.sh {pilot|full}" >&2
  exit 2
fi
if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "[err] interpreter not found: $PYTHON" >&2
  echo "      override: PYTHON=/path/to/python bash run_cc_killtest.sh $MODE" >&2
  exit 3
fi

mkdir -p "$HERE/results"
LOG="$HERE/results/cc_killtest_${MODE}.log"
exec > >(tee "$LOG") 2>&1

echo "======================================================================"
echo " CC-FedScore K1/K2 SUPPORT KILL-TEST | mode=$MODE"
echo " python=$PYTHON"
echo " repo=$HERE"
echo " NOTE: pre-registered in CC_FEDSCORE_PREREG_20261216.md."
echo "       Claim level is decided by the verdict table, NOT post-hoc."
echo "       pilot is SMOKE-ONLY, NOT interpretable."
echo "======================================================================"
"$PYTHON" "$HERE/tools/cc_support_killtest.py" "$MODE"
RC=$?

echo "----- verdict summary (from result JSON) -----"
"$PYTHON" - "$HERE" "$MODE" <<'PY'
import json, sys, os
base, mode = sys.argv[1], sys.argv[2]
p = os.path.join(base, "results", "cc_support_killtest_%s.json" % mode)
if not os.path.exists(p):
    print("  RESULT MISSING")
else:
    d = json.load(open(p, encoding="utf-8"))
    print("  k1_verdict =", d.get("k1_verdict"))
    print("  k2_verdict =", d.get("k2_verdict"))
    print("  claim_level=", d.get("claim_level"))
    k2 = d.get("k2_individual_level", {})
    for name in ("grade", "congestion", "load"):
        r = k2.get(name, {})
        print("  K2 %-10s pass_frac=%s verdict=%s" %
              (name, r.get("pass_fraction"), r.get("verdict")))
PY

echo "======================================================================"
echo "[done] cc kill-test mode=$MODE exit=$RC"
echo "log: $LOG"
exit "$RC"
