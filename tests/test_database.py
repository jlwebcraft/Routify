import importlib.util
import json
import sys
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
    load_db_config,
    load_dotenv_file,
    managed_connection,
    set_session_user_context,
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

        # Missing env fails
        with self.assertRaises(DatabaseConfigError):
            load_db_config(profile="commuter", env={})

        # Normal app profiles must refuse postgres superuser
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

    # 2. Schema, RLS state & prohibited columns
    def test_schema_16_tables_rls_forced_and_prohibited_columns_absent(self):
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

                # Confirm prohibited columns absent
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

    # 4. Real login tests: Commuter cross-user RLS, ownership & privilege denials
    def test_actual_commuter_login_permissions_and_cross_user_rls(self):
        email_a = "rls_commuter_a@example.com"
        email_b = "rls_commuter_b@example.com"
        pw_hash = "pbkdf2_sha256$260000$abcdefghijklmnop"

        # Setup two isolated commuter users via admin login; guaranteed cleanup in finally
        with managed_connection(self.dba_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM Users WHERE email = ANY(%s)", ([email_a, email_b],))
            conn.commit()

        try:
            with managed_connection(self.admin_cfg) as conn:
                with transaction(conn):
                    with conn.cursor() as cur:
                        cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Commuter A', %s, %s, 'commuter') RETURNING user_id", (email_a, pw_hash))
                        uid_a = cur.fetchone()[0]
                        cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Commuter B', %s, %s, 'commuter') RETURNING user_id", (email_b, pw_hash))
                        uid_b = cur.fetchone()[0]

            # Seed User B's preferences, journey, history & favourite via commuter login under User B's context
            with managed_connection(self.commuter_cfg) as conn:
                with transaction(conn):
                    set_session_user_context(conn, uid_b)
                    with conn.cursor() as cur:
                        cur.execute("INSERT INTO UserPreferences (user_id, max_walk_distance_m) VALUES (%s, 650.00)", (uid_b,))
                        segs_b = json.dumps([
                            {
                                "segment_order": 1,
                                "segment_type": "TRANSIT",
                                "route_id": "METRO_LINE_1",
                                "from_stop_id": "METRO_1",
                                "to_stop_id": "METRO_2",
                                "duration_min": 2.0,
                                "distance_m": 920.0,
                                "wait_min": 5.0,
                                "fare_inr": 5.0,
                                "duration_basis": "scheduled",
                            }
                        ])
                        cur.execute(
                            "CALL sp_record_journey_with_segments(NULL, 'METRO_1', 'METRO_2', 'ALL_DAY', 7.0, 0.0, 5.0, 0, 5.0, 88.0, 85.0, 'heuristic_estimated_headway', %s::jsonb, NULL)",
                            (segs_b,),
                        )
                        j_b = cur.fetchone()[0]
                        cur.execute("INSERT INTO JourneyHistory (user_id, journey_id, trip_frequency_per_month, data_origin) VALUES (%s, %s, 20, 'manual_verified')", (uid_b, j_b))
                        cur.execute("CALL sp_save_favourite_route(NULL, 'METRO_LINE_1', 'METRO_1', 'METRO_2', 'B-Secret-Route', NULL)")

            # Now connect as actual routify_commuter_app authenticated as User A
            with managed_connection(self.commuter_cfg) as conn:
                with conn.cursor() as cur:
                    # Without session identity -> procedure fails 28000 UNAUTHENTICATED
                    cur.execute("SAVEPOINT sp_noauth")
                    with self.assertRaises(psycopg.errors.InvalidAuthorizationSpecification) as ctx_unauth:
                        cur.execute("CALL sp_save_favourite_route(NULL, 'METRO_LINE_1', 'METRO_1', 'METRO_2', 'NoAuth', NULL)")
                    self.assertEqual(ctx_unauth.exception.sqlstate, "28000")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_noauth")

                    # Bind User A's transaction-local identity
                    set_session_user_context(conn, uid_a)

                    # Permitted catalog read & fare function
                    cur.execute("SELECT COUNT(*) FROM TransportRoutes")
                    self.assertEqual(cur.fetchone()[0], 627)
                    cur.execute("SELECT fn_calculate_fare('BRTS', NULL, FALSE, 'BRTS_AREA_1', 'BRTS_AREA_2', 'ADULT', DATE '2026-12-19')")
                    self.assertEqual(cur.fetchone()[0], Decimal("5.00"))

                    # Cannot read password_hash
                    cur.execute("SAVEPOINT sp_pw")
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_pw:
                        cur.execute("SELECT password_hash FROM Users WHERE user_id = %s", (uid_a,))
                    self.assertEqual(ctx_pw.exception.sqlstate, "42501")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_pw")

                    # Cannot read User B's rows across ALL user-owned tables + view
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

                    # Cannot INSERT UserPreferences or FavouriteRoutes for User B (RLS WITH CHECK -> 42501)
                    cur.execute("SAVEPOINT sp_xins")
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_xi:
                        cur.execute("INSERT INTO UserPreferences (user_id, max_walk_distance_m) VALUES (%s, 500.00)", (uid_b,))
                    self.assertEqual(ctx_xi.exception.sqlstate, "42501")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_xins")

                    # Cannot DELETE User B's favourite (0 rows affected)
                    cur.execute("DELETE FROM FavouriteRoutes WHERE user_id = %s", (uid_b,))
                    self.assertEqual(cur.rowcount, 0)

                    # Cannot call procedures on behalf of User B (42501 UNAUTHORIZED_USER_IMPERSONATION)
                    cur.execute("SAVEPOINT sp_imp1")
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_imp1:
                        cur.execute("CALL sp_save_favourite_route(%s, 'METRO_LINE_1', 'METRO_1', 'METRO_2', 'Hijack', NULL)", (uid_b,))
                    self.assertEqual(ctx_imp1.exception.sqlstate, "42501")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_imp1")

                    cur.execute("SAVEPOINT sp_imp2")
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_imp2:
                        cur.execute(
                            "CALL sp_record_journey_with_segments(%s, 'METRO_1', 'METRO_2', 'ALL_DAY', 5.0, 0.0, 2.0, 0, 5.0, 80.0, 80.0, 'heuristic', %s::jsonb, NULL)",
                            (uid_b, json.dumps([{"segment_order": 1, "segment_type": "TRANSIT", "route_id": "METRO_LINE_1", "from_stop_id": "METRO_1", "to_stop_id": "METRO_2", "duration_min": 5.0, "distance_m": 500.0, "wait_min": 0.0, "fare_inr": 5.0, "duration_basis": "scheduled"}])),
                        )
                    self.assertEqual(ctx_imp2.exception.sqlstate, "42501")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_imp2")

                    # Cannot mutate transport routes, fare rules, audit log, triggers, or grant itself roles
                    for sql_stmt in (
                        "UPDATE TransportRoutes SET route_name = 'Hacked' WHERE route_id = 'METRO_LINE_1'",
                        "DELETE FROM FareRules WHERE fare_rule_id = 'BRTS_ADULT_BRTS_AREA_1_BRTS_AREA_2'",
                        "INSERT INTO TransportAuditLog (table_name, record_id, action_type) VALUES ('X', '1', 'INSERT')",
                        "GRANT routify_admin_role TO routify_commuter_app",
                        "ALTER TABLE FareRules DISABLE TRIGGER audit_fare_rules",
                    ):
                        cur.execute("SAVEPOINT sp_deny")
                        with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx_d:
                            cur.execute(sql_stmt)
                        self.assertEqual(ctx_d.exception.sqlstate, "42501", f"Expected 42501 for: {sql_stmt}")
                        cur.execute("ROLLBACK TO SAVEPOINT sp_deny")
                conn.rollback()

            # Confirm User B's favourite survived untouched
            with managed_connection(self.admin_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM FavouriteRoutes WHERE user_id = %s", (uid_b,))
                    self.assertEqual(cur.fetchone()[0], 1)
        finally:
            with managed_connection(self.dba_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM Users WHERE email = ANY(%s)", ([email_a, email_b],))
                conn.commit()

    # 5. Real login tests: Admin & Analytics roles + audit immutability + trigger tests
    def test_actual_admin_and_analytics_logins(self):
        # Admin login: CRUD routes/fares with audit triggers; cannot alter/delete/truncate audit log or create roles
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
                    "DELETE FROM TransportAuditLog",
                    "UPDATE TransportAuditLog SET action_type = 'INSERT'",
                    "TRUNCATE TABLE TransportAuditLog",
                    "CREATE ROLE rogue_role LOGIN",
                ):
                    cur.execute("SAVEPOINT sp_adm_deny")
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege) as ctx:
                        cur.execute(forbidden)
                    self.assertEqual(ctx.exception.sqlstate, "42501")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_adm_deny")
            conn.rollback()

        # Analytics login: can read approved views/catalog; cannot read Users/password_hash/user-PII view or mutate anything
        with managed_connection(self.analytics_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*), COUNT(DISTINCT route_id) FROM vw_route_summary")
                self.assertEqual(cur.fetchone(), (627, 627))
                cur.execute("SELECT COUNT(*) FROM vw_multimodal_interchanges")
                self.assertGreater(cur.fetchone()[0], 0)
                cur.execute("SELECT COUNT(*) FROM vw_peak_vs_offpeak_metrics")
                self.assertGreaterEqual(cur.fetchone()[0], 0)

                for forbidden in (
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
                    self.assertEqual(ctx.exception.sqlstate, "42501", f"Expected 42501 for: {forbidden}")
                    cur.execute("ROLLBACK TO SAVEPOINT sp_an_deny")
            conn.rollback()

    # 6. Loader trigger atomicity on failure + seeder privilege guard + existing constraints/ACID
    def test_loader_trigger_rollback_and_seeder_guard(self):
        # Seeder must refuse commuter profile
        seed_mod = _load_seed_admin()
        with self.assertRaises(ValueError):
            seed_mod.seed_initial_admin("Bad Profile", "bad@example.com", "StrongPassword!123", profile="commuter")
        h1 = seed_mod.hash_password("StrongPassword!123")
        h2 = seed_mod.hash_password("StrongPassword!123")
        self.assertTrue(h1.startswith("pbkdf2_sha256$260000$"))
        self.assertNotEqual(h1, h2)

        # Simulate failure AFTER DISABLE TRIGGER inside transaction(): trigger MUST remain enabled ('O')
        with self.assertRaises(psycopg.errors.CheckViolation):
            with managed_connection(self.dba_cfg) as conn:
                with transaction(conn):
                    with conn.cursor() as cur:
                        cur.execute("ALTER TABLE FareRules DISABLE TRIGGER audit_fare_rules")
                        # Deliberate CHECK violation (negative fare) inside bulk-load transaction
                        cur.execute(
                            "INSERT INTO FareRules (fare_rule_id, mode_id, rider_category, metric_type, base_fare_inr, smart_card_discount_pct, effective_from, data_origin, source_record_id) "
                            "VALUES ('TST_NEG_FAIL', 'AMTS', 'ADULT', 'FLAT', -10.00, 0.00, '2026-12-01', 'synthetic', 'SRC_METRO_BASELINE_20261218')"
                        )

        with managed_connection(self.dba_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT tgenabled FROM pg_trigger WHERE tgname = 'audit_fare_rules'")
                self.assertEqual(cur.fetchone()[0], "O")

    def test_constraints_procedures_fare_and_acid(self):
        with managed_connection(self.dba_cfg) as conn:
            with conn.cursor() as cur:
                # Constraints
                cur.execute("SAVEPOINT sp")
                with self.assertRaises(psycopg.errors.CheckViolation):
                    cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('X', 'x@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'superuser')")
                cur.execute("ROLLBACK TO SAVEPOINT sp")

                with self.assertRaises(psycopg.errors.CheckViolation):
                    cur.execute("INSERT INTO TransportStops (stop_id, stop_name, mode_id, latitude, longitude, is_interchange, data_origin, source_record_id) VALUES ('T_U', 'U', 'AMTS', 23.02, NULL, FALSE, 'manual_verified', 'SRC_METRO_BASELINE_20261218')")
                cur.execute("ROLLBACK TO SAVEPOINT sp")

                with self.assertRaises(psycopg.errors.CheckViolation):
                    cur.execute("INSERT INTO JourneyAnalytics (route_id, period_type, measurement_type, avg_duration_min, median_duration_min, std_dev_duration_min, heuristic_stability_indicator, empirical_reliability_score, data_origin) VALUES ('METRO_LINE_1', 'ALL_DAY', 'scheduled', 44, 44, 0, 85, 95, 'manual_verified')")
                cur.execute("ROLLBACK TO SAVEPOINT sp")

                # fn_calculate_fare: BRTS valid, Metro valid, AMTS raises error (never 0.00)
                cur.execute("SELECT fn_calculate_fare('BRTS', NULL, FALSE, 'BRTS_AREA_1', 'BRTS_AREA_2', 'ADULT', DATE '2026-12-19')")
                self.assertEqual(cur.fetchone()[0], Decimal("5.00"))
                cur.execute("SELECT fn_calculate_fare('METRO', NULL, FALSE, 'METRO_1', 'METRO_2', 'STANDARD', DATE '2026-12-19')")
                self.assertEqual(cur.fetchone()[0], Decimal("5.00"))
                cur.execute("SAVEPOINT sp_amts")
                with self.assertRaises(psycopg.errors.RaiseException) as ctx_f:
                    cur.execute("SELECT fn_calculate_fare('AMTS', 5.0, FALSE, NULL, NULL, 'ADULT', DATE '2026-12-19')")
                self.assertIn("NO_APPLICABLE_FARE_RULE", str(ctx_f.exception))
                cur.execute("ROLLBACK TO SAVEPOINT sp_amts")

                # SAVEPOINT partial rollback
                cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Outer', 'outer_acid@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter')")
                cur.execute("SAVEPOINT sp_mid")
                cur.execute("INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Inner', 'inner_acid@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter')")
                cur.execute("ROLLBACK TO SAVEPOINT sp_mid")
                cur.execute("SELECT COUNT(*) FROM Users WHERE email = 'outer_acid@example.com'")
                self.assertEqual(cur.fetchone()[0], 1)
                cur.execute("SELECT COUNT(*) FROM Users WHERE email = 'inner_acid@example.com'")
                self.assertEqual(cur.fetchone()[0], 0)
            conn.rollback()


if __name__ == "__main__":
    unittest.main()
