# Phase 1 GTFS Dataset Audit — Routify

**Audit Date:** `2026-12-18` (UTC `2026-12-17T19:16Z`)  
**Sources Audited:** `DS-01` (Mobility Database `mdb-3131`) & `DS-02` (`croyla/amd-gtfs`)

---

## 1. Acquired Raw Archives (`data/raw/gtfs/`, Immutable & Git-Ignored)

| File | Source URL | Size (bytes) | SHA-256 |
|---|---|---|---|
| `gtfs.zip` | `https://github.com/croyla/amd-gtfs/raw/main/gtfs.zip` | `4,635,908` | `abb4d451c51db0f583f60fe9db8fa90a1fc87273eef399b4acc621e918a71099` |
| `gtfs_compat.zip` | `https://github.com/croyla/amd-gtfs/raw/main/gtfs_compat.zip` | `6,745,958` | `b878a204b052a1b04604ef7677240b30a2180283abb3e5d0d246a07779bde72a` |
| `mdb-3131-202610010020.zip` | `https://files.mobilitydatabase.org/mdb-3131/mdb-3131-202610010020/mdb-3131-202610010020.zip` | `6,745,958` | `b878a204b052a1b04604ef7677240b30a2180283abb3e5d0d246a07779bde72a` |

- **Exact Equivalence Finding:** `gtfs_compat.zip` and `mdb-3131-202610010020.zip` are **100% byte-for-byte identical** (`sha256` match).
- **Feed Metadata (`feed_info.txt`):** `feed_publisher_name = BLRTransit`, `feed_publisher_url = https://blrtransit.com`, `feed_start_date = 20260930`, `feed_end_date = 20270329`. Repository pushed `2026-09-30T13:03:34Z`, updated `2026-10-14T10:32:01Z`.

---

## 2. File Inventory & Variant Comparison (`gtfs.zip` vs. `gtfs_compat.zip`)

| GTFS File | `gtfs.zip` (Original) | `gtfs_compat.zip` / `mdb-3131` | Key Difference |
|---|---|---|---|
| `agency.txt` | `3` | `3` | Identical (`AMTS`, `AJL`, `GTSL`) |
| `routes.txt` | `978` | `639` | `AMTS` merged from `813` directional routes (`(UP)`/`(DOWN)`) to `474` bidirectional routes; `AJL` (`149`) & `GTSL` (`16`) unchanged |
| `stops.txt` | `3,235` | `3,203` | `32` fewer stops in `gtfs_compat.zip` (`AMC`: `3,161` -> `3,129`; `GTSL`: `74` unchanged) |
| `trips.txt` | `14,323` | `14,323` | Same trip count (`direction_id`: `0`=`7,564`, `1`=`6,759`); `100%` have empty `shape_id` |
| `stop_times.txt` | `646,854` | `646,471` | `383` fewer rows in `gtfs_compat.zip` |
| `calendar.txt` | `1` | `1` | Single row (`service_id='1,2,3,4,5,6,7'`, all 7 days=`1`, `20260930`–`20270329`) |
| `calendar_dates.txt` | Not present | Not present | Missing in both |
| `shapes.txt` | Not present (`0`) | `270,043` pts (`860` shapes) | Present only in `gtfs_compat.zip`, but orphaned (`trips.txt` has blank `shape_id`) |
| `fare_attributes.txt` / `fare_rules.txt` | Not present | Not present | GTFS Fares v1 absent |
| `fare_products.txt` | `22` | `22` | GTFS Fares v2 (`BRTS_ADULT_*` and `BRTS_CHILD_*` only) |
| `fare_leg_rules.txt` | `108,870` | `108,870` | BRTS area-to-area fare matrix (`BRTS_AREA_1`..`191`) |
| `areas.txt` / `stop_areas.txt` | `191` / `191` | `191` / `191` | Maps `191` BRTS stops (prefixed `AMC_*`) to `BRTS_AREA_*` |
| `rider_categories.txt` | `2` | `2` | `BRTS_ADULT`, `BRTS_CHILD` |
| `feed_info.txt` | `1` | `1` | `BLRTransit`, `20260930`–`20270329` |

### Variant Comparison Findings
1. **Route Identifiers & Direction Merging:** `gtfs.zip` assigns separate `route_id`s per direction (e.g., `AMC_1790` = `101sh ... (DOWN)`, `AMC_1791` = `101sh ... (UP)`), whereas `gtfs_compat.zip` merges them under human-readable codes (`101sh`, `1D`, `103-1`) while retaining directional separation via `trips.direction_id` (`0` and `1`).
2. **Information Loss Check:** Merging in `gtfs_compat.zip` collapses `32` stops (`3,235` -> `3,203`) and `383` `stop_times` rows, and increases `route_short_name` sharing/branching (`182` short-name collisions in `gtfs.zip` vs `122` in `gtfs_compat.zip`). Neither archive links `shapes.txt` to `trips.txt`.
3. **Recommended Variant for Routify:** Use **`gtfs_compat.zip` (`mdb-3131`)** as Routify's primary structural baseline (because clean route codes + `direction_id` map naturally to `TransportRoutes` + `RouteStops(route_id, direction, stop_sequence)`), while retaining `gtfs.zip` in `data/raw/gtfs/` as an immutable audit reference for unmerged directional `route_id`s and the `32` omitted stops.

---

## 3. Structural Validation & Data-Quality Findings

| Check | Result (`gtfs_compat.zip`) | Finding / Impact |
|---|---|---|
| **Agencies** | `AMTS`, `AJL`, `GTSL` (`Asia/Kolkata`) | `AJL` URL uses `https://www.ahmedabadbrts.com` (official is `ahmedabadbrts.org`) |
| **Routes** | `639` total, `0` dup IDs, all `route_type=3` | `AMTS`: `474`, `AJL`: `149`, `GTSL`: `16` |
| **Stops** | `3,203` total, `0` dup IDs, `0` missing/zero coords | `68` duplicate `stop_name` strings; lat `22.82227–23.33343`, lon `72.26171–72.86472` |
| **Geographic Bounds Check** | **`87` stops outside `22.85–23.35 N, 72.35–72.80 E`** | Peri-urban AMTS termini (e.g., `AMC_9555` Nenpur `22.84957`, `AMC_6183` Dahegam `72.83081`, `AMC_9528` Haldharvas `72.86472`) + `174` stops at `lat >= 23.18` (Gandhinagar corridor). Phase 2 bounding box must widen to `22.80–23.36, 72.24–72.88` or tag peri-urban stops explicitly rather than blindly dropping them. |
| **Trips** | `14,323` trips, `0` dup IDs, `0` broken `route_id`/`service_id` | `14,323` (`100%`) have empty `shape_id`; `trips` use `direction_id` `0` and `1` cleanly. |
| **Stop Times** | `646,471` rows, `0` broken trip/stop refs, `0` missing times, `0` dup/non-monotonic sequences | **`3,917` rows have times `>= 24:00:00` reaching `43:51:00`** (e.g., `AMC_9336333`), indicating upstream clock-wrap data errors that Phase 2 must detect and quarantine/normalize! |
| **Calendar** | `1` row (`1,2,3,4,5,6,7`), no `calendar_dates.txt` | **Major limitation:** Single uniform daily service masks weekday vs. weekend/holiday schedule differences. |
| **Shapes** | `270,043` pts, `860` `shape_id`s, `0` invalid coords | `27,711` consecutive duplicate points; orphaned from `trips.txt`. |
| **Fares (GTFS v2)** | `22` products, `108,870` rules across `191` BRTS areas | Covers **BRTS (`AJL`) Adult & Child fares only**; `0` unmatched `area_id`/`stop_id` refs; **zero AMTS fares**; **zero Metro coverage**. |

---

## 4. Agency Isolation Decision (`AMTS`, `AJL`, `GTSL`)

- **`AJL` (149 routes) & `AMTS` (474 routes):** Retained for Routify's primary Ahmedabad public transport network (`623` bus routes), noting `AMTS` includes some AMC-operated peri-urban routes reaching Dahegam/Nenpur/Gandhinagar (`174` stops north of `23.18°N`).
- **`GTSL` (16 routes, `74` `GTSL_*` stops):** Covers Gandhinagar/Kalol/Mansa (`Chandkheda To Pathikashram`, `Kalol To Pathikashram`, `Mansa To Pathikashram`) and is explicitly flagged in `croyla/amd-gtfs` `README.md` as *"potentially obsolete"*. **Decision:** Exclude `GTSL` from Routify's primary Ahmedabad bus network in Phase 2 (quarantine/isolate into supplementary/excluded log rather than mixing potentially obsolete Gandhinagar municipal bus times into Ahmedabad commuter comparisons).

---

## 5. Licensing Verification & Unresolved Uncertainty

- **`croyla/amd-gtfs` Repository Licence:** `MIT License` (`Copyright (c) 2026 Aayush Rai`), explicitly licensing **"the Software"** (code/packaging).
- **Underlying Transit Data Licence (Unresolved):** Neither `croyla/amd-gtfs` nor `mdb-3131` provides an official municipal open-data licence declaration from AMTS, AJL, or GTSL authorizing commercial/unrestricted redistribution of the scraped timetable/fare records.
- **Documentation Decision:** Routify uses these datasets strictly for academic research/demonstration at LJU with attribution to `croyla/amd-gtfs` (MIT), `BLRTransit` / Mobility Database (`mdb-3131`), and municipal operators, while explicitly documenting underlying transit-data redistribution licensing as **unresolved**.

---

## 6. Operational Caveat

Structural GTFS validity (`0` broken foreign keys) does **not** constitute operational verification. Because `amts.co.in` was unreachable and `ahmedabadbrts.org:8081` timed out during Phase 1, GTFS route/schedule currency remains **community-sourced (`PARTIALLY_VERIFIED` operationally)** rather than officially certified.
