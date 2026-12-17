# Phase 1 OpenStreetMap (OSM) Audit — Routify

**Audit Date:** `2026-12-18` (UTC `2026-12-17T19:21Z`)  
**OSM Data Timestamp:** `2026-12-17T19:19:42Z`  
**Attribution File:** [ATTRIBUTION.md](../../data/external/ATTRIBUTION.md)

---

## 1. Endpoint Availability & Acquisition Method (Task E1 Hierarchy)

| Priority & Endpoint | Outcome | Action Taken |
|---|---|---|
| 1. `https://overpass-api.de/api/status` | `HTTP 502 Bad Gateway` | Skipped |
| 2. `https://overpass.kumi.systems/api/status` | `HTTP 500 Internal Server Error` | Skipped |
| 2b. `https://overpass.private.coffee/api/status` | `HTTP 500 Internal Server Error` | Skipped |
| 2c. `https://lz4.overpass-api.de/api/status` / `z.overpass-api.de` | Timeout / `502 Bad Gateway` | Skipped |
| 2d. `https://maps.mail.ru/osm/tools/overpass/` | `200` on status, `504 Gateway Time-out` on transit query | Skipped |
| **2e. `https://overpass.openstreetmap.fr/api/interpreter`** | **`200 OK` (48 slots available)** | **Succeeded** with two polite bounded exact-tag queries (3s spacing) |
| 3. BBBike (`download.bbbike.org/osm/bbbike/Ahmedabad/`) | `HTTP 404 Not Found` | Not needed |
| 5. Geofabrik `india-latest.osm.pbf` (`1.6 GB`) | Available (`200 OK`) | **Avoided** because bounded Overpass succeeded at `1.84 MB` total |

---

## 2. Dataset Sizes & Feature Counts

**Bounding Box:** `22.85,72.35,23.35,72.80` (Ahmedabad–Gandhinagar)

| Raw File (Git-Ignored) | Size (bytes) | SHA-256 | Elements | Feature Breakdown |
|---|---|---|---|---|
| `data/raw/osm/ahmedabad_osm_transit.json` | `120,883` | `fbf7f1c796ae8508aaca6411c487f1bea3348342316f3a014c00ea01d57639fe` | `445` | `highway=bus_stop`: `168`; `public_transport=platform`: `144`; `public_transport=stop_position`: `144`; `public_transport=station`: `94`; `railway=station`: `90`; `station=subway`: `53`; `railway=subway_entrance`: `10`; `railway=stop`: `123`; `railway=platform`: `24` |
| `data/raw/osm/ahmedabad_osm_walking.json` | `1,719,849` | `0a0f02c475c39e7d19485815c1bad6f91de020e3650265e71232856a34232140` | `2,570` ways (`14,526` nodes) | `footway`: `1,389`; `living_street`: `875`; `path`: `156`; `steps`: `127`; `pedestrian`: `23` |

---

## 3. Scope Compliance, Completeness & Limitations

- **Strict Scope Compliance:** `ahmedabad_osm_walking.json` contains way geometry (`lat`/`lon` nodes) and `highway` type tags **strictly** for calculating walking distances within a journey and between connecting public transport stops. No footpath condition, surface scoring, accessibility intelligence, or civic reporting attributes are extracted or modeled.
- **Walking-Network Completeness Caveat:** To avoid overloading public Overpass servers, general vehicular roads permitting pedestrians (`residential`, `tertiary`, `secondary`, `unclassified`) were **not** downloaded city-wide. Consequently:
  - Dedicated pedestrian/footway graph connectivity succeeded for **20/20** tested `AMTS ↔ BRTS` close pairs and **5/20** `AMTS ↔ Metro` close pairs, while **0/12** `BRTS ↔ Metro` pairs had connected dedicated `footway` ways linking station centroids within `150 m`.
  - Where dedicated OSM walking-way paths are disconnected, Routify uses a **Haversine fallback estimate** explicitly labeled `HAVERSINE_FALLBACK_ESTIMATE`—never misrepresented as measured walking-network distance.
- **Bus Stop Coverage:** OSM maps `168` `highway=bus_stop` and `144` platforms compared to `3,203` stops in `gtfs_compat.zip`, confirming GTFS is far more complete for AMTS/BRTS stops while OSM provides `53` geo-located `station=subway` Metro stations missing from GTFS!
- **Licence:** ODbL v1.0 (`© OpenStreetMap contributors`).
