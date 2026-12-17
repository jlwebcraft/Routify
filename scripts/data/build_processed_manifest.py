#!/usr/bin/env python3
"""Phase 2 Step 6: Build data/processed/PROCESSED_MANIFEST.json with full SHA-256 provenance."""
from __future__ import annotations

import csv
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

TRANSFORMATION_VERSION = "1.0.0"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _record_count(path: Path) -> int | None:
    if path.suffix == ".csv":
        with path.open("r", encoding="utf-8", newline="") as f:
            return sum(1 for _ in csv.reader(f)) - 1
    if path.suffix == ".json":
        obj = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(obj, list):
            return len(obj)
        return len(obj) if isinstance(obj, dict) else 1
    return None


def build_processed_manifest(root: Path) -> dict:
    """Create PROCESSED_MANIFEST.json covering every generated artifact in data/processed/."""
    raw_manifest = json.loads((root / "data" / "MANIFEST.json").read_text(encoding="utf-8"))
    raw_by_rel = {e["relative_path"]: e for e in raw_manifest["files"]}

    proc_dir = root / "data" / "processed"
    out_manifest_path = proc_dir / "PROCESSED_MANIFEST.json"

    def inputs_for(rels: list[str]) -> tuple[list[str], dict[str, str]]:
        return rels, {r: raw_by_rel[r]["sha256"] for r in rels if r in raw_by_rel}

    gtfs_inputs = ["data/raw/gtfs/gtfs_compat.zip", "data/raw/gtfs/gtfs.zip", "data/raw/gtfs/mdb-3131-202610010020.zip"]
    metro_inputs = ["data/raw/manual/metro_manual_baseline.csv"]
    osm_transit_inputs = ["data/raw/osm/ahmedabad_osm_transit.json"]
    osm_walk_inputs = ["data/raw/osm/ahmedabad_osm_walking.json"]
    osm_all_inputs = osm_transit_inputs + osm_walk_inputs
    interchange_inputs = ["data/raw/manual/interchange_hubs.csv"] + gtfs_inputs[:1] + osm_all_inputs

    entries = []
    run_ts = datetime.now(timezone.utc).isoformat()

    for fp in sorted(proc_dir.rglob("*")):
        if not fp.is_file() or fp.name == ".gitkeep" or fp == out_manifest_path:
            continue
        rel = fp.relative_to(root).as_posix()
        sub = fp.relative_to(proc_dir).parts[0]

        if sub == "gtfs":
            in_paths, in_shas = inputs_for(gtfs_inputs)
            script = "scripts/data/clean_gtfs.py"
            prov = "gtfs_community (AMTS & AJL primary; GTSL excluded; unresolved municipal redistribution license)"
            lims = "Single uniform daily calendar row; orphaned shapes quarantined; 3,917 stop_times >=24h; no AMTS fares."
        elif sub == "metro":
            in_paths, in_shas = inputs_for(metro_inputs)
            script = "scripts/data/clean_metro.py"
            prov = "manual_verified (official GMRC portal & w.e.f. 18.05.2026 timetables)"
            lims = "54 operational stations; 8 WIP stations excluded; no intermediate departure timetable; summary vs get_fare diffs preserved."
        elif sub == "osm":
            in_paths, in_shas = inputs_for(osm_all_inputs + gtfs_inputs[:1] + metro_inputs)
            script = "scripts/data/clean_osm.py"
            prov = "openstreetmap (ODbL v1.0, Overpass FR)"
            lims = "Walking geometry excludes arterial streets; strictly for journey walking distance."
        elif sub == "interchange":
            in_paths, in_shas = inputs_for(interchange_inputs)
            script = "scripts/data/validate_interchanges.py"
            prov = "manual_verified + openstreetmap + gtfs_community"
            lims = "High-ratio snap-overhead pairs marked REQUIRES_REVIEW; Haversine fallbacks marked estimated."
        else:  # reports
            if "raw_integrity" in fp.name:
                in_paths = list(raw_by_rel.keys())
                in_shas = {k: v["sha256"] for k, v in raw_by_rel.items()}
                script = "scripts/data/validate_raw.py"
                prov = "raw_integrity_audit"
                lims = "Verification against Phase 1 MANIFEST.json."
            elif "metro" in fp.name:
                in_paths, in_shas = inputs_for(metro_inputs)
                script = "scripts/data/clean_metro.py"
                prov = "manual_verified"
                lims = "See metro_cleaning_report.json."
            elif "osm" in fp.name:
                in_paths, in_shas = inputs_for(osm_all_inputs)
                script = "scripts/data/clean_osm.py"
                prov = "openstreetmap (ODbL v1.0)"
                lims = "See osm_cleaning_report.json."
            elif "interchange" in fp.name:
                in_paths, in_shas = inputs_for(interchange_inputs)
                script = "scripts/data/validate_interchanges.py"
                prov = "manual_verified + openstreetmap"
                lims = "See interchange_validation_report.json."
            else:
                in_paths, in_shas = inputs_for(gtfs_inputs)
                script = "scripts/data/clean_gtfs.py"
                prov = "gtfs_community"
                lims = "See gtfs_cleaning_summary.json."

        entries.append({
            "processed_file_path": rel,
            "file_size_bytes": fp.stat().st_size,
            "sha256": _sha256(fp),
            "input_raw_file_paths": in_paths,
            "input_checksums": in_shas,
            "transformation_script": script,
            "transformation_version": TRANSFORMATION_VERSION,
            "processing_timestamp": run_ts,
            "record_count": _record_count(fp),
            "source_provenance": prov,
            "known_limitations": lims,
        })

    manifest_obj = {
        "manifest_version": "1.0",
        "phase": "Phase 2 — Data Cleaning and Preparation",
        "transformation_version": TRANSFORMATION_VERSION,
        "processing_timestamp": run_ts,
        "total_processed_files": len(entries),
        "files": entries,
    }
    out_manifest_path.write_text(json.dumps(manifest_obj, indent=2), encoding="utf-8")
    return manifest_obj


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    m = build_processed_manifest(root)
    print(f"PROCESSED MANIFEST BUILT: {m['total_processed_files']} files recorded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
