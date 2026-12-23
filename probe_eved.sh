#!/usr/bin/env bash
# probe_eved.sh — READ-ONLY eVED endpoint + file-tree + licence probe.
# Does NOT download the eVED data itself (no large blobs). No thresholds/seeds involved.
set -o pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PY:-python}"   # PORTABILITY FIX 2026-12-23
OUT="$REPO/data/eved_probe"
BB="https://Datarepo@bitbucket.org/datarepo/eved-dataset.git"
HF_API="https://huggingface.co/api/datasets/jwsouza13/ved/tree/main?recursive=true"
HF_RAW="https://huggingface.co/datasets/jwsouza13/ved/resolve/main"
mkdir -p "$OUT"

echo "============================================================"
echo " eVED READ-ONLY PROBE  (no data blobs downloaded)"
echo " repo=$REPO"
echo "============================================================"

# [1] Bitbucket reachability — PIPESTATUS[0] is git's real exit code, not head's.
echo "--- [1] Bitbucket git ls-remote HEAD ---"
git ls-remote "$BB" HEAD 2>&1 | tee "$OUT/bb_head.txt"
bb_rc=${PIPESTATUS[0]}
echo "bitbucket_rc=$bb_rc"

# [2] HuggingFace tree API — save raw JSON, capture curl's own rc (no pipe).
echo "--- [2] HuggingFace tree API ---"
curl -sS -L --max-time 60 -o "$OUT/hf_tree.json" \
  -w "http=%{http_code} bytes=%{size_download}\n" "$HF_API"
hf_rc=$?
echo "hf_rc=$hf_rc"

# [3] Parse tree with the frozen interpreter; list every file path + byte size.
echo "--- [3] Parsed file tree (size<TAB>path; ELEV = elevation-related) ---"
parse_rc=9
if [ "$hf_rc" -eq 0 ] && [ -s "$OUT/hf_tree.json" ]; then
  "$PY" - "$OUT/hf_tree.json" <<'PYEOF'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
files = [x for x in d if x.get("type") == "file"]
print("total_entries=%d total_files=%d" % (len(d), len(files)))
for x in sorted(files, key=lambda e: e.get("path", "")):
    p = x.get("path", "")
    sz = x.get("size")
    tag = "ELEV" if any(k in p.lower() for k in ("elev", "grade", "height", "dem")) else "    "
    print("%s  %12s  %s" % (tag, sz if sz is not None else "?", p))
PYEOF
  parse_rc=$?
else
  echo "skip parse: hf tree unavailable"
fi

# [4] Licence / README presence — what obligations attach to eVED.
echo "--- [4] README / LICENCE presence on HF ---"
for f in README.md LICENSE LICENSE.txt LICENSE.md; do
  code=$(curl -sS -L -o "$OUT/$f" -w "%{http_code}" --max-time 30 "$HF_RAW/$f")
  bytes=$(wc -c < "$OUT/$f" 2>/dev/null || echo 0)
  echo "$f http=$code bytes=$bytes"
done

echo "============================================================"
echo " SUMMARY  bitbucket_rc=$bb_rc  hf_rc=$hf_rc  parse_rc=$parse_rc"
echo " artifacts written under: $OUT"
echo " (READ-ONLY probe: no eVED data blobs downloaded.)"
echo "============================================================"
exit 0
