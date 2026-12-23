#!/usr/bin/env bash
# CC-FedScore R1.4 | S3 INDEPENDENT K1/K2 kill-test on the second dataset.
# Usage -- ONLY after S1 passes and S2 has produced
#   data/envirocar/tracks.csv:
#   bash run_cc_second_killtest.sh
# Optional: PYTHON=/path/to/python bash run_cc_second_killtest.sh
# Writes results/cc_second_killtest.json and results/cc_second_killtest.log ONLY.
# Never overwrites eco_* or cc_support_killtest_* artifacts.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python}"   # PORTABILITY FIX 2026-12-23

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "[err] interpreter not found: $PYTHON" >&2
  exit 3
fi
mkdir -p "$HERE/results"
LOG="$HERE/results/cc_second_killtest.log"
exec > >(tee "$LOG") 2>&1

echo "======================================================================"
echo " CC-FedScore R1.4 S3 INDEPENDENT KILL-TEST (enviroCar)"
echo " python=$PYTHON"
echo " repo=$HERE"
echo " INDEPENDENT verdict; eVED LEVEL_B_GROUP is baseline ONLY (PR §9.4)"
echo "======================================================================"
"$PYTHON" "$HERE/tools/cc_second_killtest.py"
RC=$?
echo "[done] S3 kill-test exit=$RC (4 = tracks.csv missing / no eligible clients)"
echo "log: $LOG"
exit "$RC"
