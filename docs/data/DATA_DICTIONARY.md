# Data Dictionary — Routify

This document defines the canonical schema, data types, mandatory rules, and validation constraints for cleaned (`data/processed/`) and synthetic (`data/synthetic/`) datasets prior to database loading.

---

## 1. `source_records.csv` (Historical Source Provenance)

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `source_record_id` | `VARCHAR(32)` | Unique historical source snapshot ID | `SRC_GMRC_2026_12` | Yes | Primary key, non-empty |
| `source_id` | `VARCHAR(16)` | Register reference ID (`DS-01`..`DS-15`) | `DS-04` | Yes | Matches `^DS-\d{2}$` |
| `source_name` | `VARCHAR(160)` | Human-readable source label | `GMRC Official Ahmedabad Metro Portal` | Yes | Non-empty |
| `source_url` | `VARCHAR(255)` | Official URL or file origin | `https://www.gujaratmetrorail.com/ahmedabad/` | No | Valid URL or `internal` |
| `retrieved_at` | `DATE` | Date retrieved/verified (`YYYY-MM-DD`) | `2026-12-20` | Yes | Valid ISO date |
| `effective_date` | `DATE` | Operational effective date if published | `2026-10-01` | No | Valid ISO date if present |
| `checksum_sha256` | `CHAR(64)` | SHA-256 hash of raw file if applicable | `e3b0c442...` | No | 64 hex chars if present |
| `notes` | `TEXT` | Coverage, limitations, or revision notes | `Verified operational sections and fare table` | No | Free text |

---

## 2. `transport_operators.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `operator_id` | `VARCHAR(16)` | Canonical operator identifier | `OP_AJL` | Yes | Primary key; matches `^OP_[A-Z0-9_]+$` |
| `operator_name` | `VARCHAR(120)` | Official full name | `Ahmedabad Janmarg Limited` | Yes | Non-empty, trimmed |
| `short_name` | `VARCHAR(32)` | Abbreviated label | `Janmarg` | Yes | Non-empty |
| `website_url` | `VARCHAR(255)` | Official portal URL | `https://www.ahmedabadbrts.org/` | No | Valid `http(s)://` URL if present |

---

## 3. `transport_modes.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `mode_id` | `VARCHAR(16)` | Mode identifier | `METRO` | Yes | Enum: `AMTS`, `BRTS`, `METRO` |
| `mode_name` | `VARCHAR(64)` | Human-readable mode name | `Ahmedabad Metro` | Yes | Non-empty |
| `fallback_speed_kmph` | `DECIMAL(5,2)` | Fallback commercial speed used ONLY when timetable travel time is missing | `25.00` | Yes | `5.0 <= fallback_speed_kmph <= 80.0`; trips using this must set `is_estimated=true` |

> **Audit Note:** Arbitrary pre-assigned modal reliability scores (`base_reliability_score`) are intentionally excluded so no mode is assumed inherently more reliable without observed empirical data.

---

## 4. `transport_stops.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `stop_id` | `VARCHAR(32)` | Canonical unique stop ID | `BRTS_104` | Yes | Unique, matches `^(AMTS|BRTS|METRO)_[A-Z0-9_]+$` |
| `stop_name` | `VARCHAR(120)` | Standardized stop/station name | `Ranip Cross Road` | Yes | Non-empty, 2–120 chars |
| `mode_id` | `VARCHAR(16)` | Primary transit mode | `BRTS` | Yes | FK -> `transport_modes.mode_id` |
| `latitude` | `DECIMAL(9,6)` | WGS84 latitude | `23.073420` | Yes | `22.850000 <= latitude <= 23.350000` |
| `longitude` | `DECIMAL(9,6)` | WGS84 longitude | `72.571280` | Yes | `72.350000 <= longitude <= 72.800000` |
| `zone_code` | `VARCHAR(32)` | City zone or fare area | `BRTS_AREA_2` | No | Optional non-empty string |
| `is_interchange` | `BOOLEAN` | Multimodal transfer hub indicator | `true` | Yes | `true` or `false` |
| `data_origin` | `VARCHAR(24)` | Provenance classification | `gtfs_community` | Yes | Enum: `official`, `gtfs_community`, `openstreetmap`, `manual_verified`, `synthetic` |
| `source_record_id` | `VARCHAR(32)` | Historical source reference | `SRC_MDB3131_202610` | Yes | FK -> `source_records.source_record_id` |

---

## 5. `transport_routes.csv` (Supports Multiple Corridors, Sections & Revisions)

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `route_id` | `VARCHAR(40)` | Canonical route/section identifier | `METRO_CORRIDOR1_SEC1` | Yes | Unique, matches `^(AMTS|BRTS|METRO)_[A-Z0-9_]+$` |
| `operator_id` | `VARCHAR(16)` | Operating agency ID | `OP_GMRC` | Yes | FK -> `transport_operators.operator_id` |
| `mode_id` | `VARCHAR(16)` | Transport mode ID | `METRO` | Yes | FK -> `transport_modes.mode_id` |
| `route_code` | `VARCHAR(24)` | Official commuter-facing line/route code | `CORRIDOR_1` | Yes | Non-empty |
| `route_name` | `VARCHAR(160)` | Full route/corridor label | `Verified Corridor Name` | Yes | Non-empty |
| `corridor_name` | `VARCHAR(120)` | Corridor grouping (especially for Metro corridors) | `East-West Corridor` | No | Required for multi-section Metro routes |
| `operational_section` | `VARCHAR(120)` | Operational section identifier/name | `Section-1` | No | Supports phased Metro/bus sections |
| `origin_stop_id` | `VARCHAR(32)` | Starting terminal stop ID | `METRO_STOP_01` | Yes | FK -> `transport_stops.stop_id` |
| `destination_stop_id` | `VARCHAR(32)` | Ending terminal stop ID | `METRO_STOP_17` | Yes | FK -> `transport_stops.stop_id` |
| `is_active` | `BOOLEAN` | Operational flag | `true` | Yes | `true` or `false` |
| `effective_from` | `DATE` | Operational effective start date | `2026-10-01` | Yes | Valid ISO date |
| `effective_to` | `DATE` | Superseded/end date (`NULL` if current) | `NULL` | No | `effective_to >= effective_from` if present |
| `data_origin` | `VARCHAR(24)` | Provenance classification | `manual_verified` | Yes | Enum: `official`, `gtfs_community`, `openstreetmap`, `manual_verified`, `synthetic` |
| `source_record_id` | `VARCHAR(32)` | Historical source reference | `SRC_GMRC_2026_12` | Yes | FK -> `source_records.source_record_id` |

---

## 6. `route_stops.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `route_id` | `VARCHAR(40)` | Parent route/section ID | `BRTS_1D` | Yes | FK -> `transport_routes.route_id` |
| `direction` | `VARCHAR(8)` | Direction of travel | `UP` | Yes | Enum: `UP`, `DOWN` |
| `stop_sequence` | `INTEGER` | Ordered position along route | `1` | Yes | `>= 1`, contiguous per `(route_id, direction)` |
| `stop_id` | `VARCHAR(32)` | Stop identifier | `BRTS_104` | Yes | FK -> `transport_stops.stop_id` |
| `cumulative_distance_km` | `DECIMAL(7,3)` | Distance from route start (km) | `0.000` | Yes | `>= 0.0`, non-decreasing along `stop_sequence` |
| `scheduled_segment_minutes` | `DECIMAL(6,2)` | Scheduled travel time from previous stop | `2.50` | Yes | `0.00` for seq 1; `> 0` for seq `> 1` |
| `is_estimated` | `BOOLEAN` | Whether segment duration was fallback-estimated | `false` | Yes | `true` or `false` |

---

## 7. `timetables.csv` (Supports Timetable Variations & Revisions)

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `timetable_id` | `VARCHAR(40)` | Unique schedule entry ID | `TT_BRTS_1D_WK_PEAK` | Yes | Unique primary key |
| `route_id` | `VARCHAR(40)` | Route/section reference | `BRTS_1D` | Yes | FK -> `transport_routes.route_id` |
| `day_type` | `VARCHAR(16)` | Day applicability | `WEEKDAY` | Yes | Enum: `WEEKDAY`, `WEEKEND`, `HOLIDAY`, `DAILY` |
| `period_type` | `VARCHAR(16)` | Time-of-day window | `PEAK` | Yes | Enum: `PEAK`, `OFF_PEAK`, `ALL_DAY` |
| `first_departure` | `TIME` | First service departure (`HH:MM`) | `06:00` | Yes | Valid 24h time `HH:MM` |
| `last_departure` | `TIME` | Last service departure (`HH:MM`) | `22:30` | Yes | `last_departure > first_departure` |
| `headway_minutes` | `DECIMAL(5,2)` | Scheduled interval between vehicles | `10.00` | Yes | `1.0 <= headway_minutes <= 180.0` |
| `effective_from` | `DATE` | Timetable revision start date | `2026-10-01` | Yes | Valid ISO date |
| `effective_to` | `DATE` | Timetable revision end date (`NULL` if current) | `NULL` | No | `effective_to >= effective_from` if present |
| `is_estimated` | `BOOLEAN` | Whether headway was estimated due to missing split/data | `false` | Yes | `true` or `false` |
| `source_record_id` | `VARCHAR(32)` | Historical source reference | `SRC_MDB3131_202610` | Yes | FK -> `source_records.source_record_id` |

---

## 8. `fare_rules.csv` (Supports Mode Slabs, Zone Pairs & Fare Revisions)

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `fare_rule_id` | `VARCHAR(40)` | Unique fare rule ID | `FARE_BRTS_ZONE_01` | Yes | Unique primary key |
| `mode_id` | `VARCHAR(16)` | Applicable mode | `BRTS` | Yes | FK -> `transport_modes.mode_id` |
| `metric_type` | `VARCHAR(20)` | Pricing basis | `ZONE_PAIR` | Yes | Enum: `STATION_COUNT`, `DISTANCE_KM`, `ZONE_PAIR`, `FLAT` |
| `from_zone` | `VARCHAR(32)` | Origin fare area (for `ZONE_PAIR`) | `BRTS_AREA_1` | No | Required when `metric_type='ZONE_PAIR'` |
| `to_zone` | `VARCHAR(32)` | Destination fare area (for `ZONE_PAIR`) | `BRTS_AREA_2` | No | Required when `metric_type='ZONE_PAIR'` |
| `min_value` | `DECIMAL(7,2)` | Lower inclusive bound (for slab modes) | `0.00` | No | `>= 0` when slab-based |
| `max_value` | `DECIMAL(7,2)` | Upper inclusive bound (for slab modes) | `3.00` | No | `max_value >= min_value` when slab-based |
| `base_fare_inr` | `DECIMAL(7,2)` | Standard single-journey fare (₹) | `5.00` | Yes | `>= 0` |
| `smart_card_discount_pct` | `DECIMAL(5,2)` | Verified smart-card/NCMC discount (%) | `0.00` | Yes | `0.00 <= pct <= 100.00` |
| `effective_from` | `DATE` | Tariff revision start date | `2026-10-01` | Yes | Valid ISO date |
| `effective_to` | `DATE` | Tariff revision end date (`NULL` if current) | `NULL` | No | `effective_to >= effective_from` if present |
| `data_origin` | `VARCHAR(24)` | Provenance classification | `gtfs_community` | Yes | Enum: `official`, `gtfs_community`, `manual_verified`, `synthetic` |
| `source_record_id` | `VARCHAR(32)` | Historical source reference | `SRC_MDB3131_202610` | Yes | FK -> `source_records.source_record_id` |

---

## 9. `nearby_transfers.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `from_stop_id` | `VARCHAR(32)` | Origin stop for walking transfer | `BRTS_104` | Yes | FK -> `transport_stops.stop_id` |
| `to_stop_id` | `VARCHAR(32)` | Target stop for walking transfer | `AMTS_0421` | Yes | FK -> `transport_stops.stop_id`, `!= from_stop_id` |
| `walk_distance_m` | `DECIMAL(7,2)` | Estimated walking distance (meters) | `240.00` | Yes | `0 < walk_distance_m <= 1200.00` |
| `walk_duration_min` | `DECIMAL(5,2)` | Deterministic walk time at 4.5 km/h | `3.20` | Yes | `> 0` |
| `distance_method` | `VARCHAR(24)` | Distance calculation method | `OSM_FOOTWAY` | Yes | Enum: `OSM_FOOTWAY`, `HAVERSINE_CIRCUITY`, `MANUAL_MEASURED` |

> **Scope Rule:** `nearby_transfers.csv` represents walking distance and walking duration **only**—no footpath quality, condition, or accessibility rating columns may be added.

---

## 10. `synthetic_journey_history.csv` (`data/synthetic/`)

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `synthetic_trip_id` | `VARCHAR(32)` | Synthetic trip identifier | `SYN_TRIP_0001` | Yes | Unique, starts with `SYN_` |
| `preference_preset` | `VARCHAR(24)` | Non-demographic routing priority preset | `LOW_COST` | Yes | Enum: `BALANCED`, `LOW_COST`, `FASTEST`, `MIN_TRANSFER` |
| `origin_stop_id` | `VARCHAR(32)` | Trip origin stop | `AMTS_0101` | Yes | FK -> `transport_stops.stop_id` |
| `destination_stop_id` | `VARCHAR(32)` | Trip destination stop | `BRTS_104` | Yes | FK -> `transport_stops.stop_id` |
| `time_period` | `VARCHAR(16)` | Travel window | `PEAK` | Yes | Enum: `PEAK`, `OFF_PEAK` |
| `simulated_duration_min` | `DECIMAL(6,2)` | Simulated scenario duration (min) | `42.50` | Yes | `> 0` |
| `simulated_fare_inr` | `DECIMAL(7,2)` | Computed scenario fare (₹) | `20.00` | Yes | `>= 0` |
| `data_origin` | `VARCHAR(24)` | Explicit provenance flag | `synthetic` | Yes | Must equal `synthetic` |
