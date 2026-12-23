#!/usr/bin/env bash
# CC-FedScore | post-verdict diagnostic table runner (IEEE T-ITS manuscript).
# Usage:
#   bash run_cc_diagnostic.sh
# Optional: PYTHON=/path/to/python bash run_cc_diagnostic.sh
# Reads existing full JSONs only; writes results/cc_verdict_diagnostic.{json,log}.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python}"   # PORTABILITY FIX 2026-12-23

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "[err] interpreter not found: $PYTHON" >&2
  exit 3
fi
mkdir -p "$HERE/results"
LOG="$HERE/results/cc_verdict_diagnostic.log"
exec > >(tee "$LOG") 2>&1

echo "======================================================================"
echo " CC-FedScore POST-VERDICT DIAGNOSTIC (interpretation aid, NOT a verdict)"
echo " python=$PYTHON"
echo " repo=$HERE"
echo "======================================================================"
"$PYTHON" "$HERE/tools/cc_verdict_diagnostic.py"
RC=$?
echo "[done] cc verdict diagnostic exit=$RC"
echo "log: $LOG"
exit "$RC"
