-- =============================================================================
-- Routify — Server-Side Nonce Replay Protection for Signed Identity Assertions
-- File: database/07_assertion_replay_protection.sql
-- Target DBMS: PostgreSQL 18.4 (additive migration on existing routify_db)
--
-- Adds atomic, race-safe nonce consumption + (backend_pid, txid) binding
-- inside private schema `routify_internal`, owned by dedicated non-superuser
-- role `routify_auth_verifier`. Preserves all 16 public base tables & data.
-- =============================================================================

-- 1. Private nonce-consumption registry (inaccessible to all app roles)
CREATE TABLE IF NOT EXISTS routify_internal.consumed_identity_nonces (
    key_id      VARCHAR(32)     NOT NULL,
    nonce       CHAR(32)        NOT NULL CHECK (nonce ~ '^[0-9a-f]{32}$'),
    user_id     BIGINT          NOT NULL,
    backend_pid INTEGER         NOT NULL CHECK (backend_pid > 0),
    txid        TEXT            NOT NULL CHECK (txid ~ '^[1-9][0-9]*$'),
    consumed_at TIMESTAMPTZ     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at  TIMESTAMPTZ     NOT NULL,
    PRIMARY KEY (key_id, nonce)
);

CREATE INDEX IF NOT EXISTS idx_consumed_nonces_expires_at
    ON routify_internal.consumed_identity_nonces (expires_at);

ALTER TABLE routify_internal.consumed_identity_nonces OWNER TO routify_auth_verifier;
REVOKE ALL ON TABLE routify_internal.consumed_identity_nonces
    FROM PUBLIC, routify_commuter_role, routify_admin_role, routify_analytics_ro;
GRANT SELECT, INSERT, DELETE ON TABLE routify_internal.consumed_identity_nonces
    TO routify_auth_verifier;

-- 2. Private bounded cleanup of expired consumed nonces (callable only by verifier owner)
CREATE OR REPLACE FUNCTION routify_internal.purge_expired_nonces(p_batch_size INTEGER DEFAULT 100)
RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = routify_internal, pg_catalog
AS $$
DECLARE
    v_deleted INTEGER := 0;
BEGIN
    DELETE FROM routify_internal.consumed_identity_nonces
    WHERE ctid IN (
        SELECT ctid
        FROM routify_internal.consumed_identity_nonces
        WHERE expires_at < (CURRENT_TIMESTAMP - INTERVAL '5 minutes')
        LIMIT LEAST(GREATEST(COALESCE(p_batch_size, 100), 1), 1000)
    );
    GET DIAGNOSTICS v_deleted = ROW_COUNT;
    RETURN v_deleted;
END;
$$;
ALTER FUNCTION routify_internal.purge_expired_nonces(INTEGER) OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION routify_internal.purge_expired_nonces(INTEGER)
    FROM PUBLIC, routify_commuter_role, routify_admin_role, routify_analytics_ro;

-- 3. Private helper: verify signature & return (user_id, key_id, nonce, expires_at)
--    Reuses routify_internal.verify_identity_assertion (constant-time HMAC check).
CREATE OR REPLACE FUNCTION routify_internal.parse_verified_assertion(
    p_assertion     TEXT,
    OUT out_user_id BIGINT,
    OUT out_key_id  VARCHAR(32),
    OUT out_nonce   CHAR(32),
    OUT out_expires TIMESTAMPTZ
)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = routify_internal, pg_catalog
AS $$
DECLARE
    v_parts TEXT[];
BEGIN
    out_user_id := routify_internal.verify_identity_assertion(p_assertion);
    IF out_user_id IS NULL THEN
        RETURN;
    END IF;
    v_parts := string_to_array(p_assertion, ':');
    out_key_id := v_parts[2];
    out_nonce := v_parts[6];
    out_expires := to_timestamp((v_parts[5])::BIGINT);
END;
$$;
ALTER FUNCTION routify_internal.parse_verified_assertion(TEXT) OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION routify_internal.parse_verified_assertion(TEXT)
    FROM PUBLIC, routify_commuter_role, routify_admin_role, routify_analytics_ro;

-- 4. Atomic nonce consumption bound to target (backend_pid, txid).
--    Called on an autocommit connection by bind_signed_identity_assertion() so
--    consumed nonces SURVIVE caller ROLLBACK permanently until expiration purge.
CREATE OR REPLACE FUNCTION public.fn_consume_identity_assertion(
    p_assertion  TEXT,
    p_target_pid INTEGER,
    p_target_txid TEXT
)
RETURNS BIGINT
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = routify_internal, pg_catalog
AS $$
DECLARE
    v_uid       BIGINT;
    v_key_id    VARCHAR(32);
    v_nonce     CHAR(32);
    v_expires   TIMESTAMPTZ;
    v_inserted  INTEGER := 0;
BEGIN
    IF p_target_pid IS NULL OR p_target_pid <= 0 THEN
        RAISE EXCEPTION 'INVALID_BINDING_TARGET: target backend PID must be positive'
            USING ERRCODE = '22023';
    END IF;
    IF p_target_txid IS NULL OR p_target_txid !~ '^[1-9][0-9]*$' THEN
        RAISE EXCEPTION 'INVALID_BINDING_TARGET: target transaction ID must be a positive integer string'
            USING ERRCODE = '22023';
    END IF;

    SELECT out_user_id, out_key_id, out_nonce, out_expires
    INTO v_uid, v_key_id, v_nonce, v_expires
    FROM routify_internal.parse_verified_assertion(p_assertion);

    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'INVALID_IDENTITY_ASSERTION: Signature verification failed, assertion malformed, or expired'
            USING ERRCODE = '28000';
    END IF;

    -- Bounded opportunistic purge of long-expired nonces (zero app DELETE grant needed)
    PERFORM routify_internal.purge_expired_nonces(100);

    INSERT INTO routify_internal.consumed_identity_nonces (
        key_id, nonce, user_id, backend_pid, txid, consumed_at, expires_at
    )
    VALUES (
        v_key_id, v_nonce, v_uid, p_target_pid, p_target_txid, CURRENT_TIMESTAMP, v_expires
    )
    ON CONFLICT (key_id, nonce) DO NOTHING;

    GET DIAGNOSTICS v_inserted = ROW_COUNT;
    IF v_inserted <> 1 THEN
        RAISE EXCEPTION 'ASSERTION_REPLAY_DETECTED: Identity assertion nonce has already been consumed'
            USING ERRCODE = '28000';
    END IF;

    RETURN v_uid;
END;
$$;
ALTER FUNCTION public.fn_consume_identity_assertion(TEXT, INTEGER, TEXT) OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION public.fn_consume_identity_assertion(TEXT, INTEGER, TEXT)
    FROM PUBLIC, routify_analytics_ro;
GRANT EXECUTE ON FUNCTION public.fn_consume_identity_assertion(TEXT, INTEGER, TEXT)
    TO routify_commuter_role, routify_admin_role;

-- 5. Hardened fn_bind_identity_assertion(p_assertion):
--    - Verifies signature & expiration first.
--    - If already pre-consumed by fn_consume_identity_assertion for THIS exact
--      (pg_backend_pid(), pg_current_xact_id()), binds GUC transaction-locally.
--    - If consumed for ANY other backend PID or transaction ID -> raises 28000!
--    - If not yet consumed (e.g. direct SQL call) -> consumes atomically now.
CREATE OR REPLACE FUNCTION public.fn_bind_identity_assertion(p_assertion TEXT)
RETURNS BIGINT
LANGUAGE plpgsql
VOLATILE
SECURITY DEFINER
SET search_path = routify_internal, pg_catalog
AS $$
DECLARE
    v_uid       BIGINT;
    v_key_id    VARCHAR(32);
    v_nonce     CHAR(32);
    v_expires   TIMESTAMPTZ;
    v_pid       INTEGER;
    v_txid      TEXT;
    v_row_pid   INTEGER;
    v_row_txid  TEXT;
    v_row_uid   BIGINT;
    v_inserted  INTEGER := 0;
BEGIN
    SELECT out_user_id, out_key_id, out_nonce, out_expires
    INTO v_uid, v_key_id, v_nonce, v_expires
    FROM routify_internal.parse_verified_assertion(p_assertion);

    IF v_uid IS NULL THEN
        RAISE EXCEPTION 'INVALID_IDENTITY_ASSERTION: Signature verification failed, assertion malformed, or expired'
            USING ERRCODE = '28000';
    END IF;

    v_pid := pg_backend_pid();
    v_txid := pg_current_xact_id()::TEXT;

    -- Try atomic claim for direct SQL callers
    INSERT INTO routify_internal.consumed_identity_nonces (
        key_id, nonce, user_id, backend_pid, txid, consumed_at, expires_at
    )
    VALUES (
        v_key_id, v_nonce, v_uid, v_pid, v_txid, CURRENT_TIMESTAMP, v_expires
    )
    ON CONFLICT (key_id, nonce) DO NOTHING;

    GET DIAGNOSTICS v_inserted = ROW_COUNT;
    IF v_inserted = 0 THEN
        -- Already exists: permit ONLY if bound to this exact backend PID, txid, and user_id
        SELECT c.backend_pid, c.txid, c.user_id
        INTO v_row_pid, v_row_txid, v_row_uid
        FROM routify_internal.consumed_identity_nonces c
        WHERE c.key_id = v_key_id
          AND c.nonce = v_nonce
        LIMIT 1;

        IF v_row_pid IS DISTINCT FROM v_pid
           OR v_row_txid IS DISTINCT FROM v_txid
           OR v_row_uid IS DISTINCT FROM v_uid THEN
            RAISE EXCEPTION 'ASSERTION_REPLAY_DETECTED: Identity assertion nonce has already been consumed by another transaction or connection'
                USING ERRCODE = '28000';
        END IF;
    END IF;

    PERFORM set_config('routify.identity_assertion', p_assertion, true);
    RETURN v_uid;
END;
$$;
ALTER FUNCTION public.fn_bind_identity_assertion(TEXT) OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION public.fn_bind_identity_assertion(TEXT) FROM PUBLIC, routify_analytics_ro;
GRANT EXECUTE ON FUNCTION public.fn_bind_identity_assertion(TEXT)
    TO routify_commuter_role, routify_admin_role;

-- 6. Hardened public.fn_current_app_user_id():
--    Requires ALL THREE:
--      (a) Valid unexpired HMAC-SHA256 signature on routify.identity_assertion,
--      (b) Current transaction has an assigned xid (pg_current_xact_id_if_assigned() IS NOT NULL),
--      (c) Matching row exists in consumed_identity_nonces for exact (key_id, nonce, user_id, pg_backend_pid(), txid).
--    Direct set_config('routify.identity_assertion', ...) WITHOUT binding returns NULL!
CREATE OR REPLACE FUNCTION public.fn_current_app_user_id()
RETURNS BIGINT
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = routify_internal, pg_catalog
AS $$
DECLARE
    v_assertion TEXT;
    v_txid_xid  xid8;
    v_uid       BIGINT;
    v_key_id    VARCHAR(32);
    v_nonce     CHAR(32);
    v_expires   TIMESTAMPTZ;
    v_bound     BOOLEAN := FALSE;
BEGIN
    v_assertion := NULLIF(current_setting('routify.identity_assertion', true), '');
    IF v_assertion IS NULL THEN
        RETURN NULL;
    END IF;

    v_txid_xid := pg_current_xact_id_if_assigned();
    IF v_txid_xid IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT out_user_id, out_key_id, out_nonce, out_expires
    INTO v_uid, v_key_id, v_nonce, v_expires
    FROM routify_internal.parse_verified_assertion(v_assertion);

    IF v_uid IS NULL THEN
        RETURN NULL;
    END IF;

    SELECT EXISTS (
        SELECT 1
        FROM routify_internal.consumed_identity_nonces c
        WHERE c.key_id = v_key_id
          AND c.nonce = v_nonce
          AND c.user_id = v_uid
          AND c.backend_pid = pg_backend_pid()
          AND c.txid = v_txid_xid::TEXT
          AND c.expires_at > CURRENT_TIMESTAMP
    ) INTO v_bound;

    IF NOT v_bound THEN
        RETURN NULL;
    END IF;

    RETURN v_uid;
END;
$$;
ALTER FUNCTION public.fn_current_app_user_id() OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION public.fn_current_app_user_id() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.fn_current_app_user_id()
    TO routify_commuter_role, routify_admin_role, routify_analytics_ro;
