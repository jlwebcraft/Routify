# Location-Based Journey Planning, Pedestrian Routing & Recommendations Design

**Date:** 2026-12-20  
**Scope:** Bounded post-completion enhancement (`main`). Original 14-phase `roadmap.md` remains frozen.

---

## 1. Existing-System Audit Findings

Before implementation, the repository was audited:

| Area | Finding |
|---|---|
| Origin/destination selection | `planner.html` + `planner.js` required selecting canonical `TransportStop` IDs directly from `<select>` dropdowns. |
| Walking distances | Zero (`0 m`) in stop-to-stop HTTP API responses; cross-stop walking `TransferEdges` table does not exist in PostgreSQL. |
| Local OSM data | `data/processed/osm/osm_walking_nodes.csv` (`14,526` nodes) and `osm_walking_edges.csv` (`14,142` edges) exist, but exclude arterial roads and split into **1,049 disconnected components** (largest component: `708` nodes). |
| Validated interchanges | `data/processed/interchange/validated_interchanges.csv` has 15 rows: **4** `VALIDATED_NETWORK_PATH` (`routing_eligible=true`), **5** `REQUIRES_REVIEW` (`false`), **6** `HAVERSINE_FALLBACK_ESTIMATE` (`false`). |
| Candidate cap | `POST /api/journeys/plan` returned up to `13+` raw rows (`alternatives`), including superficial variations across adjacent stops. |
| Reusable Phase 6 engines | `JourneyPlanner`, `JourneyScorer`, `PreferenceWeights`, `calculate_walking_duration(4.5 km/h)`, `calculate_stability_indicator()`, `StopDirectory._haversine_m()` were reused verbatim without duplicating scoring/stability formulas. |

---

## 2. External Providers, Policies & Empirical Probe Findings

| Capability | Chosen Provider | Policy / Rate Limit / Key Finding | Attribution |
|---|---|---|---|
| **Geocoding** | **OpenStreetMap Nominatim** (`https://nominatim.openstreetmap.org/search`) | Proxied server-side via `GET /api/locations/search`. Explicit button click ONLY (**no search-as-you-type autocomplete**). Global ≥ `1.05 s` minimum interval, custom `User-Agent`, bounded to Ahmedabad–Gandhinagar (`22.80–23.36°N`, `72.24–72.88°E`), in-memory LRU cache (`256` entries, `3600 s` TTL). | `© OpenStreetMap contributors, ODbL v1.0` |
| **Interactive map** | **Leaflet `1.9.4`** (CDN with SHA-256 SRI) + **OSM raster tiles** (`tile.openstreetmap.org/{z}/{x}/{y}.png`) | Static HTML `Referrer-Policy` adjusted from `same-origin` to `strict-origin-when-cross-origin` so tile servers receive a valid `Referer` origin per OSM Tile Usage Policy. API JSON stays `same-origin`. | `© OpenStreetMap contributors, ODbL v1.0` |
| **Pedestrian routing (primary)** | **Valhalla FOSSGIS** (`https://valhalla1.openstreetmap.de/sources_to_targets`, `costing="pedestrian"`) | Probed live (`Paldi → Gujarat University`): Valhalla returned `3.967 km` / `2886.5 s` (`4.95 km/h` real pedestrian speed). *By contrast, `router.project-osrm.org/route/v1/foot/` returned `3.966 km` / `290.2 s` (`49.2 km/h` car speed!) and was explicitly rejected.* Uses `X-Client-Id: routify-academic-prototype`, rate-limit ≥ `1.0 s`, rounded-coord cache (`512` entries). Walking **duration** is computed strictly via Routify's `calculate_walking_duration(distance_m, 4.5 km/h)`. | `© OpenStreetMap contributors, ODbL v1.0` |
| **Pedestrian routing (fallback)** | **Local OSM footway graph** (`src/routify/engine/pedestrian.py`: `LocalOsmWalkingGraph`) | Pure-Python Dijkstra on `osm_walking_nodes.csv` / `osm_walking_edges.csv` (`≤ 150 m` snap radius, connected components only). **Never falls back to Haversine.** | `© OpenStreetMap contributors, ODbL v1.0` |
| **Unavailable fallback** | Explicit `UNAVAILABLE` | If neither Valhalla nor local OSM establishes a connected path: `distance_m=None`, `duration_min=None`, `provenance="pedestrian_path_unavailable"`. Never `0 m`. | — |

---

## 3. Data Provenance Classifications

- **User location provenance:** `user_selected_coordinates`, `map_selected`, `browser_geolocation`, `osm_nominatim_geocoded` (kept strictly distinct from canonical `TransportStop` IDs).
- **Pedestrian walk provenance:**
  - `osm_valhalla_pedestrian` — network distance from Valhalla OSM pedestrian matrix; duration computed strictly as `(distance_km / 4.5) * 60` (`duration_method: "routify_distance_over_speed_4_5_kmph"`). Raw provider duration is kept strictly as informational metadata (`provider_time_min_info_only`) and never enters journey totals. Example: `3.967 km` → `52.89 min` at `4.5 km/h` (Valhalla raw `2886.5 s` / `48.11 min` is not used).
  - `osm_local_footway_network` — network distance from bundled local OSM footway Dijkstra; duration at `4.5 km/h`.
  - `pedestrian_path_unavailable` — no connected path established (`distance_m=None`, `duration_min=None`).
  - `same_stop_no_walk` — canonical stop-to-stop boarding/transfer where no street walk occurs (`0 m`).
- **Walk split & double-counting guard:** Location-mode responses expose separate `access_walk`, `transfer_walk_m`/`transfer_walk_min` (`0.0` for same-stop transfers), and `egress_walk` alongside `total_walk_min` and `walking_duration_formula`. Unrounded `access_min + egress_min` is added to `total_duration_min` exactly once.
- **Fare statuses:** `VERIFIED`, `PROVISIONAL`, `UNAVAILABLE` preserved unchanged.

---

## 4. API Changes (Backward-Compatible, Zero DB Migrations)

### New Endpoint: `GET /api/locations/search?q=<text>&limit=<1..6>`
- Validates `q` (`2–120` chars) and `limit` (`1–6`).
- Returns `{ status, provider, attribution, cached, locations: [{ display_name, latitude, longitude, place_type, provenance, in_study_area }] }`.
- Returns `422` on invalid input and `503 GEOCODING_UNAVAILABLE` if Nominatim cannot be reached.

### Extended Endpoint: `POST /api/journeys/plan`
- **Location mode** (when `origin_location` / `destination_location` provided):
  - Rejects missing/invalid/non-finite/bool/string/out-of-study-area coordinates and identical points (`< 15 m`).
  - Accepts `max_walk_m` (`50–3000`, default `1000`).
  - Pre-filters up to `5` diverse candidate stops per end via Haversine (`max_walk_m * 1.15`), then resolves genuine pedestrian distances via `PedestrianRouter`.
  - Evaluates eligible boarding×alighting pairs (up to `4×4`, skipping identical stops) via existing direct + bounded same-stop `1`-transfer queries.
  - Prepends `ACCESS` and appends `EGRESS` `WALK` segments; augments `total_duration_min` with access+egress walk minutes only when transit duration is complete.
  - Returns `input_mode: "LOCATION"`, `origin_location`, `destination_location`, `walk_routing_summary`, `recommendations` (max 4), `alternatives` (mirrors `recommendations`), `total_candidates_evaluated`, and `omitted_categories`.
- **Stop-to-stop mode** (existing payload `origin_stop_id`, `destination_stop_id`):
  - 100% backward compatible: preserves `alternatives` for existing callers/tests and adds `input_mode: "STOPS"`, `recommendations` (max 4), `total_candidates_evaluated`, and `omitted_categories`.

### Database Changes
- **None.** Existing PostgreSQL schema, RLS policies, and procedures are completely unchanged. Saving history continues to store canonical `boarding_stop_id → alighting_stop_id` endpoints to preserve FK integrity.

---

## 5. Recommendation Selection Logic (`src/routify/engine/recommendations.py`)

Returns **at most 4 genuinely distinct, truthfully categorized** recommendations:

1. **`BEST_OVERALL`** — Highest Phase 6 `JourneyScorer` composite score (with access/egress walking included in location mode; Phase 6 stability formula unchanged).
2. **`FASTEST`** — Strictly lowest **complete** total duration (omitted if no candidate has complete timing).
3. **`CHEAPEST`** — Strictly lowest **`VERIFIED`** INR fare (omitted if no candidate has a strictly `VERIFIED` fare; `PROVISIONAL` and `UNAVAILABLE` fares never participate).
4. **`FEWEST_TRANSFERS`** — Lowest `transfer_count` (ties broken by complete duration, composite score, deterministic route identity).

**Deduplication:** Equivalent `(route_ids, modes, transfer_stops)` identities are collapsed first (keeping the highest-scoring boarding/alighting stop pair), preventing superficial adjacent-stop variations from appearing as separate recommendations. Multi-category winners display once with `also_qualifies_for` / `also_qualifies_labels`. Ties prefer unselected distinct routes.

---

## 6. Known Limitations

1. Public Nominatim and FOSSGIS Valhalla instances are best-effort community infrastructure with ~1 req/s fair-use limits (not SLA-backed production services; self-hosting recommended for public traffic).
2. Local OSM footway fallback is heavily fragmented (`1,049` components) because arterial roads are excluded; when offline, many location pairs honestly return `UNAVAILABLE`.
3. `AMTS` fares remain `UNAVAILABLE`, `BRTS` fares remain `PROVISIONAL`, and `METRO` lacks DB timetables (`0`) and station coordinates (`0/54`), so `CHEAPEST` is honestly omitted on real Ahmedabad queries until strictly `VERIFIED` fares are loaded.
4. Maximum `1` same-stop transfer on canonical shared `stop_id`s; cross-stop walking transfers are limited to the `4` approved Phase 2 OSM paths (`load_validated_interchanges()`), of which only `AMC_1222 → AMC_235` has both endpoints in `TransportStops` (not yet loaded as a DB `TransferEdges` table).
5. Ride-hailing providers are excluded (see `docs/analysis/RIDE_HAILING_API_FEASIBILITY.md`).
