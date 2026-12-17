# Data Processing & Preparation Plan — Routify

**Phase Execution:** Phase 2 (after Phase 1 acquisition audit)  
**Core Principle:** Strict physical and logical separation of raw, external, cleaned, synthetic, and exported datasets—never mixing measured, scheduled, headway-estimated, and synthetic records.

---

## 1. Proposed `data/` Directory Structure

```text
data/
├── raw/                        # Immutable untouched source snapshots & verified manual transcriptions
│   ├── gtfs/                   # Raw downloaded GTFS files (excluded if large .zip)
│   └── manual/                 # Versioned manual CSV transcriptions with source_record_id metadata
├── external/                   # OpenStreetMap extracts (.osm.pbf ignored by Git) + ODbL attribution
├── processed/                  # Cleaned, validated, normalized CSVs ready for DB ingestion
│   ├── source_records.csv
│   ├── transport_operators.csv
│   ├── transport_modes.csv
│   ├── transport_stops.csv
│   ├── transport_routes.csv
│   ├── route_stops.csv
│   ├── timetables.csv
│   ├── fare_rules.csv
│   └── nearby_transfers.csv
├── synthetic/                  # Reproducibly generated demonstration datasets (data_origin='synthetic')
│   ├── synthetic_journey_history.csv
│   └── scenario_presets.csv
└── exports/                    # Runtime/dashboard CSV & chart exports (Git-ignored except .gitkeep)
```

---

## 2. Cleaning & Validation Pipeline Stages

### Stage 1: Raw-Data Preservation & Source Record Registration
- Compute SHA-256 checksums for every ingested file in `data/raw/` and `data/external/`.
- Register each dataset snapshot, URL, retrieval date, and effective date in `source_records.csv` and `data/MANIFEST.json`.

### Stage 2: Agency Filtering & Identifier Standardization
- In `mdb-3131` / `croyla/amd-gtfs`, explicitly separate `AMTS` (474 routes) and `AJL` (149 routes) from `GTSL` (16 Gandhinagar routes marked potentially obsolete in upstream README; quarantine or flag outside-scope routes cleanly).
- Assign canonical primary keys (`OP_AMTS`, `OP_AJL`, `OP_GMRC`; `AMTS_<CODE>`, `BRTS_<CODE>`, `METRO_<CODE>`).
- Normalize Unicode whitespace and stop names without discarding official station identifiers.

### Stage 3: Metro Multi-Corridor, Multi-Section & Revision Normalization
- Preserve `corridor_name`, `operational_section`, `effective_from`, and `effective_to` on `transport_routes.csv`, `timetables.csv`, and `fare_rules.csv` so phased openings, timetable variations, and tariff revisions coexist cleanly with historical source records.

### Stage 4: Coordinate Validation & Spatial Deduplication
- Enforce Ahmedabad–Gandhinagar bounding box (`22.85 <= lat <= 23.35`, `72.35 <= lon <= 72.80`) and reject finite/null errors to `data/exports/quarantine_stops.csv`.
- Deduplicate exact stop duplicates and resolve same-mode spatial near-duplicates (`< 30 m`) via logged deterministic rules.

### Stage 5: Missing-Value Handling
- Mandatory fields (`stop_id`, `stop_name`, `mode_id`, `latitude`, `longitude`, `route_id`, `stop_sequence`, `source_record_id`): reject to quarantine if missing.
- Missing schedule values (e.g., lack of weekday vs. weekend differentiation in `mdb-3131` `calendar.txt`, or missing segment travel time): if a fallback headway or `fallback_speed_kmph` is used, explicitly set `is_estimated = true`—never silently present estimated values as official timetable observations.

### Stage 6: Route-Stop, Timetable & Fare Integrity Validation
- Verify referential integrity (`route_id`, `stop_id`, `operator_id`, `mode_id`, `source_record_id`).
- Verify contiguous `stop_sequence` (`1..N`) and non-decreasing `cumulative_distance_km` per `(route_id, direction)`.
- Verify `last_departure > first_departure`, `headway_minutes > 0`, and non-overlapping active tariff/timetable effective date ranges.

### Stage 7: Synthetic Data Generation Rules
- Use fixed RNG seed (`seed = 42`) in Python/NumPy after `data/processed/` passes 100% of validation assertions.
- Generate synthetic journey logs tagged with non-demographic `preference_preset` (`BALANCED`, `LOW_COST`, `FASTEST`, `MIN_TRANSFER`) and `data_origin = 'synthetic'`. Never create synthetic demographic/occupation labels (`student`/`professional`) or fabricated live telemetry.

### Stage 8: Dataset Versioning
- Emit `data/processed/metadata.json` recording `dataset_version`, `generated_at_utc`, row counts per table, and `source_manifest_hash`.
