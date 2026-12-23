#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore R1.4 | S2 DOWNLOAD + unify (enviroCar -> data/envirocar/tracks.csv).

Pre-registration: CC_FEDSCORE_PREREG_20261216.md §9.3 (S2 gate) / §9.8.
Contract verdict: results/S2_PREFLIGHT_VERDICT_REPORT.md §2 (FROZEN, written BEFORE this run).
S3 consumer: tools/cc_second_killtest.py (REQUIRED = track_id, sensor_id,
             Speed(km/h), GPS Altitude(m), Engine Load(%)).

WHAT THIS DOES (two stages, both bounded)
----------------------------------------
  Stage A (index): GET /tracks?limit=100&page=k until Content-Range covers the
    server-reported total or MAX_INDEX_PAGES. /tracks LIST ITEMS already embed a
    `sensor` object (verified by results/cc_ec_s2_probe.json), so the
    track->sensor join is done HERE -- NO per-track /tracks/{id} detail GETs.
    The sensor-id key path is DISCOVERED (24-hex id), never guessed; zero or
    ambiguous candidates => exit 4 with the structural keys printed.
  Stage B (fetch): for a PRE-REGISTERED, result-independent bounded subset,
    GET /tracks/{id}.csv (undocumented endpoint, S1 measured HTTP 200), parse
    the ';' CSV, and write ONE long-format tracks.csv.

FROZEN SELECTION RULES (result-independent; PR §9.8 / verdict §2.2)
---------------------------------------------------------------------
  1. keep only clients with >= MIN_TRIPS_PER_DRIVER (30) tracks
     (this is S3's collate moved earlier to bound bytes, NOT tuning for PASS)
  2. per client: first CAP_TRACKS_PER_CLIENT (60) track_ids in lexicographic order
  3. overall: first MAX_TRACKS (1500) track_ids in lexicographic order

HARD BUDGETS
------------
  index GETs <= 400, index bytes <= 16 MB
  csv   GETs <= 1500, csv bytes <= 192 MB, per-CSV <= 512 KB
  SLEEP = 0.12 s between GETs; TIMEOUT = 20 s; failures recorded, never retried.

OUTPUT / SIDE EFFECTS
---------------------
  data/envirocar/track_index.json       (local intermediate metadata)
  data/envirocar/tracks.csv             (unified long format for S3)
  data/envirocar/fetch_manifest.json    (GET counts, bytes, sensor-id path,
                                        both totals + delta, selection stats,
                                        failures, sha256, row count)
  Exits 6 if tracks.csv already exists (no overwrite, no repeated download).
  Does NOT touch results/, eco_*, cc_support_killtest_*, or eVED data.
  ODbL: local intermediate use only, attribute + share-alike, NO redistribution.

Usage:  python tools/cc_ec_s2_fetch.py [--dry-run] [--out-dir PATH]
        --dry-run runs Stage A only and prints the budget (NO csv GETs).
Dependencies: Python standard library only.
"""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path

API = "https://envirocar.org/api/stable"
TIMEOUT = 20
SLEEP = 0.12
HEX24 = re.compile(r"^[0-9a-f]{24}$")
CR_RE = re.compile(r"(\d+)-(\d+)/(\d+)")

INDEX_LIMIT = 100
MAX_INDEX_PAGES = 400
MAX_INDEX_BYTES = 16 * 1024 * 1024
MAX_CSV_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 192 * 1024 * 1024

MIN_TRIPS_PER_DRIVER = 30       # frozen (a1_real_diagnostic)
CAP_TRACKS_PER_CLIENT = 60
MAX_TRACKS = 1500

OUT_COLS = [
    "track_id", "sensor_id", "time", "longitude", "latitude",
    "Speed(km/h)", "GPS Altitude(m)", "Engine Load(%)",
    "Consumption(l/h)", "CO2(kg/h)", "Rpm(u/min)",
    "Throttle Position(%)", "measurement_id",
]
# enviroCar CSV header name -> unified column name
CSV_MAP = {
    "id": "measurement_id", "time": "time", "longitude": "longitude",
    "latitude": "latitude", "Speed(km/h)": "Speed(km/h)",
    "GPS Altitude(m)": "GPS Altitude(m)", "Engine Load(%)": "Engine Load(%)",
    "Consumption(l/h)": "Consumption(l/h)", "CO2(kg/h)": "CO2(kg/h)",
    "Rpm(u/min)": "Rpm(u/min)", "Throttle Position(%)": "Throttle Position(%)",
}

ROOT_COUNTS_TRACKS = 38578       # from api-docs/root index, read 2026-12-16 21:50 [A]
ROOT_COUNTS_NOTE = ("different accounting / different moment from /tracks "
                    "Content-Range total; NEVER used as the S2 corpus size")


def get(url, accept, cap):
    req = urllib.request.Request(
        url, headers={"Accept": accept,
                      "User-Agent": "CC-FedScore-S2-fetch/1.0"})
    rec = {"url": url, "cap": cap, "headers": {}}
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            rec["http_status"] = r.status
            for h in ("Content-Range", "Link", "Content-Type"):
                v = r.headers.get(h)
                if v is not None:
                    rec["headers"][h] = v[:300]
            raw = r.read(cap + 1)
            rec["bytes_read"] = len(raw)
            rec["truncated"] = len(raw) > cap
            rec["body"] = raw[:cap]
            rec["error"] = None
    except (urllib.error.URLError, urllib.error.HTTPError, OSError) as e:
        rec["http_status"] = getattr(e, "code", None)
        rec["bytes_read"] = 0
        rec["truncated"] = False
        rec["body"] = b""
        rec["error"] = "%s: %s" % (type(e).__name__, e)
    return rec


def list_of(obj, key):
    if isinstance(obj, list):
        return obj
    if isinstance(obj, dict):
        for k in (key, "results", "features", "items"):
            if isinstance(obj.get(k), list):
                return obj[k]
    return []


def find_hex_paths(obj, path="", depth=0, max_depth=4, budget=None):
    """Locate 24-hex id values inside a `sensor` object; path is dot-separated."""
    if budget is None:
        budget = [200]
    out = []
    if budget[0] <= 0 or depth > max_depth:
        return out
    budget[0] -= 1
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = (path + "." if path else "") + str(k)
            if isinstance(v, str) and HEX24.match(v):
                out.append((p, v))
            elif isinstance(v, (dict, list)):
                out.extend(find_hex_paths(v, p, depth + 1, max_depth, budget))
    elif isinstance(obj, list):
        for i, v in enumerate(obj[:5]):
            out.extend(find_hex_paths(v, path + "[%d]" % i,
                                      depth + 1, max_depth, budget))
    return out


def path_value(obj, dotted):
    """Resolve a discovered dot-path (no '[i]' needed for sensor objects)."""
    cur = obj
    for part in dotted.split("."):
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    return cur if isinstance(cur, str) and HEX24.match(cur) else None


def structural_keys(obj, depth=0):
    if not isinstance(obj, dict):
        return {"type": type(obj).__name__}
    return {str(k): ("%s(%s)" % (type(v).__name__, len(v))
                     if isinstance(v, (dict, list)) else str(v)[:60])
            for k, v in list(obj.items())[:20]}


def stage_a_index(cap):
    """Return (index_dict, meta). index_dict: track_id -> sensor_id."""
    index = {}
    meta = {"index_gets": 0, "index_bytes": 0, "pages": 0,
            "content_range_total": None, "sensor_id_path": None,
            "sensor_id_discovery": None, "failures": [], "sleep_s": SLEEP}
    for page in range(1, MAX_INDEX_PAGES + 1):
        if meta["index_bytes"] > MAX_INDEX_BYTES:
            meta["stop_reason"] = "MAX_INDEX_BYTES"
            break
        url = "%s/tracks?limit=%d&page=%d" % (API, INDEX_LIMIT, page)
        rec = get(url, "application/json", cap)
        meta["index_gets"] += 1
        meta["index_bytes"] += rec["bytes_read"]
        if rec["error"] or not rec["body"]:
            meta["failures"].append({"stage": "index", "url": url,
                                     "error": rec["error"] or "empty body"})
            meta["stop_reason"] = "index GET failure"
            break
        try:
            tracks = list_of(json.loads(rec["body"].decode("utf-8", errors="replace")),
                             "tracks")
        except (ValueError, UnicodeDecodeError) as e:
            meta["failures"].append({"stage": "index", "url": url,
                                     "error": "decode: %s" % e})
            meta["stop_reason"] = "index decode failure"
            break
        if not tracks:
            meta["stop_reason"] = "empty page"
            break
        meta["pages"] += 1

        # discover sensor-id path ONCE, on the first item that has a sensor
        if meta["sensor_id_path"] is None:
            for t in tracks:
                s = t.get("sensor") if isinstance(t, dict) else None
                if s is None:
                    continue
                if isinstance(s, str) and HEX24.match(s):
                    meta["sensor_id_path"] = "<sensor is scalar 24-hex>"
                    meta["sensor_id_discovery"] = {"mode": "scalar", "path": "<self>"}
                    break
                cands = find_hex_paths(s)
                uniq = sorted(set(cands), key=lambda x: (len(x[0]), x[0]))
                meta["sensor_id_discovery"] = {
                    "mode": "nested", "candidates": [p for p, _ in uniq[:8]],
                    "structure": structural_keys(s),
                }
                if uniq:
                    # all candidate paths must point to the SAME value
                    vals = set(v for _, v in uniq)
                    if len(vals) == 1:
                        meta["sensor_id_path"] = uniq[0][0]
                    else:
                        meta["sensor_id_discovery"]["ambiguous"] = True
                break

        if meta["sensor_id_path"] is None:
            sys.stderr.write("ERROR: could not discover sensor-id path; structure=%s\n"
                             % json.dumps(meta["sensor_id_discovery"], ensure_ascii=False))
            sys.exit(4)
        if meta["sensor_id_discovery"].get("ambiguous"):
            sys.stderr.write("ERROR: ambiguous sensor-id candidates: %s\n"
                             % meta["sensor_id_discovery"]["candidates"])
            sys.exit(4)

        for t in tracks:
            if not isinstance(t, dict):
                continue
            tid = t.get("id")
            s = t.get("sensor")
            if not tid or s is None:
                continue
            if meta["sensor_id_path"] == "<sensor is scalar 24-hex>":
                sid = s if isinstance(s, str) and HEX24.match(s) else None
            else:
                sid = path_value(s, meta["sensor_id_path"])
            if sid is None:
                meta["failures"].append({"stage": "index", "track_id": str(tid),
                                         "error": "sensor-id path did not resolve",
                                         "structure": structural_keys(s)})
                continue
            index[str(tid)] = sid

        cr = rec["headers"].get("Content-Range", "")
        m = CR_RE.search(cr)
        if m:
            end, total = int(m.group(2)), int(m.group(3))
            meta["content_range_total"] = total
            if end >= total:
                meta["stop_reason"] = "Content-Range covered"
                break
        else:
            meta["stop_reason"] = "no Content-Range"
            break
        time.sleep(SLEEP)
    else:
        meta["stop_reason"] = "MAX_INDEX_PAGES"
    return index, meta


def select(index):
    """Frozen, result-independent bounded selection (PR §9.8)."""
    by_client = defaultdict(list)
    for tid, sid in index.items():
        by_client[sid].append(tid)
    kept = {s: sorted(v) for s, v in by_client.items()
            if len(v) >= MIN_TRIPS_PER_DRIVER}
    capped = {}
    for s, v in kept.items():
        capped[s] = v[:CAP_TRACKS_PER_CLIENT]
    chosen = sorted(tid for v in capped.values() for tid in v)[:MAX_TRACKS]
    return chosen, {
        "n_clients_total": len(by_client),
        "n_clients_kept_min_trips": len(kept),
        "n_candidate_tracks_after_cap": sum(len(v) for v in capped.values()),
        "n_selected_tracks": len(chosen),
        "client_track_count_distribution_kept": {
            s: len(v) for s, v in sorted(kept.items(),
                                         key=lambda x: -len(x[1]))[:20]},
        "rules": {
            "min_trips_per_driver": MIN_TRIPS_PER_DRIVER,
            "cap_tracks_per_client": CAP_TRACKS_PER_CLIENT,
            "max_tracks": MAX_TRACKS,
            "order": "track_id lexicographic; NO result-dependent filtering",
            "note": "clients with >= MIN_TRIPS_PER_DRIVER kept so S3 collate has data; "
                    "S3 STILL re-runs collate and K1/K2 independently",
        },
    }


def parse_track_csv(body, tid, sid):
    """Return list of unified row dicts; empty list on unusable body."""
    txt = body.decode("utf-8", errors="replace")
    lines = [ln for ln in txt.splitlines() if ln.strip()]
    if len(lines) < 2:
        return []
    delim = ";" if lines[0].count(";") > lines[0].count(",") else ","
    try:
        rows = list(csv.reader(io.StringIO("\n".join(lines)),
                               delimiter=delim, skipinitialspace=True))
    except csv.Error:
        return []
    if not rows:
        return []
    header = [h.strip().strip('"') for h in rows[0]]
    out = []
    for r in rows[1:]:
        rec = {c: "" for c in OUT_COLS}
        rec["track_id"], rec["sensor_id"] = tid, sid
        for name, val in zip(header, r):
            col = CSV_MAP.get(name)
            if col is not None:
                rec[col] = val.strip().strip('"')
        out.append(rec)
    return out


def stage_b_fetch(chosen, index, out_dir, meta, dry_run=False):
    csv_path = out_dir / "tracks.csv"
    res = {"csv_gets": 0, "csv_bytes": 0, "rows_written": 0,
           "failures": [], "per_csv_cap_bytes": MAX_CSV_BYTES,
           "total_cap_bytes": MAX_TOTAL_BYTES, "dry_run": bool(dry_run)}
    if dry_run:
        res["note"] = "--dry-run: Stage B skipped, NO csv GETs"
        return res
    if csv_path.exists():
        sys.stderr.write("ERROR: %s already exists; refusing to overwrite\n" % csv_path)
        sys.exit(6)

    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=OUT_COLS, lineterminator="\n")
    w.writeheader()
    for tid in chosen:
        if res["csv_gets"] >= len(chosen) or res["csv_bytes"] >= MAX_TOTAL_BYTES:
            res["stop_reason"] = "budget/selected exhausted"
            break
        url = "%s/tracks/%s.csv" % (API, tid)
        rec = get(url, "text/csv", MAX_CSV_BYTES)
        res["csv_gets"] += 1
        res["csv_bytes"] += rec["bytes_read"]
        if rec["error"] or not rec["body"]:
            res["failures"].append({"track_id": tid,
                                    "error": rec["error"] or "empty body"})
        else:
            rows = parse_track_csv(rec["body"], tid, index[tid])
            if not rows:
                res["failures"].append({"track_id": tid, "error": "unusable CSV"})
            else:
                for row in rows:
                    w.writerow(row)
                res["rows_written"] += len(rows)
        time.sleep(SLEEP)
    text = buf.getvalue()
    csv_path.write_text(text, encoding="utf-8")
    res["sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    res["n_lines"] = text.count("\n")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent
                                             / "data" / "envirocar"))
    args = ap.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 72)
    print(" CC-FedScore R1.4 S2 DOWNLOAD + UNIFY (enviroCar)")
    print("=" * 72)
    index, meta = stage_a_index(512 * 1024)
    print("Stage A: gets=%d pages=%d bytes=%d tracks=%d total(CR)=%s stop=%s" %
          (meta["index_gets"], meta["pages"], meta["index_bytes"], len(index),
           meta["content_range_total"], meta.get("stop_reason")))
    print("  sensor-id path = %s" % meta["sensor_id_path"])
    if not index:
        sys.stderr.write("ERROR: empty index\n")
        sys.exit(4)
    (out_dir / "track_index.json").write_text(
        json.dumps({"n_tracks": len(index),
                    "sensor_id_path": meta["sensor_id_path"],
                    "content_range_total": meta["content_range_total"],
                    "root_counts_tracks": ROOT_COUNTS_TRACKS,
                    "note": "local intermediate metadata; ODbL cite-only"},
                   indent=2, ensure_ascii=False), encoding="utf-8")

    chosen, sel = select(index)
    print("Stage A selection: %s" % json.dumps({k: v for k, v in sel.items()
                                                if k != "client_track_count_distribution_kept"},
                                               ensure_ascii=False))
    if not chosen:
        sys.stderr.write("ERROR: no clients satisfy frozen MIN_TRIPS_PER_DRIVER=%d\n"
                         % MIN_TRIPS_PER_DRIVER)
        sys.exit(4)

    res = stage_b_fetch(chosen, index, out_dir, meta, dry_run=args.dry_run)
    print("Stage B: gets=%d bytes=%d rows=%d dry_run=%s failures=%d" %
          (res["csv_gets"], res["csv_bytes"], res["rows_written"],
           res["dry_run"], len(res["failures"])))

    manifest = {
        "artifact": "cc_ec_s2_fetch_manifest",
        "prereg": "CC_FEDSCORE_PREREG_20261216.md §9.3/§9.8",
        "contract": "results/S2_PREFLIGHT_VERDICT_REPORT.md §2",
        "api_base": API,
        "license_note": "ODbL anonymized open data; LOCAL intermediate use only, "
                        "attribute + share-alike, NO redistribution of derived content",
        "endpoint_risk": "/tracks/{id}.csv measured HTTP 200 by S1 but NOT in OpenAPI "
                         "(undocumented endpoint, stability risk)",
        "stage_a_index": meta,
        "selection": sel,
        "stage_b_fetch": res,
        "totals": {
            "content_range_total": meta["content_range_total"],
            "api_root_counts_tracks": ROOT_COUNTS_TRACKS,
            "delta": (ROOT_COUNTS_TRACKS - meta["content_range_total"]
                      if meta["content_range_total"] is not None else None),
            "root_counts_note": ROOT_COUNTS_NOTE,
            "corpus_size_basis": "Content-Range total ONLY",
        },
        "budgets": {
            "index_limit": INDEX_LIMIT, "max_index_pages": MAX_INDEX_PAGES,
            "max_index_bytes": MAX_INDEX_BYTES, "max_csv_bytes": MAX_CSV_BYTES,
            "max_total_bytes": MAX_TOTAL_BYTES, "sleep_s": SLEEP,
        },
        "discipline": [
            "selection rules are frozen and result-independent (PR §9.8)",
            "S3 still re-runs collate and K1/K2 independently; this script decides NO criterion",
            "no frozen constant/bin count/threshold changed; no existing artifact overwritten",
        ],
    }
    (out_dir / "fetch_manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print("-" * 72)
    print("wrote: %s" % (out_dir / "track_index.json"))
    if not args.dry_run:
        print("wrote: %s" % (out_dir / "tracks.csv"))
    print("wrote: %s" % (out_dir / "fetch_manifest.json"))
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
