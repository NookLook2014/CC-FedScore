#!/usr/bin/env bash
# Self-contained runner for the round-2 TITS revision experiments.
# PORTABILITY FIX 2026-12-23: removed the hard-coded
# `cd /mnt/d/github/counterfactual-driving-fairness` and the WSL-only
# interpreter; the repository is now located from this script's own path.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
cd "$ROOT" || exit 1
PY="${PYTHON:-python}"
for s in cc_tits_protocol2x2 cc_tits_fallback_stats cc_tits_sash; do
  echo "=== RUN $s ==="
  "$PY" "tools/$s.py" > "results/$s.log" 2>&1
  rc=$?
  echo "RC_$s=$rc"
  tail -45 "results/$s.log"
done
