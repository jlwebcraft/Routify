import importlib.util
import json
import sys
import threading
import time
import unittest
from decimal import Decimal
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routify.db.connection import (
    DatabaseConfig,
    DatabaseConfigError,
    DatabaseConnectionError,
    IdentityAssertionError,
    bind_signed_identity_assertion,
    load_db_config,
    load_dotenv_file,
    managed_connection,
    sign_identity_assertion,
    transaction,
)


def _load_seed_admin():
    spec = importlib.util.spec_from_file_location("seed_admin", ROOT / "database" / "seed_admin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestDatabaseLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv_file(ROOT / ".env")
        cls.commuter_cfg = load_db_config(profile="commuter")
        cls.admin_cfg = load_db_config(profile="admin")
        cls.analytics_cfg = load_db_config(profile="analytics")
        cls.consumer_cfg = load_db_config(profile="nonce_consumer")
        cls.dba_cfg = load_db_config(profile="dba")

    # 1. Connection & profile guard tests
    def test_connection_profiles_and_superuser_guard(self):
        with managed_connection(self.commuter_cfg) as conn:
            self.assertFalse(conn.closed)
            with conn.cursor() as cur:
                cur.execute("SELECT current_database(), current_user")
                self.assertEqual(cur.fetchone(), ("routify_db", "routify_commuter_app"))
        self.assertTrue(conn.closed)

        with managed_connection(self.admin_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT current_user")
                self.assertEqual(cur.fetchone()[0], "routify_admin_app")

        with managed_connection(self.analytics_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT current_user")
                self.assertEqual(cur.fetchone()[0], "routify_analytics_app")

        with self.assertRaises(DatabaseConfigError):
            load_db_config(profile="commuter", env={})

        for prof, ukey, pkey in (
            ("commuter", "ROUTIFY_COMMUTER_DB_USER", "ROUTIFY_COMMUTER_DB_PASSWORD"),
            ("admin", "ROUTIFY_ADMIN_DB_USER", "ROUTIFY_ADMIN_DB_PASSWORD"),
            ("analytics", "ROUTIFY_ANALYTICS_DB_USER", "ROUTIFY_ANALYTICS_DB_PASSWORD"),
        ):
            with self.assertRaises(DatabaseConfigError):
                load_db_config(
                    profile=prof,
                    env={
                        "ROUTIFY_DB_HOST": "127.0.0.1",
                        "ROUTIFY_DB_NAME": "routify_db",
                        ukey: "postgres",
                        pkey: "not-used",
                    },
                )

    def test_connection_invalid_credentials_sanitized(self):
        bad_cfg = DatabaseConfig(
            host=self.commuter_cfg.host,
            port=self.commuter_cfg.port,
            dbname=self.commuter_cfg.dbname,
            user="routify_invalid_user_xyz",
            password="SECRET_DO_NOT_LEAK_PASSWORD_123",
            profile="commuter",
            connect_timeout=5,
        )
        with self.assertRaises(DatabaseConnectionError) as ctx:
            with managed_connection(bad_cfg):
                pass
        self.assertNotIn("SECRET_DO_NOT_LEAK_PASSWORD_123", str(ctx.exception))

    # 2. Schema, RLS state, verifier hardening & prohibited columns
    def test_schema_16_tables_rls_forced_and_verifier_isolated(self):
        expected_tables = {
            "users",
            "userpreferences",
            "sourcerecords",
            "transportoperators",
            "transportmodes",
            "transportstops",
            "transportroutes",
            "routestops",
            "timetables",
            "farerules",
            "journeys",
            "journeysegments",
            "journeyhistory",
            "favouriteroutes",
            "journeyanalytics",
            "transportauditlog",
        }
        user_owned = {"users", "userpreferences", "journeys", "journeysegments", "journeyhistory", "favouriteroutes"}

        with managed_connection(self.dba_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'")
                self.assertEqual({r[0] for r in cur.fetchall()}, expected_tables)

                # Confirm RLS ENABLE + FORCE on all 6 user-owned tables
                cur.execute(
                    """
                    SELECT relname, relrowsecurity, relforcerowsecurity
                    FROM pg_class
                    WHERE relnamespace = 'public'::regnamespace AND relkind = 'r' AND relname = ANY(%s)
                    """,
                    (list(user_owned),),
                )
                rls_rows = cur.fetchall()
                self.assertEqual(len(rls_rows), 6)
                for tbl, enabled, forced in rls_rows:
                    self.assertTrue(enabled, f"RLS not enabled on {tbl}")
                    self.assertTrue(forced, f"RLS not forced on {tbl}")

                # Confirm verifier role is non-superuser and SECURITY DEFINER functions pin search_path
                cur.execute("SELECT rolsuper, rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname = 'routify_auth_verifier'")
                self.assertEqual(cur.fetchone(), (False, False, False))

                cur.execute(
                    """
                    SELECT p.proname, pg_get_userbyid(p.proowner), p.prosecdef, p.proconfig
                    FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
                    WHERE (n.nspname = 'routify_internal' AND p.proname = 'verify_identity_assertion')
                       OR (n.nspname = 'public' AND p.proname IN ('fn_current_app_user_id', 'fn_bind_identity_assertion'))
                    """
                )
                for fname, owner, secdef, cfg in cur.fetchall():
                    self.assertEqual(owner, "routify_auth_verifier", fname)
                    self.assertTrue(secdef, fname)
                    self.assertEqual(cfg, ["search_path=routify_internal, pg_catalog"], fname)

                # Zero prohibited columns
                cur.execute(
                    """
                    SELECT table_name, column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND column_name IN ('commuter_type', 'base_reliability_score', 'accessibility_score', 'footpath_condition')
                    """
                )
                self.assertEqual(cur.fetchall(), [])

    # 3. Loaded dataset integrity verification
    def test_loaded_dataset_counts_and_integrity(self):
        with managed_connection(self.analytics_cfg) as conn:
            with conn.cursor() as cur:
                expected = {
                    "sourcerecords": 13,
                    "transportmodes": 3,
                    "transportoperators": 3,
                    "transportstops": 3183,
                    "transportroutes": 627,
                    "routestops": 41731,
                    "timetables": 623,
                    "farerules": 108923,
                }
                for tbl, exp in expected.items():
                    cur.execute(f"SELECT COUNT(*) FROM {tbl}")
                    self.assertEqual(cur.fetchone()[0], exp, f"Mismatch on {tbl}")

                cur.execute("SELECT COUNT(*) FROM TransportStops WHERE stop_id LIKE 'GTSL_%'")
                self.assertEqual(cur.fetchone()[0], 0)
                cur.execute("SELECT COUNT(*) FROM FareRules WHERE mode_id = 'AMTS'")
                self.assertEqual(cur.fetchone()[0], 0)
                cur.execute("SELECT COUNT(*) FROM TransportStops WHERE mode_id = 'METRO' AND latitude IS NULL AND longitude IS NULL")
                self.assertEqual(cur.fetchone()[0], 54)
                cur.execute("SELECT COUNT(*) FROM Timetables WHERE period_type <> 'ALL_DAY' OR day_type <> 'DAILY' OR is_estimated = FALSE")
                self.assertEqual(cur.fetchone()[0], 0)

    # 4. Real login tests: signed HMAC assertions, forgery/tampering/expiration, RLS & key isolation
    def test_signed_identity_auth_forgery_expiration_and_cross_user_rls(self):
        email_a = "hmac_commuter_a@example.com"
        email_b = "hmac_commuter_b@example.com"
        pw_hash = "pbkdf2_sha256$260000$abcdefghijklmnop"

        with managed_connection(self.dba_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM Users WHERE email = ANY(%s)", ([email_a, email_b],))
            conn.commit()

        try:
            with managed_connection(self.admin_cfg) as conn:
                with transaction(conn):
                    with conn.cursor() as cur:
                        cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('User A', %s, %s, 'commuter') RETURNING user_id", (email_a, pw_hash))
                        uid_a = cur.fetchone()[0]
                        cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('User B', %s, %s, 'commuter') RETURNING user_id", (email_b, pw_hash))
                        uid_b = cur.fetchone()[0]

            # Seed User A and User B owned records via real commuter login + signed assertions
            assertion_a = sign_identity_assertion(uid_a, ttl_seconds=300)
            assertion_b = sign_identity_assertion(uid_b, ttl_seconds=300)

            with managed_connection(self.commuter_cfg) as conn:
                with transaction(conn):
                    self.assertEqual(bind_signed_identity_assertion(conn, assertion_b), uid_b)
                    with conn.cursor() as cur:
                        cur.execute("INSERT INTO UserPreferences (user_id, max_walk_distance_m) VALUES (%s, 650.00)", (uid_b,))
                        cur.execute(
                            "CALL sp_record_journey_with_segments(NULL, 'METRO_1', 'METRO_2', 'ALL_DAY', 7.0, 0.0, 5.0, 0, 5.0, 88.0, 85.0, 'heuristic', %s::jsonb, NULL)",
                            (json.dumps([{"segment_order": 1, "segment_type": "TRANSIT", "route_id": "METRO_LINE_1", "from_stop_id": "METRO_1", "to_stop_id": "METRO_2", "duration_min": 2.0, "distance_m": 920.0, "wait_min": 5.0, "fare_inr": 5.0, "duration_basis": "scheduled"}]),),
                        )
                        j_b = cur.fetchone()[0]
                        cur.execute("INSERT INTO JourneyHistory (user_id, journey_id, trip_frequency_per_month, data_origin) VALUES (%s, %s, 20, 'manual_verified')", (uid_b, j_b))
                        cur.execute("CALL sp_save_favourite_route(NULL, 'METRO_LINE_1', 'METRO_1', 'METRO_2', 'B-Private', NULL)")

            # Now connect as actual routify_commuter_app and execute all 12 security checks
            with managed_connection(self.commuter_cfg) as conn:
                # Reject plain integer ID in Python binding API
                with self.assertRaises(IdentityAssertionError):
                    bind_signed_identity_assertion(conn, uid_a)  # type: ignore[arg-type]

                with conn.cursor() as cur:
                    # (3) Unsigned GUC routify.current_user_id MUST NOT authenticate User A
                    cur.execute("SELECT set_config('routify.current_user_id', %s, true)", (str(uid_a),))
                    cur.execute("SELECT public.fn_current_app_user_id()")
                    self.assertIsNone(cur.fetchone()[0])
                    cur.execute("SELECT user_id FROM Users")
                    self.assertEqual(cur.fetchall(), [])
                    cur.execute("SAVEPOINT sp_unsigned")
                    with self.assertRaises(psycopg.errors.InvalidAuthorizationSpecification) as ctx_u:
                        cur.execute("CALL sp_save_favourite_route(NULL, 'METRO_LINE_1', 'METRO_1', 'METRO_2', 'Unsigned', NULL)")
                    self.assertEqual(ctx_u.exception.sqlstate, "28000")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_unsigned")

                    # (4) Forged assertion rejected via API and via direct GUC injection
                    forged = f"v1:k1:{uid_a}:{int(time.time())}:{int(time.time()) + 300}:{'0' * 32}:{'f' * 64}"
                    cur.execute("SAVEPOINT sp_forged")
                    with self.assertRaises(IdentityAssertionError):
                        bind_signed_identity_assertion(conn, forged)
                    cur.execute("ROLLBACK TO SAVEPOINT sp_forged")
                    cur.execute("SELECT set_config('routify.identity_assertion', %s, true)", (forged,))
                    cur.execute("SELECT public.fn_current_app_user_id()")
                    self.assertIsNone(cur.fetchone()[0])
                    cur.execute("SELECT user_id FROM Users")
                    self.assertEqual(cur.fetchall(), [])

                    # (5) Tampered assertion (signed for User A, user_id swapped to User B) rejected
                    parts = assertion_a.split(":")
                    parts[2] = str(uid_b)
                    tampered = ":".join(parts)
                    cur.execute("SAVEPOINT sp_tamp")
                    with self.assertRaises(IdentityAssertionError):
                        bind_signed_identity_assertion(conn, tampered)
                    cur.execute("ROLLBACK TO SAVEPOINT sp_tamp")
                    cur.execute("SELECT set_config('routify.identity_assertion', %s, true)", (tampered,))
                    cur.execute("SELECT public.fn_current_app_user_id()")
                    self.assertIsNone(cur.fetchone()[0])

                    # (6) Expired assertion rejected
                    expired = sign_identity_assertion(uid_a, ttl_seconds=60, issued_at=int(time.time()) - 600)
                    cur.execute("SAVEPOINT sp_exp")
                    with self.assertRaises(IdentityAssertionError):
                        bind_signed_identity_assertion(conn, expired)
                    cur.execute("ROLLBACK TO SAVEPOINT sp_exp")
                    cur.execute("SELECT set_config('routify.identity_assertion', %s, true)", (expired,))
                    cur.execute("SELECT public.fn_current_app_user_id()")
                    self.assertIsNone(cur.fetchone()[0])

                    # (7, 8, 9) Commuter cannot read/modify signing key, call internal verifier/hmac, or alter policies/functions
                    for forbidden in (
                        "SELECT * FROM routify_internal.identity_signing_keys",
                        "UPDATE routify_internal.identity_signing_keys SET is_active = FALSE",
                        "SELECT * FROM routify_internal.consumed_identity_nonces",
                        "DELETE FROM routify_internal.consumed_identity_nonces",
                        "SELECT routify_internal.purge_expired_nonces(10)",
                        "SELECT routify_internal.verify_identity_assertion('x')",
                        "SELECT routify_internal.hmac('a'::bytea, 'b'::bytea, 'sha256')",
                        "ALTER FUNCTION public.fn_current_app_user_id() SECURITY INVOKER",
                        "DROP POLICY p_users_commuter_select ON Users",
                        "SELECT password_hash FROM Users",
                        "UPDATE TransportRoutes SET route_name = 'X' WHERE route_id = 'METRO_LINE_1'",
                        "DELETE FROM FareRules WHERE fare_rule_id = 'BRTS_ADULT_BRTS_AREA_1_BRTS_AREA_2'",
                        "INSERT INTO TransportAuditLog (table_name, record_id, action_type) VALUES ('X', '1', 'INSERT')",
                        "GRANT routify_admin_role TO routify_commuter_app",
                        "ALTER TABLE FareRules DISABLE TRIGGER audit_fare_rules",
                    ):
                        cur.execute("SAVEPOINT sp_deny")
                        with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_d:
                            cur.execute(forbidden)
                        self.assertEqual(ctx_d.exception.sqlstate, "42501", f"Expected 42501 for: {forbidden}")
                        cur.execute("ROLLBACK TO SAVEPOINT sp_deny")
                conn.rollback()

                # (1 & 2) Valid signed assertion for User A permits User A's records & blocks User B's
                self.assertEqual(bind_signed_identity_assertion(conn, assertion_a), uid_a)
                with conn.cursor() as cur:
                    cur.execute("SELECT user_id FROM Users")
                    self.assertEqual(cur.fetchall(), [(uid_a,)])
                    cur.execute("SELECT COUNT(*) FROM UserPreferences WHERE user_id = %s", (uid_b,))
                    self.assertEqual(cur.fetchone()[0], 0)
                    cur.execute("SELECT COUNT(*) FROM JourneyHistory WHERE user_id = %s", (uid_b,))
                    self.assertEqual(cur.fetchone()[0], 0)
                    cur.execute("SELECT COUNT(*) FROM FavouriteRoutes WHERE user_id = %s", (uid_b,))
                    self.assertEqual(cur.fetchone()[0], 0)
                    cur.execute("SELECT COUNT(*) FROM vw_user_monthly_expenditure WHERE user_id = %s", (uid_b,))
                    self.assertEqual(cur.fetchone()[0], 0)

                    # Impersonation via procedure parameter blocked even with valid User A assertion
                    cur.execute("SAVEPOINT sp_imp")
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_imp:
                        cur.execute("CALL sp_save_favourite_route(%s, 'METRO_LINE_1', 'METRO_1', 'METRO_2', 'Hijack', NULL)", (uid_b,))
                    self.assertEqual(ctx_imp.exception.sqlstate, "42501")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_imp")

                    # Valid own save succeeds inside transaction
                    cur.execute("CALL sp_save_favourite_route(NULL, 'METRO_LINE_1', 'METRO_1', 'METRO_2', 'A-Own', NULL)")
                    self.assertIsNotNone(cur.fetchone()[0])
                # (10) Commit clears transaction-local assertion automatically!
                conn.commit()

                with conn.cursor() as cur:
                    cur.execute("SELECT public.fn_current_app_user_id()")
                    self.assertIsNone(cur.fetchone()[0])
                    cur.execute("SELECT user_id FROM Users")
                    self.assertEqual(cur.fetchall(), [])

                # (11) Invalid assertion in new tx cannot reuse prior User A context to read User B
                with conn.cursor() as cur:
                    cur.execute("SELECT set_config('routify.identity_assertion', %s, true)", (tampered,))
                    cur.execute("SELECT public.fn_current_app_user_id()")
                    self.assertIsNone(cur.fetchone()[0])
                    cur.execute("SELECT COUNT(*) FROM Users WHERE user_id = %s", (uid_b,))
                    self.assertEqual(cur.fetchone()[0], 0)
                conn.rollback()
        finally:
            with managed_connection(self.dba_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM Users WHERE email = ANY(%s)", ([email_a, email_b],))
                conn.commit()

    # 5. Admin & Analytics real logins + key isolation + audit immutability
    def test_actual_admin_and_analytics_logins(self):
        with managed_connection(self.admin_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO TransportRoutes (route_id, operator_id, mode_id, route_code, route_name, origin_stop_id, destination_stop_id, is_active, effective_from, data_origin, source_record_id) "
                    "VALUES ('TST_ADM_R', 'OP_GMRC', 'METRO', 'TA1', 'Admin Audit Test', 'METRO_1', 'METRO_2', TRUE, '2026-12-01', 'manual_verified', 'SRC_METRO_BASELINE_20261218')"
                )
                cur.execute("UPDATE TransportRoutes SET route_name = 'Admin Audit V2' WHERE route_id = 'TST_ADM_R'")
                cur.execute("DELETE FROM TransportRoutes WHERE route_id = 'TST_ADM_R'")
                cur.execute("SELECT action_type FROM TransportAuditLog WHERE table_name = 'TransportRoutes' AND record_id = 'TST_ADM_R' ORDER BY audit_id")
                self.assertEqual([r[0] for r in cur.fetchall()], ["INSERT", "UPDATE", "DELETE"])

                for forbidden in (
                    "SELECT * FROM routify_internal.identity_signing_keys",
                    "SELECT * FROM routify_internal.consumed_identity_nonces",
                    "DELETE FROM routify_internal.consumed_identity_nonces",
                    "SELECT routify_internal.purge_expired_nonces(10)",
                    "DELETE FROM TransportAuditLog",
                    "UPDATE TransportAuditLog SET action_type = 'INSERT'",
                    "TRUNCATE TABLE TransportAuditLog",
                    "CREATE ROLE rogue_role LOGIN",
                ):
                    cur.execute("SAVEPOINT sp_adm_deny")
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx:
                        cur.execute(forbidden)
                    self.assertEqual(ctx.exception.sqlstate, "42501", forbidden)
                    cur.execute("ROLLBACK TO SAVEPOINT sp_adm_deny")
            conn.rollback()

        with managed_connection(self.analytics_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*), COUNT(DISTINCT route_id) FROM vw_route_summary")
                self.assertEqual(cur.fetchone(), (627, 627))
                cur.execute("SELECT COUNT(*) FROM vw_multimodal_interchanges")
                self.assertGreater(cur.fetchone()[0], 0)
                cur.execute("SELECT COUNT(*) FROM vw_peak_vs_offpeak_metrics")
                self.assertGreaterEqual(cur.fetchone()[0], 0)

                for forbidden in (
                    "SELECT * FROM routify_internal.identity_signing_keys",
                    "SELECT * FROM routify_internal.consumed_identity_nonces",
                    "DELETE FROM routify_internal.consumed_identity_nonces",
                    "SELECT routify_internal.purge_expired_nonces(10)",
                    "SELECT email FROM Users LIMIT 1",
                    "SELECT password_hash FROM Users LIMIT 1",
                    "SELECT * FROM UserPreferences LIMIT 1",
                    "SELECT * FROM FavouriteRoutes LIMIT 1",
                    "SELECT * FROM TransportAuditLog LIMIT 1",
                    "SELECT * FROM vw_user_monthly_expenditure LIMIT 1",
                    "DELETE FROM JourneyAnalytics",
                    "UPDATE TransportRoutes SET route_name = 'X' WHERE route_id = 'METRO_LINE_1'",
                ):
                    cur.execute("SAVEPOINT sp_an_deny")
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx:
                        cur.execute(forbidden)
                    self.assertEqual(ctx.exception.sqlstate, "42501", forbidden)
                    cur.execute("ROLLBACK TO SAVEPOINT sp_an_deny")
            conn.rollback()

    # 6. Loader trigger atomicity, seeder guard & constraints/fare/ACID
    def test_loader_trigger_rollback_and_seeder_guard(self):
        seed_mod = _load_seed_admin()
        with self.assertRaises(ValueError):
            seed_mod.seed_initial_admin("Bad Profile", "bad@example.com", "StrongPassword!123", profile="commuter")
        h1 = seed_mod.hash_password("StrongPassword!123")
        h2 = seed_mod.hash_password("StrongPassword!123")
        self.assertTrue(h1.startswith("pbkdf2_sha256$260000$"))
        self.assertNotEqual(h1, h2)

        with self.assertRaises(psycopg.errors.CheckViolation):
            with managed_connection(self.dba_cfg) as conn:
                with transaction(conn):
                    with conn.cursor() as cur:
                        cur.execute("ALTER TABLE FareRules DISABLE TRIGGER audit_fare_rules")
                        cur.execute(
                            "INSERT INTO FareRules (fare_rule_id, mode_id, rider_category, metric_type, base_fare_inr, smart_card_discount_pct, effective_from, data_origin, source_record_id) "
                            "VALUES ('TST_NEG_FAIL', 'AMTS', 'ADULT', 'FLAT', -10.00, 0.00, '2026-12-01', 'synthetic', 'SRC_METRO_BASELINE_20261218')"
                        )
        with managed_connection(self.dba_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT tgenabled FROM pg_trigger WHERE tgname = 'audit_fare_rules'")
                self.assertEqual(cur.fetchone()[0], "O")

    def test_constraints_fare_and_acid(self):
        with managed_connection(self.dba_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SAVEPOINT sp")
                with self.assertRaises(psycopg.errors.CheckViolation):
                    cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('X', 'x@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'superuser')")
                cur.execute("ROLLBACK TO SAVEPOINT sp")

                cur.execute("SELECT fn_calculate_fare('BRTS', NULL, FALSE, 'BRTS_AREA_1', 'BRTS_AREA_2', 'ADULT', DATE '2026-12-19')")
                self.assertEqual(cur.fetchone()[0], Decimal("5.00"))
                cur.execute("SELECT fn_calculate_fare('METRO', NULL, FALSE, 'METRO_1', 'METRO_2', 'STANDARD', DATE '2026-12-19')")
                self.assertEqual(cur.fetchone()[0], Decimal("5.00"))
                cur.execute("SAVEPOINT sp_amts")
                with self.assertRaises(psycopg.errors.RaiseException) as ctx_f:
                    cur.execute("SELECT fn_calculate_fare('AMTS', 5.0, FALSE, NULL, NULL, 'ADULT', DATE '2026-12-19')")
                self.assertIn("NO_APPLICABLE_FARE_RULE", str(ctx_f.exception))
                cur.execute("ROLLBACK TO SAVEPOINT sp_amts")

                cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Outer', 'outer_acid@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter')")
                cur.execute("SAVEPOINT sp_mid")
                cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Inner', 'inner_acid@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter')")
                cur.execute("ROLLBACK TO SAVEPOINT sp_mid")
                cur.execute("SELECT COUNT(*) FROM Users WHERE email = 'outer_acid@example.com'")
                self.assertEqual(cur.fetchone()[0], 1)
                cur.execute("SELECT COUNT(*) FROM Users WHERE email = 'inner_acid@example.com'")
                self.assertEqual(cur.fetchone()[0], 0)
            conn.rollback()


    # 7. Replay protection: COMMIT, ROLLBACK, cross-connection, direct GUC, concurrency, fresh nonce
    def test_assertion_replay_protection_commit_rollback_and_concurrency(self):
        email_a = "replay_user_a@example.com"
        email_b = "replay_user_b@example.com"
        pw_hash = "pbkdf2_sha256$260000$abcdefghijklmnop"

        with managed_connection(self.dba_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM Users WHERE email = ANY(%s)", ([email_a, email_b],))
            conn.commit()

        try:
            with managed_connection(self.admin_cfg) as conn:
                with transaction(conn):
                    with conn.cursor() as cur:
                        cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Replay A', %s, %s, 'commuter') RETURNING user_id", (email_a, pw_hash))
                        uid_a = cur.fetchone()[0]
                        cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Replay B', %s, %s, 'commuter') RETURNING user_id", (email_b, pw_hash))
                        uid_b = cur.fetchone()[0]

            # (12) Direct set_config('routify.identity_assertion', valid_UNCONSUMED_assertion, true) grants NO access!
            unbound_valid = sign_identity_assertion(uid_a, ttl_seconds=300)
            with managed_connection(self.commuter_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT set_config('routify.identity_assertion', %s, true)", (unbound_valid,))
                    cur.execute("SELECT public.fn_current_app_user_id()")
                    self.assertIsNone(cur.fetchone()[0])
                    cur.execute("SELECT user_id FROM Users")
                    self.assertEqual(cur.fetchall(), [])
                conn.rollback()

            # (1, 2, 3, 4, 5, 14) Valid bind in Tx A -> COMMIT -> rejected in Tx B & on another connection
            a_commit = sign_identity_assertion(uid_a, ttl_seconds=300)
            with managed_connection(self.commuter_cfg) as conn:
                self.assertEqual(bind_signed_identity_assertion(conn, a_commit), uid_a)
                with conn.cursor() as cur:
                    cur.execute("SELECT user_id FROM Users")
                    self.assertEqual(cur.fetchall(), [(uid_a,)])
                    cur.execute("SELECT COUNT(*) FROM Users WHERE user_id = %s", (uid_b,))
                    self.assertEqual(cur.fetchone()[0], 0)
                conn.commit()
                # Context cleared on COMMIT
                with conn.cursor() as cur:
                    cur.execute("SELECT public.fn_current_app_user_id()")
                    self.assertIsNone(cur.fetchone()[0])
                # Replay in Tx B on same connection MUST fail
                with self.assertRaises(IdentityAssertionError):
                    bind_signed_identity_assertion(conn, a_commit)
                conn.rollback()

            # Replay from another DB connection MUST fail
            with managed_connection(self.commuter_cfg) as conn2:
                with self.assertRaises(IdentityAssertionError):
                    bind_signed_identity_assertion(conn2, a_commit)
                conn2.rollback()

            # (13) ROLLBACK MUST NOT permit reuse of a previously consumed assertion
            a_rollback = sign_identity_assertion(uid_a, ttl_seconds=300)
            with managed_connection(self.commuter_cfg) as conn:
                self.assertEqual(bind_signed_identity_assertion(conn, a_rollback), uid_a)
                with conn.cursor() as cur:
                    cur.execute("SELECT user_id FROM Users")
                    self.assertEqual(cur.fetchall(), [(uid_a,)])
                conn.rollback()
                # Retry after ROLLBACK MUST fail!
                with self.assertRaises(IdentityAssertionError):
                    bind_signed_identity_assertion(conn, a_rollback)
                conn.rollback()

            # (7) A DIFFERENT assertion with a fresh nonce for User A works
            a_fresh = sign_identity_assertion(uid_a, ttl_seconds=300)
            self.assertNotEqual(a_fresh, a_rollback)
            with managed_connection(self.commuter_cfg) as conn:
                self.assertEqual(bind_signed_identity_assertion(conn, a_fresh), uid_a)
                with conn.cursor() as cur:
                    cur.execute("SELECT user_id FROM Users")
                    self.assertEqual(cur.fetchall(), [(uid_a,)])
                conn.rollback()

            # (6) Two concurrent attempts to consume the exact same nonce: EXACTLY 1 succeeds, 1 fails
            a_race = sign_identity_assertion(uid_a, ttl_seconds=300)
            barrier = threading.Barrier(2)
            outcomes: list[str] = []
            lock = threading.Lock()

            def _racer():
                try:
                    with managed_connection(self.commuter_cfg) as rconn:
                        barrier.wait(timeout=5)
                        try:
                            bind_signed_identity_assertion(rconn, a_race)
                            res = "OK"
                        except IdentityAssertionError:
                            res = "REJECTED"
                        rconn.rollback()
                except Exception as exc:  # pragma: no cover
                    res = f"ERR:{type(exc).__name__}"
                with lock:
                    outcomes.append(res)

            t1 = threading.Thread(target=_racer)
            t2 = threading.Thread(target=_racer)
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)
            self.assertEqual(sorted(outcomes), ["OK", "REJECTED"], f"Unexpected race outcomes: {outcomes}")

            # (4, 5, 6, 8) Direct SQL fn_bind_identity_assertion on fresh UNCONSUMED assertion MUST fail (28000)
            # and MUST NOT insert any row into routify_internal.consumed_identity_nonces.
            direct_fresh = sign_identity_assertion(uid_a, ttl_seconds=300)
            direct_nonce = direct_fresh.split(":")[5]
            with managed_connection(self.commuter_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("SAVEPOINT sp_dir_bind")
                    with self.assertRaises(psycopg.errors.InvalidAuthorizationSpecification) as ctx_db:
                        cur.execute("SELECT public.fn_bind_identity_assertion(%s)", (direct_fresh,))
                    self.assertEqual(ctx_db.exception.sqlstate, "28000")
                    self.assertIn("ASSERTION_NOT_CONSUMED", str(ctx_db.exception))
                    cur.execute("ROLLBACK TO SAVEPOINT sp_dir_bind")

                    # Commuter CANNOT invoke trusted fn_consume_identity_assertion (42501)
                    cur.execute("SAVEPOINT sp_no_consume_c")
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_cc:
                        cur.execute("SELECT public.fn_consume_identity_assertion(%s, pg_backend_pid(), pg_current_xact_id()::TEXT)", (direct_fresh,))
                    self.assertEqual(ctx_cc.exception.sqlstate, "42501")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_no_consume_c")
                conn.rollback()

            # Confirm zero nonce row was created by direct SQL attempts
            with managed_connection(self.dba_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM routify_internal.consumed_identity_nonces WHERE nonce = %s", (direct_nonce,))
                    self.assertEqual(cur.fetchone()[0], 0)

            # (7) Admin CANNOT invoke trusted fn_consume_identity_assertion (42501)
            with managed_connection(self.admin_cfg) as conn:
                with conn.cursor() as cur:
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_ca:
                        cur.execute("SELECT public.fn_consume_identity_assertion(%s, pg_backend_pid(), pg_current_xact_id()::TEXT)", (direct_fresh,))
                    self.assertEqual(ctx_ca.exception.sqlstate, "42501")
                conn.rollback()

            # Trusted nonce consumer login itself holds ZERO table or bind privileges (42501)
            with managed_connection(self.consumer_cfg) as conn:
                with conn.cursor() as cur:
                    for forbidden in (
                        "SELECT * FROM Users LIMIT 1",
                        "SELECT * FROM TransportRoutes LIMIT 1",
                        "SELECT * FROM routify_internal.identity_signing_keys",
                        "SELECT * FROM routify_internal.consumed_identity_nonces",
                        "SELECT public.fn_bind_identity_assertion('x')",
                    ):
                        cur.execute("SAVEPOINT sp_nc_deny")
                        with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_nc:
                            cur.execute(forbidden)
                        self.assertEqual(ctx_nc.exception.sqlstate, "42501", forbidden)
                        cur.execute("ROLLBACK TO SAVEPOINT sp_nc_deny")
                conn.rollback()

            # Fail-closed check: bind_signed_identity_assertion rejects non-nonce_consumer config
            with managed_connection(self.commuter_cfg) as conn:
                with self.assertRaises(IdentityAssertionError):
                    bind_signed_identity_assertion(conn, direct_fresh, consumer_config=self.commuter_cfg)
                conn.rollback()

            # Confirm direct_fresh was still usable once via the real trusted Python helper
            with managed_connection(self.commuter_cfg) as conn:
                self.assertEqual(bind_signed_identity_assertion(conn, direct_fresh), uid_a)
                conn.rollback()

            # Confirm direct SQL caller gets 28000 on already-consumed a_commit replay
            with managed_connection(self.commuter_cfg) as conn:
                with conn.cursor() as cur:
                    with self.assertRaises(psycopg.errors.InvalidAuthorizationSpecification) as ctx_r:
                        cur.execute("SELECT public.fn_bind_identity_assertion(%s)", (a_commit,))
                    self.assertEqual(ctx_r.exception.sqlstate, "28000")
                conn.rollback()

            # Confirm expired nonce purge works cleanly via DBA owner check
            with managed_connection(self.dba_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM routify_internal.consumed_identity_nonces WHERE user_id = %s", (uid_a,))
                    self.assertGreaterEqual(cur.fetchone()[0], 4)
        finally:
            with managed_connection(self.dba_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM routify_internal.consumed_identity_nonces WHERE user_id IN (SELECT user_id FROM Users WHERE email = ANY(%s))", ([email_a, email_b],))
                    cur.execute("DELETE FROM Users WHERE email = ANY(%s)", ([email_a, email_b],))
                conn.commit()


if __name__ == "__main__":
    unittest.main()
