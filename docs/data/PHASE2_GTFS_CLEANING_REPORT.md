# Phase 2 GTFS Cleaning Report — Routify

**Script:** `scripts/data/clean_gtfs.py` (`v1.0.0`)  
**Primary Archive:** `data/raw/gtfs/gtfs_compat.zip` (`6,745,958` bytes, byte-identical to `mdb-3131-202610010020.zip`)  
**Secondary Audit Reference:** `data/raw/gtfs/gtfs.zip` (`4,635,908` bytes)  
**Origin / Status:** `data_origin = 'gtfs_community'`, `verification_status = 'PARTIALLY_VERIFIED'`

---

## 1. Raw vs. Processed Record Counts

| Entity | `gtfs.zip` (Orig) | `gtfs_compat.zip` (Raw) | Excluded (`GTSL`) | Processed Primary (`AMTS` + `AJL`) |
|---|---|---|---|---|
| **Agencies** | `3` | `3` | `1` (`GTSL`) | **`2`** (`AMTS`, `AJL`) |
| **Routes** | `978` | `639` | `16` | **`623`** (`AMTS`: `474`, `AJL`: `149`) |
| **Stops** | `3,235` | `3,203` | `74` | **`3,129`** (`32` omitted from `gtfs.zip` logged in `gtfs_variant_omitted_stops.csv`) |
| **Trips** | `14,323` | `14,323` | `216` | **`14,107`** |
| **Stop Times** | `646,854` | `646,471` | `4,130` | **`642,341`** |
| **Shapes** | `0` | `270,043` | N/A | **`242,332`** quarantined (`27,711` consecutive duplicates removed) |
| **BRTS Fare Leg Rules** | `108,870` | `108,870` | `0` | **`108,870`** (`22` fare products, `191` areas/stop_areas) |

---

## 2. Agency Isolation, Route & Stop Validation

- **GTSL Exclusion:** All `16` `GTSL` routes, `74` `GTSL_*` stops, `216` trips, and `4,130` `stop_times` were excluded from primary outputs and documented in `reports/excluded_gtsl_routes.csv` and `reports/excluded_gtsl_stops.csv`.
- **Routes:** `0` duplicate `route_id`s; `383` rows share an agency-internal `route_short_name` branching collision (logged in `reports/gtfs_route_collisions.csv` without altering source IDs).
- **Stops Geography (`3,129` primary stops):**
  - `CORE_AHMEDABAD`: **`2,506`**
  - `AHMEDABAD_PERI_URBAN`: **`623`**
  - `OUTSIDE_STUDY_AREA`: **`0`**
  - `GEOGRAPHIC_ANOMALY`: **`0`**
  - Review report (`gtfs_stops_review_report.csv`): **`146` rows** (`duplicate_stop_name` groups + `7` near-identical coordinate pairs `< 5 m`), all preserved cleanly.

---

## 3. Extended Service-Day Time & Trip Integrity

| Metric / Classification | Count | Handling |
|---|---|---|
| `VALID_STANDARD` (`00:00:00`–`23:59:59`) | **`640,382`** | Parsed to `0..86,399` sec |
| `VALID_EXTENDED_SERVICE_DAY` (`24:00:00`–`29:59:59`) | **`52`** | Parsed to `86,400..107,999` sec without wrapping |
| `SUSPICIOUS_INTERPRETABLE` (`30:00:00`–`47:59:59`, e.g. `43:51:00`) | **`1,242`** | Preserved & flagged `REQUIRES_REVIEW` in `gtfs_stop_times_anomalies.csv` |
| `INVALID_UNPARSEABLE` (`>= 48:00:00` or malformed/reversed) | **`665`** | `arrival_sec`/`departure_sec` left blank & logged in `gtfs_stop_times_anomalies.csv` |
| Broken `route`/`service`/`trip`/`stop` refs | **`0`** | Verified |
| Stop sequence or time-order violations | **`0`** | Verified |
| Implausible long trips (`> 4 hours`) | **`44`** | Logged in `gtfs_stop_times_anomalies.csv` |
| Trips with repeated stops (loop/turning info) | **`1,268`** | Noted as informational |

---

## 4. Calendar, Shapes, Fares & Licensing Limitations

- **Calendar (`gtfs_calendar_limitation.json`):** Single `1,2,3,4,5,6,7` row (`20260930`–`20270329`), `calendar_dates.txt` absent, `weekday_weekend_verified = false`.
- **Shapes (`quarantined_shapes.csv`):** All `14,107` trips have blank `shape_id`. All `860` shapes (`242,332` deduplicated points after removing `27,711` consecutive duplicates) are quarantined as `ORPHANED_NO_TRIP_LINK`.
- **GTFS Fares v2 (`gtfs_fares_audit.json`):** Applies to **AJL (BRTS) ONLY** (`22` Adult/Child products, `108,870` unique leg rules, `0` duplicates, `0` broken refs). **`2` of `193` AJL trip stops lack `stop_areas.txt` mappings:** `AMC_315` (`Soni ni Chali B`) and `AMC_388` (`Airport Circle`). AMTS fares remain **`UNAVAILABLE`**.
- **Unresolved Redistribution Licence:** `croyla/amd-gtfs` MIT licence covers software only; underlying municipal transit schedule redistribution licensing remains **unresolved** (hence processed GTFS CSVs remain Git-ignored).
