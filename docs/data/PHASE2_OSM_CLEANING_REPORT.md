# Phase 2 OpenStreetMap (OSM) Cleaning Report

- **Phase:** Phase 2 — Data Cleaning and Preparation
- **Script:** `scripts/data/clean_osm.py` (v1.1.1)
- **Raw Inputs:**
  - `data/raw/osm/ahmedabad_osm_transit.json`
  - `data/raw/osm/ahmedabad_osm_walking.json`
  - `data/processed/gtfs/stops.csv` & `data/processed/metro/metro_stations.csv` (for candidate matching)
- **Attribution & Licence:** Map data © OpenStreetMap contributors, Open Database License (ODbL v1.0). See `data/external/ATTRIBUTION.md`.

---

## 1. OSM Transit Dataset Summary (`osm_transit_features.csv`)

### 1.1 Unique Element Identity & Validation
Every OSM element is keyed by its immutable composite identity `(osm_type, osm_id)`:

| Metric | Count | Notes |
|---|---:|---|
| Raw OSM transit elements | 445 | Zero skipped elements |
| Unique `(osm_type, osm_id)` records | 445 | All elements unique and within study bounds |
| Duplicate elements skipped | 0 | Zero duplicate OSM IDs |
| Missing coordinates skipped | 0 | Nodes use direct `lat`/`lon`; ways/relations use `center` |
| Outside widened study area (`22.80–23.36 N, 72.24–72.88 E`) | 0 | Zero out-of-bounds transit features |

### 1.2 Mutually Exclusive Primary Roles vs. Overlapping OSM Tag Counts
OpenStreetMap elements frequently carry multiple transit tags simultaneously (for example, a station node may have both `railway=station` and `public_transport=station`). Summing tag-category counts directly inflates feature totals. Routify assigns exactly one mutually exclusive `primary_role` per unique element, while also logging raw non-additive tag counts separately:

| Mutually Exclusive `primary_role` | Unique Elements |
|---|---:|
| `BUS_STOP` | 168 |
| `STOP_POSITION` | 144 |
| `METRO_STATION` | 53 |
| `RAILWAY_STATION` | 37 |
| `TRANSIT_PLATFORM` | 28 |
| `METRO_ENTRANCE` | 10 |
| `OTHER_TRANSIT` | 5 |
| **Total Unique Elements** | **445** |

Non-additive overlapping tag occurrences (do **not** sum across rows):
- `highway=bus_stop`: 168
- `public_transport=stop_position`: 144
- `public_transport=platform`: 144
- `railway=stop`: 123
- `public_transport=station`: 94
- `railway=station`: 90
- `station=subway`: 53
- `railway=platform`: 24
- `railway=subway_entrance`: 10

### 1.3 Spatial Duplicate Detection (`< 25 m`)
- **Detected spatial duplicate pairs (`< 25 m`):** **115 pairs** written to `data/processed/reports/osm_transit_duplicates.csv`.
- **Interpretation:** Most pairs represent valid dual OSM representations (such as a `stop_position` on the street centerline paired with a nearby `bus_stop` / `platform` node, or opposing Metro platform/entrance nodes) rather than errors. Original OSM IDs are preserved untouched.

### 1.4 Feature Verification Metadata Separation (`v1.0.0` → `v1.1.0` Correction)
- **Previous Behavior:** `v1.0.0` emitted `"verification_status": "VERIFIED"` on all 445 extracted OSM features merely because the Overpass response parsed successfully.
- **Corrected Behavior:** Downloading a community-mapped OSM feature confirms extract presence and geometry, **not** independent physical identity verification. `osm_transit_features.csv` now separates three explicit metadata dimensions:
  - `source_extraction_status = EXTRACTED_VALID` (`445/445`)
  - `geographic_validity = IN_STUDY_AREA` (`445/445`, `0` outside bounds)
  - `identity_verification_status = OSM_COMMUNITY_UNVERIFIED` (`445/445`)

---

## 2. GTFS / Metro Candidate Matching (`osm_gtfs_metro_matches.csv`)

### 2.1 Targeted Corrections (`v1.0.0` → `v1.1.1`)
- **`v1.1.0` (`metro_stations`):** Fixed blanket `STRONG_NAME_AND_GEO_MATCH` claims when `metro_stations.csv` lacked coordinates. `match_metro_candidates` requires independent target coordinates (`<= 250.0 m`) to set `geo_verified=true` and `STRONG_NAME_AND_GEO_MATCH`; without independent coordinates, matches receive **`NAME_MATCH_GEO_UNVERIFIED`**.
- **`v1.1.1` (`gtfs_stops` geographic verification semantics):** Fixed `match_gtfs_bus_candidates` where the fallback `or same_name` branch previously set `geo_verified=true` even when `distance_m > BUS_STRONG_GEO_THRESHOLD_M` (`100.0 m`), which had inflated `geo_verified` on `4` name-only GTFS matches (`132.2 m–234.5 m`). Enforced independent evaluation of geographic proximity, name agreement, candidate ambiguity, and identity matching confidence:
  - Name match + distance `<= 100.0 m` (unambiguous) → `STRONG_NAME_AND_GEO_MATCH`, `geo_verified=true`
  - Name match + distance `> 100.0 m` → `POSSIBLE_MATCH_REQUIRES_REVIEW`, `geo_verified=false`
  - Different name + distance `<= 100.0 m` → `POSSIBLE_MATCH_REQUIRES_REVIEW`, `geo_verified=true`
  - Ambiguous multi-candidate match → `POSSIBLE_MATCH_REQUIRES_REVIEW`, `geo_verified` set strictly from distance threshold
  - Unmatched → `UNMATCHED`, `geo_verified=false` (blank `matched_id`/`matched_name`)
- **Semantics Distinction:** `geo_verified=true` indicates **only** that the configured proximity threshold was satisfied, **not** independent physical real-world verification (`identity_verification_status=OSM_COMMUNITY_UNVERIFIED`).

### 2.2 Updated Confidence & Geographic Verification Counts (`249` Candidate Evaluations)

| Target Dataset | Confidence Category | Count | `geo_verified = true` | `geo_verified = false` | Distance / Evidence Breakdown |
|---|---|---:|---:|---:|---|
| `metro_stations` (`53`) | `NAME_MATCH_GEO_UNVERIFIED` | **53** | 0 | 53 | Matched by exact name or documented alias; independent coordinates absent |
| `metro_stations` (`53`) | `STRONG_NAME_AND_GEO_MATCH` | **0** | 0 | 0 | Independent Metro coordinates unavailable |
| `gtfs_stops` (`196`) | `STRONG_NAME_AND_GEO_MATCH` | **59** | 59 | 0 | `distance_m <= 100.0 m`, unique name & coordinate agreement |
| `gtfs_stops` (`196`) | `POSSIBLE_MATCH_REQUIRES_REVIEW` | **93** | 89 | 4 | `89` within `100.0 m` (geo-only or ambiguous); `4` name matches `> 100.0 m` (`132.2–234.5 m`) with `geo_verified = false` |
| `gtfs_stops` (`196`) | `UNMATCHED` | **44** | 0 | 44 | No qualifying GTFS stop match within `250.0 m` |
| **Combined Total** | **All `249` Candidates** | **249** | **148** | **101** | **`148` GTFS-threshold satisfied (`0` Metro); `53` Metro name-only; `44` unmatched** |

---

## 3. OSM Walking-Network Graph (`osm_walking_nodes.csv`, `osm_walking_edges.csv`)

### 3.1 Scope Restriction
The walking network is extracted and processed **strictly** for calculating walking distances within journeys and between connecting public transport stops. It contains zero footpath-condition, surface-rating, accessibility-scoring, or civic-reporting attributes.

### 3.2 Geometry Validation & Highway Breakdown
| Metric | Value | Notes |
|---|---:|---|
| Raw OSM ways | 2,570 | Zero invalid ways skipped |
| Duplicate consecutive node refs removed | 0 | Clean node sequences |
| Zero-length segments skipped | 0 | All segments have positive length |
| Unique graph nodes | 14,526 | Preserved OSM node IDs |
| Undirected graph edges | 14,142 | Weighted by Haversine length (meters) |
| Connected components | 1,049 | Fragmented pedestrian subgraphs |
| Largest component node count | 708 | ~4.87% of total nodes |

Breakdown of the 2,570 OSM walking ways by `highway` tag:
- `footway`: 1,389
- `living_street`: 875
- `path`: 156
- `steps`: 127
- `pedestrian`: 23

---

## 4. Coverage Limitations & Provenance
1. **Arterial Street Exclusion:** As documented in Phase 1, the `ahmedabad_osm_walking.json` Overpass extract explicitly queried dedicated pedestrian tags (`footway`, `pedestrian`, `path`, `steps`, `living_street`) and omitted general arterial/residential streets (`primary`, `secondary`, `tertiary`, `residential`). Consequently, the walking graph fragments into 1,049 disconnected components (largest 708 nodes).
2. **Routing Interpretation:** A missing graph path between two nearby stops does **not** prove no pedestrian crossing or sidewalk exists in reality; it reflects extract scope limits.
3. **Attribution:** All outputs under `data/processed/osm/` carry `data_origin = openstreetmap` and `odbl_attribution = Map data (c) OpenStreetMap contributors, ODbL v1.0`.
