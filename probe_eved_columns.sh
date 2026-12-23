#!/usr/bin/env bash
# probe_eved_columns.sh — READ-ONLY header probe via HTTP Range (no full download).
# Fetches only the first ~64KB of the smallest eVED weekly file and its matching
# original VED file, then prints the CSV header so we can confirm whether eVED
# actually carries an elevation/grade column. NO full data blobs downloaded.
set -o pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="${PY:-python}"   # PORTABILITY FIX 2026-12-23
OUT="$REPO/data/eved_probe"
BASE="https://huggingface.co/datasets/jwsouza13/ved/resolve/main"
EVED="eVED/eVED_181107_week.csv"      # smallest enhanced weekly file (30,472,323 B)
VED="ved_2/VED_181107_week.csv"        # matching original (16,737,410 B)
mkdir -p "$OUT"

echo "============================================================"
echo " eVED COLUMN PROBE  (HTTP Range: first 64KB only)"
echo " enhanced=$EVED"
echo " original=$VED"
echo "============================================================"

probe_header() {
  local tag="$1" rel="$2"
  local out="$OUT/${tag}_head.bin"
  echo "--- [$tag] $rel ---"
  # Range 0-65535; HuggingFace resolve endpoint supports byte ranges.
  curl -sS -L --max-time 90 -r 0-65535 -o "$out" \
    -w "http=%{http_code} bytes=%{size_download}\n" "$BASE/$rel"
  echo "${tag}_curl_rc=$?"
  echo "${tag}_file_bytes=$(wc -c < "$out" 2>/dev/null || echo 0)"
}

probe_header EVED "$EVED"
probe_header VED  "$VED"

echo "--- parsed first CSV line (header) ---"
"$PY" - "$OUT" <<'PYEOF'
import sys, os
out = sys.argv[1]
def header(tag):
    p = os.path.join(out, f"{tag}_head.bin")
    if not os.path.exists(p):
        return None, f"missing:{p}"
    with open(p, "rb") as f:
        raw = f.read(65536)
    # first line, strip BOM
    first = raw.split(b"\n", 1)[0].lstrip(b"\xef\xbb\xbf")
    return first.decode("utf-8", "replace"), None

for tag in ("EVED", "VED"):
    h, err = header(tag)
    if err:
        print(f"[{tag}] ERROR {err}")
        continue
    cols = [c.strip().strip('"') for c in h.split(",")]
    print(f"[{tag}] ncols={len(cols)}")
    print(f"[{tag}] header={h}")
    # FIX 2026-12-16: removed "deg" (false positives: Latitude[deg], Longitude[deg], OAT[DegC]).
    # Precise terrain keys only; "gradient" for slope, "elevation" for height.
    elev = [c for c in cols if any(k in c.lower() for k in ("elevation", "gradient", "grade", "slope", "altitude"))]
    print(f"[{tag}] terrain_cols={elev}")
PYEOF

echo "============================================================"
echo " NOTE: this is a HEADER probe only. No weekly file was downloaded in full."
echo " artifacts: $OUT/{EVED,VED}_head.bin (<=64KB each)"
echo "============================================================"
exit 0
