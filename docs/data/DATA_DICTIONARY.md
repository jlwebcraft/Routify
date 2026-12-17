# Data Dictionary — Routify

This document defines the canonical schema, data types, mandatory rules, and validation constraints for cleaned (`data/processed/`) and synthetic (`data/synthetic/`) datasets prior to database loading.

---

## 1. `transport_operators.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `operator_id` | `VARCHAR(16)` | Canonical operator identifier | `OP_BRTS` | Yes | Primary key; matches `^OP_[A-Z0-9_]+$` |
| `operator_name` | `VARCHAR(120)` | Official full name | `Ahmedabad Janmarg Limited` | Yes | Non-empty, trimmed |
| `short_name` | `VARCHAR(32)` | Abbreviated label | `Janmarg` | Yes | Non-empty |
| `website_url` | `VARCHAR(255)` | Official portal URL | `https://www.ahmedabadbrts.org/` | No | Valid `http(s)://` URL if present |

---

## 2. `transport_modes.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `mode_id` | `VARCHAR(16)` | Mode identifier | `METRO` | Yes | Enum: `AMTS`, `BRTS`, `METRO` |
| `mode_name` | `VARCHAR(64)` | Human-readable mode name | `Ahmedabad Metro` | Yes | Non-empty |
| `avg_speed_kmph` | `DECIMAL(5,2)` | Deterministic average commercial speed | `32.00` | Yes | `5.0 <= avg_speed_kmph <= 80.0` |
| `base_reliability_score` | `DECIMAL(4,2)` | Baseline schedule reliability (0–100) | `92.00` | Yes | `0.0 <= score <= 100.0` |

---

## 3. `transport_stops.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `stop_id` | `VARCHAR(32)` | Canonical unique stop ID | `BRTS_RANIP` | Yes | Unique, matches `^(AMTS|BRTS|METRO)_[A-Z0-9_]+$` |
| `stop_name` | `VARCHAR(120)` | Standardized stop/station name | `Ranip Cross Road` | Yes | Non-empty, 2–120 chars |
| `mode_id` | `VARCHAR(16)` | Primary transit mode | `BRTS` | Yes | FK -> `transport_modes.mode_id` |
| `latitude` | `DECIMAL(9,6)` | WGS84 latitude | `23.073420` | Yes | `22.850000 <= latitude <= 23.350000` |
| `longitude` | `DECIMAL(9,6)` | WGS84 longitude | `72.571280` | Yes | `72.350000 <= longitude <= 72.800000` |
| `zone_code` | `VARCHAR(32)` | City zone or corridor area | `North-West` | No | Optional non-empty string |
| `is_interchange` | `BOOLEAN` | Multimodal transfer hub indicator | `true` | Yes | `true` or `false` |
| `data_origin` | `VARCHAR(24)` | Provenance classification | `openstreetmap` | Yes | Enum: `official`, `openstreetmap`, `manual_verified`, `synthetic` |

---

## 4. `transport_routes.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `route_id` | `VARCHAR(32)` | Canonical route identifier | `METRO_BLUE` | Yes | Unique, matches `^(AMTS|BRTS|METRO)_[A-Z0-9_]+$` |
| `operator_id` | `VARCHAR(16)` | Operating agency ID | `OP_GMRC` | Yes | FK -> `transport_operators.operator_id` |
| `mode_id` | `VARCHAR(16)` | Transport mode ID | `METRO` | Yes | FK -> `transport_modes.mode_id` |
| `route_code` | `VARCHAR(24)` | Official commuter-facing line/route code | `BLUE` | Yes | Non-empty |
| `route_name` | `VARCHAR(160)` | Full corridor label | `Thaltej Gam - Vastral Gam` | Yes | Non-empty |
| `origin_stop_id` | `VARCHAR(32)` | Starting terminal stop ID | `METRO_THALTEJ_GAM` | Yes | FK -> `transport_stops.stop_id` |
| `destination_stop_id` | `VARCHAR(32)` | Ending terminal stop ID | `METRO_VASTRAL_GAM` | Yes | FK -> `transport_stops.stop_id` |
| `is_active` | `BOOLEAN` | Operational flag | `true` | Yes | `true` or `false` |
| `data_origin` | `VARCHAR(24)` | Provenance classification | `manual_verified` | Yes | Enum: `official`, `openstreetmap`, `manual_verified`, `synthetic` |

---

## 5. `route_stops.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `route_id` | `VARCHAR(32)` | Parent route ID | `METRO_BLUE` | Yes | FK -> `transport_routes.route_id` |
| `direction` | `VARCHAR(8)` | Direction of travel | `UP` | Yes | Enum: `UP`, `DOWN` |
| `stop_sequence` | `INTEGER` | Ordered position along route | `1` | Yes | `>= 1`, contiguous per `(route_id, direction)` |
| `stop_id` | `VARCHAR(32)` | Stop identifier | `METRO_THALTEJ_GAM` | Yes | FK -> `transport_stops.stop_id` |
| `cumulative_distance_km` | `DECIMAL(7,3)` | Distance from route start (km) | `0.000` | Yes | `>= 0.0`, non-decreasing along `stop_sequence` |
| `avg_segment_minutes` | `DECIMAL(6,2)` | Travel time from previous stop | `2.50` | Yes | `0.00` for seq 1; `> 0` for seq `> 1` |

---

## 6. `timetables.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `timetable_id` | `VARCHAR(32)` | Unique schedule entry ID | `TT_METRO_BLUE_PEAK` | Yes | Unique primary key |
| `route_id` | `VARCHAR(32)` | Route reference | `METRO_BLUE` | Yes | FK -> `transport_routes.route_id` |
| `day_type` | `VARCHAR(16)` | Day applicability | `WEEKDAY` | Yes | Enum: `WEEKDAY`, `WEEKEND`, `DAILY` |
| `period_type` | `VARCHAR(16)` | Peak/off-peak window | `PEAK` | Yes | Enum: `PEAK`, `OFF_PEAK` |
| `first_departure` | `TIME` | First service departure (`HH:MM`) | `06:20` | Yes | Valid 24h time `HH:MM` |
| `last_departure` | `TIME` | Last service departure (`HH:MM`) | `22:00` | Yes | `last_departure > first_departure` |
| `headway_minutes` | `DECIMAL(5,2)` | Scheduled interval between vehicles | `8.00` | Yes | `1.0 <= headway_minutes <= 120.0` |
| `is_estimated` | `BOOLEAN` | Whether headway was filled from mode default | `false` | Yes | `true` or `false` |

---

## 7. `fare_rules.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `fare_rule_id` | `VARCHAR(32)` | Unique fare slab ID | `FARE_METRO_S1` | Yes | Unique primary key |
| `mode_id` | `VARCHAR(16)` | Applicable mode | `METRO` | Yes | FK -> `transport_modes.mode_id` |
| `metric_type` | `VARCHAR(16)` | Slab basis | `STATION_COUNT` | Yes | Enum: `STATION_COUNT`, `DISTANCE_KM`, `FLAT` |
| `min_value` | `DECIMAL(7,2)` | Lower inclusive bound | `1.00` | Yes | `>= 0` |
| `max_value` | `DECIMAL(7,2)` | Upper inclusive bound | `3.00` | Yes | `max_value >= min_value` |
| `base_fare_inr` | `DECIMAL(7,2)` | Standard single-journey fare (₹) | `5.00` | Yes | `>= 0` |
| `smart_card_discount_pct` | `DECIMAL(5,2)` | Discount percentage for smart card/NCMC | `10.00` | Yes | `0.00 <= pct <= 100.00` |
| `data_origin` | `VARCHAR(24)` | Provenance classification | `official` | Yes | Enum: `official`, `manual_verified`, `synthetic` |

---

## 8. `nearby_transfers.csv`

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `from_stop_id` | `VARCHAR(32)` | Origin stop for transfer | `BRTS_RANIP` | Yes | FK -> `transport_stops.stop_id` |
| `to_stop_id` | `VARCHAR(32)` | Target stop for transfer | `METRO_RANIP` | Yes | FK -> `transport_stops.stop_id`, `!= from_stop_id` |
| `walk_distance_m` | `DECIMAL(7,2)` | Estimated walking distance (meters) | `240.00` | Yes | `0 < walk_distance_m <= 1200.00` |
| `walk_duration_min` | `DECIMAL(5,2)` | Deterministic walk time at 4.5 km/h | `3.20` | Yes | `> 0` |
| `distance_method` | `VARCHAR(24)` | How distance was computed | `HAVERSINE_CIRCUITY` | Yes | Enum: `OSM_FOOTWAY`, `HAVERSINE_CIRCUITY`, `MANUAL_MEASURED` |

---

## 9. `synthetic_journey_history.csv` (`data/synthetic/`)

| Column Name | Data Type | Description | Example | Mandatory | Validation Rules |
|---|---|---|---|---|---|
| `synthetic_trip_id` | `VARCHAR(32)` | Synthetic trip identifier | `SYN_TRIP_0001` | Yes | Unique, starts with `SYN_` |
| `user_profile_type` | `VARCHAR(24)` | Persona category | `STUDENT` | Yes | Enum: `STUDENT`, `PROFESSIONAL`, `GENERAL` |
| `origin_stop_id` | `VARCHAR(32)` | Trip origin stop | `AMTS_LJU_SARKHEJ` | Yes | FK -> `transport_stops.stop_id` |
| `destination_stop_id` | `VARCHAR(32)` | Trip destination stop | `METRO_THALTEJ` | Yes | FK -> `transport_stops.stop_id` |
| `time_period` | `VARCHAR(16)` | Travel window | `PEAK` | Yes | Enum: `PEAK`, `OFF_PEAK` |
| `total_duration_min` | `DECIMAL(6,2)` | Computed total duration (min) | `42.50` | Yes | `> 0` |
| `total_fare_inr` | `DECIMAL(7,2)` | Computed fare (₹) | `25.00` | Yes | `>= 0` |
| `data_origin` | `VARCHAR(24)` | Explicit provenance flag | `synthetic` | Yes | Must equal `synthetic` |
