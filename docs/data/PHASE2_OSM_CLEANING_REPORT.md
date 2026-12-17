# Phase 2 OpenStreetMap (OSM) Cleaning Report

- **Phase:** Phase 2 — Data Cleaning and Preparation
- **Script:** `scripts/data/clean_osm.py` (v1.0.0)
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

---

## 2. GTFS / Metro Candidate Matching (`osm_gtfs_metro_matches.csv`)

OSM transit elements were screened against cleaned AMTS/AJL GTFS stops and operational Metro stations using geographic proximity and normalized name similarity. **No GTFS or Metro identifiers were invented or merged into OSM records.**

| Matching Confidence Category | Count | Interpretation |
|---|---:|---|
| `STRONG_NAME_AND_GEO_MATCH` | 108 | Strong geographic proximity and normalized name agreement |
| `POSSIBLE_MATCH_REQUIRES_REVIEW` | 92 | Geographic or partial name similarity requiring manual verification |
| `UNMATCHED` | 49 | No high-confidence GTFS/Metro counterpart within screening radius |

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
