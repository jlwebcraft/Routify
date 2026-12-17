# Phase 2 GTFS Cleaning Report — Routify

**Script:** `scripts/data/clean_gtfs.py` (`v1.1.0`)  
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

## 3. Extended Service-Day Time & Trip-Level Contextual Integrity

### 3.1 Targeted Correction (`v1.0.0` → `v1.1.0`)
- **Previous Behavior:** `v1.0.0` applied arbitrary hour thresholds at `30:00:00` and `48:00:00`, marking `1,242` rows (`30h–47h59m`) as `SUSPICIOUS_INTERPRETABLE` and rejecting `665` syntactically valid rows (`>= 48:00:00`, up to `71:xx:xx`) as `INVALID_UNPARSEABLE` with blank `arrival_sec`/`departure_sec`, which masked multi-day trip span durations on trips reaching `>= 48h`.
- **Corrected Behavior:** `parse_gtfs_time_seconds` strictly enforces GTFS syntax (`^(\d+):([0-5]\d):([0-5]\d)$`) with **no arbitrary hour limits**, converting every valid `H:MM:SS`/`HH:MM:SS` string into exact integer seconds without midnight wrapping and classifying rows cleanly into **syntax class** (`VALID_STANDARD` vs `VALID_EXTENDED_SERVICE_DAY` vs `INVALID_SYNTAX`). Contextual plausibility is evaluated separately by `assess_trip_timing_context` at trip level (sequence monotonicity, dwell/stop chronology, and elapsed duration `> 4 hours`), preserving original strings and parsed seconds for every extended-hour row.

### 3.2 Updated Time & Trip-Context Counts (`642,341` Primary Rows)

| Dimension | Category | Count | Rationale / Handling |
|---|---|---:|---|
| **Syntax** | `VALID_STANDARD` (`00:00:00`–`23:59:59`) | **640,382** | Standard same-day seconds (`0..86,399`) |
| **Syntax** | `VALID_EXTENDED_SERVICE_DAY` (`>= 24:00:00`) | **1,959** | Valid GTFS extended syntax (incl. `>= 30h` and `>= 48h`, `0` discarded) |
| **Syntax** | `INVALID_SYNTAX` (empty/malformed/neg/`>=60`m/s) | **0** | Zero syntax defects in `gtfs_compat.zip` primary trips |
| **Trip Context** | `CONTEXT_NORMAL` | **636,472** | Coherent sequence, chronology, and elapsed span (`<= 4h`), incl. normal overnight trips ending `24:00:00` |
| **Trip Context** | `CONTEXT_SUSPICIOUS_DURATION` (`79` trips) | **5,869** | Trip elapsed span `> 14,400 s` (`4 hours`, e.g., `18:10:00` → `44:20:00`), now fully exposed without `>=48h` masking |
| **Trip Context** | `CONTEXT_CHRONOLOGY_INCONSISTENT` / `SEQUENCE_ERROR` | **0** | Zero negative dwell/stop regressions or sequence errors |
| **Info** | Trips with repeated stops (loop/turning info) | **1,268** | Preserved as informational |

---

## 4. Calendar, Shapes, Fares & Licensing Limitations

- **Calendar (`gtfs_calendar_limitation.json`):** Single `1,2,3,4,5,6,7` row (`20260930`–`20270329`), `calendar_dates.txt` absent, `weekday_weekend_verified = false`.
- **Shapes (`quarantined_shapes.csv`):** All `14,107` trips have blank `shape_id`. All `860` shapes (`242,332` deduplicated points after removing `27,711` consecutive duplicates) are quarantined as `ORPHANED_NO_TRIP_LINK`.
- **GTFS Fares v2 (`gtfs_fares_audit.json`):** Applies to **AJL (BRTS) ONLY** (`22` Adult/Child products, `108,870` unique leg rules, `0` duplicates, `0` broken refs). **`2` of `193` AJL trip stops lack `stop_areas.txt` mappings:** `AMC_315` (`Soni ni Chali B`) and `AMC_388` (`Airport Circle`). AMTS fares remain **`UNAVAILABLE`**.
- **Unresolved Redistribution Licence:** `croyla/amd-gtfs` MIT licence covers software only; underlying municipal transit schedule redistribution licensing remains **unresolved** (hence processed GTFS CSVs remain Git-ignored).
