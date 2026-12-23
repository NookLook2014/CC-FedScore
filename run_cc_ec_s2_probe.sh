#!/usr/bin/env bash
# CC-FedScore R1.4 | S2 PRE-FLIGHT READ-ONLY probe (enviroCar).
# Usage:
#   bash run_cc_ec_s2_probe.sh
# Optional: PYTHON=/path/to/python bash run_cc_ec_s2_probe.sh
# SIDE EFFECTS: exactly 5 small GETs, each capped at 256 KB (~1.25 MB total);
#   writes results/cc_ec_s2_probe.json and results/cc_ec_s2_probe.log ONLY.
# NO bulk download. data/envirocar/ NOT created. S2 download / S3 NOT started.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON="${PYTHON:-python}"   # PORTABILITY FIX 2026-12-23

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "[err] interpreter not found: $PYTHON" >&2
  exit 3
fi
mkdir -p "$HERE/results"
LOG="$HERE/results/cc_ec_s2_probe.log"
exec > >(tee "$LOG") 2>&1

echo "======================================================================"
echo " CC-FedScore R1.4 S2 PRE-FLIGHT READ-ONLY PROBE (enviroCar)"
echo " python=$PYTHON"
echo " repo=$HERE"
echo " NO BULK DOWNLOAD ; S2 DOWNLOAD / S3 NOT STARTED"
echo "======================================================================"
"$PYTHON" "$HERE/tools/cc_ec_s2_probe.py"
RC=$?
echo "[done] S2 pre-flight probe exit=$RC (5 = API unreachable / decode failure)"
echo "log: $LOG"
exit "$RC"
