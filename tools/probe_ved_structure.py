#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
CDF-DE | VED structure probe (post-download).

Reads extracted weekly CSVs and static xlsx under data/raw/, reports:
  - file/row counts, column presence, VehId / Trip cardinality
  - availability of context proxies: grade (absent in raw VED), congestion
    proxy (speed), load proxy (Absolute Load, Generalized_Weight)
  - per-vehicle trip counts (input to A1 overlap diagnostic)
Writes a JSON report to results/ved_structure_probe.json.

This is a STRUCTURE probe, not an A1 verdict. It does not compute ψ_d or any
causal estimand. Grade is absent in raw VED; eVED is the elevation-enriched path.
"""

import json
import sys
from pathlib import Path

try:
    import numpy as np
    import pandas as pd
except ImportError:
    sys.stderr.write("ERROR: pandas/numpy required but not importable.\n")
    sys.exit(3)

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW = REPO_ROOT / "data" / "raw"
RESULTS = REPO_ROOT / "results"
RESULTS.mkdir(parents=True, exist_ok=True)

EXPECTED_DYNAMIC_COLS = [
    "DayNum", "VehId", "Trip", "Timestamp(ms)", "Latitude[deg]", "Longitude[deg]",
    "Vehicle Speed[km/h]", "MAF[g/sec]", "Engine RPM[RPM]", "Absolute Load[%]",
    "Outside Air Temperature[DegC]", "Fuel Rate[L/hr]",
]

GRADE_COLS = ["Grade", "Road Grade", "Elevation", "Altitude", "Elevation[m]"]
CONGESTION_COLS = ["Vehicle Speed[km/h]"]
LOAD_COLS = ["Absolute Load[%]", "Generalized_Weight"]

probe = {
    "artifact": "ved_structure_probe",
    "purpose": "post-download structure probe; NOT an A1 verdict",
    "raw_dir": str(RAW),
    "dynamic_csv": {},
    "static_xlsx": {},
    "context_proxy_availability": {},
    "warnings": [],
}


def probe_static():
    for f in sorted(RAW.glob("VED_Static_Data_*.xlsx")):
        try:
            df = pd.read_excel(f, sheet_name=0)
        except Exception as exc:  # noqa: BLE001
            probe["static_xlsx"][f.name] = {"error": str(exc)}
            continue
        probe["static_xlsx"][f.name] = {
            "sheets": pd.ExcelFile(f).sheet_names,
            "rows": int(len(df)),
            "columns": list(df.columns),
            "has_generalized_weight": "Generalized_Weight" in df.columns,
            "vehid_nunique": int(df["VehId"].nunique()) if "VehId" in df.columns else None,
        }


def probe_dynamic():
    csvs = sorted(RAW.glob("VED_*week.csv"))
    if not csvs:
        probe["warnings"].append(
            "no VED_*week.csv found under data/raw/; archives may not be extracted yet"
        )
        return
    total_rows = 0
    all_vehids = set()
    first_cols = None
    col_sets = {}
    for f in csvs:
        try:
            df = pd.read_csv(f, nrows=None, usecols=lambda c: c in set(EXPECTED_DYNAMIC_COLS + GRADE_COLS + CONGESTION_COLS + LOAD_COLS))
        except Exception as exc:  # noqa: BLE001
            probe["dynamic_csv"][f.name] = {"error": str(exc)}
            continue
        total_rows += len(df)
        if "VehId" in df.columns:
            all_vehids.update(df["VehId"].dropna().unique().tolist())
        if first_cols is None:
            first_cols = list(df.columns)
        col_sets[f.name] = list(df.columns)
        probe["dynamic_csv"][f.name] = {"rows": int(len(df)), "columns": list(df.columns)}
    probe["dynamic_csv"]["_summary"] = {
        "n_files": len(csvs),
        "total_rows": int(total_rows),
        "vehid_nunique": len(all_vehids),
        "first_file_columns": first_cols,
    }
    cols = set(first_cols or [])
    probe["context_proxy_availability"] = {
        "grade_or_elevation": [c for c in GRADE_COLS if c in cols],
        "congestion_speed": [c for c in CONGESTION_COLS if c in cols],
        "load": [c for c in LOAD_COLS if c in cols],
    }
    if not any(c in cols for c in GRADE_COLS):
        probe["warnings"].append(
            "raw VED has NO grade/elevation column; A1 context Z cannot include grade "
            "without eVED enrichment or DEM inversion. Do not treat proxies as ground truth."
        )


def main():
    probe_static()
    probe_dynamic()
    out = RESULTS / "ved_structure_probe.json"
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(probe, fh, indent=2, ensure_ascii=False)
    print("wrote: %s" % out)
    print("static files: %d" % len(probe["static_xlsx"]))
    print("dynamic files: %s" % probe["dynamic_csv"].get("_summary", {}).get("n_files", 0))
    for w in probe["warnings"]:
        print("WARNING: %s" % w)
    return 0


if __name__ == "__main__":
    sys.exit(main())
