#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore R1.4 | S2 PRE-FLIGHT READ-ONLY probe (enviroCar).

Purpose
-------
Determine, WITHOUT any bulk download, the two facts S2 needs:
  (1) the real pagination contract (Content-Range / Link / page semantics),
  (2) how a track is linked to its sensor (client id for S3's REQUIRED column).

Pre-registration: CC_FEDSCORE_PREREG_20261216.md §9.3 (S2 gate).
Motivation: results/M1_MAIN_VERDICT_REPORT.md §2.4.

SIDE EFFECTS (stated before execution)
-------------------------------------
  * NETWORK: exactly 5 small GETs against https://envirocar.org/api/stable,
    each capped at 256 KB (total hard cap ~1.25 MB). NO bulk download.
  * DISK: writes ONE small JSON (default results/cc_ec_s2_probe.json).
    NO request body is persisted (ODbL: cite-only, no redistribution of
    third-party derived content); only structural keys/paths are recorded.
  * Does NOT create data/envirocar/, does NOT start S2 download or S3,
    does NOT touch any existing results/ artifact.

This is a PRE-FLIGHT PROBE, not an experiment and not a verdict.
The Agent decides the S2 download contract from its output.

Usage:  python tools/cc_ec_s2_probe.py [--out PATH] [--max-bytes N]
Dependencies: Python standard library only.
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://envirocar.org/api/stable"
TIMEOUT = 20
DEFAULT_MAX_BYTES = 256 * 1024

# Confirmed from /api-docs (OpenAPI) at 2026-12-16 21:50 [A]:
#   GET /tracks supports limit (default 100), page (default 1), Range header;
#   collection responses carry Content-Range: ^items\s+\d+-\d+/(\d+|\*)$
#   /tracks/{id}.csv is NOT documented (S1 measured HTTP 200 anyway).
DOCUMENTED_PAGINATION = {
    "limit": {"in": "query", "default": 100, "description": "The number of entities per page."},
    "page": {"in": "query", "default": 1, "description": "The page of entities to request."},
    "range": {"in": "header", "name": "Range", "description": "The range of entities to request."},
    "size": "NOT DOCUMENTED", "offset": "NOT DOCUMENTED", "scroll": "NOT DOCUMENTED",
    "max_page_size": "NOT DOCUMENTED",
    "tracks_id_csv": "NOT DOCUMENTED (S1 measured HTTP 200; stability risk)",
}
API_ROOT_COUNTS = {
    "tracks": 38578, "sensors": 1026, "measurements": 11252179,
    "users": 1333, "phenomenons": 32,
    "source": "https://envirocar.org/api/stable/ root index, read 2026-12-16 21:50 [A]",
    "note": "counts are server-side totals, NOT the default page size",
}


def get(url, accept, cap):
    req = urllib.request.Request(
        url, headers={"Accept": accept,
                      "User-Agent": "CC-FedScore-S2-preflight/1.0"})
    rec = {"url": url, "accept": accept, "cap_bytes": cap, "headers": {}}
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            rec["http_status"] = r.status
            for h in ("Content-Range", "Link", "Content-Type"):
                v = r.headers.get(h)
                if v is not None:
                    rec["headers"][h] = v[:500]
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


def parse_json(rec):
    if rec["error"] or not rec["body"]:
        return None, "no body / error"
    try:
        return json.loads(rec["body"].decode("utf-8", errors="replace")), None
    except (ValueError, UnicodeDecodeError) as e:
        return None, "json decode failed (%s)%s" % (e, " [TRUNCATED]" if rec["truncated"] else "")


def list_of(obj, key):
    if isinstance(obj, list):
        return obj, "top-level list"
    if isinstance(obj, dict):
        for k in (key, "results", "features", "items"):
            if isinstance(obj.get(k), list):
                return obj[k], k
        return [], "no list under %r (keys=%s)" % (key, sorted(obj.keys())[:12])
    return [], "unexpected top-level type %s" % type(obj).__name__


def first_track_id(tracks):
    for t in tracks:
        if isinstance(t, dict):
            for k in ("id", "track.id", "identifier"):
                if k in t and t[k]:
                    return str(t[k])
            props = t.get("properties")
            if isinstance(props, dict) and props.get("id"):
                return str(props["id"])
    return None


def scalar_keys(obj, limit=40):
    """Structural summary only; never persist third-party content."""
    if not isinstance(obj, dict):
        return {"type": type(obj).__name__}
    out = {}
    for k, v in list(obj.items())[:limit]:
        if isinstance(v, (dict, list)):
            out[str(k)] = "%s(%s)" % (type(v).__name__, len(v))
        else:
            out[str(k)] = str(v)[:120]
    return out


def find_paths(obj, needle="sensor", depth=0, max_depth=5, budget=None, path=""):
    """Locate candidate keys that link a track/measurement to its sensor."""
    if budget is None:
        budget = [400]
    out = []
    if budget[0] <= 0:
        return out
    budget[0] -= 1
    if isinstance(obj, dict):
        for k, v in obj.items():
            p = (path + "." if path else "") + str(k)
            if needle in str(k).lower():
                out.append({"path": p, "type": type(v).__name__,
                            "value_preview": str(v)[:160]})
            if depth < max_depth:
                out.extend(find_paths(v, needle, depth + 1, max_depth, budget, p))
    elif isinstance(obj, list) and depth < max_depth:
        for i, v in enumerate(obj[:5]):
            out.extend(find_paths(v, needle, depth + 1, max_depth, budget,
                                  path + "[%d]" % i))
    return out


def content_range_total(rec):
    v = rec.get("headers", {}).get("Content-Range", "")
    if "/" in v:
        tail = v.rsplit("/", 1)[1].strip()
        return tail if tail and tail != "*" else None
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent
                                         / "results" / "cc_ec_s2_probe.json"))
    ap.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    args = ap.parse_args()
    cap = args.max_bytes

    # 5 small GETs, no bulk download
    r_p1 = get(API + "/tracks?limit=5&page=1", "application/json", cap)
    r_p2 = get(API + "/tracks?limit=5&page=2", "application/json", cap)
    j_p1, e_p1 = parse_json(r_p1)
    j_p2, e_p2 = parse_json(r_p2)
    t1, k1 = list_of(j_p1, "tracks")
    t2, k2 = list_of(j_p2, "tracks")
    tid = first_track_id(t1)

    r_track = get(API + "/tracks/" + tid, "application/json", cap) if tid else None
    r_meas = get(API + "/tracks/" + tid + "/measurements?limit=3",
                 "application/json", cap) if tid else None
    r_sens = get(API + "/sensors?limit=3&page=1", "application/json", cap)

    j_track, e_track = parse_json(r_track) if r_track else (None, "no track id")
    j_meas, e_meas = parse_json(r_meas) if r_meas else (None, "no track id")
    j_sens, e_sens = parse_json(r_sens)
    meas, meas_key = list_of(j_meas, "measurements")

    recs = [r for r in (r_p1, r_p2, r_track, r_meas, r_sens) if r is not None]
    errors = [r["url"] for r in recs if r["error"] is not None]
    decode_errors = [e for e in (e_p1, e_p2, e_track, e_meas, e_sens) if e]
    ok = (not errors and not decode_errors and len(t1) > 0 and tid is not None)

    payload = {
        "artifact": "cc_ec_s2_probe",
        "purpose": "R1.4 S2 PRE-FLIGHT read-only probe: pagination contract + track->sensor link; NOT an experiment / NOT a verdict",
        "prereg": "CC_FEDSCORE_PREREG_20261216.md §9.3 (S2 gate)",
        "motivation": "results/M1_MAIN_VERDICT_REPORT.md §2.4",
        "api_base": API,
        "status": "OK" if ok else "ERROR",
        "license_note": "ODbL anonymized open data; structural keys/paths only, NO request body persisted (cite-only, no redistribution)",
        "documented_pagination": DOCUMENTED_PAGINATION,
        "api_root_counts": API_ROOT_COUNTS,
        "pagination": {
            "tracks_page1": {"http": {k: v for k, v in r_p1.items() if k != "body"},
                             "container_key": k1, "n_items": len(t1),
                             "decode_error": e_p1,
                             "content_range_total": content_range_total(r_p1)},
            "tracks_page2": {"http": {k: v for k, v in r_p2.items() if k != "body"},
                             "container_key": k2, "n_items": len(t2),
                             "decode_error": e_p2,
                             "content_range_total": content_range_total(r_p2)},
            "sensors_page1": {"http": {k: v for k, v in r_sens.items() if k != "body"},
                              "decode_error": e_sens,
                              "content_range_total": content_range_total(r_sens)},
            "page2_differs_from_page1": bool(tid and first_track_id(t2) and
                                             first_track_id(t2) != tid),
        },
        "track_object": {
            "first_track_id": tid,
            "list_item_keys": scalar_keys(t1[0]) if t1 else None,
            "detail_http": {k: v for k, v in r_track.items() if k != "body"} if r_track else None,
            "detail_keys": scalar_keys(j_track) if isinstance(j_track, dict) else None,
            "detail_decode_error": e_track,
            "sensor_key_paths": find_paths(j_track),
        },
        "track_measurements": {
            "http": {k: v for k, v in r_meas.items() if k != "body"} if r_meas else None,
            "container_key": meas_key, "n_items": len(meas),
            "decode_error": e_meas,
            "first_item_keys": scalar_keys(meas[0]) if meas else None,
            "sensor_key_paths": find_paths(meas[:3]),
        },
        "s3_required_columns": ["track_id", "sensor_id", "Speed(km/h)",
                                "GPS Altitude(m)", "Engine Load(%)"],
        "read_only_guarantees": [
            "exactly 5 GETs, each capped at %d bytes (total hard cap ~%.2f MB)" % (cap, 5 * cap / 1048576.0),
            "no request body persisted; only structural keys and key-paths recorded",
            "NO bulk download; data/envirocar/ NOT created; S2 download and S3 NOT started",
            "writes exactly one small JSON: %s" % args.out,
        ],
        "next_gate": "Agent must decide the S2 download contract (paging + sensor join + byte budget) BEFORE any bulk download",
        "caveats": [
            "OpenAPI does NOT document /tracks/{id}.csv; S1 measured HTTP 200 -> undocumented endpoint, stability risk",
            "per-track field coverage is unknown (envirocar-py: not all variables available for all tracks)",
            "Content-Range total is server-reported and may change between requests",
            "S3 needs sensor_id; neither /tracks list items nor the CSV header contain it -> join path must be established here",
        ],
        "errors": errors, "decode_errors": decode_errors,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 72)
    print(" CC-FedScore R1.4 S2 PRE-FLIGHT READ-ONLY PROBE")
    print("=" * 72)
    print("status = %s ; GETs = %d ; total cap = %.2f MB" %
          (payload["status"], len(recs), 5 * cap / 1048576.0))
    for n in ("tracks_page1", "tracks_page2", "sensors_page1"):
        r = payload["pagination"][n]
        print("  %-14s http=%s bytes=%s Content-Range=%s total=%s" %
              (n, r["http"]["http_status"], r["http"]["bytes_read"],
               r["http"]["headers"].get("Content-Range"), r["content_range_total"]))
    print("  page2 differs = %s" % payload["pagination"]["page2_differs_from_page1"])
    print("  first_track_id = %s" % tid)
    print("  track list item keys = %s" % (list(payload["track_object"]["list_item_keys"].keys())
                                           if payload["track_object"]["list_item_keys"] else None))
    print("  track detail sensor paths = %s" % payload["track_object"]["sensor_key_paths"])
    print("  measurements sensor paths = %s" % payload["track_measurements"]["sensor_key_paths"])
    print("-" * 72)
    print("READ-ONLY: NO bulk download; data/envirocar/ NOT created; S2/S3 NOT started.")
    print("wrote: %s" % out)
    print("=" * 72)
    return 0 if ok else 5


if __name__ == "__main__":
    sys.exit(main())
