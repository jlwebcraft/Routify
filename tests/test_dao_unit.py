"""Isolated unit tests for Routify DAOs (fakes/mocks, zero live PostgreSQL required)."""
from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path
from unittest import mock

import psycopg

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.db.connection import IdentityAssertionError
from routify.db.dao import (
    FareDAO,
    FavouriteRouteDAO,
    JourneyDAO,
    TransportDAO,
    UserDAO,
    UserPreferencesDAO,
    bind_authenticated_session,
    open_app_connection,
    resolve_verified_user_id,
)
from routify.db.dao._base import decimal_from_db, translate_db_error
from routify.exceptions import (
    AuthenticationError,
    AuthorizationError,
    DuplicateEntityError,
    FareNotAvailableError,
    RoutifyError,
    ValidationError,
)
from routify.models import Journey, TransitSegment, UserPreferences, WalkSegment
from routify.security import hash_password


class _FakeCursor:
    def __init__(self, fetchone_results=None, fetchall_results=None, rowcount=1):
        self.executed: list[tuple[str, tuple | None]] = []
        self._one = list(fetchone_results or [])
        self._all = list(fetchall_results or [])
        self.rowcount = rowcount

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        return self._one.pop(0) if self._one else None

    def fetchall(self):
        return self._all.pop(0) if self._all else []


class _FakeConn:
    def __init__(self, cursor: _FakeCursor):
        self._cursor = cursor
        self.committed = False
        self.rolled_back = False
        self.closed = False

    def cursor(self):
        return self._cursor

    def commit(self):
        self.committed = True

    def rollback(self):
        self.rolled_back = True

    def close(self):
        self.closed = True


class _FakePGError(psycopg.Error):
    def __init__(self, sqlstate: str, msg: str = ""):
        super().__init__(msg)
        self.sqlstate = sqlstate


class TestDAOBaseAndSecurity(unittest.TestCase):
    def test_open_app_connection_forbids_dba_and_nonce_consumer(self):
        for forbidden in ("dba", "nonce_consumer", "postgres", "unknown"):
            with self.assertRaises(AuthorizationError):
                with open_app_connection(profile=forbidden):
                    pass

    def test_bind_and_resolve_identity_guards(self):
        cur = _FakeCursor(fetchone_results=[(None,)])
        conn = _FakeConn(cur)
        for bad in ("", "   ", 123, None):
            with self.assertRaises(AuthenticationError):
                bind_authenticated_session(conn, bad)  # type: ignore[arg-type]

        with self.assertRaises(AuthenticationError):
            resolve_verified_user_id(conn)  # DB returns NULL

        with mock.patch("routify.db.dao._base.bind_signed_identity_assertion", side_effect=IdentityAssertionError("bad")):
            with self.assertRaises(AuthenticationError):
                bind_authenticated_session(conn, "v1:k1:1:1:2:nonce:sig")

        self.assertFalse(conn.committed)
        self.assertFalse(conn.rolled_back)
        self.assertFalse(conn.closed)

    def test_translate_db_error_sqlstates(self):
        self.assertIsInstance(translate_db_error(_FakePGError("28000"), context="x"), AuthenticationError)
        self.assertIsInstance(translate_db_error(_FakePGError("42501"), context="x"), AuthorizationError)
        self.assertIsInstance(translate_db_error(_FakePGError("23505"), context="x"), DuplicateEntityError)
        self.assertIsInstance(translate_db_error(_FakePGError("23503"), context="x"), ValidationError)
        self.assertIsInstance(translate_db_error(_FakePGError("23514"), context="x"), ValidationError)
        self.assertIsInstance(translate_db_error(_FakePGError("P0001", "NO_APPLICABLE_FARE_RULE"), context="x"), FareNotAvailableError)
        self.assertIsInstance(translate_db_error(_FakePGError("P0001", "DUPLICATE_FAVOURITE"), context="x"), DuplicateEntityError)
        self.assertIsInstance(translate_db_error(_FakePGError("P0001", "UNAUTHORIZED_USER_IMPERSONATION"), context="x"), AuthorizationError)
        self.assertIsInstance(translate_db_error(_FakePGError("P0001", "UNAUTHENTICATED"), context="x"), AuthenticationError)
        self.assertIsInstance(translate_db_error(_FakePGError("P0001", "INVALID_ROUTE"), context="x"), ValidationError)
        self.assertIsInstance(translate_db_error(_FakePGError("08006"), context="x"), RoutifyError)

    def test_decimal_from_db_handling(self):
        self.assertIsNone(decimal_from_db(None))
        self.assertEqual(decimal_from_db(Decimal("5.50")), Decimal("5.50"))
        self.assertEqual(decimal_from_db("12.34"), Decimal("12.34"))
        with self.assertRaises(ValidationError):
            decimal_from_db(True)


class TestDAOMappingAndParameterization(unittest.TestCase):
    def test_transport_dao_maps_null_coords_and_times_without_select_star(self):
        cur = _FakeCursor(
            fetchall_results=[
                [("METRO_1", "Station 1", "METRO", None, None, None, True, "manual_verified", "SRC_1")],
                [("TT_1", "R1", "DAILY", "ALL_DAY", time(6, 0), time(22, 30), Decimal("10.00"), date(2026, 1, 1), None, True, "SRC_1")],
            ]
        )
        conn = _FakeConn(cur)
        dao = TransportDAO()
        stops = dao.list_stops(conn, mode_id="METRO", interchanges_only=True)
        self.assertEqual(len(stops), 1)
        self.assertIsNone(stops[0].latitude)
        self.assertIsNone(stops[0].longitude)
        self.assertFalse(stops[0].has_coordinates())

        tts = dao.list_timetables(conn, route_id="R1")
        self.assertEqual(tts[0].first_departure, "06:00:00")
        self.assertEqual(tts[0].last_departure, "22:30:00")
        self.assertTrue(tts[0].is_estimated)

        for sql, params in cur.executed:
            self.assertNotIn("SELECT *", sql.upper())
            self.assertIsInstance(params, tuple)
        self.assertFalse(conn.committed)
        self.assertFalse(conn.closed)

    def test_user_dao_never_exposes_hash_in_public_lookup_and_no_commit(self):
        now = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
        pw_hash = hash_password("TestPassword!2026")
        cur = _FakeCursor(
            fetchone_results=[
                (5, "Test User", "test@example.com", "commuter", True, now),
                (5, "Test User", "test@example.com", pw_hash, "commuter", True, now),
            ]
        )
        conn = _FakeConn(cur)
        dao = UserDAO()

        pub = dao.get_by_id(conn, 5)
        self.assertEqual(pub["email"], "test@example.com")
        self.assertNotIn("password_hash", pub)

        auth_user = dao.get_user_for_auth(conn, "  TEST@Example.COM ")
        self.assertIsNotNone(auth_user)
        self.assertFalse(hasattr(auth_user, "password_hash"))
        self.assertTrue(auth_user.verify_password("TestPassword!2026"))
        self.assertEqual(cur.executed[1][1], ("test@example.com",))
        self.assertFalse(conn.committed)

    def test_journey_dao_reconstructs_walk_and_transit_and_preserves_null_fare(self):
        now = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)
        jrow = (
            99, 7, "STOP_A", "STOP_C", "ALL_DAY",
            Decimal("20.00"), Decimal("200.00"), Decimal("5.00"), 0, None,
            Decimal("70.00"), Decimal("60.00"), "heuristic_estimated_headway", now,
        )
        srows = [
            (1, 99, 1, "WALK", None, "STOP_A", "STOP_B", Decimal("3.00"), Decimal("200.00"), Decimal("0.00"), None, "walk_estimated"),
            (2, 99, 2, "TRANSIT", "BRTS_1", "STOP_B", "STOP_C", Decimal("17.00"), Decimal("4000.00"), Decimal("5.00"), None, "headway_estimated"),
        ]
        cur = _FakeCursor(fetchone_results=[(7,), jrow], fetchall_results=[srows])
        conn = _FakeConn(cur)
        dao = JourneyDAO()
        journey = dao.get_journey_by_id(conn, 99)
        self.assertIsInstance(journey, Journey)
        self.assertIsNone(journey.total_fare_inr)
        self.assertIsInstance(journey.segments[0], WalkSegment)
        self.assertIsInstance(journey.segments[1], TransitSegment)
        self.assertIsNone(journey.segments[0].fare_inr)
        self.assertIsNone(journey.segments[1].fare_inr)
        self.assertEqual(journey.segments[1].route_id, "BRTS_1")
        self.assertFalse(conn.committed)

    def test_journey_dao_and_prefs_reject_cross_user_before_sql(self):
        cur = _FakeCursor(fetchone_results=[(7,), (7,)])
        conn = _FakeConn(cur)
        w = WalkSegment(
            segment_order=1, from_stop_id="A", to_stop_id="B",
            duration_min=Decimal("3.00"), distance_m=Decimal("200.00"), wait_min=Decimal("0.00"),
        )
        j = Journey(
            user_id=999, origin_stop_id="A", destination_stop_id="B", period_type="ALL_DAY",
            total_duration_min=Decimal("3.00"), total_walk_m=Decimal("200.00"), total_wait_min=Decimal("0.00"),
            transfer_count=0, total_fare_inr=None, composite_score=Decimal("50.00"),
            heuristic_stability_indicator=Decimal("50.00"), segments=[w], created_at=datetime.now(timezone.utc),
        )
        with self.assertRaises(AuthorizationError):
            JourneyDAO().record_journey(conn, j)
        with self.assertRaises(AuthorizationError):
            UserPreferencesDAO().create(conn, UserPreferences(user_id=999))

    def test_fare_dao_translates_missing_fare_to_domain_error(self):
        cur = _FakeCursor()
        cur.execute = mock.Mock(side_effect=_FakePGError("P0001", "NO_APPLICABLE_FARE_RULE"))
        conn = _FakeConn(cur)
        with self.assertRaises(FareNotAvailableError):
            FareDAO().calculate_fare(conn, mode_id="AMTS", query_date=date(2026, 12, 19), metric_value=Decimal("5.00"))

    def test_negative_inputs_and_dao_contract_invariants(self):
        import ast

        cur = _FakeCursor(fetchone_results=[(7,)])
        conn = _FakeConn(cur)
        with self.assertRaises(ValidationError):
            UserDAO().update_user_fields(conn, 7)
        for bad_limit in (0, -5, True, False):
            with self.assertRaises(ValidationError):
                FareDAO().list_fare_rules(conn, limit=bad_limit)  # type: ignore[arg-type]

        # Enforce caller-owned lifecycle and explicit column lists across the entire DAO package
        for dao_file in (ROOT / "src" / "routify" / "db" / "dao").glob("*.py"):
            src = dao_file.read_text(encoding="utf-8")
            self.assertNotIn("SELECT *", src.upper(), f"SELECT * found in {dao_file.name}")
            tree = ast.parse(src)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    self.assertNotIn(
                        node.func.attr,
                        ("commit", "rollback", "close"),
                        f"DAO must not call .{node.func.attr}() in {dao_file.name}:{node.lineno}",
                    )


if __name__ == "__main__":
    unittest.main()
