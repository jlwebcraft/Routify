# Routify — Commuter Product API Contract

**Date:** 2026-12-20  
**Base URL:** `http://127.0.0.1:8000` (same-origin localhost prototype; no CORS required)  
**Backward compatibility:** All existing request shapes and fields remain supported during transition. Zero unnecessary endpoints added.

---

## 1. Existing Endpoints Retained Unchanged

- `POST /api/auth/register`, `POST /api/auth/login`, `POST /api/auth/logout`
- `GET/PUT /api/profile`, `GET/PUT /api/preferences`
- `GET /api/stops`, `GET /api/stops/nearby`, `GET /api/routes` (incl. `?route_id=` stop sequence)
- `GET /api/locations/search?q=<text>&limit=<1..6>`
- `POST/PUT /api/admin/{stops,routes,timetables,fares}[/<id>]`, `POST /api/admin/users/provision-admin`

---

## 2. Minimal New Endpoints (2 total)

### 2.1 `GET /api/auth/session` *(Public — returns `200` always)*
Eliminates signed-out `401` console errors when the shared header checks login status.

```json
{
  "authenticated": true,
  "user": {
    "full_name": "Asha Patel",
    "email": "asha@example.com",
    "role": "commuter"
  }
}
```
When signed out: `{ "authenticated": false, "user": null }`. Never exposes `password_hash`, token digests, or CSRF secrets (CSRF continues to be issued on login/authenticated responses).

### 2.2 `GET /api/history/<journey_id>` *(Session required; RLS-enforced)*
Returns full structured details for **one owned saved journey** (`404` if not found or owned by another user), formatted with the exact same `legs[]` contract as `POST /api/journeys/plan` so `journey_view.js` is 100% reusable.

---

## 3. Extended Existing Endpoints

### 3.1 `GET /api/locations/search?q=<text>&limit=<1..6>` *(Existing — unchanged contract)*
- Explicit button/Enter trigger only (no autocomplete).
- `200`: `{ status: "AVAILABLE" | "NO_RESULTS", provider: "OSM Nominatim", attribution: "...", cached: bool, locations: [{ display_name, latitude, longitude, place_type, provenance, in_study_area }] }`.
- `422`: query `< 2` or `> 120` chars, invalid `limit`.
- `503`: `GEOCODING_UNAVAILABLE` (sanitized).

### 3.2 `POST /api/journeys/plan` *(Extended — Slice 1 Implemented, backward-compatible)*

**Request (location mode):**
```json
{
  "origin_location": { "latitude": 23.0146, "longitude": 72.5635, "label": "Paldi", "provenance": "osm_nominatim_geocoded" },
  "destination_location": { "latitude": 23.0373, "longitude": 72.5447, "label": "Gujarat University", "provenance": "osm_nominatim_geocoded" },
  "max_walk_m": 1000,
  "period_type": "ALL_DAY",
  "uses_smart_card": false,
  "max_transfers": 1
}
```
*(Stop-to-stop mode `{ origin_stop_id, destination_stop_id, ... }` continues to work identically.)*

**New structured fields added to each item in `recommendations[]` (max 4):**
```json
{
  "recommendation_category": "FASTEST",
  "recommendation_label": "Fastest",
  "recommendation_reason": "Shortest complete estimated journey time (108.5 min including walking and waits).",
  "also_qualifies_for": [],
  "also_qualifies_labels": [],
  "summary": {
    "total_duration_min": 108.5,
    "duration_label": "108.5 min (estimated)",
    "timing_status": "ESTIMATED",
    "total_walk_m": 1097,
    "total_walk_min": 14.6,
    "walk_label": "1.1 km walk (15 min)",
    "transfer_count": 1,
    "transfer_label": "1 transfer",
    "total_fare_inr": null,
    "fare_status": "UNAVAILABLE",
    "fare_label": "Fare unavailable",
    "route_badges": [
      { "mode_id": "AMTS", "route_code": "89/3" },
      { "mode_id": "BRTS", "route_code": "4U" }
    ],
    "departure_estimate": null,
    "arrival_estimate": null,
    "schedule_note": "Frequency-based estimate; live arrival times unavailable."
  },
  "legs": [
    {
      "leg_order": 1,
      "leg_type": "ACCESS_WALK",
      "from_label": "Ahmedabad Railway Station",
      "to_stop_name": "Kalupur Metro Station",
      "distance_m": 460.0,
      "duration_min": 6.13,
      "duration_status": "ESTIMATED",
      "walk_source_label": "Street walking route (4.5 km/h)",
      "provenance": "osm_valhalla_pedestrian"
    },
    {
      "leg_order": 2,
      "leg_type": "RIDE",
      "mode_id": "AMTS",
      "route_code": "89/3",
      "route_name": "...",
      "direction": "UP",
      "boarding_stop_name": "Kalupur Metro Station",
      "alighting_stop_name": "...",
      "stops_count": 14,
      "intermediate_stops": [
        { "stop_sequence": 2, "stop_name": "..." }
      ],
      "duration_min": 42.0,
      "distance_m": 9200.0,
      "wait_min": 12.5,
      "headway_minutes": 25.0,
      "service_window": { "first_departure": "06:00:00", "last_departure": "22:00:00", "is_estimated": true },
      "timing_label": "Scheduled segment · Est. wait 13 min",
      "fare_status": "UNAVAILABLE",
      "fare_inr": null
    },
    {
      "leg_order": 3,
      "leg_type": "TRANSFER",
      "transfer_stop_name": "...",
      "transfer_kind": "SAME_STOP",
      "transfer_walk_m": 0.0,
      "wait_min": 10.34,
      "instruction": "Transfer at the same stop to BRTS 4U",
      "timing_label": "Estimated boarding wait ~10 min"
    },
    {
      "leg_order": 4,
      "leg_type": "RIDE",
      "mode_id": "BRTS",
      "route_code": "4U",
      "route_name": "...",
      "direction": "UP",
      "boarding_stop_name": "...",
      "alighting_stop_name": "LD Engg. College",
      "stops_count": 7,
      "intermediate_stops": [],
      "duration_min": 29.0,
      "distance_m": 5100.0,
      "wait_min": 10.34,
      "headway_minutes": 20.68,
      "service_window": { "first_departure": "06:00:00", "last_departure": "22:30:00", "is_estimated": true },
      "timing_label": "Scheduled segment · Est. wait 10 min",
      "fare_status": "PROVISIONAL",
      "fare_inr": "10.00"
    },
    {
      "leg_order": 5,
      "leg_type": "EGRESS_WALK",
      "from_stop_name": "LD Engg. College",
      "to_label": "LD College of Engineering",
      "distance_m": 637.0,
      "duration_min": 8.49,
      "duration_status": "ESTIMATED",
      "walk_source_label": "Street walking route (4.5 km/h)",
      "provenance": "osm_valhalla_pedestrian"
    }
  ]
}
```

*(Note: existing top-level keys `boarding_stop_id`, `alighting_stop_id`, `route_ids`, `access_walk`, `egress_walk`, `transfer_walk_m`, `total_duration_min`, `fare_status`, `segments[]`, `composite_score`, `heuristic_stability_indicator`, `stability_label` are retained for backward compatibility; internal keys such as `_exact_total_duration_min` are never emitted. Raw DB IDs inside `legs[]` may be omitted from commuter display labels and kept only in `boarding_stop_id`/`alighting_stop_id` where persistence requires FK IDs.)*

### 3.3 `GET /api/history` *(Extended — backward-compatible)*
Adds `origin_stop_name`, `destination_stop_name`, `route_codes[]`, `modes[]`, `duration_available`, and `fare_label` via one batched stop/route lookup.

### 3.4 `GET /api/favourites` *(Extended — backward-compatible)*
Adds `origin_stop_name`, `destination_stop_name`, `route_code`, `route_name`, and `mode_id` via one batched stop/route lookup.

---

## 4. Data-Integrity Guarantees Enforced Across All Contracts

1. **No fabricated data:** `departure_estimate` / `arrival_estimate` remain `null` until exact stop-departure schedules exist in DB.
2. **Fare honesty:** `UNAVAILABLE` stays `null` + `"Fare unavailable"` (never `₹0`); `PROVISIONAL` stays distinct from `VERIFIED` and never wins `CHEAPEST`.
3. **Walking honesty:** Unavailable walks stay `null` + `"Walking route unavailable"` (never `0 m` or Haversine). Authoritative speed stays `4.5 km/h`.
4. **Precision:** `FASTEST` is chosen strictly from exact unrounded finite durations; display labels format independently.
5. **Security:** `POST /api/history` accepts only server-cached `{ plan_id, option_index }` or owned `{ journey_id }`; cross-user access strictly returns `404`.
