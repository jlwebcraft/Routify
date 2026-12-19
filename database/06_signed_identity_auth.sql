-- =============================================================================
-- Routify — Final Phase 3 Hardening: Cryptographically Authenticated DB Identity
-- File: database/06_signed_identity_auth.sql
-- Target DBMS: PostgreSQL 18.4 (additive migration on existing routify_db)
--
-- Replaces trust in unsigned custom GUC `routify.current_user_id` with an
-- HMAC-SHA256 signed identity assertion verified inside PostgreSQL using
-- pgcrypto, owned by a dedicated non-superuser role (`routify_auth_verifier`)
-- in a private schema (`routify_internal`) unreachable by any app login.
--
-- Assertion format (UTF-8 canonical string):
--   v1:<key_id>:<user_id>:<issued_at_epoch>:<expires_at_epoch>:<nonce>:<sig_hex>
-- Signed payload (everything before the final `:`):
--   v1:<key_id>:<user_id>:<issued_at_epoch>:<expires_at_epoch>:<nonce>
--
-- Preserves all 16 public base tables, all views, indexes, triggers, and data.
-- No signing function exists inside PostgreSQL; only verification exists.
-- =============================================================================

-- 1. Dedicated non-superuser owner role for verification objects (NOLOGIN)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'routify_auth_verifier') THEN
        CREATE ROLE routify_auth_verifier NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;
END;
$$;

-- 2. Private schema strictly isolated from all application roles
CREATE SCHEMA IF NOT EXISTS routify_internal AUTHORIZATION routify_auth_verifier;
REVOKE ALL ON SCHEMA routify_internal FROM PUBLIC, routify_commuter_role, routify_admin_role, routify_analytics_ro;
GRANT USAGE ON SCHEMA routify_internal TO routify_auth_verifier;

-- 3. Install pgcrypto into the private schema (HMAC-SHA256 primitive)
CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA routify_internal;

-- 4. Private key table (NOT in public schema; unreadable by all app roles)
CREATE TABLE IF NOT EXISTS routify_internal.identity_signing_keys (
    key_id      VARCHAR(32)     PRIMARY KEY CHECK (key_id ~ '^[A-Za-z0-9_-]{1,32}$'),
    secret_hex  TEXT            NOT NULL CHECK (secret_hex ~ '^[0-9a-f]{64,}$'),
    is_active   BOOLEAN         NOT NULL DEFAULT TRUE,
    created_at  TIMESTAMPTZ     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at  TIMESTAMPTZ     NULL
);
ALTER TABLE routify_internal.identity_signing_keys OWNER TO routify_auth_verifier;
REVOKE ALL ON TABLE routify_internal.identity_signing_keys FROM PUBLIC, routify_commuter_role, routify_admin_role, routify_analytics_ro;
GRANT SELECT (key_id, secret_hex, is_active, expires_at) ON TABLE routify_internal.identity_signing_keys TO routify_auth_verifier;

-- 5. Private constant-time HMAC-SHA256 hex comparator (prevents early-exit leaks)
CREATE OR REPLACE FUNCTION routify_internal.constant_time_hex_eq(p_a TEXT, p_b TEXT)
RETURNS BOOLEAN
LANGUAGE plpgsql
IMMUTABLE
AS $$
DECLARE
    v_len  INTEGER;
    v_diff INTEGER := 0;
    v_i    INTEGER;
BEGIN
    IF p_a IS NULL OR p_b IS NULL THEN
        RETURN FALSE;
    END IF;
    v_len := LENGTH(p_a);
    IF v_len <> LENGTH(p_b) OR v_len = 0 THEN
        RETURN FALSE;
    END IF;
    FOR v_i IN 1..v_len LOOP
        v_diff := v_diff | (ASCII(SUBSTR(p_a, v_i, 1)) # ASCII(SUBSTR(p_b, v_i, 1)));
    END LOOP;
    RETURN v_diff = 0;
END;
$$;
ALTER FUNCTION routify_internal.constant_time_hex_eq(TEXT, TEXT) OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION routify_internal.constant_time_hex_eq(TEXT, TEXT) FROM PUBLIC, routify_commuter_role, routify_admin_role, routify_analytics_ro;

-- 6. Private SECURITY DEFINER verifier (dedicated non-superuser owner, fixed search_path)
CREATE OR REPLACE FUNCTION routify_internal.verify_identity_assertion(p_assertion TEXT)
RETURNS BIGINT
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = routify_internal, pg_catalog
AS $$
DECLARE
    v_parts     TEXT[];
    v_ver       TEXT;
    v_key_id    TEXT;
    v_uid_txt   TEXT;
    v_iat_txt   TEXT;
    v_exp_txt   TEXT;
    v_nonce     TEXT;
    v_sig       TEXT;
    v_payload   TEXT;
    v_secret    TEXT;
    v_expected  TEXT;
    v_uid       BIGINT;
    v_iat       BIGINT;
    v_exp       BIGINT;
    v_now       BIGINT;
BEGIN
    IF p_assertion IS NULL OR LENGTH(p_assertion) > 512 THEN
        RETURN NULL;
    END IF;

    v_parts := string_to_array(p_assertion, ':');
    IF array_length(v_parts, 1) <> 7 THEN
        RETURN NULL;
    END IF;

    v_ver     := v_parts[1];
    v_key_id  := v_parts[2];
    v_uid_txt := v_parts[3];
    v_iat_txt := v_parts[4];
    v_exp_txt := v_parts[5];
    v_nonce   := v_parts[6];
    v_sig     := v_parts[7];

    -- Strict syntax checks
    IF v_ver <> 'v1' THEN
        RETURN NULL;
    END IF;
    IF v_key_id !~ '^[A-Za-z0-9_-]{1,32}$' THEN
        RETURN NULL;
    END IF;
    IF v_uid_txt !~ '^[1-9][0-9]{0,17}$' THEN
        RETURN NULL;
    END IF;
    IF v_iat_txt !~ '^[0-9]{9,12}$' OR v_exp_txt !~ '^[0-9]{9,12}$' THEN
        RETURN NULL;
    END IF;
    IF v_nonce !~ '^[0-9a-f]{32}$' THEN
        RETURN NULL;
    END IF;
    IF v_sig !~ '^[0-9a-f]{64}$' THEN
        RETURN NULL;
    END IF;

    v_uid := v_uid_txt::BIGINT;
    v_iat := v_iat_txt::BIGINT;
    v_exp := v_exp_txt::BIGINT;
    v_now := FLOOR(EXTRACT(EPOCH FROM CURRENT_TIMESTAMP))::BIGINT;

    -- Validity window checks (max 1h lifetime, 30s clock skew, strictly unexpired)
    IF v_exp <= v_iat OR (v_exp - v_iat) > 3600 THEN
        RETURN NULL;
    END IF;
    IF v_iat > (v_now + 30) OR v_exp <= v_now THEN
        RETURN NULL;
    END IF;

    -- Lookup active key (never returns or logs secret_hex)
    SELECT k.secret_hex
    INTO v_secret
    FROM routify_internal.identity_signing_keys k
    WHERE k.key_id = v_key_id
      AND k.is_active = TRUE
      AND (k.expires_at IS NULL OR k.expires_at > CURRENT_TIMESTAMP)
    LIMIT 1;

    IF v_secret IS NULL THEN
        RETURN NULL;
    END IF;

    v_payload := v_ver || ':' || v_key_id || ':' || v_uid_txt || ':' || v_iat_txt || ':' || v_exp_txt || ':' || v_nonce;
    v_expected := encode(
        routify_internal.hmac(convert_to(v_payload, 'UTF8'), decode(v_secret, 'hex'), 'sha256'),
        'hex'
    );

    IF NOT routify_internal.constant_time_hex_eq(v_expected, v_sig) THEN
        RETURN NULL;
    END IF;

    RETURN v_uid;
END;
$$;
ALTER FUNCTION routify_internal.verify_identity_assertion(TEXT) OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION routify_internal.verify_identity_assertion(TEXT) FROM PUBLIC, routify_commuter_role, routify_admin_role, routify_analytics_ro;

-- 7. Replace public.fn_current_app_user_id(): ignores unsigned routify.current_user_id completely!
CREATE OR REPLACE FUNCTION public.fn_current_app_user_id()
RETURNS BIGINT
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = routify_internal, pg_catalog
AS $$
    SELECT routify_internal.verify_identity_assertion(
        NULLIF(current_setting('routify.identity_assertion', true), '')
    );
$$;
ALTER FUNCTION public.fn_current_app_user_id() OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION public.fn_current_app_user_id() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.fn_current_app_user_id()
    TO routify_commuter_role, routify_admin_role, routify_analytics_ro;

-- 8. Helper to verify & bind a signed assertion transaction-locally (never accepts raw user IDs)
CREATE OR REPLACE FUNCTION public.fn_bind_identity_assertion(p_assertion TEXT)
RETURNS BIGINT
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = routify_internal, pg_catalog
AS $$
DECLARE
    v_uid BIGINT;
BEGIN
    v_uid := routify_internal.verify_identity_assertion(p_assertion);
    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'INVALID_IDENTITY_ASSERTION: Signature verification failed, assertion malformed, or expired'
            USING ERRCODE = '28000';
    END IF;
    PERFORM set_config('routify.identity_assertion', p_assertion, true);
    RETURN v_uid;
END;
$$;
ALTER FUNCTION public.fn_bind_identity_assertion(TEXT) OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION public.fn_bind_identity_assertion(TEXT) FROM PUBLIC, routify_analytics_ro;
GRANT EXECUTE ON FUNCTION public.fn_bind_identity_assertion(TEXT)
    TO routify_commuter_role, routify_admin_role;

-- 9. Update stored procedure error text to reflect cryptographically verified identity context
CREATE OR REPLACE PROCEDURE public.sp_record_journey_with_segments(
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
    v_auth_user_id := public.fn_current_app_user_id();
    IF v_auth_user_id IS NULL THEN
        RAISE EXCEPTION 'UNAUTHENTICATED: A valid signed identity assertion is required'
            USING ERRCODE = '28000';
    END IF;
    IF p_user_id IS NOT NULL AND p_user_id <> v_auth_user_id THEN
        RAISE EXCEPTION 'UNAUTHORIZED_USER_IMPERSONATION: Cannot record journey for user % as verified user %',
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
        user_id, origin_stop_id, destination_stop_id, period_type,
        total_duration_min, total_walk_m, total_wait_min, transfer_count,
        total_fare_inr, composite_score, heuristic_stability_indicator, stability_basis
    )
    VALUES (
        v_effective_uid, p_origin_stop_id, p_destination_stop_id, p_period_type,
        p_total_duration_min, p_total_walk_m, p_total_wait_min, p_transfer_count,
        p_total_fare_inr, p_composite_score, p_heuristic_stability_indicator,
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
            journey_id, segment_order, segment_type, route_id,
            from_stop_id, to_stop_id, duration_min, distance_m, wait_min, fare_inr, duration_basis
        )
        VALUES (
            p_journey_id,
            COALESCE((v_seg ->> 'segment_order')::INTEGER, v_idx),
            v_seg_type, v_route_id,
            v_seg ->> 'from_stop_id', v_seg ->> 'to_stop_id',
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

CREATE OR REPLACE PROCEDURE public.sp_save_favourite_route(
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
    v_auth_user_id := public.fn_current_app_user_id();
    IF v_auth_user_id IS NULL THEN
        RAISE EXCEPTION 'UNAUTHENTICATED: A valid signed identity assertion is required'
            USING ERRCODE = '28000';
    END IF;
    IF p_user_id IS NOT NULL AND p_user_id <> v_auth_user_id THEN
        RAISE EXCEPTION 'UNAUTHORIZED_USER_IMPERSONATION: Cannot save favourite for user % as verified user %',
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
        INSERT INTO FavouriteRoutes (user_id, route_id, origin_stop_id, destination_stop_id, label_name)
        VALUES (v_effective_uid, p_route_id, p_origin_stop_id, p_destination_stop_id, TRIM(p_label_name))
        RETURNING favourite_id INTO p_favourite_id;
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'DUPLICATE_FAVOURITE: Favourite "%" already saved for user % and this OD pair',
                TRIM(p_label_name), v_effective_uid;
    END;
END;
$$;

REVOKE ALL ON PROCEDURE public.sp_record_journey_with_segments(BIGINT, VARCHAR, VARCHAR, VARCHAR, NUMERIC, NUMERIC, NUMERIC, INTEGER, NUMERIC, NUMERIC, NUMERIC, VARCHAR, JSONB, BIGINT) FROM PUBLIC;
REVOKE ALL ON PROCEDURE public.sp_save_favourite_route(BIGINT, VARCHAR, VARCHAR, VARCHAR, VARCHAR, BIGINT) FROM PUBLIC;
GRANT EXECUTE ON PROCEDURE public.sp_record_journey_with_segments(BIGINT, VARCHAR, VARCHAR, VARCHAR, NUMERIC, NUMERIC, NUMERIC, INTEGER, NUMERIC, NUMERIC, NUMERIC, VARCHAR, JSONB, BIGINT) TO routify_commuter_role;
GRANT EXECUTE ON PROCEDURE public.sp_save_favourite_route(BIGINT, VARCHAR, VARCHAR, VARCHAR, VARCHAR, BIGINT) TO routify_commuter_role;
