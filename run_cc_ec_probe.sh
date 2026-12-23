#!/usr/bin/env bash
# CC-FedScore R1.4 | S1 READ-ONLY enviroCar feasibility probe.
# Usage:
#   bash run_cc_ec_probe.sh
# Optional: PYTHON=/path/to/python bash run_cc_ec_probe.sh
# SIDE EFFECTS: 2 metadata GETs + 1 CSV GET capped at 64 KB; writes
#   results/cc_ec_probe.json and results/cc_ec_probe.log ONLY.
# NO bulk download. S2/S3 are NOT started by this script.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python}"   # PORTABILITY FIX 2026-12-23

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "[err] interpreter not found: $PYTHON" >&2
  exit 3
fi
mkdir -p "$HERE/results"
LOG="$HERE/results/cc_ec_probe.log"
exec > >(tee "$LOG") 2>&1

echo "======================================================================"
echo " CC-FedScore R1.4 S1 READ-ONLY PROBE (enviroCar)"
echo " python=$PYTHON"
echo " repo=$HERE"
echo " NO BULK DOWNLOAD ; S2/S3 NOT STARTED"
echo "======================================================================"
"$PYTHON" "$HERE/tools/cc_ec_probe.py"
RC=$?
echo "[done] S1 probe exit=$RC (5 = API unreachable / metadata failure)"
echo "log: $LOG"
exit "$RC"
