#!/usr/bin/env bash
# fetch_eved.sh — download eVED enhanced weekly CSVs with sha256 verification.
# eVED is a SUPERSET of raw VED: first 22 columns are identical, plus elevation/
# gradient and map-matched attributes. So no join with raw VED is needed.
# Integrity: HF tree exposes LFS oid (= sha256 of file content) in hf_tree.json.
#
# Usage:
#   bash fetch_eved.sh pilot            # smallest file only (~30 MB) — validate pipeline
#   bash fetch_eved.sh full             # all 54 weekly files (~5.83 GB)
#   bash fetch_eved.sh one <filename>   # a single named file
set -o pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PY:-python}"   # PORTABILITY FIX 2026-12-23
OUT="$REPO/data/eved"
TREE="$REPO/data/eved_probe/hf_tree.json"
BASE="https://huggingface.co/datasets/jwsouza13/ved/resolve/main/eVED"
MODE="${1:-pilot}"
ARG="${2:-}"
mkdir -p "$OUT"

echo "============================================================"
echo " eVED FETCH  mode=$MODE  arg=$ARG"
echo " out=$OUT"
echo "============================================================"
command -v curl >/dev/null || { echo "[err] curl missing" >&2; exit 3; }
command -v sha256sum >/dev/null || { echo "[err] sha256sum missing" >&2; exit 3; }
[ -s "$TREE" ] || { echo "[err] hf_tree.json missing: $TREE" >&2; exit 4; }

# Build manifest TSV: name<TAB>size<TAB>lfs_sha256 from the frozen tree probe.
"$PY" - "$TREE" "$OUT/manifest.tsv" "$MODE" "$ARG" <<'PYEOF'
import json, sys
tree = json.load(open(sys.argv[1], encoding="utf-8"))
mode, arg = sys.argv[3], sys.argv[4]
rows = []
for x in tree:
    p = x.get("path", "")
    if p.startswith("eVED/") and x.get("type") == "file" and p.endswith(".csv"):
        name = p.split("/", 1)[1]
        sha = (x.get("lfs") or {}).get("oid", "")
        rows.append((name, x.get("size", 0), sha))
if mode == "pilot":
    rows = [r for r in rows if r[0] == "eVED_181107_week.csv"]
elif mode == "one":
    rows = [r for r in rows if r[0] == arg]
elif mode == "full":
    pass
else:
    raise SystemExit("unknown mode: " + mode)
if not rows:
    raise SystemExit("no files selected for mode=%s arg=%s" % (mode, arg))
rows.sort()
with open(sys.argv[2], "w", encoding="utf-8") as f:
    for name, size, sha in rows:
        f.write("%s\t%s\t%s\n" % (name, size, sha))
print("[manifest] mode=%s files=%d total_bytes=%d" % (mode, len(rows), sum(r[1] for r in rows)))
PYEOF
rc=$?
[ "$rc" -ne 0 ] && { echo "[err] manifest build failed rc=$rc" >&2; exit 7; }

fail=0
while IFS=$'\t' read -r name size sha; do
    [ -z "$name" ] && continue
    outfile="$OUT/$name"
    if [ -s "$outfile" ] && [ -n "$sha" ]; then
        got="$(sha256sum "$outfile" | awk '{print $1}')"
        if [ "$got" = "$sha" ]; then
            echo "[skip] $name (sha256 verified)"
            continue
        fi
        echo "[redo] $name sha mismatch -> redownload" >&2
    fi
    echo "[get] $name ($size bytes)"
    curl -fSL --retry 3 --retry-delay 2 -o "$outfile" "$BASE/$name" || { echo "[err] download failed: $name" >&2; fail=1; continue; }
    if [ -n "$sha" ]; then
        got="$(sha256sum "$outfile" | awk '{print $1}')"
        if [ "$got" != "$sha" ]; then
            echo "[err] sha256 mismatch exp=$sha got=$got :: $name" >&2
            fail=1
        else
            echo "[ok] $name sha256 verified"
        fi
    else
        echo "[warn] no lfs sha in tree for $name; size=$(wc -c < "$outfile")"
    fi
done < "$OUT/manifest.tsv"

echo "[done] fail=$fail out=$OUT"
exit "$fail"
