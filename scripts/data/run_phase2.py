#!/usr/bin/env python3
"""Phase 2 Master Orchestrator: Execute deterministic data cleaning and validation pipeline."""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from build_processed_manifest import build_processed_manifest
from clean_gtfs import clean_gtfs
from clean_metro import clean_metro
from clean_osm import clean_osm
from validate_interchanges import validate_interchanges
from validate_raw import validate_raw_datasets


def run_phase2(root: Path) -> dict:
    """Run full Phase 2 cleaning pipeline deterministically and safely (idempotent)."""
    raw_res = validate_raw_datasets(root, report_path=root / "data" / "processed" / "reports" / "raw_integrity_report.json")
    gtfs_res = clean_gtfs(root)
    metro_res = clean_metro(root)
    osm_res = clean_osm(root)
    interchange_res = validate_interchanges(root)
    manifest_res = build_processed_manifest(root)
    return {
        "raw_verified": raw_res["verified_count"],
        "gtfs": gtfs_res["processed_primary_counts"],
        "metro": {
            "line_station_rows": metro_res["processed_line_station_rows"],
            "unique_stations": metro_res["unique_operational_stations"],
        },
        "osm": {
            "unique_transit_features": osm_res["transit"]["unique_elements"],
            "walk_nodes": osm_res["walking_network"]["unique_nodes"],
            "walk_edges": osm_res["walking_network"]["directed_undirected_edges"],
        },
        "interchanges": {
            "total_hubs": interchange_res["total_hubs"],
            "requires_review": interchange_res["requires_review_count"],
        },
        "processed_manifest_files": manifest_res["total_processed_files"],
    }


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    summary = run_phase2(root)
    print("PHASE 2 PIPELINE COMPLETE:")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
