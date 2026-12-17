# Phase 2 Audit Log — Data Cleaning and Preparation

- **Phase:** Phase 2 — Data Cleaning and Preparation
- **Execution Date (UTC):** 2026-12-17 (`v1.1.1 RUN1: 2026-12-17T19:55:30.586622+00:00`, `v1.1.1 RUN2: 2026-12-17T19:55:46.310545+00:00`)
- **Repository:** `https://github.com/jlwebcraft/Routify` (`main`)
- **Starting Approved Commit:** `43248bfaa4b47c2efb59c8358c8264c3a9b8c720`
- **Approved Stack Enforcement:** Python `3.13.5` + Python standard library only (zero Pandas, GeoPandas, Shapely, NetworkX, React, Next.js, Node.js, Express, Flask, FastAPI, or MongoDB; zero `src/`, `frontend/`, `dashboard/`, or `database/` code).

---

## 1. Raw-Data Integrity Verification (`scripts/data/validate_raw.py`)

All **13/13** immutable raw files declared in `data/MANIFEST.json` and `data/source_records.csv` passed existence, byte-size, and SHA-256 checksum checks before and after cleaning (`28,161,275` total bytes across `gtfs/` [3 files, 18,127,824 B], `osm/` [2 files, 1,840,732 B], `supplementary/` [6 files, 8,179,138 B], and `manual/` [2 files, 13,581 B]). Zero files in `data/raw/` were modified.

---

## 2. Cleaning Scripts Executed (`scripts/data/`)

| Script | Responsibility | Key Output Counts |
|---|---|---|
| `scripts/data/validate_raw.py` | Verifies raw existence, byte sizes, SHA-256 checksums, and `source_records.csv` | `13/13` raw files verified (`raw_integrity_report.json`) |
| `scripts/data/clean_gtfs.py` | Parses `gtfs_compat.zip` + cross-checks `gtfs.zip`, isolates AMTS & AJL, excludes GTSL, parses service-day times, separates BRTS Fares v2, quarantines orphaned shapes | `2` agencies, `623` routes (`474` AMTS, `149` AJL), `3,129` stops, `14,107` trips, `642,341` stop_times, `242,332` quarantined shape pts, `108,870` BRTS fare rules |
| `scripts/data/clean_metro.py` | Validates 57 operational line-station rows, 54 unique stations, 3 junctions, monotonicity, `2026-05-18` effective date, WIP exclusion, summary-vs-`get_fare` discrepancies | `57` line-station rows, `54` unique stations, `3` junctions, `8` WIP excluded, `4` discrepancy records |
| `scripts/data/clean_osm.py` | Deduplicates unique `(osm_type, osm_id)` elements, separates primary roles & verification metadata, flags `< 25 m` pairs, matches GTFS/Metro with strict geo threshold semantics, builds walking graph | `445` transit elements, `115` duplicate pairs, `249` match rows (`59` strong geo+name / `53` Metro name-only / `93` review / `44` unmatched; `148` `geo_verified=true`), `14,526` walk nodes, `14,142` edges, `1,049` components |
| `scripts/data/validate_interchanges.py` | Verifies 15 transfer hubs against GTFS stops, OSM features, Haversine, OSM walking graph, and routing eligibility | `15` hubs: `4` `VALIDATED_NETWORK_PATH` (`routing_eligible=true`), `5` `REQUIRES_REVIEW` (`false`), `6` `VALID_FALLBACK_ESTIMATE` (`false`) |
| `scripts/data/build_processed_manifest.py` | Generates deterministic SHA-256 provenance manifest for all processed outputs | `33` processed files indexed in `data/processed/PROCESSED_MANIFEST.json` |
| `scripts/data/run_phase2.py` | Orchestrates end-to-end Phase 2 execution sequentially | Exited `0` on consecutive deterministic runs (`DIFFS=0`) |

---

## 3. Summary of Key Cleaning Decisions & Quarantined Records

1. **Agency Separation (`GTSL` Excluded):** Excluded `1` agency (`GTSL` — Gandhinagar), `16` routes, `74` stops, `216` trips, and `4,130` stop_times to `data/processed/reports/excluded_gtsl_routes.csv` and `excluded_gtsl_stops.csv`. Retained `AMTS` (`474` routes) and `AJL` (`149` routes).
2. **GTFS Variant Reconciliation:** Retained `gtfs_compat.zip` as primary baseline; logged `32` stops present in `gtfs.zip` but omitted from `gtfs_compat.zip` in `gtfs_variant_omitted_stops.csv`.
3. **Stop Geography & Quality:** `2,506` stops classified `CORE_AHMEDABAD` and `623` classified `AHMEDABAD_PERI_URBAN` inside widened screening bounds (`22.80–23.36 N, 72.24–72.88 E`), `0` outside. Logged `146` stop review rows and `7` near-duplicate coordinate pairs (`< 5 m`) without silent deletion. Logged `383` `route_short_name` collision rows.
4. **Extended GTFS Service-Day Times (`v1.1.0` correction):** Out of `642,341` primary `stop_times`, `640,382` are syntax `VALID_STANDARD` (`00:00:00–23:59:59`), `1,959` are syntax `VALID_EXTENDED_SERVICE_DAY` (`>= 24:00:00`, zero discarded), and `0` are `INVALID_SYNTAX`. Trip-level contextual evaluation (`assess_trip_timing_context`) identifies `636,472` `CONTEXT_NORMAL` rows and `5,869` `CONTEXT_SUSPICIOUS_DURATION` rows across `79` trips whose elapsed span exceeds `4 hours` (all original strings & seconds retained).
5. **Orphaned Shapes Quarantined:** Removed `27,711` consecutive duplicate points from `270,043` raw shape points and quarantined `242,332` shape points to `data/processed/gtfs/quarantined_shapes.csv` because all `14,107` trips carry empty `shape_id`.
6. **BRTS Fares v2 vs. AMTS/Metro Fares:** Separated `22` BRTS fare products, `2` rider categories, `191` areas, `191` stop-areas, and `108,870` leg rules. Flagged the `2` AJL stops missing `stop_areas.txt` mappings (`AMC_315` *Soni ni Chali B* and `AMC_388` *Airport Circle*) without inventing fares. AMTS fares remain unavailable; Metro fares come strictly from the verified Metro baseline.
7. **Metro Baseline Preservation:** Preserved `3` junction stations (`Old High Court`, `Koteshwar Road`, `GNLU`) across lines and preserved all `4` official line summary-vs-`get_fare` distance/time discrepancies (`REQUIRES_REVIEW`) alongside effective timetable date `2026-05-18`. Kept the `8` non-operational WIP stations excluded and generated zero synthetic departures.
8. **OSM Verification, Geographic Matching & Transfer Routing Eligibility (`v1.1.1` corrections):** Separated OSM `source_extraction_status=EXTRACTED_VALID`, `geographic_validity=IN_STUDY_AREA`, and `identity_verification_status=OSM_COMMUNITY_UNVERIFIED` (`445/445`). Reclassified all `53` Metro OSM matches as `NAME_MATCH_GEO_UNVERIFIED` (`0` geo-verified Metro rows because `metro_stations.csv` has no coordinates). Fixed `match_gtfs_bus_candidates` so `geo_verified=true` holds **only** when `distance_m <= 100.0 m`, reducing `geo_verified_matches_count` from `152` to `148` (`59` strong + `89` reviewable within `<= 100 m`, while the `4` name-only GTFS matches `> 100 m` now report `geo_verified=false`). Added `routing_eligible` to `validated_interchanges.csv`: only the `4` `VALIDATED_NETWORK_PATH` records have `routing_eligible=true`, while all `5` snap-dominated `REQUIRES_REVIEW` records (including `AMC_8275` *Jhansi ni Rani* → `AMC_29` *Jhansi Ki Rani*, `3.8 m` vs `199.6 m` / `52.53x`) and all `6` `VALID_FALLBACK_ESTIMATE` rows have `routing_eligible=false`.

---

## 4. Remaining Limitations & Deferred Items

1. **GTFS Municipal Redistribution Licence:** The upstream community archive carries an MIT software licence while municipal Ahmedabad transit data ownership/redistribution terms remain unresolved. Large derived GTFS CSVs (`data/processed/gtfs/*.csv`) and large OSM walking graph CSVs (`osm_walking_nodes.csv`, `osm_walking_edges.csv`) remain excluded from Git tracking via `.gitignore`.
2. **GTFS Single Calendar Row:** `calendar.csv` has `1` uniform daily row (`1,1,1,1,1,1,1`, no `calendar_dates.txt`), so weekday/weekend/holiday variation is unverified (`gtfs_calendar_limitation.json`).
3. **AMTS Fares & Metro Intermediate Timetables:** AMTS fare charts remain unavailable from official portals; Metro lacks intermediate station-by-station departure timetables.
4. **Deferred Task (`P02-T06`):** Synthetic commuter history generation (`data/synthetic/`) was **not** executed during this cleaning milestone to preserve strict separation between cleaned empirical/documented data and future synthetic demonstration datasets. `data/synthetic/` remains empty (`.gitkeep` only), and `P02-T06` remains unchecked `[ ]` in `roadmap.md`.

---

## 5. Verification, Determinism & Git-Ignore Summary

- **Determinism (`run_phase2.py` x2):** Run 1 (`2026-12-17T19:55:30.586622+00:00`) vs. Run 2 (`2026-12-17T19:55:46.310545+00:00`) yielded `0` SHA-256 differences across all `33` processed files (`TOTAL_FILES=33 DIFFS=0`).
- **Automated Test Suite (`tests/test_*.py`):** Verified via `python -m unittest discover -s tests -p "test_*.py" -v` (17 test methods covering raw integrity, GTFS extended-time syntax & trip context, Metro validation, OSM verification metadata/geo-matching semantics/walking graph, interchange routing eligibility & snap anomalies, manifest SHA-256 matching, and prohibited-scope checks).
- **Phase 2 Completion Decision:** Cleaning and validation deliverables (`P02-T01`–`P02-T05`, `P02-T07`) are complete and verified. Phase 3 (Database Design and Implementation) has **not** started.
