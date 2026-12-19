# Database Normalization Proof & ER Design — Routify

**Project:** Routify — Ahmedabad Multimodal Public Transport Journey Intelligence Platform  
**Database Name:** `routify_db`  
**Selected DBMS:** PostgreSQL 18.4 (`x86_64-windows`)  
**Python Driver:** `psycopg[binary]==3.3.10` (DB-API 2.0, zero ORM)  
**Scope:** Formal relational design covering all 16 approved tables (1NF → 2NF → 3NF → BCNF).

---

## 1. Database Objectives and Scope

The `routify_db` relational database stores:
1. Authenticated commuter/admin accounts and non-demographic preference configurations (`Users`, `UserPreferences`).
2. Provenance-tracked transport network data across AMTS, BRTS (AJL), and Ahmedabad Metro (GMRC) (`SourceRecords`, `TransportOperators`, `TransportModes`, `TransportStops`, `TransportRoutes`, `RouteStops`, `Timetables`, `FareRules`).
3. Multimodal journey plans, segment breakdowns, history, favourites, and derived analytics (`Journeys`, `JourneySegments`, `JourneyHistory`, `FavouriteRoutes`, `JourneyAnalytics`).
4. Immutable-by-policy administrative and data-change audit trails (`TransportAuditLog`).

**Explicit Exclusions:** Zero `commuter_type` or demographic segmentation columns; zero `base_reliability_score` modal-superiority assumptions; zero civic/community reporting, footpath-condition, or accessibility-scoring entities.

---

## 2. DBMS Selection and Version

- **Selected Engine:** PostgreSQL **18.4** (`PostgreSQL 18.4 on x86_64-windows, compiled by msvc-19.44.35227, 64-bit`).
- **Operational Verification:** Service `postgresql-x64-18` running (`Automatic`), `127.0.0.1:5432`, `scram-sha-256` auth verified via `psql.exe` (`PostgreSQL 18.4`).
- **Why Not MySQL:** MySQL/MariaDB is not installed on the local workstation.
- **SQL Capability Fit:** Native `CHECK` constraints (enforced), `PL/pgSQL` procedures/functions/triggers, `SAVEPOINT` & transactional DDL, `JSONB` audit payloads (stored as structured `TEXT`/JSON), and fine-grained `GRANT`/`REVOKE` role hierarchy.

---

## 3. Entity Identification (16 Approved Relations)

1. `Users` — Registered commuter and administrator accounts.
2. `UserPreferences` — Per-user journey preference weights and walk limit (1:1 with `Users`).
3. `SourceRecords` — Immutable provenance snapshots linking data rows to Phase 1/2 source files.
4. `TransportOperators` — Transit operating agencies (`AMTS`, `AJL`, `GMRC`).
5. `TransportModes` — Transit modes (`AMTS`, `BRTS`, `METRO`) with fallback speed metadata.
6. `TransportStops` — Stops/stations across modes with optional WGS84 coordinates.
7. `TransportRoutes` — Routes, Metro corridors, operational sections, and effective-date revisions.
8. `RouteStops` — Ordered sequence of stops per `(route_id, direction, stop_sequence)`.
9. `Timetables` — Route-level daily/period schedules and headway metadata.
10. `FareRules` — Zone-pair, distance/station-count slab, and flat fare rules with rider category and revision dates.
11. `Journeys` — Planned/saved multimodal journeys and aggregate metrics.
12. `JourneySegments` — Ordered atomic `WALK` and `TRANSIT` legs of a journey.
13. `JourneyHistory` — User-to-journey selection log with timestamp and provenance tag.
14. `FavouriteRoutes` — Saved user route/OD pairs preventing duplicates.
15. `JourneyAnalytics` — Route-level statistical aggregates strictly keyed by `measurement_type`.
16. `TransportAuditLog` — Audit trail for route/fare mutations and admin provisioning.

---

## 4. Entity Attributes, Data Types & Domain Constraints

| Table | Key Attributes & PostgreSQL Types |
|---|---|
| `Users` | `user_id BIGSERIAL`, `full_name VARCHAR(120)`, `email VARCHAR(255)`, `password_hash VARCHAR(255)`, `role VARCHAR(16)`, `is_active BOOLEAN`, `created_at TIMESTAMPTZ` |
| `UserPreferences` | `preference_id BIGSERIAL`, `user_id BIGINT`, `weight_duration/cost/walking/transfers/stability NUMERIC(4,3)`, `max_walk_distance_m NUMERIC(6,2)`, `uses_smart_card BOOLEAN`, `updated_at TIMESTAMPTZ` |
| `SourceRecords` | `source_record_id VARCHAR(40)`, `source_id VARCHAR(16)`, `source_name VARCHAR(160)`, `source_url VARCHAR(512)`, `retrieved_at DATE`, `effective_date DATE NULL`, `checksum_sha256 CHAR(64) NULL`, `data_origin VARCHAR(24)`, `verification_status VARCHAR(24)`, `notes TEXT NULL` |
| `TransportOperators` | `operator_id VARCHAR(16)`, `operator_name VARCHAR(120)`, `short_name VARCHAR(32)`, `website_url VARCHAR(255) NULL` |
| `TransportModes` | `mode_id VARCHAR(16)`, `mode_name VARCHAR(64)`, `fallback_speed_kmph NUMERIC(5,2)` |
| `TransportStops` | `stop_id VARCHAR(40)`, `stop_name VARCHAR(160)`, `mode_id VARCHAR(16)`, `latitude NUMERIC(9,6) NULL`, `longitude NUMERIC(9,6) NULL`, `zone_code VARCHAR(32) NULL`, `is_interchange BOOLEAN`, `data_origin VARCHAR(24)`, `source_record_id VARCHAR(40)` |
| `TransportRoutes` | `route_id VARCHAR(48)`, `operator_id VARCHAR(16)`, `mode_id VARCHAR(16)`, `route_code VARCHAR(32)`, `route_name VARCHAR(200)`, `corridor_name VARCHAR(120) NULL`, `operational_section VARCHAR(120) NULL`, `origin_stop_id VARCHAR(40)`, `destination_stop_id VARCHAR(40)`, `is_active BOOLEAN`, `effective_from DATE`, `effective_to DATE NULL`, `data_origin VARCHAR(24)`, `source_record_id VARCHAR(40)` |
| `RouteStops` | `route_id VARCHAR(48)`, `direction VARCHAR(8)`, `stop_sequence INTEGER`, `stop_id VARCHAR(40)`, `cumulative_distance_km NUMERIC(7,3) NULL`, `scheduled_segment_minutes NUMERIC(6,2) NULL`, `is_estimated BOOLEAN` |
| `Timetables` | `timetable_id VARCHAR(64)`, `route_id VARCHAR(48)`, `day_type VARCHAR(16)`, `period_type VARCHAR(16)`, `first_departure TIME NULL`, `last_departure TIME NULL`, `headway_minutes NUMERIC(6,2) NULL`, `effective_from DATE`, `effective_to DATE NULL`, `is_estimated BOOLEAN`, `source_record_id VARCHAR(40)` |
| `FareRules` | `fare_rule_id VARCHAR(80)`, `mode_id VARCHAR(16)`, `rider_category VARCHAR(24)`, `metric_type VARCHAR(20)`, `from_zone VARCHAR(40) NULL`, `to_zone VARCHAR(40) NULL`, `min_value NUMERIC(7,2) NULL`, `max_value NUMERIC(7,2) NULL`, `base_fare_inr NUMERIC(8,2)`, `smart_card_discount_pct NUMERIC(5,2)`, `effective_from DATE`, `effective_to DATE NULL`, `review_status VARCHAR(24)`, `data_origin VARCHAR(24)`, `source_record_id VARCHAR(40)` |
| `Journeys` | `journey_id BIGSERIAL`, `user_id BIGINT NULL`, `origin_stop_id VARCHAR(40)`, `destination_stop_id VARCHAR(40)`, `period_type VARCHAR(16)`, `total_duration_min NUMERIC(7,2)`, `total_walk_m NUMERIC(8,2)`, `total_wait_min NUMERIC(7,2)`, `transfer_count INTEGER`, `total_fare_inr NUMERIC(8,2) NULL`, `composite_score NUMERIC(5,2)`, `heuristic_stability_indicator NUMERIC(5,2)`, `stability_basis VARCHAR(48)`, `created_at TIMESTAMPTZ` |
| `JourneySegments` | `segment_id BIGSERIAL`, `journey_id BIGINT`, `segment_order INTEGER`, `segment_type VARCHAR(16)`, `route_id VARCHAR(48) NULL`, `from_stop_id VARCHAR(40)`, `to_stop_id VARCHAR(40)`, `duration_min NUMERIC(7,2)`, `distance_m NUMERIC(8,2)`, `wait_min NUMERIC(7,2)`, `fare_inr NUMERIC(8,2) NULL`, `duration_basis VARCHAR(24)` |
| `JourneyHistory` | `history_id BIGSERIAL`, `user_id BIGINT`, `journey_id BIGINT`, `viewed_or_selected_at TIMESTAMPTZ`, `trip_frequency_per_month INTEGER`, `data_origin VARCHAR(24)` |
| `FavouriteRoutes` | `favourite_id BIGSERIAL`, `user_id BIGINT`, `route_id VARCHAR(48) NULL`, `origin_stop_id VARCHAR(40)`, `destination_stop_id VARCHAR(40)`, `label_name VARCHAR(100)`, `created_at TIMESTAMPTZ` |
| `JourneyAnalytics` | `analytics_id BIGSERIAL`, `route_id VARCHAR(48)`, `period_type VARCHAR(16)`, `measurement_type VARCHAR(24)`, `avg_duration_min NUMERIC(7,2)`, `median_duration_min NUMERIC(7,2)`, `std_dev_duration_min NUMERIC(7,2)`, `avg_wait_min NUMERIC(7,2) NULL`, `heuristic_stability_indicator NUMERIC(5,2)`, `empirical_reliability_score NUMERIC(5,2) NULL`, `computed_at TIMESTAMPTZ`, `data_origin VARCHAR(24)` |
| `TransportAuditLog` | `audit_id BIGSERIAL`, `table_name VARCHAR(64)`, `record_id VARCHAR(80)`, `action_type VARCHAR(24)`, `changed_by VARCHAR(120)`, `changed_at TIMESTAMPTZ`, `old_summary TEXT NULL`, `new_summary TEXT NULL` |

---

## 5. Primary Keys and Candidate Keys

| Table | Primary Key | Other Candidate Keys (UNIQUE) |
|---|---|---|
| `Users` | `{user_id}` | `{email}` |
| `UserPreferences` | `{preference_id}` | `{user_id}` (enforces 1:1) |
| `SourceRecords` | `{source_record_id}` | — |
| `TransportOperators` | `{operator_id}` | `{operator_name}` |
| `TransportModes` | `{mode_id}` | `{mode_name}` |
| `TransportStops` | `{stop_id}` | — (stop names/coords can legitimately repeat across modes/directions) |
| `TransportRoutes` | `{route_id}` | — (`route_code` collides across branches/revisions, e.g. `383` GTFS collision rows) |
| `RouteStops` | `{route_id, direction, stop_sequence}` | — (loop routes may revisit the same `stop_id`) |
| `Timetables` | `{timetable_id}` | `{route_id, day_type, period_type, effective_from}` |
| `FareRules` | `{fare_rule_id}` | Composite uniqueness by `(mode_id, rider_category, metric_type, from_zone, to_zone, effective_from)` via partial unique index |
| `Journeys` | `{journey_id}` | — |
| `JourneySegments` | `{segment_id}` | `{journey_id, segment_order}` |
| `JourneyHistory` | `{history_id}` | — (same user may repeat same journey over time) |
| `FavouriteRoutes` | `{favourite_id}` | `{user_id, origin_stop_id, destination_stop_id, label_name}` |
| `JourneyAnalytics` | `{analytics_id}` | `{route_id, period_type, measurement_type, data_origin}` |
| `TransportAuditLog` | `{audit_id}` | — (append-only event history) |

---

## 6. Foreign-Key Relationships

- `UserPreferences.user_id → Users.user_id` (`ON DELETE CASCADE`)
- `TransportStops.mode_id → TransportModes.mode_id` (`ON DELETE RESTRICT`)
- `TransportStops.source_record_id → SourceRecords.source_record_id` (`ON DELETE RESTRICT`)
- `TransportRoutes.operator_id → TransportOperators.operator_id` (`ON DELETE RESTRICT`)
- `TransportRoutes.mode_id → TransportModes.mode_id` (`ON DELETE RESTRICT`)
- `TransportRoutes.{origin_stop_id, destination_stop_id} → TransportStops.stop_id` (`ON DELETE RESTRICT`)
- `TransportRoutes.source_record_id → SourceRecords.source_record_id` (`ON DELETE RESTRICT`)
- `RouteStops.route_id → TransportRoutes.route_id` (`ON DELETE CASCADE`)
- `RouteStops.stop_id → TransportStops.stop_id` (`ON DELETE RESTRICT`)
- `Timetables.route_id → TransportRoutes.route_id` (`ON DELETE CASCADE`)
- `Timetables.source_record_id → SourceRecords.source_record_id` (`ON DELETE RESTRICT`)
- `FareRules.mode_id → TransportModes.mode_id` (`ON DELETE RESTRICT`)
- `FareRules.source_record_id → SourceRecords.source_record_id` (`ON DELETE RESTRICT`)
- `Journeys.user_id → Users.user_id` (`ON DELETE SET NULL`)
- `Journeys.{origin_stop_id, destination_stop_id} → TransportStops.stop_id` (`ON DELETE RESTRICT`)
- `JourneySegments.journey_id → Journeys.journey_id` (`ON DELETE CASCADE`)
- `JourneySegments.route_id → TransportRoutes.route_id` (`ON DELETE RESTRICT`)
- `JourneySegments.{from_stop_id, to_stop_id} → TransportStops.stop_id` (`ON DELETE RESTRICT`)
- `JourneyHistory.user_id → Users.user_id` (`ON DELETE CASCADE`)
- `JourneyHistory.journey_id → Journeys.journey_id` (`ON DELETE CASCADE`)
- `FavouriteRoutes.user_id → Users.user_id` (`ON DELETE CASCADE`)
- `FavouriteRoutes.route_id → TransportRoutes.route_id` (`ON DELETE SET NULL`)
- `FavouriteRoutes.{origin_stop_id, destination_stop_id} → TransportStops.stop_id` (`ON DELETE RESTRICT`)
- `JourneyAnalytics.route_id → TransportRoutes.route_id` (`ON DELETE CASCADE`)

---

## 7. Functional Dependency Analysis

Let $K$ denote the primary key and $C$ additional candidate keys. Non-trivial functional dependencies (FDs):

1. `Users`: `{user_id} → {full_name, email, password_hash, role, is_active, created_at}`; `{email} → {user_id, full_name, password_hash, role, is_active, created_at}`.
2. `UserPreferences`: `{preference_id} → {user_id, weights..., max_walk_distance_m, uses_smart_card, updated_at}`; `{user_id} → {preference_id, ...}`.
3. `SourceRecords`: `{source_record_id} → {source_id, source_name, source_url, retrieved_at, effective_date, checksum_sha256, data_origin, verification_status, notes}`. *(Deliberate note on `source_id → source_name` discussed in Section 11/16.)*
4. `TransportOperators`: `{operator_id} → {operator_name, short_name, website_url}`; `{operator_name} → {operator_id, short_name, website_url}`.
5. `TransportModes`: `{mode_id} → {mode_name, fallback_speed_kmph}`; `{mode_name} → {mode_id, fallback_speed_kmph}`.
6. `TransportStops`: `{stop_id} → {stop_name, mode_id, latitude, longitude, zone_code, is_interchange, data_origin, source_record_id}`.
7. `TransportRoutes`: `{route_id} → {operator_id, mode_id, route_code, route_name, corridor_name, operational_section, origin_stop_id, destination_stop_id, is_active, effective_from, effective_to, data_origin, source_record_id}`.
8. `RouteStops`: `{route_id, direction, stop_sequence} → {stop_id, cumulative_distance_km, scheduled_segment_minutes, is_estimated}`.
9. `Timetables`: `{timetable_id} → {route_id, day_type, period_type, first_departure, last_departure, headway_minutes, effective_from, effective_to, is_estimated, source_record_id}`; `{route_id, day_type, period_type, effective_from} → {timetable_id, ...}`.
10. `FareRules`: `{fare_rule_id} → {mode_id, rider_category, metric_type, from_zone, to_zone, min_value, max_value, base_fare_inr, smart_card_discount_pct, effective_from, effective_to, review_status, data_origin, source_record_id}`.
11. `Journeys`: `{journey_id} → {user_id, origin_stop_id, destination_stop_id, period_type, total_duration_min, total_walk_m, total_wait_min, transfer_count, total_fare_inr, composite_score, heuristic_stability_indicator, stability_basis, created_at}`. *(Note: cached aggregates derivable from `JourneySegments` are explained in Section 16.)*
12. `JourneySegments`: `{segment_id} → {journey_id, segment_order, segment_type, route_id, from_stop_id, to_stop_id, duration_min, distance_m, wait_min, fare_inr, duration_basis}`; `{journey_id, segment_order} → {segment_id, ...}`.
13. `JourneyHistory`: `{history_id} → {user_id, journey_id, viewed_or_selected_at, trip_frequency_per_month, data_origin}`.
14. `FavouriteRoutes`: `{favourite_id} → {user_id, route_id, origin_stop_id, destination_stop_id, label_name, created_at}`; `{user_id, origin_stop_id, destination_stop_id, label_name} → {favourite_id, route_id, created_at}`.
15. `JourneyAnalytics`: `{analytics_id} → {route_id, period_type, measurement_type, avg_duration_min, median_duration_min, std_dev_duration_min, avg_wait_min, heuristic_stability_indicator, empirical_reliability_score, computed_at, data_origin}`; `{route_id, period_type, measurement_type, data_origin} → {analytics_id, ...}`.
16. `TransportAuditLog`: `{audit_id} → {table_name, record_id, action_type, changed_by, changed_at, old_summary, new_summary}`.

---

## 8. First Normal Form (1NF)

Every relation uses **atomic, single-valued domains** and a defined primary key with no repeating groups:
- Instead of storing comma-separated stops inside `TransportRoutes`, ordered stops are decomposed into `RouteStops`.
- Instead of storing arrays of legs or JSON blobs inside `Journeys`, legs are decomposed into `JourneySegments`.
- **Exception / Deliberate Choice:** `UserPreferences` stores scalar numeric weights (`weight_duration`, etc.) rather than a comma-separated `preferred_modes` string; `TransportAuditLog` stores `old_summary`/`new_summary` as serialized audit snapshots (text), which are append-only historical payloads not queried as relational attributes.

---

## 9. Second Normal Form (2NF)

A relation is in 2NF iff it is in 1NF and no non-prime attribute is partially dependent on a proper subset of any candidate key.
- Single-attribute PK tables (`Users`, `UserPreferences`, `SourceRecords`, `TransportOperators`, `TransportModes`, `TransportStops`, `TransportRoutes`, `Timetables`, `FareRules`, `Journeys`, `JourneySegments`, `JourneyHistory`, `FavouriteRoutes`, `JourneyAnalytics`, `TransportAuditLog`) automatically satisfy 2NF against their single-attribute keys; checking composite candidate keys:
  - In `Timetables`, `{route_id, day_type, period_type, effective_from}` has no proper subset determining `first_departure`, `last_departure`, or `headway_minutes`.
  - In `JourneySegments`, neither `{journey_id}` nor `{segment_order}` alone determines segment stops or durations.
  - In `FavouriteRoutes`, no proper subset of `{user_id, origin_stop_id, destination_stop_id, label_name}` uniquely determines `route_id` or `created_at`.
  - In `JourneyAnalytics`, `{route_id, period_type, measurement_type, data_origin}` is minimal for all statistical metrics.
- In composite-PK **`RouteStops(route_id, direction, stop_sequence)`**: attributes that depended only on `stop_id` (`stop_name`, `latitude`, `longitude`, `mode_id`) were decomposed into `TransportStops`; attributes that depended only on `route_id` (`route_code`, `operator_id`) reside in `TransportRoutes`. Every remaining non-prime attribute (`stop_id`, `cumulative_distance_km`, `scheduled_segment_minutes`, `is_estimated`) depends on the **entire** composite key `{route_id, direction, stop_sequence}`.
- **Result:** All 16 relations satisfy **2NF**.

---

## 10. Third Normal Form (3NF)

A relation is in 3NF iff for every non-trivial FD $X \to A$, either $X$ is a superkey or $A$ is a prime attribute.
- `operator_id → operator_name, short_name, website_url` is eliminated from `TransportRoutes` by decomposition into `TransportOperators`.
- `mode_id → mode_name, fallback_speed_kmph` is eliminated from `TransportStops`, `TransportRoutes`, and `FareRules` by decomposition into `TransportModes`.
- `source_record_id → source_url, retrieved_at, checksum_sha256` is eliminated from all transport tables via `SourceRecords`.
- **Transparent Note on `SourceRecords`:** Within `SourceRecords`, `source_id` (`DS-01`..`DS-15`) functionally determines the catalog label across snapshots of the same logical register entry (`source_id → source_name` in strict theory when unmodified), representing a deliberate 3NF/BCNF exception to stay strictly within the approved 16-table schema rather than introducing a 17th `DataSourceCatalog` table. See Section 16.
- **Result:** 15 of 16 tables strictly satisfy **3NF**; `SourceRecords` carries one documented, low-volume catalog-label exception (13 rows).

---

## 11. Boyce-Codd Normal Form (BCNF)

A relation is in BCNF iff for every non-trivial FD $X \to Y$, $X$ is a superkey.

| Relation | Every Determinant a Superkey? | Status |
|---|---|---|
| `Users` | `{user_id}`, `{email}` are both superkeys | **BCNF** |
| `UserPreferences` | `{preference_id}`, `{user_id}` are both superkeys | **BCNF** |
| `SourceRecords` | `{source_record_id}` is superkey; `source_id` may co-determine catalog metadata in snapshots | **Justified Exception (within 16-table cap)** |
| `TransportOperators` | `{operator_id}`, `{operator_name}` are superkeys | **BCNF** |
| `TransportModes` | `{mode_id}`, `{mode_name}` are superkeys | **BCNF** |
| `TransportStops` | `{stop_id}` is superkey (`stop_name` is non-unique across modes/bays) | **BCNF** |
| `TransportRoutes` | `{route_id}` is superkey (`route_code` collides across branches/revisions) | **BCNF** |
| `RouteStops` | `{route_id, direction, stop_sequence}` is superkey (loop routes may repeat `stop_id`) | **BCNF** |
| `Timetables` | `{timetable_id}` and `{route_id, day_type, period_type, effective_from}` are superkeys | **BCNF** |
| `FareRules` | `{fare_rule_id}` and zone-pair composite unique index are superkeys | **BCNF** |
| `Journeys` | `{journey_id}` is superkey (aggregates noted as materialized snapshot cache) | **BCNF (with snapshot note)** |
| `JourneySegments` | `{segment_id}` and `{journey_id, segment_order}` are superkeys | **BCNF** |
| `JourneyHistory` | `{history_id}` is superkey | **BCNF** |
| `FavouriteRoutes` | `{favourite_id}` and `{user_id, origin_stop_id, destination_stop_id, label_name}` are superkeys | **BCNF** |
| `JourneyAnalytics` | `{analytics_id}` and `{route_id, period_type, measurement_type, data_origin}` are superkeys | **BCNF** |
| `TransportAuditLog` | `{audit_id}` is superkey | **BCNF** |

---

## 12. Lossless-Join and Dependency Preservation

- **Lossless-Join Property:** Every decomposition splits an attribute set $R$ into $R_1$ and $R_2$ such that $R_1 \cap R_2$ is a **candidate/primary key** of at least one side (Heath's Theorem). Examples:
  - `TransportRoutes ⋈_{operator_id} TransportOperators`: `operator_id` is PK of `TransportOperators`.
  - `RouteStops ⋈_{stop_id} TransportStops`: `stop_id` is PK of `TransportStops`.
  - `TransportRoutes ⋈_{source_record_id} SourceRecords`: `source_record_id` is PK of `SourceRecords`.
  - `JourneySegments ⋈_{journey_id} Journeys`: `journey_id` is PK of `Journeys`.
  Therefore, reconstructing joined views yields **zero spurious tuples**.
- **Dependency Preservation:** All single-table FDs remain enforceable directly on their owning table via `PRIMARY KEY`, `UNIQUE`, and `CHECK` constraints without cross-table joins. Cross-table referential integrity is enforced declaratively via `FOREIGN KEY` constraints.

---

## 13. Final Relational Schema (Summary)

Refer to [`database/01_schema.sql`](../../database/01_schema.sql) for the authoritative executable PostgreSQL 18.4 DDL matching all 16 tables listed in Section 4.

---

## 14. Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    Users ||--o| UserPreferences : configures
    Users ||--o{ Journeys : plans
    Users ||--o{ JourneyHistory : logs
    Users ||--o{ FavouriteRoutes : saves

    SourceRecords ||--o{ TransportStops : documents
    SourceRecords ||--o{ TransportRoutes : documents
    SourceRecords ||--o{ Timetables : documents
    SourceRecords ||--o{ FareRules : documents

    TransportOperators ||--o{ TransportRoutes : operates
    TransportModes ||--o{ TransportStops : classifies
    TransportModes ||--o{ TransportRoutes : serves
    TransportModes ||--o{ FareRules : prices

    TransportRoutes ||--o{ RouteStops : sequences
    TransportStops ||--o{ RouteStops : appears_in
    TransportStops ||--o{ TransportRoutes : "origin/dest"
    TransportRoutes ||--o{ Timetables : schedules
    TransportRoutes ||--o{ JourneyAnalytics : summarizes
    TransportRoutes ||--o{ JourneySegments : used_in
    TransportRoutes ||--o{ FavouriteRoutes : bookmarked_in

    Journeys ||--o{ JourneySegments : comprises
    Journeys ||--o{ JourneyHistory : recorded_in
    TransportStops ||--o{ Journeys : "origin/dest"
    TransportStops ||--o{ JourneySegments : "from/to"
    TransportStops ||--o{ FavouriteRoutes : "origin/dest"

    TransportAuditLog {
        BIGSERIAL audit_id PK
        VARCHAR table_name
        VARCHAR record_id
        VARCHAR action_type
        VARCHAR changed_by
        TIMESTAMPTZ changed_at
    }
```

---

## 15. Important Design Decisions

1. **Nullable Paired Coordinates (`TransportStops`):** Because GMRC's official portal baseline (`metro_stations.csv`) provides no lat/lon coordinates, `latitude` and `longitude` are nullable with a paired `CHECK` constraint enforcing either both `NULL` or both within the widened Ahmedabad–Gandhinagar bounds (`22.80–23.36 N, 72.24–72.88 E`).
2. **`rider_category` on `FareRules`:** Phase 2 verified that BRTS GTFS Fares v2 mixes `ADULT`, `CHILD`, and `LUGGAGE` products. Adding `rider_category` prevents child or luggage tariffs from contaminating adult single-journey fare calculations.
3. **Nullable `total_fare_inr` / `fare_inr`:** Official AMTS fares remain unavailable. Allowing `NULL` (never silently substituting `0.00`) preserves honesty when a fare rule is missing.
4. **Strict Separation of `WALK` vs. `TRANSIT` Legs (`JourneySegments`):** A `CHECK` constraint requires `route_id IS NULL` for `WALK` segments and `route_id IS NOT NULL` for `TRANSIT` segments.
5. **No `commuter_type` / No `base_reliability_score`:** User roles remain strictly `commuter` or `admin`; transport modes carry no assumed superiority scores.

---

## 16. Known Limitations and Deliberate Compromises

1. **`SourceRecords` Catalog Label:** Keeping `source_id` and `source_name` inside `SourceRecords` avoids creating a 17th `DataSourceCatalog` table while tracking only ~13 provenance rows.
2. **Materialized Journey Totals (`Journeys`):** Storing `total_duration_min`, `total_walk_m`, `total_wait_min`, `transfer_count`, and `total_fare_inr` alongside `JourneySegments` is a deliberate controlled redundancy for historical snapshot immutability (so historical comparisons remain intact even if future tariff revisions alter live `FareRules`) and fast dashboard queries, written atomically via `sp_record_journey_with_segments`.
3. **No Artificial `PEAK`/`OFF_PEAK` GTFS Splits:** Because the Phase 2 GTFS calendar contains only one uniform daily row (`1,2,3,4,5,6,7`), `Timetables` stores `day_type = 'DAILY'`, `period_type = 'ALL_DAY'` with `is_estimated = TRUE` for derived headways.
4. **Single-Start Metro Fares:** Only verified GMRC line-start cumulative token fares (`LINE-1..4`) are seeded into `FareRules` with `review_status = 'REQUIRES_REVIEW'`; intermediate non-terminal station-pair fares are not invented.
