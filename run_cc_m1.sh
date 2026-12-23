#!/usr/bin/env bash
# CC-FedScore R1.4 | M1 hard-gated context-bin experts: P1/P3/P4 main experiments.
# Usage:
#   bash run_cc_m1.sh
# Optional: PYTHON=/path/to/python bash run_cc_m1.sh
# Reads the EXISTING trip cache data/metrics/trip_metrics_full.csv (no 5.83 GB re-read).
# Writes results/cc_m1_score_full.json and results/cc_m1_score.log ONLY.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python}"   # PORTABILITY FIX 2026-12-23

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "[err] interpreter not found: $PYTHON" >&2
  exit 3
fi
mkdir -p "$HERE/results"
LOG="$HERE/results/cc_m1_score.log"
exec > >(tee "$LOG") 2>&1

echo "======================================================================"
echo " CC-FedScore M1 MAIN EXPERIMENTS (P1/P3/P4) - G3 FROZEN LEVEL_B_GROUP"
echo " python=$PYTHON"
echo " repo=$HERE"
echo "======================================================================"
"$PYTHON" "$HERE/tools/cc_m1_score.py"
RC=$?
echo "[done] cc M1 experiments exit=$RC"
echo "log: $LOG"
exit "$RC"
