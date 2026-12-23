#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CC-FedScore R1.4 | S1 READ-ONLY probe of the second dataset (enviroCar).

Pre-registration: CC_FEDSCORE_PREREG_20261216.md §9.3 (step S1).
Dataset novelty check: SECOND_DATASET_NOVELTY_CHECK_20261216.md.

SIDE EFFECTS (deliberately minimal, stated before execution)
------------------------------------------------------------
  * NETWORK: 2 metadata GETs (/sensors, /tracks) + ONE track CSV GET with a
    hard 64 KB read cap. NO bulk download, NO measurement ingestion.
  * DISK: writes ONE small JSON (default results/cc_ec_probe.json).
  * Does NOT touch any existing results/eco_*, results/cc_support_killtest_*,
    data/eved/ or data/metrics/ artifact.

This is a FEASIBILITY PROBE, not an experiment and not a verdict.
If the API is unreachable it exits 5 and writes an explicit ERROR record
(no fabricated data). S2 (download) and S3 (independent K1/K2 kill-test)
are NOT started until S1 is judged by the Agent.

Usage:  python tools/cc_ec_probe.py [--out PATH] [--max-bytes N]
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
DEFAULT_MAX_BYTES = 5_000_000      # metadata cap per GET
CSV_MAX_BYTES = 64 * 1024          # header + a few rows only

WANTED = [
    "GPS Altitude(m)", "Engine Load(%)", "Consumption(l/h)", "CO2(kg/h)",
    "Speed(km/h)", "GPS Speed(km/h)", "Rpm(u/min)", "Throttle Position(%)",
    "MAF(l/s)", "longitude", "latitude", "time", "id",
]


def get(url, accept, cap):
    req = urllib.request.Request(url, headers={"Accept": accept,
                                               "User-Agent": "CC-FedScore-S1-probe/1.0"})
    rec = {"url": url, "accept": accept, "cap_bytes": cap}
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            rec["http_status"] = r.status
            raw = r.read(cap + 1)
            rec["bytes_read"] = len(raw)
            rec["truncated"] = len(raw) > cap
            body = raw[:cap]
            rec["body"] = body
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
    """Return (list, container_key) for the common API shapes."""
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


def sample_sensor(sensors):
    for s in sensors[:1]:
        if isinstance(s, dict):
            props = s.get("properties", s)
            if isinstance(props, dict):
                return {k: props.get(k) for k in
                        ("id", "manufacturer", "model", "fuelType",
                         "constructionYear", "engineDisplacement", "type")}
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent.parent / "results" / "cc_ec_probe.json"))
    ap.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    args = ap.parse_args()

    r_s = get(API + "/sensors", "application/json", args.max_bytes)
    r_t = get(API + "/tracks", "application/json", args.max_bytes)
    j_s, e_s = parse_json(r_s)
    j_t, e_t = parse_json(r_t)
    sensors, s_key = list_of(j_s, "sensors")
    tracks, t_key = list_of(j_t, "tracks")

    tid = first_track_id(tracks)
    csv_rec = None
    header, sample = [], []
    if tid:
        csv_rec = get(API + "/tracks/" + tid + ".csv", "text/csv", CSV_MAX_BYTES)
        if not csv_rec["error"] and csv_rec["body"]:
            txt = csv_rec["body"].decode("utf-8", errors="replace")
            lines = [ln for ln in txt.splitlines() if ln.strip()][:3]
            if lines:
                delim = ";" if lines[0].count(";") > lines[0].count(",") else ","
                header = [c.strip().strip('"') for c in lines[0].split(delim)]
                sample = [ln[:400] for ln in lines[1:3]]
            csv_rec["delimiter"] = delim if lines else None
        csv_rec.pop("body", None)

    r_s.pop("body", None)
    r_t.pop("body", None)
    ok = (r_s["error"] is None and r_t["error"] is None and
          e_s is None and e_t is None and len(sensors) > 0 and len(tracks) > 0)

    payload = {
        "artifact": "cc_ec_probe",
        "purpose": "R1.4 S1 READ-ONLY feasibility probe for the second dataset; NOT an experiment / NOT a verdict",
        "prereg": "CC_FEDSCORE_PREREG_20261216.md §9.3",
        "novelty_check": "SECOND_DATASET_NOVELTY_CHECK_20261216.md",
        "api_base": API,
        "license_note": "DataHub/EU Data Portal: ODbL; anonymized (cannot connect to driver). Software components have separate licences; data only.",
        "status": "OK" if ok else "ERROR",
        "sensors": {
            "http": r_s, "container_key": s_key, "decode_error": e_s,
            "n_sensors": len(sensors), "truncated_list": r_s["truncated"],
            "example": sample_sensor(sensors),
        },
        "tracks": {
            "http": r_t, "container_key": t_key, "decode_error": e_t,
            "n_tracks": len(tracks), "truncated_list": r_t["truncated"],
            "first_track_id": tid,
        },
        "track_csv_sample": {
            "http": csv_rec, "header": header, "sample_rows": sample,
            "n_header_cols": len(header),
            "wanted_fields_present": [c for c in WANTED if c in header],
            "wanted_fields_missing": [c for c in WANTED if c not in header],
        },
        "read_only_guarantees": [
            "2 metadata GETs + 1 track CSV GET capped at %d bytes" % CSV_MAX_BYTES,
            "no bulk download, no measurement ingestion, no existing artifact modified",
            "writes exactly one small JSON: %s" % args.out,
        ],
        "next_gate": "S1 result must be judged by Agent BEFORE S2 (download) or S3 (independent K1/K2 kill-test)",
        "caveats": [
            "/tracks and /sensors lists may be truncated by the byte cap -> counts are LOWER BOUNDS",
            "envirocar-py states not all variables are available for all tracks -> per-field coverage unknown until S2",
            "GPS Altitude / Engine Load / Consumption are PROXIES relative to eVED's Gradient / Absolute Load / Energy_Consumption",
            "ODbL database licence: attribute and share-alike; do not redistribute third-party derived content",
        ],
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    print("=" * 72)
    print(" CC-FedScore R1.4 S1 READ-ONLY PROBE (enviroCar)")
    print("=" * 72)
    print("status = %s" % payload["status"])
    for name in ("sensors", "tracks"):
        r = payload[name]
        print("  %-8s http=%s bytes=%s truncated=%s n=%s key=%s" %
              (name, r["http"]["http_status"], r["http"]["bytes_read"],
               r["http"]["truncated"], r["n_" + ("sensors" if name == "sensors" else "tracks")],
               r["container_key"]))
    tc = payload["track_csv_sample"]
    print("  csv      http=%s cols=%s delim=%s" %
          (tc["http"]["http_status"] if tc["http"] else None,
           tc["n_header_cols"], tc["http"]["delimiter"] if tc["http"] else None))
    print("  wanted present : %s" % tc["wanted_fields_present"])
    print("  wanted missing : %s" % tc["wanted_fields_missing"])
    print("-" * 72)
    print("READ-ONLY: no bulk download; S2/S3 NOT started.")
    print("wrote: %s" % out)
    print("=" * 72)
    return 0 if ok else 5


if __name__ == "__main__":
    sys.exit(main())
