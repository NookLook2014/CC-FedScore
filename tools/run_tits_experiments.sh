#!/usr/bin/env bash
# Self-contained runner for the four TITS extension experiments.
# Locates the repository from its own path; no hard-coded /mnt/d mount point.
# PORTABILITY FIX 2026-12-23: the original hard-coded WSL interpreter
# /home/lulin/anaconda3/envs/fedscore/bin/python is replaced by ${PYTHON:-python}
# so the published repository runs on any host. Use tools/run_tits_all.sh for
# the full revision campaign; this entry point keeps the original 4-stage scope.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
PY="${PYTHON:-python}"
cd "$ROOT" || exit 1
for s in cc_tits_external cc_tits_biasvariance cc_tits_historical cc_tits_imbalance; do
  echo "=== RUN $s ==="
  "$PY" "tools/$s.py" > "results/$s.log" 2>&1
  rc=$?
  echo "RC_$s=$rc"
  tail -8 "results/$s.log"
done
