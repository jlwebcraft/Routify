# OpenStreetMap Attribution & Licensing — Routify

**Required Attribution:**  
> Map and geographical transit/walking-network data © OpenStreetMap contributors, available under the **Open Database License (ODbL v1.0)** (`https://www.openstreetmap.org/copyright`).

---

## 1. Extraction Metadata

| Field | Value |
|---|---|
| **Retrieval Date (UTC)** | `2026-12-17T19:21:16Z` (`2026-12-18 00:51 IST`) |
| **OSM Data Timestamp (`osm3s`)** | `2026-12-17T19:19:42Z` |
| **Query Endpoint Used** | `https://overpass.openstreetmap.fr/api/interpreter` (Overpass API France instance) |
| **Fallback Endpoints Tested (Unavailable)** | `overpass-api.de` (`502 Bad Gateway`), `overpass.kumi.systems` (`500 Internal Server Error`), `overpass.private.coffee` (`500 Internal Server Error`), `lz4.overpass-api.de` (timed out), `z.overpass-api.de` (`502`), `maps.mail.ru` (`504 Gateway Time-out` / timed out) |
| **Geofabrik 1.6 GB India PBF** | Avoided (`india-latest.osm.pbf` was not downloaded because bounded Overpass extraction succeeded at `1.84 MB` total) |
| **Geographic Bounding Box** | `south=22.85, west=72.35, north=23.35, east=72.80` (Ahmedabad–Gandhinagar region) |
| **Extraction Method** | Two bounded Overpass QL queries (`out center tags;` for transit features; `out body geom;` for walking-network ways) |

---

## 2. Acquired Raw OSM Files (Git-Ignored)

1. `data/raw/osm/ahmedabad_osm_transit.json` (`120,883` bytes, SHA-256: `fbf7f1c796ae8508aaca6411c487f1bea3348342316f3a014c00ea01d57639fe`)
2. `data/raw/osm/ahmedabad_osm_walking.json` (`1,719,849` bytes, SHA-256: `0a0f02c475c39e7d19485815c1bad6f91de020e3650265e71232856a34232140`)

---

## 3. ODbL v1.0 & Redistribution Obligations

- **Licence:** Open Database License (**ODbL v1.0**) — individual contents/geometry licensed under DbCL v1.0; cartographic representations under CC BY-SA 2.0 where applicable.
- **Permitted Use:** Copy, distribute, transmit, and adapt the data for academic and non-commercial/commercial analytical use with explicit attribution to **OpenStreetMap contributors**.
- **Share-Alike Obligation:** Any publicly distributed modified or derived database constructed directly from OSM data must remain licensed under ODbL v1.0 (or a compatible licence).
- **Routify Scope Constraint:** OSM walking-network geometry is used **strictly** to calculate walking distances within a journey and between connecting public transport stops—never for footpath condition monitoring, pedestrian infrastructure scoring, or accessibility intelligence.
