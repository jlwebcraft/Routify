-- =============================================================================
-- Routify — Phase 3 Corrective Security Migration: RLS & Ownership Enforcement
-- File: database/05_security_rls_and_logins.sql
-- Target DBMS: PostgreSQL 18.4 (additive migration on existing routify_db)
--
-- Applies cleanly WITHOUT dropping tables or losing loaded Phase 2 data:
--   1. Adds fn_current_app_user_id() reading transaction-local session context.
--   2. Hardens sp_record_journey_with_segments & sp_save_favourite_route to
--      reject missing or mismatched authenticated user context.
--   3. Enables & FORCES Row-Level Security (RLS) on all 6 user-owned tables:
--      Users, UserPreferences, Journeys, JourneySegments, JourneyHistory,
--      FavouriteRoutes.
--   4. Restricts vw_user_monthly_expenditure to security_invoker = true and
--      revokes direct access from routify_analytics_ro (no Users.full_name leak).
--
-- Rollback instructions (DBA only, if ever required):
--   ALTER VIEW vw_user_monthly_expenditure SET (security_invoker = false);
--   GRANT SELECT ON vw_user_monthly_expenditure TO routify_analytics_ro;
--   -- Drop policies and DISABLE/NO FORCE RLS on the 6 user-owned tables.
--   DROP FUNCTION IF EXISTS fn_current_app_user_id();
--   -- Re-run previous revision of 03_procedures_functions_triggers.sql.
-- =============================================================================

-- 1. Helper: read transaction-local authenticated user ID set by the backend
CREATE OR REPLACE FUNCTION fn_current_app_user_id()
RETURNS BIGINT
LANGUAGE sql
STABLE
AS $$
    SELECT NULLIF(current_setting('routify.current_user_id', true), '')::BIGINT;
$$;

REVOKE ALL ON FUNCTION fn_current_app_user_id() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION fn_current_app_user_id()
    TO routify_commuter_role, routify_admin_role, routify_analytics_ro;

-- 2. Harden stored procedures: enforce authenticated session ownership (SECURITY INVOKER)
CREATE OR REPLACE PROCEDURE sp_record_journey_with_segments(
    IN p_user_id                        BIGINT,
    IN p_origin_stop_id                 VARCHAR(40),
    IN p_destination_stop_id            VARCHAR(40),
    IN p_period_type                    VARCHAR(16),
    IN p_total_duration_min             NUMERIC(7, 2),
    IN p_total_walk_m                   NUMERIC(8, 2),
    IN p_total_wait_min                 NUMERIC(7, 2),
    IN p_transfer_count                 INTEGER,
    IN p_total_fare_inr                 NUMERIC(8, 2),
    IN p_composite_score                NUMERIC(5, 2),
    IN p_heuristic_stability_indicator  NUMERIC(5, 2),
    IN p_stability_basis                VARCHAR(48),
    IN p_segments                       JSONB,
    INOUT p_journey_id                  BIGINT DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    v_auth_user_id  BIGINT;
    v_effective_uid BIGINT;
    v_seg           JSONB;
    v_idx           INTEGER := 0;
    v_seg_type      VARCHAR(16);
    v_route_id      VARCHAR(48);
BEGIN
    v_auth_user_id := fn_current_app_user_id();
    IF v_auth_user_id IS NULL THEN
        RAISE EXCEPTION 'UNAUTHENTICATED: Session identity routify.current_user_id is required'
            USING ERRCODE = '28000';
    END IF;
    IF p_user_id IS NOT NULL AND p_user_id <> v_auth_user_id THEN
        RAISE EXCEPTION 'UNAUTHORIZED_USER_IMPERSONATION: Cannot record journey for user % as authenticated user %',
            p_user_id, v_auth_user_id
            USING ERRCODE = '42501';
    END IF;
    v_effective_uid := v_auth_user_id;

    IF p_segments IS NULL OR jsonb_typeof(p_segments) <> 'array' OR jsonb_array_length(p_segments) = 0 THEN
        RAISE EXCEPTION 'INVALID_SEGMENTS: At least one journey segment JSON object is required';
    END IF;

    IF p_total_duration_min < 0 THEN
        RAISE EXCEPTION 'INVALID_DURATION: total_duration_min must be non-negative';
    END IF;

    IF NOT EXISTS (SELECT 1 FROM TransportStops WHERE stop_id = p_origin_stop_id) THEN
        RAISE EXCEPTION 'INVALID_ORIGIN_STOP: Stop % does not exist', p_origin_stop_id;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM TransportStops WHERE stop_id = p_destination_stop_id) THEN
        RAISE EXCEPTION 'INVALID_DEST_STOP: Stop % does not exist', p_destination_stop_id;
    END IF;

    INSERT INTO Journeys (
        user_id,
        origin_stop_id,
        destination_stop_id,
        period_type,
        total_duration_min,
        total_walk_m,
        total_wait_min,
        transfer_count,
        total_fare_inr,
        composite_score,
        heuristic_stability_indicator,
        stability_basis
    )
    VALUES (
        v_effective_uid,
        p_origin_stop_id,
        p_destination_stop_id,
        p_period_type,
        p_total_duration_min,
        p_total_walk_m,
        p_total_wait_min,
        p_transfer_count,
        p_total_fare_inr,
        p_composite_score,
        p_heuristic_stability_indicator,
        COALESCE(NULLIF(TRIM(p_stability_basis), ''), 'heuristic_estimated_headway')
    )
    RETURNING journey_id INTO p_journey_id;

    FOR v_seg IN SELECT * FROM jsonb_array_elements(p_segments)
    LOOP
        v_idx := v_idx + 1;
        v_seg_type := v_seg ->> 'segment_type';
        v_route_id := NULLIF(v_seg ->> 'route_id', '');

        IF v_seg_type = 'WALK' AND v_route_id IS NOT NULL THEN
            RAISE EXCEPTION 'INVALID_SEGMENT_ROUTE: WALK segment % cannot reference route %', v_idx, v_route_id;
        END IF;
        IF v_seg_type = 'TRANSIT' AND v_route_id IS NULL THEN
            RAISE EXCEPTION 'INVALID_SEGMENT_ROUTE: TRANSIT segment % requires a non-null route_id', v_idx;
        END IF;

        INSERT INTO JourneySegments (
            journey_id,
            segment_order,
            segment_type,
            route_id,
            from_stop_id,
            to_stop_id,
            duration_min,
            distance_m,
            wait_min,
            fare_inr,
            duration_basis
        )
        VALUES (
            p_journey_id,
            COALESCE((v_seg ->> 'segment_order')::INTEGER, v_idx),
            v_seg_type,
            v_route_id,
            v_seg ->> 'from_stop_id',
            v_seg ->> 'to_stop_id',
            (v_seg ->> 'duration_min')::NUMERIC(7, 2),
            COALESCE((v_seg ->> 'distance_m')::NUMERIC(8, 2), 0.00),
            COALESCE((v_seg ->> 'wait_min')::NUMERIC(7, 2), 0.00),
            CASE
                WHEN (v_seg ? 'fare_inr') AND jsonb_typeof(v_seg -> 'fare_inr') <> 'null'
                    THEN (v_seg ->> 'fare_inr')::NUMERIC(8, 2)
                ELSE NULL
            END,
            v_seg ->> 'duration_basis'
        );
    END LOOP;
END;
$$;

CREATE OR REPLACE PROCEDURE sp_save_favourite_route(
    IN p_user_id                BIGINT,
    IN p_route_id               VARCHAR(48),
    IN p_origin_stop_id         VARCHAR(40),
    IN p_destination_stop_id    VARCHAR(40),
    IN p_label_name             VARCHAR(100),
    INOUT p_favourite_id        BIGINT DEFAULT NULL
)
LANGUAGE plpgsql
SECURITY INVOKER
AS $$
DECLARE
    v_auth_user_id  BIGINT;
    v_effective_uid BIGINT;
BEGIN
    v_auth_user_id := fn_current_app_user_id();
    IF v_auth_user_id IS NULL THEN
        RAISE EXCEPTION 'UNAUTHENTICATED: Session identity routify.current_user_id is required'
            USING ERRCODE = '28000';
    END IF;
    IF p_user_id IS NOT NULL AND p_user_id <> v_auth_user_id THEN
        RAISE EXCEPTION 'UNAUTHORIZED_USER_IMPERSONATION: Cannot save favourite for user % as authenticated user %',
            p_user_id, v_auth_user_id
            USING ERRCODE = '42501';
    END IF;
    v_effective_uid := v_auth_user_id;

    IF NOT EXISTS (SELECT 1 FROM Users WHERE user_id = v_effective_uid AND is_active = TRUE) THEN
        RAISE EXCEPTION 'INVALID_USER: Active user % does not exist', v_effective_uid;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM TransportStops WHERE stop_id = p_origin_stop_id) THEN
        RAISE EXCEPTION 'INVALID_ORIGIN_STOP: Stop % does not exist', p_origin_stop_id;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM TransportStops WHERE stop_id = p_destination_stop_id) THEN
        RAISE EXCEPTION 'INVALID_DEST_STOP: Stop % does not exist', p_destination_stop_id;
    END IF;
    IF p_route_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM TransportRoutes WHERE route_id = p_route_id) THEN
        RAISE EXCEPTION 'INVALID_ROUTE: Route % does not exist', p_route_id;
    END IF;

    BEGIN
        INSERT INTO FavouriteRoutes (
            user_id,
            route_id,
            origin_stop_id,
            destination_stop_id,
            label_name
        )
        VALUES (
            v_effective_uid,
            p_route_id,
            p_origin_stop_id,
            p_destination_stop_id,
            TRIM(p_label_name)
        )
        RETURNING favourite_id INTO p_favourite_id;
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'DUPLICATE_FAVOURITE: Favourite "%" already saved for user % and this OD pair',
                TRIM(p_label_name), v_effective_uid;
    END;
END;
$$;

-- Re-apply least-privilege EXECUTE grants on updated procedure signatures
REVOKE ALL ON PROCEDURE sp_record_journey_with_segments(BIGINT, VARCHAR, VARCHAR, VARCHAR, NUMERIC, NUMERIC, NUMERIC, INTEGER, NUMERIC, NUMERIC, NUMERIC, VARCHAR, JSONB, BIGINT) FROM PUBLIC;
REVOKE ALL ON PROCEDURE sp_save_favourite_route(BIGINT, VARCHAR, VARCHAR, VARCHAR, VARCHAR, BIGINT) FROM PUBLIC;
GRANT EXECUTE ON PROCEDURE sp_record_journey_with_segments(BIGINT, VARCHAR, VARCHAR, VARCHAR, NUMERIC, NUMERIC, NUMERIC, INTEGER, NUMERIC, NUMERIC, NUMERIC, VARCHAR, JSONB, BIGINT) TO routify_commuter_role;
GRANT EXECUTE ON PROCEDURE sp_save_favourite_route(BIGINT, VARCHAR, VARCHAR, VARCHAR, VARCHAR, BIGINT) TO routify_commuter_role;

-- Also ensure routify_commuter_role has NO direct access to password_hash (reinforcing 04_rbac)
REVOKE SELECT ON Users FROM routify_commuter_role;
GRANT SELECT (user_id, full_name, email, role, is_active, created_at) ON Users TO routify_commuter_role;

-- 3. Enable and FORCE Row-Level Security (RLS) on all 6 user-owned tables
ALTER TABLE Users ENABLE ROW LEVEL SECURITY;
ALTER TABLE Users FORCE ROW LEVEL SECURITY;

ALTER TABLE UserPreferences ENABLE ROW LEVEL SECURITY;
ALTER TABLE UserPreferences FORCE ROW LEVEL SECURITY;

ALTER TABLE Journeys ENABLE ROW LEVEL SECURITY;
ALTER TABLE Journeys FORCE ROW LEVEL SECURITY;

ALTER TABLE JourneySegments ENABLE ROW LEVEL SECURITY;
ALTER TABLE JourneySegments FORCE ROW LEVEL SECURITY;

ALTER TABLE JourneyHistory ENABLE ROW LEVEL SECURITY;
ALTER TABLE JourneyHistory FORCE ROW LEVEL SECURITY;

ALTER TABLE FavouriteRoutes ENABLE ROW LEVEL SECURITY;
ALTER TABLE FavouriteRoutes FORCE ROW LEVEL SECURITY;

-- Drop existing policies for idempotency
DROP POLICY IF EXISTS p_users_commuter_select ON Users;
DROP POLICY IF EXISTS p_users_admin_all ON Users;
DROP POLICY IF EXISTS p_prefs_commuter_select ON UserPreferences;
DROP POLICY IF EXISTS p_prefs_commuter_insert ON UserPreferences;
DROP POLICY IF EXISTS p_prefs_commuter_update ON UserPreferences;
DROP POLICY IF EXISTS p_prefs_admin_select ON UserPreferences;
DROP POLICY IF EXISTS p_journeys_commuter_select ON Journeys;
DROP POLICY IF EXISTS p_journeys_commuter_insert ON Journeys;
DROP POLICY IF EXISTS p_journeys_admin_select ON Journeys;
DROP POLICY IF EXISTS p_journeys_analytics_select ON Journeys;
DROP POLICY IF EXISTS p_segments_commuter_select ON JourneySegments;
DROP POLICY IF EXISTS p_segments_commuter_insert ON JourneySegments;
DROP POLICY IF EXISTS p_segments_admin_select ON JourneySegments;
DROP POLICY IF EXISTS p_segments_analytics_select ON JourneySegments;
DROP POLICY IF EXISTS p_history_commuter_select ON JourneyHistory;
DROP POLICY IF EXISTS p_history_commuter_insert ON JourneyHistory;
DROP POLICY IF EXISTS p_history_admin_select ON JourneyHistory;
DROP POLICY IF EXISTS p_history_analytics_select ON JourneyHistory;
DROP POLICY IF EXISTS p_favs_commuter_select ON FavouriteRoutes;
DROP POLICY IF EXISTS p_favs_commuter_insert ON FavouriteRoutes;
DROP POLICY IF EXISTS p_favs_commuter_delete ON FavouriteRoutes;
DROP POLICY IF EXISTS p_favs_admin_select ON FavouriteRoutes;

-- Users policies
CREATE POLICY p_users_commuter_select ON Users
    FOR SELECT TO routify_commuter_role
    USING (user_id = fn_current_app_user_id());

CREATE POLICY p_users_admin_all ON Users
    FOR ALL TO routify_admin_role
    USING (TRUE)
    WITH CHECK (TRUE);

-- UserPreferences policies
CREATE POLICY p_prefs_commuter_select ON UserPreferences
    FOR SELECT TO routify_commuter_role
    USING (user_id = fn_current_app_user_id());

CREATE POLICY p_prefs_commuter_insert ON UserPreferences
    FOR INSERT TO routify_commuter_role
    WITH CHECK (user_id = fn_current_app_user_id());

CREATE POLICY p_prefs_commuter_update ON UserPreferences
    FOR UPDATE TO routify_commuter_role
    USING (user_id = fn_current_app_user_id())
    WITH CHECK (user_id = fn_current_app_user_id());

CREATE POLICY p_prefs_admin_select ON UserPreferences
    FOR SELECT TO routify_admin_role
    USING (TRUE);

-- Journeys policies
CREATE POLICY p_journeys_commuter_select ON Journeys
    FOR SELECT TO routify_commuter_role
    USING (user_id = fn_current_app_user_id());

CREATE POLICY p_journeys_commuter_insert ON Journeys
    FOR INSERT TO routify_commuter_role
    WITH CHECK (user_id = fn_current_app_user_id());

CREATE POLICY p_journeys_admin_select ON Journeys
    FOR SELECT TO routify_admin_role
    USING (TRUE);

CREATE POLICY p_journeys_analytics_select ON Journeys
    FOR SELECT TO routify_analytics_ro
    USING (TRUE);

-- JourneySegments policies (ownership inherited from parent Journeys row)
CREATE POLICY p_segments_commuter_select ON JourneySegments
    FOR SELECT TO routify_commuter_role
    USING (
        EXISTS (
            SELECT 1 FROM Journeys j
            WHERE j.journey_id = JourneySegments.journey_id
              AND j.user_id = fn_current_app_user_id()
        )
    );

CREATE POLICY p_segments_commuter_insert ON JourneySegments
    FOR INSERT TO routify_commuter_role
    WITH CHECK (
        EXISTS (
            SELECT 1 FROM Journeys j
            WHERE j.journey_id = JourneySegments.journey_id
              AND j.user_id = fn_current_app_user_id()
        )
    );

CREATE POLICY p_segments_admin_select ON JourneySegments
    FOR SELECT TO routify_admin_role
    USING (TRUE);

CREATE POLICY p_segments_analytics_select ON JourneySegments
    FOR SELECT TO routify_analytics_ro
    USING (TRUE);

-- JourneyHistory policies
CREATE POLICY p_history_commuter_select ON JourneyHistory
    FOR SELECT TO routify_commuter_role
    USING (user_id = fn_current_app_user_id());

CREATE POLICY p_history_commuter_insert ON JourneyHistory
    FOR INSERT TO routify_commuter_role
    WITH CHECK (user_id = fn_current_app_user_id());

CREATE POLICY p_history_admin_select ON JourneyHistory
    FOR SELECT TO routify_admin_role
    USING (TRUE);

CREATE POLICY p_history_analytics_select ON JourneyHistory
    FOR SELECT TO routify_analytics_ro
    USING (TRUE);

-- FavouriteRoutes policies
CREATE POLICY p_favs_commuter_select ON FavouriteRoutes
    FOR SELECT TO routify_commuter_role
    USING (user_id = fn_current_app_user_id());

CREATE POLICY p_favs_commuter_insert ON FavouriteRoutes
    FOR INSERT TO routify_commuter_role
    WITH CHECK (user_id = fn_current_app_user_id());

CREATE POLICY p_favs_commuter_delete ON FavouriteRoutes
    FOR DELETE TO routify_commuter_role
    USING (user_id = fn_current_app_user_id());

CREATE POLICY p_favs_admin_select ON FavouriteRoutes
    FOR SELECT TO routify_admin_role
    USING (TRUE);

-- 4. Enforce invoker RLS on vw_user_monthly_expenditure & hide PII from analytics_ro
ALTER VIEW vw_user_monthly_expenditure SET (security_invoker = true);
REVOKE SELECT ON vw_user_monthly_expenditure FROM routify_analytics_ro;
