"""Live PostgreSQL 18.4 integration tests for Routify DAOs.

Uses the actual provisioned TCP login identities (commuter, admin, analytics,
nonce_consumer). Test-created users, preferences, journeys, and favourites are
cleaned up explicitly in ``tearDownClass`` without touching existing project data.
"""
from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.db.connection import (
    load_db_config,
    load_dotenv_file,
    managed_connection,
    sign_identity_assertion,
    transaction,
)
from routify.db.dao import (
    FareDAO,
    FavouriteRouteDAO,
    JourneyDAO,
    TransportDAO,
    UserDAO,
    UserPreferencesDAO,
    bind_authenticated_session,
    open_app_connection,
)
from routify.exceptions import (
    AuthenticationError,
    AuthorizationError,
    DuplicateEntityError,
    FareNotAvailableError,
)
from routify.models import Journey, TransitSegment, UserPreferences, WalkSegment
from routify.security import hash_password


class TestDAOIntegrationLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        load_dotenv_file(ROOT / ".env")
        cls.commuter_cfg = load_db_config(profile="commuter")
        cls.admin_cfg = load_db_config(profile="admin")
        cls.analytics_cfg = load_db_config(profile="analytics")
        cls.dba_cfg = load_db_config(profile="dba")

        cls.user_dao = UserDAO()
        cls.pref_dao = UserPreferencesDAO()
        cls.transport_dao = TransportDAO()
        cls.fare_dao = FareDAO()
        cls.journey_dao = JourneyDAO()
        cls.fav_dao = FavouriteRouteDAO()

        cls.pw_a = "DaoTestPassA!2026"
        cls.pw_b = "DaoTestPassB!2026"
        cls.email_a = "dao_test_user_a@example.com"
        cls.email_b = "dao_test_user_b@example.com"
        cls.created_user_ids: list[int] = []

        # Create isolated test users using admin profile (commuter role cannot INSERT Users)
        with open_app_connection(config=cls.admin_cfg) as conn:
            with transaction(conn):
                ua = cls.user_dao.create_commuter(
                    conn,
                    full_name="DAO Test A",
                    email=cls.email_a,
                    password_hash=hash_password(cls.pw_a),
                )
                ub = cls.user_dao.create_commuter(
                    conn,
                    full_name="DAO Test B",
                    email=cls.email_b,
                    password_hash=hash_password(cls.pw_b),
                )
                cls.uid_a = int(ua["user_id"])
                cls.uid_b = int(ub["user_id"])
                cls.created_user_ids.extend([cls.uid_a, cls.uid_b])

    @classmethod
    def tearDownClass(cls):
        if not cls.created_user_ids:
            return
        with managed_connection(config=cls.dba_cfg) as conn:
            with transaction(conn):
                with conn.cursor() as cur:
                    # Delete journeys FIRST so ON DELETE SET NULL leaves zero orphan rows
                    cur.execute("DELETE FROM Journeys WHERE user_id = ANY(%s)", (cls.created_user_ids,))
                    cur.execute("DELETE FROM FavouriteRoutes WHERE user_id = ANY(%s)", (cls.created_user_ids,))
                    cur.execute("DELETE FROM UserPreferences WHERE user_id = ANY(%s)", (cls.created_user_ids,))
                    cur.execute("DELETE FROM Users WHERE user_id = ANY(%s)", (cls.created_user_ids,))

    def test_transport_and_fare_dao_live_reads_commuter_and_analytics(self):
        for cfg in (self.commuter_cfg, self.analytics_cfg):
            with open_app_connection(config=cfg) as conn:
                sources = self.transport_dao.list_source_records(conn)
                ops = self.transport_dao.list_operators(conn)
                modes = self.transport_dao.list_modes(conn)
                routes = self.transport_dao.list_routes(conn)
                metro_stop = self.transport_dao.get_stop_by_id(conn, "METRO_1")
                route_stops = self.transport_dao.list_route_stops(conn, "METRO_LINE_1")
                tts = self.transport_dao.list_timetables(conn, route_id="BRTS_1")
                rules = self.fare_dao.list_fare_rules(conn, mode_id="BRTS", limit=5)

                self.assertEqual(len(sources), 13)
                self.assertEqual(len(ops), 3)
                self.assertEqual(len(modes), 3)
                self.assertEqual(len(routes), 627)
                self.assertIsNotNone(metro_stop)
                self.assertIsNone(metro_stop.latitude)
                self.assertIsNone(metro_stop.longitude)
                self.assertGreater(len(route_stops), 0)
                self.assertIsInstance(tts, list)
                self.assertEqual(len(rules), 5)

                self.assertEqual(
                    self.fare_dao.calculate_fare(
                        conn, mode_id="BRTS", query_date=date(2026, 12, 19),
                        from_zone="BRTS_AREA_1", to_zone="BRTS_AREA_2", rider_category="ADULT",
                    ),
                    Decimal("5.00"),
                )
                self.assertEqual(
                    self.fare_dao.calculate_fare(
                        conn, mode_id="METRO", query_date=date(2026, 12, 19),
                        from_zone="METRO_1", to_zone="METRO_2", rider_category="STANDARD",
                    ),
                    Decimal("5.00"),
                )
                with self.assertRaises(FareNotAvailableError):
                    self.fare_dao.calculate_fare(
                        conn, mode_id="AMTS", query_date=date(2026, 12, 19),
                        metric_value=Decimal("5.00"),
                    )

        # Analytics profile remains strictly read-only and cannot read Users
        with open_app_connection(config=self.analytics_cfg) as conn:
            with self.assertRaises(AuthorizationError):
                self.user_dao.get_by_id(conn, self.uid_a)
            conn.rollback()

    def test_user_dao_auth_duplicate_and_privilege_separation(self):
        with open_app_connection(config=self.admin_cfg) as conn:
            auth_user = self.user_dao.get_user_for_auth(conn, self.email_a)
            self.assertIsNotNone(auth_user)
            self.assertTrue(auth_user.verify_password(self.pw_a))
            self.assertFalse(hasattr(auth_user, "password_hash"))

            with self.assertRaises(DuplicateEntityError):
                self.user_dao.create_commuter(
                    conn,
                    full_name="Duplicate",
                    email=self.email_a,
                    password_hash=hash_password("AnotherPass!2026"),
                )
            conn.rollback()

            # Deactivate inside transaction -> get_user_for_auth returns None
            updated = self.user_dao.update_user_fields(conn, self.uid_b, is_active=False)
            self.assertFalse(updated["is_active"])
            self.assertIsNone(self.user_dao.get_user_for_auth(conn, self.email_b))
            conn.rollback()

        # Commuter profile CANNOT INSERT into Users or read password_hash
        with open_app_connection(config=self.commuter_cfg) as conn:
            with self.assertRaises(AuthorizationError):
                self.user_dao.create_commuter(
                    conn,
                    full_name="Illegal",
                    email="illegal_commuter@example.com",
                    password_hash=hash_password("IllegalPass!2026"),
                )
            conn.rollback()
            with self.assertRaises(AuthorizationError):
                self.user_dao.get_user_for_auth(conn, self.email_a)
            conn.rollback()

    def test_preferences_journey_favourite_rls_and_rollback_live(self):
        # Unsigned call MUST fail closed
        with open_app_connection(config=self.commuter_cfg) as conn:
            with self.assertRaises(AuthenticationError):
                self.pref_dao.get_for_authenticated_user(conn)
            conn.rollback()

        # Full multi-DAO workflow inside ONE commuter transaction with signed identity A
        a_assertion = sign_identity_assertion(self.uid_a, ttl_seconds=300)
        journey_id_a: int | None = None
        fav_id_a: int | None = None
        with open_app_connection(config=self.commuter_cfg) as conn:
            with transaction(conn):
                verified = bind_authenticated_session(conn, a_assertion)
                self.assertEqual(verified, self.uid_a)

                # UserPreferences create -> read -> update
                p_in = UserPreferences(user_id=self.uid_a, max_walk_distance_m=950, uses_smart_card=True)
                p_created = self.pref_dao.create(conn, p_in)
                self.assertEqual(p_created.max_walk_distance_m, 950)
                p_read = self.pref_dao.get_for_authenticated_user(conn)
                self.assertEqual(p_read.preference_id, p_created.preference_id)
                p_upd = self.pref_dao.update(conn, UserPreferences(user_id=self.uid_a, max_walk_distance_m=1200))
                self.assertEqual(p_upd.max_walk_distance_m, 1200)

                # JourneyDAO record with mixed WALK + TRANSIT and nullable fare
                segs = [
                    WalkSegment(
                        segment_order=1,
                        from_stop_id="METRO_1",
                        to_stop_id="METRO_1",
                        duration_min=Decimal("2.00"),
                        distance_m=Decimal("150.00"),
                        wait_min=Decimal("0.00"),
                        fare_inr=None,
                    ),
                    TransitSegment(
                        segment_order=2,
                        route_id="METRO_LINE_1",
                        from_stop_id="METRO_1",
                        to_stop_id="METRO_2",
                        duration_min=Decimal("5.00"),
                        distance_m=Decimal("920.00"),
                        wait_min=Decimal("4.00"),
                        fare_inr=None,
                        duration_basis="scheduled",
                    ),
                ]
                j_obj = Journey(
                    origin_stop_id="METRO_1",
                    destination_stop_id="METRO_2",
                    period_type="ALL_DAY",
                    total_duration_min=Decimal("11.00"),
                    total_walk_m=Decimal("150.00"),
                    total_wait_min=Decimal("4.00"),
                    transfer_count=0,
                    total_fare_inr=None,
                    composite_score=Decimal("82.50"),
                    heuristic_stability_indicator=Decimal("74.00"),
                    segments=segs,
                    created_at=datetime.now(timezone.utc),
                )
                journey_id_a = self.journey_dao.record_journey(conn, j_obj)
                self.assertGreater(journey_id_a, 0)

                fetched = self.journey_dao.get_journey_by_id(conn, journey_id_a)
                self.assertIsNotNone(fetched)
                self.assertEqual(fetched.user_id, self.uid_a)
                self.assertIsNone(fetched.total_fare_inr)
                self.assertIsInstance(fetched.segments[0], WalkSegment)
                self.assertIsInstance(fetched.segments[1], TransitSegment)
                self.assertEqual([s.segment_order for s in fetched.segments], [1, 2])

                listed = self.journey_dao.list_journeys_for_authenticated_user(conn)
                self.assertTrue(any(j.journey_id == journey_id_a for j in listed))

                # FavouriteRouteDAO save -> list -> duplicate rejected (with savepoint) -> delete
                fav_id_a = self.fav_dao.save_favourite(
                    conn,
                    origin_stop_id="METRO_1",
                    destination_stop_id="METRO_2",
                    label_name="DAO-Test-Fav",
                    route_id="METRO_LINE_1",
                )
                favs = self.fav_dao.list_for_authenticated_user(conn)
                self.assertTrue(any(f["favourite_id"] == fav_id_a for f in favs))

                with conn.cursor() as cur:
                    cur.execute("SAVEPOINT sp_dup_fav")
                with self.assertRaises(DuplicateEntityError):
                    self.fav_dao.save_favourite(
                        conn,
                        origin_stop_id="METRO_1",
                        destination_stop_id="METRO_2",
                        label_name="DAO-Test-Fav",
                        route_id="METRO_LINE_1",
                    )
                with conn.cursor() as cur:
                    cur.execute("ROLLBACK TO SAVEPOINT sp_dup_fav")

        # Cross-user denial: User B CANNOT read User A's journey, preferences, or delete User A's favourite
        b_assertion = sign_identity_assertion(self.uid_b, ttl_seconds=300)
        with open_app_connection(config=self.commuter_cfg) as conn:
            bind_authenticated_session(conn, b_assertion)
            self.assertIsNone(self.pref_dao.get_for_authenticated_user(conn))
            self.assertIsNone(self.journey_dao.get_journey_by_id(conn, journey_id_a))
            self.assertEqual(self.journey_dao.list_journeys_for_authenticated_user(conn), [])
            self.assertFalse(self.fav_dao.delete_favourite(conn, fav_id_a))
            conn.rollback()

        # Rollback verification: journey recorded in rolled-back transaction is NOT persisted
        a_rb = sign_identity_assertion(self.uid_a, ttl_seconds=300)
        rb_jid: int | None = None
        with open_app_connection(config=self.commuter_cfg) as conn:
            bind_authenticated_session(conn, a_rb)
            rb_j = Journey(
                origin_stop_id="METRO_1",
                destination_stop_id="METRO_2",
                period_type="OFF_PEAK",
                total_duration_min=Decimal("5.00"),
                total_walk_m=Decimal("0.00"),
                total_wait_min=Decimal("2.00"),
                transfer_count=0,
                total_fare_inr=Decimal("5.00"),
                composite_score=Decimal("80.00"),
                heuristic_stability_indicator=Decimal("70.00"),
                segments=[
                    TransitSegment(
                        segment_order=1,
                        route_id="METRO_LINE_1",
                        from_stop_id="METRO_1",
                        to_stop_id="METRO_2",
                        duration_min=Decimal("3.00"),
                        distance_m=Decimal("920.00"),
                        wait_min=Decimal("2.00"),
                        fare_inr=Decimal("5.00"),
                        duration_basis="scheduled",
                    )
                ],
                created_at=datetime.now(timezone.utc),
            )
            rb_jid = self.journey_dao.record_journey(conn, rb_j)
            conn.rollback()

        a_check = sign_identity_assertion(self.uid_a, ttl_seconds=300)
        with open_app_connection(config=self.commuter_cfg) as conn:
            bind_authenticated_session(conn, a_check)
            self.assertIsNone(self.journey_dao.get_journey_by_id(conn, rb_jid))
            self.assertTrue(self.fav_dao.delete_favourite(conn, fav_id_a))
            conn.commit()


if __name__ == "__main__":
    unittest.main()
