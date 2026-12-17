# Data Processing & Preparation Plan — Routify

**Phase Execution:** Phase 2 (after Phase 1 acquisition audit)  
**Core Principle:** Strict physical and logical separation of raw, external, cleaned, synthetic, and exported datasets.

---

## 1. Proposed `data/` Directory Structure

```text
data/
├── raw/                        # Immutable untouched source snapshots & verified manual transcriptions
│   ├── gtfs/                   # Raw downloaded GTFS files (excluded if large .zip)
│   └── manual/                 # Versioned manual CSV transcriptions with source metadata
├── external/                   # OpenStreetMap extracts (.osm.pbf ignored by Git) + ODbL attribution
├── processed/                  # Cleaned, validated, normalized CSVs ready for DB ingestion
│   ├── transport_operators.csv
│   ├── transport_modes.csv
│   ├── transport_stops.csv
│   ├── transport_routes.csv
│   ├── route_stops.csv
│   ├── timetables.csv
│   ├── fare_rules.csv
│   └── nearby_transfers.csv
├── synthetic/                  # Reproducibly generated demonstration datasets (flagged synthetic)
│   ├── synthetic_users.csv
│   ├── synthetic_journey_history.csv
│   └── scenario_presets.csv
└── exports/                    # Runtime/dashboard CSV & chart exports (Git-ignored except .gitkeep)
```

> **Isolation Rule:** Scripts must **never** overwrite files in `data/raw/` or mix `data/synthetic/` records into `data/processed/` without an explicit `data_origin = 'synthetic'` column.

---

## 2. Cleaning & Validation Pipeline Stages

### Stage 1: Raw-Data Preservation & Provenance Checksums
- Compute SHA-256 checksums for every ingested file in `data/raw/` and `data/external/` and record them in a manifest (`data/MANIFEST.json`).

### Stage 2: Identifier Standardization & Consistency
- Assign deterministic canonical primary keys:
  - Operators: `OP_AMTS`, `OP_BRTS`, `OP_GMRC`
  - Modes: `AMTS`, `BRTS`, `METRO`
  - Stops: `<MODE>_<CODE>` (e.g., `BRTS_104`, `METRO_THALTEJ_GAM`, `AMTS_0421`)
  - Routes: `<MODE>_<ROUTE_CODE>` (e.g., `BRTS_1D`, `METRO_BLUE`, `AMTS_40`)
- Normalize Unicode whitespace, casing (`Title Case` for stop names), and strip duplicate punctuation.

### Stage 3: Coordinate Validation
- Verify `latitude` and `longitude` are finite floats (no `NaN`, `null`, or `0.0`).
- Enforce Ahmedabad–Gandhinagar bounding box:
  - `22.85 <= latitude <= 23.35`
  - `72.35 <= longitude <= 72.80`
- Flag any out-of-bounds coordinates to a quarantine report (`data/exports/quarantine_stops.csv`) rather than silently dropping or keeping corrupt points.

### Stage 4: Duplicate Detection & Resolution
- Exact duplicates: deduplicate on `(mode_code, normalized_stop_name, rounded_coords)`.
- Spatial near-duplicates within the same mode (`Haversine distance < 30 m` with matching or near-matching names): merge or assign distinct platform IDs (`UP`/`DOWN`) with logged rule.

### Stage 5: Missing-Value Handling
- **Mandatory fields** (`stop_id`, `stop_name`, `mode_code`, `latitude`, `longitude`, `route_id`, `stop_sequence`): reject record to quarantine if missing.
- **Optional/schedule gaps** (e.g., missing off-peak headway on minor AMTS route): impute only using documented mode-level defaults (flagged `is_estimated = true`), never silently.

### Stage 6: Route-Stop & Timetable Integrity Validation
- Verify every `route_stop.route_id` exists in `transport_routes` and every `route_stop.stop_id` exists in `transport_stops`.
- Verify `stop_sequence` is strictly positive, contiguous (`1, 2, ..., N`), and monotonically increasing per `(route_id, direction)`.
- Verify `cumulative_distance_km` is non-negative and monotonically non-decreasing along `stop_sequence`.
- Verify `first_departure < last_departure` and `headway_minutes > 0`.

### Stage 7: Synthetic Data Generation Rules
- Use a fixed seed (`seed = 42`) in Python/NumPy so synthetic outputs are 100% reproducible.
- Generate synthetic commuter trip histories, peak-hour delay variances, and preference profiles **only** after `data/processed/` passes 100% of validation assertions.
- Tag every synthetic row with `data_origin = 'synthetic'`.

### Stage 8: Dataset Versioning
- Tag processed releases with semantic data version metadata (`dataset_version`, `generated_at_utc`, `row_counts`, `source_manifest_hash`) stored in `data/processed/metadata.json`.
