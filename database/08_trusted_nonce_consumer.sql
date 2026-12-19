-- =============================================================================
-- Routify — Trusted Nonce Consumption Boundary (Close Direct-SQL Rollback Path)
-- File: database/08_trusted_nonce_consumer.sql
-- Target DBMS: PostgreSQL 18.4 (additive migration on existing routify_db)
--
-- Closes the direct-SQL rollback replay path:
--   1. Revokes EXECUTE on public.fn_consume_identity_assertion() from PUBLIC,
--      routify_commuter_role, routify_admin_role, and routify_analytics_ro.
--   2. Grants EXECUTE on fn_consume_identity_assertion() strictly to dedicated
--      minimal-privilege role `routify_nonce_consumer` (NO table/schema grants,
--      NOSUPERUSER, NOINHERIT, NOBYPASSRLS, zero membership in app/admin roles).
--   3. Removes the transactional INSERT fallback from fn_bind_identity_assertion():
--      fn_bind_identity_assertion() ONLY verifies that a matching row already
--      exists in routify_internal.consumed_identity_nonces for (key_id, nonce,
--      user_id, pg_backend_pid(), pg_current_xact_id()).
-- =============================================================================

-- 1. Create dedicated minimal-privilege trusted consumer role (password set locally via provision_nonce_consumer.py)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'routify_nonce_consumer') THEN
        CREATE ROLE routify_nonce_consumer NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;
END;
$$;

-- 2. Lock down public.fn_consume_identity_assertion() strictly to routify_nonce_consumer
REVOKE ALL ON FUNCTION public.fn_consume_identity_assertion(TEXT, INTEGER, TEXT)
    FROM PUBLIC, routify_commuter_role, routify_admin_role, routify_analytics_ro;

GRANT USAGE ON SCHEMA public TO routify_nonce_consumer;
GRANT EXECUTE ON FUNCTION public.fn_consume_identity_assertion(TEXT, INTEGER, TEXT)
    TO routify_nonce_consumer;

-- Explicitly ensure routify_nonce_consumer holds zero privileges on application/internal tables
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM routify_nonce_consumer;
REVOKE ALL ON SCHEMA routify_internal FROM routify_nonce_consumer;

-- 3. Remove transactional INSERT fallback from public.fn_bind_identity_assertion():
--    MUST find an already-committed consumed nonce bound to this exact (pid, txid, user_id).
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
    v_row_exp   TIMESTAMPTZ;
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

    -- Read-only lookup: ZERO INSERT fallback permitted in caller's transaction!
    SELECT c.backend_pid, c.txid, c.user_id, c.expires_at
    INTO v_row_pid, v_row_txid, v_row_uid, v_row_exp
    FROM routify_internal.consumed_identity_nonces c
    WHERE c.key_id = v_key_id
      AND c.nonce = v_nonce
    LIMIT 1;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'ASSERTION_NOT_CONSUMED: Identity assertion nonce has not been consumed by the trusted nonce consumer'
            USING ERRCODE = '28000';
    END IF;

    IF v_row_pid IS DISTINCT FROM v_pid
       OR v_row_txid IS DISTINCT FROM v_txid
       OR v_row_uid IS DISTINCT FROM v_uid
       OR v_row_exp <= CURRENT_TIMESTAMP THEN
        RAISE EXCEPTION 'ASSERTION_REPLAY_DETECTED: Identity assertion nonce is bound to another transaction, connection, or user'
            USING ERRCODE = '28000';
    END IF;

    PERFORM set_config('routify.identity_assertion', p_assertion, true);
    RETURN v_uid;
END;
$$;
ALTER FUNCTION public.fn_bind_identity_assertion(TEXT) OWNER TO routify_auth_verifier;
REVOKE ALL ON FUNCTION public.fn_bind_identity_assertion(TEXT)
    FROM PUBLIC, routify_analytics_ro, routify_nonce_consumer;
GRANT EXECUTE ON FUNCTION public.fn_bind_identity_assertion(TEXT)
    TO routify_commuter_role, routify_admin_role;
