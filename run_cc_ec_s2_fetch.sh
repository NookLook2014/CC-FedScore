#!/usr/bin/env bash
# CC-FedScore R1.4 | S2 DOWNLOAD + unify (enviroCar -> data/envirocar/tracks.csv).
# Usage:
#   bash run_cc_ec_s2_fetch.sh
#   bash run_cc_ec_s2_fetch.sh dry   # Stage A only
# Optional: PYTHON=/path/to/python bash run_cc_ec_s2_fetch.sh
# SIDE EFFECTS (hard budgets, see results/S2_PREFLIGHT_VERDICT_REPORT.md §2):
#   index GETs <= 400 / <= 16 MB ; csv GETs <= 1500 / <= 192 MB ; SLEEP=0.12s
#   writes data/envirocar/{track_index.json,tracks.csv,fetch_manifest.json}
#          + results/cc_ec_s2_fetch.log ONLY.
#   Exits 6 if tracks.csv already exists (no overwrite). S3 is NOT started.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python}"   # PORTABILITY FIX 2026-12-23
MODE="${1:-fetch}"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "[err] interpreter not found: $PYTHON" >&2
  exit 3
fi
mkdir -p "$HERE/results" "$HERE/data/envirocar"
LOG="$HERE/results/cc_ec_s2_fetch.log"
exec > >(tee "$LOG") 2>&1

echo "======================================================================"
echo " CC-FedScore R1.4 S2 DOWNLOAD + UNIFY (enviroCar)"
echo " python=$PYTHON"
echo " repo=$HERE"
echo " mode=$MODE ; S3 NOT STARTED"
echo " budgets: index<=400 GET/16MB ; csv<=1500 GET/192MB ; sleep=0.12s"
echo "======================================================================"
EXTRA=""
if [ "$MODE" = "dry" ]; then
  EXTRA="--dry-run"
elif [ "$MODE" != "fetch" ]; then
  echo "[err] unknown mode: $MODE (use fetch or dry)" >&2
  exit 3
fi
"$PYTHON" "$HERE/tools/cc_ec_s2_fetch.py" $EXTRA
RC=$?
echo "[done] S2 fetch exit=$RC (4 = index/sensor-id discovery failure; 6 = tracks.csv exists)"
echo "log: $LOG"
exit "$RC"
