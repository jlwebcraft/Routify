-- =============================================================================
-- Routify — Least-Privilege RBAC Roles & ACID Transaction Patterns
-- File: database/04_rbac_and_transactions.sql
-- Target DBMS: PostgreSQL 18.4
--
-- Note: Database RBAC enforces defense-in-depth at PostgreSQL level;
-- application-level authorization (session auth, role=='admin', ownership checks,
-- blocking public admin signup) is enforced separately in the backend layer.
-- =============================================================================

-- Create idempotent NOLOGIN group roles (no hardcoded passwords!)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'routify_commuter_role') THEN
        CREATE ROLE routify_commuter_role NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'routify_admin_role') THEN
        CREATE ROLE routify_admin_role NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'routify_analytics_ro') THEN
        CREATE ROLE routify_analytics_ro NOLOGIN;
    END IF;
END;
$$;

-- Tighten PUBLIC defaults on schema public inside routify_db
REVOKE ALL ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL PROCEDURES IN SCHEMA public FROM PUBLIC;

GRANT USAGE ON SCHEMA public TO routify_commuter_role, routify_admin_role, routify_analytics_ro;

-- -----------------------------------------------------------------------------
-- Role 1: routify_commuter_role
-- Read-only on transport catalog; manage own journeys/preferences/favourites.
-- Explicitly CANNOT mutate TransportRoutes, FareRules, Timetables, or AuditLog.
-- -----------------------------------------------------------------------------
GRANT SELECT ON
    SourceRecords, TransportOperators, TransportModes, TransportStops,
    TransportRoutes, RouteStops, Timetables, FareRules, JourneyAnalytics,
    vw_route_summary, vw_multimodal_interchanges, vw_peak_vs_offpeak_metrics
TO routify_commuter_role;

GRANT SELECT, INSERT, UPDATE ON UserPreferences TO routify_commuter_role;
GRANT SELECT, INSERT, DELETE ON FavouriteRoutes TO routify_commuter_role;
GRANT SELECT, INSERT ON Journeys, JourneySegments, JourneyHistory TO routify_commuter_role;
GRANT SELECT (user_id, full_name, email, role, is_active, created_at) ON Users TO routify_commuter_role;
GRANT SELECT ON vw_user_monthly_expenditure TO routify_commuter_role;

GRANT USAGE, SELECT ON SEQUENCE
    userpreferences_preference_id_seq,
    journeys_journey_id_seq,
    journeysegments_segment_id_seq,
    journeyhistory_history_id_seq,
    favouriteroutes_favourite_id_seq
TO routify_commuter_role;

GRANT EXECUTE ON FUNCTION fn_calculate_fare(VARCHAR, NUMERIC, BOOLEAN, VARCHAR, VARCHAR, VARCHAR, DATE) TO routify_commuter_role;
GRANT EXECUTE ON PROCEDURE sp_record_journey_with_segments(BIGINT, VARCHAR, VARCHAR, VARCHAR, NUMERIC, NUMERIC, NUMERIC, INTEGER, NUMERIC, NUMERIC, NUMERIC, VARCHAR, JSONB, BIGINT) TO routify_commuter_role;
GRANT EXECUTE ON PROCEDURE sp_save_favourite_route(BIGINT, VARCHAR, VARCHAR, VARCHAR, VARCHAR, BIGINT) TO routify_commuter_role;

-- Explicit denials reinforcing least privilege
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON
    TransportOperators, TransportModes, TransportStops, TransportRoutes,
    RouteStops, Timetables, FareRules, SourceRecords, TransportAuditLog, Users
FROM routify_commuter_role;

-- -----------------------------------------------------------------------------
-- Role 2: routify_admin_role
-- Full CRUD on transport domain tables + append-only INSERT on TransportAuditLog.
-- (Audit triggers require INSERT on TransportAuditLog when modifying routes/fares.)
-- -----------------------------------------------------------------------------
GRANT SELECT, INSERT, UPDATE, DELETE ON
    SourceRecords, TransportOperators, TransportModes, TransportStops,
    TransportRoutes, RouteStops, Timetables, FareRules, JourneyAnalytics
TO routify_admin_role;

GRANT SELECT, INSERT, UPDATE ON Users TO routify_admin_role;
GRANT SELECT, INSERT ON TransportAuditLog TO routify_admin_role;
GRANT SELECT ON
    UserPreferences, Journeys, JourneySegments, JourneyHistory, FavouriteRoutes,
    vw_route_summary, vw_multimodal_interchanges, vw_user_monthly_expenditure, vw_peak_vs_offpeak_metrics
TO routify_admin_role;

GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO routify_admin_role;
GRANT EXECUTE ON FUNCTION fn_calculate_fare(VARCHAR, NUMERIC, BOOLEAN, VARCHAR, VARCHAR, VARCHAR, DATE) TO routify_admin_role;

-- Prevent even admins from deleting/editing audit history rows via standard role
REVOKE UPDATE, DELETE, TRUNCATE ON TransportAuditLog FROM routify_admin_role;

-- -----------------------------------------------------------------------------
-- Role 3: routify_analytics_ro
-- Strictly read-only access for Streamlit/Matplotlib analytics dashboard.
-- Excludes Users.password_hash via column-level privilege restriction.
-- -----------------------------------------------------------------------------
GRANT SELECT ON
    SourceRecords, TransportOperators, TransportModes, TransportStops,
    TransportRoutes, RouteStops, Timetables, FareRules,
    Journeys, JourneySegments, JourneyHistory, JourneyAnalytics,
    vw_route_summary, vw_multimodal_interchanges, vw_user_monthly_expenditure, vw_peak_vs_offpeak_metrics
TO routify_analytics_ro;

REVOKE ALL ON Users, UserPreferences, FavouriteRoutes, TransportAuditLog FROM routify_analytics_ro;
GRANT EXECUTE ON FUNCTION fn_calculate_fare(VARCHAR, NUMERIC, BOOLEAN, VARCHAR, VARCHAR, VARCHAR, DATE) TO routify_analytics_ro;

-- -----------------------------------------------------------------------------
-- ACID Transaction Reference Patterns (documented & exercised in test_database.py)
-- -----------------------------------------------------------------------------
-- A (Atomicity): CALL sp_record_journey_with_segments(...) inserts both Journeys
--     and JourneySegments; any error rolls back the entire unit of work.
-- C (Consistency): CHECK / FK / UNIQUE constraints enforce domain invariants
--     immediately at statement/commit time.
-- I (Isolation): PostgreSQL default READ COMMITTED (MVCC snapshots) prevents
--     dirty reads across concurrent readers and writers.
-- D (Durability): COMMIT flushes WAL records to disk before acknowledging.
--
-- Example SAVEPOINT workflow (executed inside tests/test_database.py):
--   BEGIN;
--     INSERT INTO TransportModes (mode_id, mode_name, fallback_speed_kmph) ...;
--     SAVEPOINT sp_before_bad_row;
--     -- failing INSERT violates CHECK constraint
--     ROLLBACK TO SAVEPOINT sp_before_bad_row;
--     -- outer valid changes remain intact until COMMIT or ROLLBACK
--   ROLLBACK;
