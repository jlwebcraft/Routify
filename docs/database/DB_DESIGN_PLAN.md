# Database Design & Implementation Plan — Routify

**Target DBMS:** PostgreSQL or MySQL (final engine verified and locked in Phase 3 based on local installation)  
**Scope:** Relational Database Design, Normalization (1NF–BCNF), Advanced SQL, Transactions & Access Control

---

## 1. Entity-Relationship Overview (Mermaid)

```mermaid
erDiagram
    Users ||--|| UserPreferences : configures
    Users ||--o{ Journeys : plans
    Users ||--o{ JourneyHistory : records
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
    TransportRoutes ||--o{ Timetables : schedules
    Journeys ||--o{ JourneySegments : comprises
    Journeys ||--o{ JourneyHistory : logged_in
    TransportRoutes ||--o{ JourneyAnalytics : summarizes
```

---

## 2. Core Proposed Entities

All entities are strictly scoped to approved Routify functionality (zero excluded community/civic/accessibility tables and zero mandatory demographic `commuter_type` user categories):

1. **`Users`**: `user_id` (PK), `full_name`, `email` (UNIQUE), `password_hash`, `role` (`'commuter'` | `'admin'`), `is_active`, `created_at`. *(No `commuter_type` / employment / student classification field.)*
2. **`UserPreferences`**: `preference_id` (PK), `user_id` (FK UNIQUE -> `Users`), `weight_duration`, `weight_cost`, `weight_walking`, `weight_transfers`, `weight_stability`, `max_walk_distance_m`, `preferred_modes`, `uses_smart_card`.
3. **`SourceRecords`**: `source_record_id` (PK), `source_id`, `source_name`, `source_url`, `retrieved_at`, `effective_date`, `checksum_sha256`, `notes`. *(Supports historical source provenance across revisions.)*
4. **`TransportOperators`**: `operator_id` (PK), `operator_name`, `short_name`, `website_url`.
5. **`TransportModes`**: `mode_id` (PK: `'AMTS'` | `'BRTS'` | `'METRO'`), `mode_name`, `fallback_speed_kmph`. *(No arbitrary pre-assigned modal reliability assumptions.)*
6. **`TransportStops`**: `stop_id` (PK), `stop_name`, `mode_id` (FK -> `TransportModes`), `latitude`, `longitude`, `zone_code`, `is_interchange`, `data_origin`, `source_record_id` (FK -> `SourceRecords`).
7. **`TransportRoutes`**: `route_id` (PK), `operator_id` (FK), `mode_id` (FK), `route_code`, `route_name`, `corridor_name`, `operational_section`, `origin_stop_id` (FK -> `TransportStops`), `destination_stop_id` (FK -> `TransportStops`), `is_active`, `effective_from`, `effective_to`, `data_origin`, `source_record_id` (FK -> `SourceRecords`). *(Supports multiple Metro corridors, operational sections, and route revisions.)*
8. **`RouteStops`**: `(route_id, direction, stop_sequence)` (Composite PK), `stop_id` (FK -> `TransportStops`), `cumulative_distance_km`, `scheduled_segment_minutes`, `is_estimated`.
9. **`Timetables`**: `timetable_id` (PK), `route_id` (FK), `day_type`, `period_type` (`'PEAK'` | `'OFF_PEAK'` | `'ALL_DAY'`), `first_departure`, `last_departure`, `headway_minutes`, `effective_from`, `effective_to`, `is_estimated`, `source_record_id` (FK -> `SourceRecords`).
10. **`FareRules`**: `fare_rule_id` (PK), `mode_id` (FK), `metric_type`, `from_zone`, `to_zone`, `min_value`, `max_value`, `base_fare_inr`, `smart_card_discount_pct`, `effective_from`, `effective_to`, `data_origin`, `source_record_id` (FK -> `SourceRecords`). *(Supports zone pairs, slabs, and tariff revisions.)*
11. **`Journeys`**: `journey_id` (PK), `user_id` (FK nullable for anonymous demo), `origin_stop_id` (FK), `destination_stop_id` (FK), `period_type`, `total_duration_min`, `total_walk_m`, `total_wait_min`, `transfer_count`, `total_fare_inr`, `composite_score`, `heuristic_stability_indicator`, `stability_basis`, `created_at`.
12. **`JourneySegments`**: `segment_id` (PK), `journey_id` (FK -> `Journeys` ON DELETE CASCADE), `segment_order`, `segment_type` (`'WALK'` | `'TRANSIT'`), `route_id` (FK nullable for walk), `from_stop_id` (FK), `to_stop_id` (FK), `duration_min`, `distance_m`, `wait_min`, `fare_inr`, `duration_basis` (`'scheduled'` | `'headway_estimated'` | `'walk_estimated'`).
13. **`JourneyHistory`**: `history_id` (PK), `user_id` (FK), `journey_id` (FK), `viewed_or_selected_at`, `trip_frequency_per_month`, `data_origin`.
14. **`FavouriteRoutes`**: `favourite_id` (PK), `user_id` (FK), `route_id` (FK nullable), `origin_stop_id` (FK), `destination_stop_id` (FK), `label_name`, `created_at`. *(UNIQUE constraint on `(user_id, origin_stop_id, destination_stop_id, label_name)`)*
15. **`JourneyAnalytics`**: `analytics_id` (PK), `route_id` (FK), `period_type`, `measurement_type` (`'measured'` | `'scheduled'` | `'headway_estimated'` | `'synthetic'`), `avg_duration_min`, `median_duration_min`, `std_dev_duration_min`, `avg_wait_min`, `heuristic_stability_indicator` *(Heuristic Journey Stability Indicator, assumption-based)*, `empirical_reliability_score` *(NULL unless verified `measured` delay data exists)*, `computed_at`, `data_origin`.
16. **`TransportAuditLog`** *(Audit Trail Supporting Table)*: `audit_id` (PK), `table_name`, `record_id`, `action_type` (`INSERT`/`UPDATE`/`DELETE`/`PROVISION_ADMIN`), `changed_by`, `changed_at`, `old_summary`, `new_summary`. *(Records both transport-data modifications and subsequent administrator provisioning actions.)*

---

## 3. Normalization & Functional Dependencies Plan

Phase 3 will formally document functional dependencies (FDs) and lossless-join / dependency-preserving decomposition across:
- **1NF:** Atomic attributes only; repeating route stops separated from `TransportRoutes` into `RouteStops`; repeating journey legs separated from `Journeys` into `JourneySegments`.
- **2NF:** Eliminate partial dependencies on composite keys (e.g., `stop_name`, `latitude`, `longitude` depend only on `stop_id`, not `(route_id, direction, stop_sequence)` -> stored in `TransportStops`).
- **3NF:** Eliminate transitive dependencies (e.g., `operator_name` depends on `operator_id`, not `route_id` -> stored in `TransportOperators`; `source_url` and `retrieved_at` depend on `source_record_id` -> stored in `SourceRecords`).
- **BCNF:** Verify every non-trivial FD $X \to Y$ has $X$ as a superkey (e.g., `user_id` in `UserPreferences` is a candidate key; loop-route exceptions on `RouteStops` handled cleanly via composite PK `(route_id, direction, stop_sequence)`).

---

## 4. Relational Constraints & Advanced SQL Curriculum Coverage

| SQL Concept | Planned Implementation in `database/` |
|---|---|
| **Keys & Constraints** | `PRIMARY KEY`, `FOREIGN KEY` (`ON DELETE RESTRICT` / `CASCADE`), `UNIQUE`, `NOT NULL`, `CHECK` (valid coordinates, positive durations, valid date ranges `effective_to >= effective_from`, valid enums). |
| **SQL CRUD** | Parameterized `INSERT`, `SELECT`, `UPDATE`, `DELETE` scripts and Python DAO methods. |
| **Aggregate Functions & Grouping** | `COUNT`, `AVG`, `MIN`, `MAX`, `SUM`, `GROUP BY`, `HAVING` for route counts per mode, average fare per corridor, and user monthly expense summaries. |
| **Joins & Subqueries** | `INNER JOIN`, `LEFT JOIN`, self-joins (transfer stop matching), correlated and scalar subqueries (routes faster than mode average). |
| **Views** | `vw_route_summary`, `vw_multimodal_interchanges`, `vw_user_monthly_expenditure`, `vw_peak_vs_offpeak_metrics`. |
| **Stored Procedures & Functions** | Procedure `sp_record_journey_with_segments(...)`, `sp_save_favourite_route(...)`; Function `fn_calculate_fare(mode_id, metric_val, smart_card)`. |
| **Triggers & Audit Trails** | `AFTER INSERT / UPDATE / DELETE` triggers on `TransportRoutes` and `FareRules` writing immutable entries to `TransportAuditLog`. |
| **Transactions & ACID** | Explicit `BEGIN` / `START TRANSACTION`, `COMMIT`, `ROLLBACK`, and `SAVEPOINT` in multi-segment journey insertion and admin batch fare updates; demonstration of Atomicity, Consistency, Isolation, and Durability. |
| **Query Optimization** | `EXPLAIN` / `EXPLAIN ANALYZE` benchmarks before and after composite B-Tree indexes on `RouteStops(stop_id, route_id)`, `TransportStops(mode_id, is_interchange)`, `FareRules(mode_id, effective_from)`, and `JourneyHistory(user_id, viewed_or_selected_at)`. |
| **Access Control (RBAC) & Admin Provisioning** | Least-privilege DB roles (`routify_commuter_role`, `routify_admin_role`, `routify_analytics_ro`) using `GRANT` / `REVOKE`. Public app registration creates `role='commuter'` only; initial `admin` is seeded via a controlled local setup script (no public admin-signup endpoint); subsequent `admin` accounts can only be provisioned by an authenticated existing `admin` with `TransportAuditLog` recording. |
