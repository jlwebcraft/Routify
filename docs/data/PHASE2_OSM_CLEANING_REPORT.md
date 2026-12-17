# Phase 2 OpenStreetMap (OSM) Cleaning Report

- **Phase:** Phase 2 — Data Cleaning and Preparation
- **Script:** `scripts/data/clean_osm.py` (v1.1.0)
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

### 2.1 Targeted Correction (`v1.0.0` → `v1.1.0`)
- **Previous Behavior:** `v1.0.0` matched Metro OSM `METRO_STATION` features via normalized names and substring fallback and assigned `STRONG_NAME_AND_GEO_MATCH` with blank `distance_m`, even though GMRC's `metro_stations.csv` contains zero station coordinates.
- **Corrected Behavior:** `match_metro_candidates` uses strict `norm_name` + documented explicit alias rules (`METRO_EXPLICIT_ALIASES`, zero unsafe substring guesses), requires independent target coordinates to perform Haversine verification against `METRO_GEO_THRESHOLD_M = 250.0 m`, detects ambiguous/duplicate candidate matches (`POSSIBLE_MATCH_REQUIRES_REVIEW`), and assigns **`NAME_MATCH_GEO_UNVERIFIED`** whenever independent target coordinates are absent. `match_gtfs_bus_candidates` evaluates real GTFS stop coordinates against `BUS_STRONG_GEO_THRESHOLD_M = 100.0 m` (search radius `250.0 m`) and checks multi-stop ambiguity. **No station coordinates or identifiers are fabricated.**

### 2.2 Updated Confidence Counts (`249` Candidate Evaluations)

| Target Dataset | Confidence Category | Count | Geographic Evidence (`geo_verified`) |
|---|---|---:|---|
| `metro_stations` (`53` OSM features) | `NAME_MATCH_GEO_UNVERIFIED` | **53** | `false` (`metro_stations.csv` has no coordinates; all `53` matched by exact name or documented alias) |
| `metro_stations` (`53` OSM features) | `STRONG_NAME_AND_GEO_MATCH` | **0** | Independent Metro coordinates unavailable |
| `gtfs_stops` (`196` OSM features) | `STRONG_NAME_AND_GEO_MATCH` | **59** | `true` (`distance_m <= 100.0 m`, unique name & coordinate agreement) |
| `gtfs_stops` (`196` OSM features) | `POSSIBLE_MATCH_REQUIRES_REVIEW` | **93** | `true` (geo-only, name-only, or multi-stop ambiguity within `250.0 m`) |
| `gtfs_stops` (`196` OSM features) | `UNMATCHED` | **44** | `false` (no matching GTFS stop within `250.0 m` + name check) |
| **All Targets Combined (`249`)** | **Geographically Verified (`geo_verified = true`)** | **152** | `59` strong GTFS + `93` reviewable GTFS candidates |
| **All Targets Combined (`249`)** | **Name-Only / Geo-Unverified (`geo_verified = false`)** | **53** | Metro name/alias matches awaiting independent coordinate verification |
| **All Targets Combined (`249`)** | **Unmatched (`UNMATCHED`)** | **44** | Bus/platform OSM features without qualifying GTFS match |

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
