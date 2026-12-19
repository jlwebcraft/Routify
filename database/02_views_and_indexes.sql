-- =============================================================================
-- Routify — Analytical Views & Composite B-Tree Indexes
-- File: database/02_views_and_indexes.sql
-- Target DBMS: PostgreSQL 18.4
-- =============================================================================

-- -----------------------------------------------------------------------------
-- Composite B-Tree Indexes (justifying join, filter, and lookup patterns)
-- -----------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS idx_routestops_stop_route
    ON RouteStops (stop_id, route_id);

CREATE INDEX IF NOT EXISTS idx_stops_mode_interchange
    ON TransportStops (mode_id, is_interchange);

CREATE INDEX IF NOT EXISTS idx_farerules_mode_effective
    ON FareRules (mode_id, effective_from);

CREATE INDEX IF NOT EXISTS idx_farerules_zone_lookup
    ON FareRules (mode_id, rider_category, metric_type, from_zone, to_zone, effective_from)
    WHERE metric_type = 'ZONE_PAIR';

CREATE INDEX IF NOT EXISTS idx_journeyhistory_user_time
    ON JourneyHistory (user_id, viewed_or_selected_at DESC);

CREATE INDEX IF NOT EXISTS idx_journeysegments_route
    ON JourneySegments (route_id)
    WHERE route_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_timetables_route_active
    ON Timetables (route_id, day_type, period_type, effective_from);

-- -----------------------------------------------------------------------------
-- View 1: vw_route_summary
-- Pre-aggregates RouteStops and Timetables independently to prevent 1:N fanout.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_route_summary AS
WITH rs_agg AS (
    SELECT
        route_id,
        COUNT(*) AS total_route_stop_rows,
        COUNT(DISTINCT stop_id) AS unique_stop_count,
        MAX(cumulative_distance_km) AS max_route_distance_km,
        BOOL_OR(is_estimated) AS has_estimated_segments
    FROM RouteStops
    GROUP BY route_id
),
tt_agg AS (
    SELECT
        route_id,
        COUNT(*) AS timetable_entry_count,
        MIN(first_departure) AS earliest_departure,
        MAX(last_departure) AS latest_departure,
        ROUND(AVG(headway_minutes), 2) AS avg_headway_min,
        BOOL_OR(is_estimated) AS has_estimated_headway
    FROM Timetables
    GROUP BY route_id
)
SELECT
    r.route_id,
    r.route_code,
    r.route_name,
    r.corridor_name,
    r.operational_section,
    r.mode_id,
    m.mode_name,
    o.operator_id,
    o.short_name AS operator_short_name,
    r.is_active,
    r.effective_from,
    r.effective_to,
    r.data_origin,
    COALESCE(rs.total_route_stop_rows, 0) AS total_route_stop_rows,
    COALESCE(rs.unique_stop_count, 0) AS unique_stop_count,
    rs.max_route_distance_km,
    COALESCE(rs.has_estimated_segments, FALSE) AS has_estimated_segments,
    COALESCE(tt.timetable_entry_count, 0) AS timetable_entry_count,
    tt.earliest_departure,
    tt.latest_departure,
    tt.avg_headway_min,
    COALESCE(tt.has_estimated_headway, FALSE) AS has_estimated_headway,
    CASE
        WHEN tt.timetable_entry_count IS NULL OR tt.timetable_entry_count = 0 THEN 'no_timetable'
        WHEN tt.has_estimated_headway THEN 'headway_estimated'
        ELSE 'scheduled'
    END AS timing_basis_label
FROM TransportRoutes r
INNER JOIN TransportModes m ON m.mode_id = r.mode_id
INNER JOIN TransportOperators o ON o.operator_id = r.operator_id
LEFT JOIN rs_agg rs ON rs.route_id = r.route_id
LEFT JOIN tt_agg tt ON tt.route_id = r.route_id;

-- -----------------------------------------------------------------------------
-- View 2: vw_multimodal_interchanges
-- Lists verified interchange-flagged stops with their distinct serving route count.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_multimodal_interchanges AS
WITH stop_routes AS (
    SELECT
        rs.stop_id,
        COUNT(DISTINCT rs.route_id) AS serving_route_count,
        COUNT(DISTINCT r.mode_id) AS serving_mode_count
    FROM RouteStops rs
    INNER JOIN TransportRoutes r ON r.route_id = rs.route_id
    GROUP BY rs.stop_id
)
SELECT
    s.stop_id,
    s.stop_name,
    s.mode_id AS primary_mode_id,
    s.latitude,
    s.longitude,
    s.zone_code,
    s.is_interchange,
    s.data_origin,
    COALESCE(sr.serving_route_count, 0) AS serving_route_count,
    COALESCE(sr.serving_mode_count, 0) AS serving_mode_count,
    CASE
        WHEN s.latitude IS NULL OR s.longitude IS NULL THEN 'coordinates_unavailable'
        ELSE 'coordinates_present'
    END AS coordinate_availability
FROM TransportStops s
LEFT JOIN stop_routes sr ON sr.stop_id = s.stop_id
WHERE s.is_interchange = TRUE;

-- -----------------------------------------------------------------------------
-- View 3: vw_user_monthly_expenditure
-- Computes monthly expenditure estimates without turning missing fares into INR 0.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_user_monthly_expenditure AS
SELECT
    u.user_id,
    u.full_name,
    u.role,
    DATE_TRUNC('month', jh.viewed_or_selected_at)::DATE AS expenditure_month,
    jh.data_origin,
    COUNT(jh.history_id) AS recorded_selections,
    COUNT(j.total_fare_inr) AS priced_selections,
    COUNT(jh.history_id) - COUNT(j.total_fare_inr) AS unpriced_selections,
    ROUND(SUM(COALESCE(j.total_fare_inr, 0) * jh.trip_frequency_per_month), 2) AS known_monthly_fare_inr,
    ROUND(AVG(j.total_fare_inr), 2) AS avg_single_trip_fare_inr,
    ROUND(AVG(j.total_duration_min), 2) AS avg_duration_min
FROM Users u
INNER JOIN JourneyHistory jh ON jh.user_id = u.user_id
INNER JOIN Journeys j ON j.journey_id = jh.journey_id
GROUP BY
    u.user_id,
    u.full_name,
    u.role,
    DATE_TRUNC('month', jh.viewed_or_selected_at)::DATE,
    jh.data_origin;

-- -----------------------------------------------------------------------------
-- View 4: vw_peak_vs_offpeak_metrics
-- Separates measurement_type strictly; never blends measured/scheduled/synthetic
-- and never labels heuristic_stability_indicator as live reliability.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW vw_peak_vs_offpeak_metrics AS
SELECT
    r.route_id,
    r.route_code,
    r.mode_id,
    ja.period_type,
    ja.measurement_type,
    ja.data_origin,
    ja.avg_duration_min,
    ja.median_duration_min,
    ja.std_dev_duration_min,
    ja.avg_wait_min,
    ja.heuristic_stability_indicator,
    'Heuristic (Estimated - Not Live Reliability)'::TEXT AS stability_label,
    ja.empirical_reliability_score,
    ja.computed_at
FROM JourneyAnalytics ja
INNER JOIN TransportRoutes r ON r.route_id = ja.route_id;
