# Phase 2 Cleaning Methodology — Routify

**Phase:** Phase 2 — Data Cleaning and Preparation  
**Pipeline Version:** `1.1.1`  
**Approved Stack:** Python 3 (`3.13.5`) + Python Standard Library (`csv`, `json`, `hashlib`, `zipfile`, `io`, `re`, `math`, `heapq`, `pathlib`, `unittest`). Zero unapproved libraries (`Pandas`, `GeoPandas`, `Shapely`, `NetworkX` excluded).

---

## 1. Processing Architecture & Directory Layout

```text
scripts/data/
├── validate_raw.py             # Verifies 13 Phase 1 raw files vs data/MANIFEST.json & source_records.csv
├── clean_gtfs.py               # Agency isolation, stops geo-screening, extended-time parser, fares/shapes
├── clean_metro.py              # Operational Metro sequence, monotonicity, junction & discrepancy audit
├── clean_osm.py                # Unique OSM elements, role separation, GTFS/Metro matching, walk graph
├── validate_interchanges.py    # 15 transfer hubs Haversine + Dijkstra OSM path + ratio anomaly flags
├── build_processed_manifest.py # Generates data/processed/PROCESSED_MANIFEST.json with SHA-256 hashes
└── run_phase2.py               # Idempotent master orchestrator
```

All outputs live strictly under `data/processed/{gtfs,metro,osm,interchange,reports}/` and `data/processed/PROCESSED_MANIFEST.json`. `data/raw/` is never modified; `data/synthetic/` remains untouched (`.gitkeep` only).

---

## 2. Input Files & Immutability

- GTFS primary: `data/raw/gtfs/gtfs_compat.zip` (audit refs: `gtfs.zip`, `mdb-3131-202610010020.zip`)
- Metro manual baseline: `data/raw/manual/metro_manual_baseline.csv`
- OSM raw extracts: `data/raw/osm/ahmedabad_osm_transit.json`, `data/raw/osm/ahmedabad_osm_walking.json`
- Transfer hubs: `data/raw/manual/interchange_hubs.csv`

---

## 3. Core Transformation & Validation Rules

1. **Raw Integrity (`validate_raw.py`):** Every raw file must match exact byte size, SHA-256 checksum, and `source_records.csv` metadata before any cleaning runs. Failures raise `RawIntegrityError` without modifying manifests.
2. **Agency Isolation (`clean_gtfs.py`):** Retain `AMTS` and `AJL`; exclude `GTSL` (`16` routes, `74` stops, `216` trips, `4,130` stop_times) into `reports/excluded_gtsl_*.csv`.
3. **Geographic Screening Bounds:** Widened Ahmedabad–Gandhinagar study area (`22.80–23.36 N, 72.24–72.88 E`) vs Core Ahmedabad (`22.92–23.16 N, 72.44–72.70 E`). Coordinates and IDs are preserved; duplicate stop names/coordinates are flagged in `gtfs_stops_review_report.csv`, not deleted.
4. **Extended GTFS Service-Day Times:** `parse_gtfs_time_seconds` strictly follows GTFS syntax (`^(\d+):([0-5]\d):([0-5]\d)$`) without arbitrary 30h or 48h cutoffs, converting every syntactically valid time into total seconds since service-day origin without wrapping `25:30:00` around midnight and preserving raw strings. Rows are tagged with syntax class (`VALID_STANDARD`, `VALID_EXTENDED_SERVICE_DAY`, `INVALID_SYNTAX`), while `assess_trip_timing_context` separately evaluates sequence, intra-row/cross-stop chronology, and elapsed trip span (`> 4 hours` flagged `CONTEXT_SUSPICIOUS_DURATION`).
5. **Calendar & Shapes Integrity:** Single 7-day calendar row flagged `weekday_weekend_verified=false`; orphaned `shapes.txt` (`0` linked trips) quarantined to `quarantined_shapes.csv` with consecutive duplicate removal count (`27,711`).
6. **Metro Preservation (`clean_metro.py`):** Preserves all `57` ordered rows (`54` unique stations, `3` junctions), validates contiguous sequences & monotonic km/min/fare, retains differing official GMRC distance/time figures verbatim with `REQUIRES_REVIEW`, and never invents intermediate departure timestamps.
7. **OSM Role, Verification Metadata & Matching (`clean_osm.py`):** Deduplicates on `(osm_type, osm_id)`, assigns non-overlapping primary roles, separates four independent dimensions—(a) source extraction status (`EXTRACTED_VALID`), (b) geographic proximity (`geo_verified=true` strictly iff target coordinates exist and `distance_m <= threshold_m`), (c) normalized name/alias agreement and ambiguity detection, and (d) independent real-world identity verification (`OSM_COMMUNITY_UNVERIFIED`)—assigning `NAME_MATCH_GEO_UNVERIFIED` whenever independent coordinates are absent, `POSSIBLE_MATCH_REQUIRES_REVIEW` with `geo_verified=false` when a name match exceeds `100.0 m`, and builds an undirected walking graph strictly for journey walking distance.
8. **Interchange Ratio & Eligibility Gate (`validate_interchanges.py`):** Recalculates Haversine and Dijkstra OSM path distances, verifies endpoint existence/study bounds/path endpoints, records snap overhead, flags high-ratio/snap-dominated detours as `REQUIRES_REVIEW` (`routing_eligible=false`), restricts `routing_eligible=true` strictly to verified `VALIDATED_NETWORK_PATH` records, and marks `HAVERSINE_FALLBACK_ESTIMATE` rows `routing_eligible=false` (`FALLBACK_POLICY_ONLY_NOT_NETWORK_EDGE`) with `measurement_type=estimated`.

---

## 4. Reproducibility, Provenance & Rerunning

- Outputs are 100% deterministic: consecutive runs produce byte-identical SHA-256 digests across all `33` processed data files.
- Large generated CSVs (`data/processed/gtfs/*.csv`, `osm_walking_edges.csv`, `osm_walking_nodes.csv`) are Git-ignored due to file size (`stop_times.csv` = `83.8 MB`) and unresolved municipal GTFS redistribution licensing; they are regenerated deterministically via:
  ```powershell
  python scripts/data/run_phase2.py
  python -m unittest discover -s tests -p "test_*.py" -v
  ```
