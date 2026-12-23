#!/usr/bin/env bash
# Unified, portable runner for the IEEE T-ITS revision experiments.
# Self-locating (no hard-coded /mnt/d or WSL mount point); interpreter overridable.
#
#   bash tools/run_tits_all.sh                 # all revision experiments
#   PYTHON=/path/to/python bash tools/run_tits_all.sh
#   bash tools/run_tits_all.sh figures        # only redraw figure PDFs (needs --figs)
#
# Frozen scripts are executed unchanged; stdout/stderr go to results/<name>.log.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
PYTHON="${PYTHON:-python}"
MODE="${1:-all}"
cd "$ROOT" || exit 1
mkdir -p results

STAGES=(
  cc_tits_external.py
  cc_tits_biasvariance.py
  cc_tits_historical.py
  cc_tits_imbalance.py
  cc_tits_protocol2x2.py
  cc_tits_fallback_stats.py
  cc_tits_sash.py
  cc_tits_external_powertrain.py
  cc_sas_generalization.py
  cc_sas_generalization_partial.py
  cc_sas_non_iid.py
  cc_envirocar_full.py
  cc_sas_concentrated.py
  audit_c2_by_powertrain.py
)

EXTENSION_STAGES=(
  cc_tits_external.py
  cc_tits_biasvariance.py
  cc_tits_historical.py
  cc_tits_imbalance.py
)
ROUND2_STAGES=(
  cc_tits_protocol2x2.py
  cc_tits_fallback_stats.py
  cc_tits_sash.py
)

case "$MODE" in
  all)        LIST=("${STAGES[@]}") ;;
  extension)  LIST=("${EXTENSION_STAGES[@]}") ;;
  round2)     LIST=("${ROUND2_STAGES[@]}") ;;
  figures)
    FIGS="${2:-}"
    [ -z "$FIGS" ] && { echo "[usage] $0 figures <figs_dir>"; exit 2; }
    "$PYTHON" tools/cc_tits_fig1_redraw.py "$FIGS" 2>&1 | tee results/cc_tits_fig1_redraw.log
    # cc_tits_figures.py::make_figure is the DEFECT version (in-panel legend +
    # tall vertical colour bar over the third panel). It is kept only as a
    # comparison artifact and for aggregate_tables(); figures now come from
    # cc_tits_fig3_redraw.py (figure-level legend + horizontal colour bar).
    "$PYTHON" tools/cc_tits_fig3_redraw.py "$FIGS" 2>&1 | tee results/cc_tits_fig3_redraw.log
    echo "[done] figures -> $FIGS"; exit 0 ;;
  *) echo "[usage] $0 [all|extension|round2|figures <figs_dir>]"; exit 2 ;;
esac

echo "==== IEEE T-ITS revision experiments ===="
echo "root   : $ROOT"
echo "python : $PYTHON"
echo "mode   : $MODE"
RC=0
for s in "${LIST[@]}"; do
  name="${s%.py}"
  echo "----- $s -----"
  "$PYTHON" "tools/$s" > "results/$name.log" 2>&1
  rc=$?
  echo "RC_$name=$rc"
  tail -6 "results/$name.log"
  if [ "$rc" -ne 0 ]; then echo "[err] $s exit=$rc"; RC=$rc; break; fi
done
echo "[done] mode=$MODE exit=$RC"
exit "$RC"
