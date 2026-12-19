import json
import os
import sys
import unittest
from datetime import date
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
    managed_connection,
)


def _get_live_config() -> DatabaseConfig:
    env = dict(os.environ)
    env.setdefault("ROUTIFY_DB_NAME", "routify_db")
    return load_db_config(env)


class TestDatabaseLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = _get_live_config()

    # 1. Connection tests
    def test_connection_success_and_cleanup(self):
        with managed_connection(self.cfg) as conn:
            self.assertFalse(conn.closed)
            with conn.cursor() as cur:
                cur.execute("SELECT current_database(), version()")
                db_name, ver = cur.fetchone()
                self.assertEqual(db_name, "routify_db")
                self.assertIn("PostgreSQL 18", ver)
        self.assertTrue(conn.closed)

    def test_connection_missing_config_raises(self):
        with self.assertRaises(DatabaseConfigError):
            load_db_config({})
        # Even if unrelated DB_NAME is set, missing ROUTIFY_DB_NAME must fail
        with self.assertRaises(DatabaseConfigError):
            load_db_config({"DB_HOST": "localhost", "DB_NAME": "supply_chain_db", "DB_USERNAME": "postgres", "DB_PASSWORD": "x"})

    def test_connection_invalid_credentials_sanitized(self):
        bad_cfg = DatabaseConfig(
            host=self.cfg.host,
            port=self.cfg.port,
            dbname=self.cfg.dbname,
            user="routify_invalid_user_xyz",
            password="SECRET_DO_NOT_LEAK_PASSWORD_123",
            connect_timeout=5,
        )
        with self.assertRaises(DatabaseConnectionError) as ctx:
            with managed_connection(bad_cfg):
                pass
        self.assertNotIn("SECRET_DO_NOT_LEAK_PASSWORD_123", str(ctx.exception))

    # 2. Schema, table inventory & negative constraint tests
    def test_schema_16_tables_and_prohibited_columns_absent(self):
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
        with managed_connection(self.cfg) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT table_name
                    FROM information_schema.tables
                    WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
                    """
                )
                found = {r[0] for r in cur.fetchall()}
                self.assertEqual(found, expected_tables)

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

                # Confirm PKs & FKs exist
                cur.execute("SELECT COUNT(*) FROM information_schema.table_constraints WHERE constraint_schema = 'public' AND constraint_type = 'PRIMARY KEY'")
                self.assertEqual(cur.fetchone()[0], 16)
                cur.execute("SELECT COUNT(*) FROM information_schema.table_constraints WHERE constraint_schema = 'public' AND constraint_type = 'FOREIGN KEY'")
                self.assertGreaterEqual(cur.fetchone()[0], 20)

    def test_constraints_reject_invalid_values(self):
        with managed_connection(self.cfg) as conn:
            with conn.cursor() as cur:
                # 1. Invalid user role rejected
                cur.execute("SAVEPOINT sp")
                with self.assertRaises(psycopg.errors.CheckViolation):
                    cur.execute(
                        "INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Bad Role', 'badrole@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'superuser')"
                    )
                cur.execute("ROLLBACK TO SAVEPOINT sp")

                # 2. Unpaired stop coordinates rejected
                with self.assertRaises(psycopg.errors.CheckViolation):
                    cur.execute(
                        "INSERT INTO TransportStops (stop_id, stop_name, mode_id, latitude, longitude, is_interchange, data_origin, source_record_id) "
                        "VALUES ('TST_UNPAIRED', 'Unpaired', 'AMTS', 23.020000, NULL, FALSE, 'manual_verified', 'SRC_METRO_BASELINE_20261218')"
                    )
                cur.execute("ROLLBACK TO SAVEPOINT sp")

                # 3. Out-of-bounds stop coordinates rejected
                with self.assertRaises(psycopg.errors.CheckViolation):
                    cur.execute(
                        "INSERT INTO TransportStops (stop_id, stop_name, mode_id, latitude, longitude, is_interchange, data_origin, source_record_id) "
                        "VALUES ('TST_OOB', 'OutOfBounds', 'AMTS', 19.076000, 72.877700, FALSE, 'manual_verified', 'SRC_METRO_BASELINE_20261218')"
                    )
                cur.execute("ROLLBACK TO SAVEPOINT sp")

                # 4. Route effective_to < effective_from rejected
                with self.assertRaises(psycopg.errors.CheckViolation):
                    cur.execute(
                        "INSERT INTO TransportRoutes (route_id, operator_id, mode_id, route_code, route_name, origin_stop_id, destination_stop_id, is_active, effective_from, effective_to, data_origin, source_record_id) "
                        "VALUES ('TST_BADDATE', 'OP_GMRC', 'METRO', 'T1', 'Bad Date', 'METRO_1', 'METRO_2', TRUE, '2026-12-01', '2026-11-01', 'manual_verified', 'SRC_METRO_BASELINE_20261218')"
                    )
                cur.execute("ROLLBACK TO SAVEPOINT sp")

                # 5. empirical_reliability_score non-NULL when measurement_type != 'measured' rejected
                with self.assertRaises(psycopg.errors.CheckViolation):
                    cur.execute(
                        "INSERT INTO JourneyAnalytics (route_id, period_type, measurement_type, avg_duration_min, median_duration_min, std_dev_duration_min, heuristic_stability_indicator, empirical_reliability_score, data_origin) "
                        "VALUES ('METRO_LINE_1', 'ALL_DAY', 'scheduled', 44.0, 44.0, 0.0, 85.0, 92.0, 'manual_verified')"
                    )
                cur.execute("ROLLBACK TO SAVEPOINT sp")

                # 6. Duplicate user email rejected (UNIQUE)
                cur.execute(
                    "INSERT INTO Users (full_name, email, password_hash, role) VALUES ('User One', 'dup@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter')"
                )
                cur.execute("SAVEPOINT sp_dup")
                with self.assertRaises(psycopg.errors.UniqueViolation):
                    cur.execute(
                        "INSERT INTO Users (full_name, email, password_hash, role) VALUES ('User Two', 'dup@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter')"
                    )
                cur.execute("ROLLBACK TO SAVEPOINT sp_dup")

                # 7. FK violation rejected
                with self.assertRaises(psycopg.errors.ForeignKeyViolation):
                    cur.execute(
                        "INSERT INTO UserPreferences (user_id) VALUES (999999999)"
                    )
                cur.execute("ROLLBACK TO SAVEPOINT sp_dup")
            conn.rollback()

    # 3. Loaded dataset integrity verification
    def test_loaded_dataset_counts_and_integrity(self):
        with managed_connection(self.cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM SourceRecords")
                self.assertEqual(cur.fetchone()[0], 13)
                cur.execute("SELECT COUNT(*) FROM TransportModes")
                self.assertEqual(cur.fetchone()[0], 3)
                cur.execute("SELECT COUNT(*) FROM TransportOperators")
                self.assertEqual(cur.fetchone()[0], 3)
                cur.execute("SELECT COUNT(*) FROM TransportStops")
                self.assertEqual(cur.fetchone()[0], 3183)
                cur.execute("SELECT COUNT(*) FROM TransportRoutes")
                self.assertEqual(cur.fetchone()[0], 627)
                cur.execute("SELECT COUNT(*) FROM RouteStops")
                self.assertEqual(cur.fetchone()[0], 41731)
                cur.execute("SELECT COUNT(*) FROM Timetables")
                self.assertEqual(cur.fetchone()[0], 623)
                cur.execute("SELECT COUNT(*) FROM FareRules")
                self.assertEqual(cur.fetchone()[0], 108923)

                # Zero GTSL records
                cur.execute("SELECT COUNT(*) FROM TransportStops WHERE stop_id LIKE 'GTSL_%'")
                self.assertEqual(cur.fetchone()[0], 0)
                cur.execute("SELECT COUNT(*) FROM TransportOperators WHERE operator_id = 'OP_GTSL'")
                self.assertEqual(cur.fetchone()[0], 0)

                # Zero AMTS fare rules (official fares remain unavailable)
                cur.execute("SELECT COUNT(*) FROM FareRules WHERE mode_id = 'AMTS'")
                self.assertEqual(cur.fetchone()[0], 0)

                # All 54 Metro stations preserve honest NULL coordinates
                cur.execute("SELECT COUNT(*) FROM TransportStops WHERE mode_id = 'METRO' AND latitude IS NULL AND longitude IS NULL")
                self.assertEqual(cur.fetchone()[0], 54)

                # Zero invented PEAK/OFF_PEAK GTFS timetable rows
                cur.execute("SELECT COUNT(*) FROM Timetables WHERE period_type <> 'ALL_DAY' OR day_type <> 'DAILY' OR is_estimated = FALSE")
                self.assertEqual(cur.fetchone()[0], 0)

    # 4. CRUD, Joins, Aggregations, GROUP BY, HAVING, Subqueries & Views
    def test_crud_joins_aggregations_subqueries_and_views(self):
        with managed_connection(self.cfg) as conn:
            with conn.cursor() as cur:
                # CRUD inside rolled-back tx
                cur.execute(
                    "INSERT INTO Users (full_name, email, password_hash, role) VALUES ('CRUD User', 'crud@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter') RETURNING user_id"
                )
                uid = cur.fetchone()[0]
                cur.execute("SELECT full_name FROM Users WHERE user_id = %s", (uid,))
                self.assertEqual(cur.fetchone()[0], "CRUD User")
                cur.execute("UPDATE Users SET full_name = 'CRUD Updated' WHERE user_id = %s", (uid,))
                cur.execute("SELECT full_name FROM Users WHERE user_id = %s", (uid,))
                self.assertEqual(cur.fetchone()[0], "CRUD Updated")
                cur.execute("DELETE FROM Users WHERE user_id = %s", (uid,))
                cur.execute("SELECT COUNT(*) FROM Users WHERE user_id = %s", (uid,))
                self.assertEqual(cur.fetchone()[0], 0)

                # INNER JOIN + GROUP BY + HAVING
                cur.execute(
                    """
                    SELECT m.mode_id, COUNT(r.route_id) AS cnt
                    FROM TransportModes m
                    INNER JOIN TransportRoutes r ON r.mode_id = m.mode_id
                    GROUP BY m.mode_id
                    HAVING COUNT(r.route_id) >= 4
                    ORDER BY m.mode_id
                    """
                )
                self.assertEqual(cur.fetchall(), [("AMTS", 474), ("BRTS", 149), ("METRO", 4)])

                # LEFT JOIN + subquery (routes exceeding mode-average stop count)
                cur.execute(
                    """
                    WITH route_len AS (
                        SELECT r.route_id, r.mode_id, COUNT(rs.stop_id) AS stop_cnt
                        FROM TransportRoutes r
                        LEFT JOIN RouteStops rs ON rs.route_id = r.route_id
                        GROUP BY r.route_id, r.mode_id
                    )
                    SELECT COUNT(*)
                    FROM route_len rl
                    WHERE rl.stop_cnt > (
                        SELECT AVG(rl2.stop_cnt) FROM route_len rl2 WHERE rl2.mode_id = rl.mode_id
                    )
                    """
                )
                self.assertGreater(cur.fetchone()[0], 0)

                # All 4 views execute cleanly and vw_route_summary has zero 1:N fanout
                cur.execute("SELECT COUNT(*), COUNT(DISTINCT route_id) FROM vw_route_summary")
                total_v, distinct_v = cur.fetchone()
                self.assertEqual(total_v, 627)
                self.assertEqual(distinct_v, 627)

                cur.execute("SELECT COUNT(*) FROM vw_multimodal_interchanges")
                self.assertGreater(cur.fetchone()[0], 0)
                cur.execute("SELECT COUNT(*) FROM vw_user_monthly_expenditure")
                self.assertGreaterEqual(cur.fetchone()[0], 0)
                cur.execute("SELECT COUNT(*) FROM vw_peak_vs_offpeak_metrics")
                self.assertGreaterEqual(cur.fetchone()[0], 0)
            conn.rollback()

    # 5. Stored procedures, function & triggers
    def test_procedures_function_and_audit_triggers(self):
        with managed_connection(self.cfg) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Proc User', 'proc@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter') RETURNING user_id"
                )
                uid = cur.fetchone()[0]

                # Valid sp_record_journey_with_segments
                segs_ok = json.dumps([
                    {
                        "segment_order": 1,
                        "segment_type": "WALK",
                        "route_id": None,
                        "from_stop_id": "METRO_1",
                        "to_stop_id": "METRO_1",
                        "duration_min": 3.0,
                        "distance_m": 225.0,
                        "wait_min": 0.0,
                        "fare_inr": None,
                        "duration_basis": "walk_estimated",
                    },
                    {
                        "segment_order": 2,
                        "segment_type": "TRANSIT",
                        "route_id": "METRO_LINE_1",
                        "from_stop_id": "METRO_1",
                        "to_stop_id": "METRO_2",
                        "duration_min": 2.0,
                        "distance_m": 920.0,
                        "wait_min": 6.0,
                        "fare_inr": 5.0,
                        "duration_basis": "scheduled",
                    },
                ])
                cur.execute(
                    "CALL sp_record_journey_with_segments(%s, 'METRO_1', 'METRO_2', 'ALL_DAY', 11.0, 225.0, 6.0, 0, 5.0, 88.5, 82.0, 'heuristic_estimated_headway', %s::jsonb, NULL)",
                    (uid, segs_ok),
                )
                jid = cur.fetchone()[0]
                self.assertIsNotNone(jid)
                cur.execute("SELECT COUNT(*) FROM JourneySegments WHERE journey_id = %s", (jid,))
                self.assertEqual(cur.fetchone()[0], 2)

                # Invalid WALK segment with non-null route_id must fail cleanly (no partial insert)
                cur.execute("SELECT COUNT(*) FROM Journeys")
                before_j = cur.fetchone()[0]
                cur.execute("SAVEPOINT sp_bad_j")
                segs_bad = json.dumps([
                    {
                        "segment_order": 1,
                        "segment_type": "WALK",
                        "route_id": "METRO_LINE_1",
                        "from_stop_id": "METRO_1",
                        "to_stop_id": "METRO_2",
                        "duration_min": 3.0,
                        "distance_m": 200.0,
                        "wait_min": 0.0,
                        "fare_inr": None,
                        "duration_basis": "walk_estimated",
                    }
                ])
                with self.assertRaises(psycopg.errors.RaiseException):
                    cur.execute(
                        "CALL sp_record_journey_with_segments(%s, 'METRO_1', 'METRO_2', 'ALL_DAY', 3.0, 200.0, 0.0, 0, NULL, 50.0, 75.0, 'fallback', %s::jsonb, NULL)",
                        (uid, segs_bad),
                    )
                cur.execute("ROLLBACK TO SAVEPOINT sp_bad_j")
                cur.execute("SELECT COUNT(*) FROM Journeys")
                self.assertEqual(cur.fetchone()[0], before_j)

                # sp_save_favourite_route + duplicate rejection
                cur.execute(
                    "CALL sp_save_favourite_route(%s, 'METRO_LINE_1', 'METRO_1', 'METRO_2', 'Home-College', NULL)",
                    (uid,),
                )
                fav_id = cur.fetchone()[0]
                self.assertIsNotNone(fav_id)
                cur.execute("SAVEPOINT sp_dup_fav")
                with self.assertRaises(psycopg.errors.RaiseException) as ctx:
                    cur.execute(
                        "CALL sp_save_favourite_route(%s, 'METRO_LINE_1', 'METRO_1', 'METRO_2', 'Home-College', NULL)",
                        (uid,),
                    )
                self.assertIn("DUPLICATE_FAVOURITE", str(ctx.exception))
                cur.execute("ROLLBACK TO SAVEPOINT sp_dup_fav")

                # fn_calculate_fare: BRTS valid, Metro valid, AMTS raises error (never 0.00!)
                cur.execute("SELECT fn_calculate_fare('BRTS', NULL, FALSE, 'BRTS_AREA_1', 'BRTS_AREA_2', 'ADULT', DATE '2026-12-19')")
                self.assertEqual(cur.fetchone()[0], Decimal("5.00"))
                cur.execute("SELECT fn_calculate_fare('METRO', NULL, FALSE, 'METRO_1', 'METRO_2', 'STANDARD', DATE '2026-12-19')")
                self.assertEqual(cur.fetchone()[0], Decimal("5.00"))
                cur.execute("SAVEPOINT sp_amts_fare")
                with self.assertRaises(psycopg.errors.RaiseException) as ctx_f:
                    cur.execute("SELECT fn_calculate_fare('AMTS', 5.0, FALSE, NULL, NULL, 'ADULT', DATE '2026-12-19')")
                self.assertIn("NO_APPLICABLE_FARE_RULE", str(ctx_f.exception))
                cur.execute("ROLLBACK TO SAVEPOINT sp_amts_fare")

                # Audit triggers on TransportRoutes (INSERT/UPDATE/DELETE)
                cur.execute(
                    "INSERT INTO TransportRoutes (route_id, operator_id, mode_id, route_code, route_name, origin_stop_id, destination_stop_id, is_active, effective_from, data_origin, source_record_id) "
                    "VALUES ('TST_AUDIT_R', 'OP_GMRC', 'METRO', 'TA1', 'Audit Route', 'METRO_1', 'METRO_2', TRUE, '2026-12-01', 'manual_verified', 'SRC_METRO_BASELINE_20261218')"
                )
                cur.execute("UPDATE TransportRoutes SET route_name = 'Audit Route V2' WHERE route_id = 'TST_AUDIT_R'")
                cur.execute("DELETE FROM TransportRoutes WHERE route_id = 'TST_AUDIT_R'")
                cur.execute(
                    "SELECT action_type FROM TransportAuditLog WHERE table_name = 'TransportRoutes' AND record_id = 'TST_AUDIT_R' ORDER BY audit_id"
                )
                self.assertEqual([r[0] for r in cur.fetchall()], ["INSERT", "UPDATE", "DELETE"])

                # Audit triggers on FareRules (INSERT/UPDATE/DELETE) + Smart Card discount test
                cur.execute(
                    "INSERT INTO FareRules (fare_rule_id, mode_id, rider_category, metric_type, min_value, max_value, base_fare_inr, smart_card_discount_pct, effective_from, review_status, data_origin, source_record_id) "
                    "VALUES ('TST_AUDIT_F', 'AMTS', 'ADULT', 'DISTANCE_KM', 0, 10, 20.00, 10.00, '2026-12-01', 'VERIFIED', 'synthetic', 'SRC_METRO_BASELINE_20261218')"
                )
                cur.execute("SELECT fn_calculate_fare('AMTS', 5.0, TRUE, NULL, NULL, 'ADULT', DATE '2026-12-19')")
                self.assertEqual(cur.fetchone()[0], Decimal("18.00"))
                cur.execute("UPDATE FareRules SET base_fare_inr = 25.00 WHERE fare_rule_id = 'TST_AUDIT_F'")
                cur.execute("DELETE FROM FareRules WHERE fare_rule_id = 'TST_AUDIT_F'")
                cur.execute(
                    "SELECT action_type FROM TransportAuditLog WHERE table_name = 'FareRules' AND record_id = 'TST_AUDIT_F' ORDER BY audit_id"
                )
                self.assertEqual([r[0] for r in cur.fetchall()], ["INSERT", "UPDATE", "DELETE"])
            conn.rollback()

    # 6. ACID COMMIT / ROLLBACK / SAVEPOINT verification
    def test_acid_commit_rollback_and_savepoint(self):
        test_email = "acid_commit_check@example.com"
        # Clean residual just in case
        with managed_connection(self.cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM Users WHERE email = %s", (test_email,))
            conn.commit()
        try:
            # COMMIT persists across fresh connection
            with managed_connection(self.cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Acid User', %s, 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter')",
                        (test_email,),
                    )
                conn.commit()
            with managed_connection(self.cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM Users WHERE email = %s", (test_email,))
                    self.assertEqual(cur.fetchone()[0], 1)

            # ROLLBACK discards uncommitted changes; SAVEPOINT keeps earlier valid statement
            with managed_connection(self.cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Outer User', 'outer_sp@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter')"
                    )
                    cur.execute("SAVEPOINT sp_mid")
                    cur.execute(
                        "INSERT INTO Users (full_name, email, password_hash, role) VALUES ('Inner User', 'inner_sp@example.com', 'pbkdf2_sha256$260000$abcdefghijklmnop', 'commuter')"
                    )
                    cur.execute("ROLLBACK TO SAVEPOINT sp_mid")
                    cur.execute("SELECT COUNT(*) FROM Users WHERE email = 'outer_sp@example.com'")
                    self.assertEqual(cur.fetchone()[0], 1)
                    cur.execute("SELECT COUNT(*) FROM Users WHERE email = 'inner_sp@example.com'")
                    self.assertEqual(cur.fetchone()[0], 0)
                conn.rollback()
            with managed_connection(self.cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM Users WHERE email = 'outer_sp@example.com'")
                    self.assertEqual(cur.fetchone()[0], 0)
        finally:
            with managed_connection(self.cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM Users WHERE email = %s", (test_email,))
                conn.commit()

    # 7. Real PostgreSQL RBAC tests using SET LOCAL ROLE inside rolled-back tx
    def test_rbac_least_privilege_roles(self):
        with managed_connection(self.cfg) as conn:
            with conn.cursor() as cur:
                # Commuter role
                cur.execute("SET LOCAL ROLE routify_commuter_role")
                cur.execute("SELECT COUNT(*) FROM TransportRoutes")
                self.assertEqual(cur.fetchone()[0], 627)
                cur.execute("SELECT fn_calculate_fare('BRTS', NULL, FALSE, 'BRTS_AREA_1', 'BRTS_AREA_2', 'ADULT', DATE '2026-12-19')")
                self.assertEqual(cur.fetchone()[0], Decimal("5.00"))

                cur.execute("SAVEPOINT sp_c1")
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM TransportRoutes WHERE route_id = 'METRO_LINE_1'")
                cur.execute("ROLLBACK TO SAVEPOINT sp_c1")

                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    cur.execute("INSERT INTO TransportAuditLog (table_name, record_id, action_type) VALUES ('X', '1', 'INSERT')")
                cur.execute("ROLLBACK TO SAVEPOINT sp_c1")

                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    cur.execute("SELECT password_hash FROM Users LIMIT 1")
                cur.execute("ROLLBACK TO SAVEPOINT sp_c1")

                cur.execute("RESET ROLE")

                # Analytics read-only role
                cur.execute("SET LOCAL ROLE routify_analytics_ro")
                cur.execute("SELECT COUNT(*) FROM vw_route_summary")
                self.assertEqual(cur.fetchone()[0], 627)

                cur.execute("SAVEPOINT sp_a1")
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM JourneyAnalytics")
                cur.execute("ROLLBACK TO SAVEPOINT sp_a1")

                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    cur.execute("SELECT email FROM Users LIMIT 1")
                cur.execute("ROLLBACK TO SAVEPOINT sp_a1")

                cur.execute("RESET ROLE")

                # Admin role (can mutate routes with audit trigger, cannot delete audit log)
                cur.execute("SET LOCAL ROLE routify_admin_role")
                cur.execute(
                    "INSERT INTO TransportRoutes (route_id, operator_id, mode_id, route_code, route_name, origin_stop_id, destination_stop_id, is_active, effective_from, data_origin, source_record_id) "
                    "VALUES ('TST_RBAC_R', 'OP_GMRC', 'METRO', 'TR1', 'RBAC Route', 'METRO_1', 'METRO_2', TRUE, '2026-12-01', 'manual_verified', 'SRC_METRO_BASELINE_20261218')"
                )
                cur.execute("SAVEPOINT sp_ad1")
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    cur.execute("DELETE FROM TransportAuditLog")
                cur.execute("ROLLBACK TO SAVEPOINT sp_ad1")
            conn.rollback()


if __name__ == "__main__":
    unittest.main()
