"""Phase 12 HTTP prototype API, security, RBAC, and PostgreSQL integration tests."""
from __future__ import annotations

import http.client
import json
import sys
import threading
import unittest
import uuid
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dashboard.components import repository as dashboard_repo
from routify.api import RoutifyAPIHandlers, SessionStore, create_server
from routify.api.handlers import APIRequest, SESSION_COOKIE_NAME
from routify.config import AppConfig, IdentityAssertionConfig, load_app_config
from routify.db.connection import load_db_config, load_dotenv_file, managed_connection
from routify.models.fare import FareRule
from routify.models.transport import Timetable, TransportRoute, TransportStop
from routify.models.user import User, UserPreferences
from routify.security import hash_password


def _http_call(
    port: int,
    method: str,
    path: str,
    *,
    body: bytes | dict | None = None,
    headers: dict[str, str] | None = None,
    raw_content_length: str | None = None,
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        req_headers = dict(headers or {})
        payload_bytes: bytes | None = None
        if isinstance(body, dict):
            payload_bytes = json.dumps(body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        elif isinstance(body, bytes):
            payload_bytes = body
        if raw_content_length is not None:
            req_headers["Content-Length"] = raw_content_length
        elif payload_bytes is not None:
            req_headers["Content-Length"] = str(len(payload_bytes))
        conn.putrequest(method, path)
        for key, value in req_headers.items():
            conn.putheader(key, value)
        conn.endheaders()
        if payload_bytes is not None and raw_content_length is None:
            conn.send(payload_bytes)
        resp = conn.getresponse()
        data = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, resp_headers, data
    finally:
        conn.close()


def _extract_cookie(set_cookie: str | None) -> str | None:
    if not set_cookie:
        return None
    pair = set_cookie.split(";", 1)[0].strip()
    return pair if pair.startswith(f"{SESSION_COOKIE_NAME}=") else None


class _FakeConn:
    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass


class _FakeUserDAO:
    def __init__(self) -> None:
        self.by_email: dict[str, User] = {}
        self.by_id: dict[int, User] = {}
        self.next_id = 1

    def seed(self, full_name: str, email: str, password: str, role: str) -> User:
        uid = self.next_id
        self.next_id += 1
        user = User(user_id=uid, full_name=full_name, email=email, password_hash=hash_password(password), role=role)
        self.by_email[user.email] = user
        self.by_id[uid] = user
        return user

    def get_user_for_auth(self, _conn, email: str) -> User | None:
        return self.by_email.get(email.strip().lower())

    def get_by_id(self, _conn, user_id: int, **_kwargs):
        u = self.by_id.get(user_id)
        if u is None:
            return None
        return {"user_id": u.user_id, "full_name": u.full_name, "email": u.email, "role": u.role, "is_active": u.is_active}

    def create_commuter(self, _conn, *, full_name: str, email: str, password_hash: str):
        uid = self.next_id
        self.next_id += 1
        user = User(user_id=uid, full_name=full_name, email=email, password_hash=password_hash, role="commuter")
        self.by_email[user.email] = user
        self.by_id[uid] = user
        return {"user_id": uid, "full_name": user.full_name, "email": user.email, "role": "commuter", "is_active": True}

    def update_user_fields(self, _conn, user_id: int, *, full_name: str | None = None, is_active: bool | None = None):
        u = self.by_id.get(user_id)
        if u is None:
            return None
        updated = User(
            user_id=u.user_id,
            full_name=full_name if full_name is not None else u.full_name,
            email=u.email,
            password_hash=u._password_hash,
            role=u.role,
            is_active=is_active if is_active is not None else u.is_active,
        )
        self.by_email[updated.email] = updated
        self.by_id[user_id] = updated
        return {"user_id": updated.user_id, "full_name": updated.full_name, "email": updated.email, "role": updated.role, "is_active": updated.is_active}


class _FakePrefsDAO:
    def __init__(self) -> None:
        self.rows: dict[int, UserPreferences] = {}

    def get_for_authenticated_user(self, _conn, **_kwargs):
        return next(iter(self.rows.values()), None) if False else self._last

    _last: UserPreferences | None = None

    def create(self, _conn, prefs: UserPreferences, **_kwargs):
        self.rows[prefs.user_id] = prefs
        self._last = prefs
        return prefs

    def update(self, _conn, prefs: UserPreferences, **_kwargs):
        self.rows[prefs.user_id] = prefs
        self._last = prefs
        return prefs


class _FakeTransportDAO:
    def __init__(self) -> None:
        self.stops = [
            TransportStop(
                stop_id="BRTS_A", stop_name="Alpha BRTS", mode_id="BRTS",
                latitude=Decimal("23.022500"), longitude=Decimal("72.571400"),
                zone_code="Z1", is_interchange=False, data_origin="gtfs_community", source_record_id="SR-BRTS-01",
            ),
            TransportStop(
                stop_id="BRTS_B", stop_name="Beta BRTS", mode_id="BRTS",
                latitude=Decimal("23.030000"), longitude=Decimal("72.580000"),
                zone_code="Z1", is_interchange=False, data_origin="gtfs_community", source_record_id="SR-BRTS-01",
            ),
            TransportStop(
                stop_id="METRO_A", stop_name="Alpha Metro", mode_id="METRO",
                latitude=Decimal("23.023000"), longitude=Decimal("72.571900"),
                zone_code="M1", is_interchange=True, data_origin="official", source_record_id="SR-METRO-01",
            ),
        ]
        self.routes = [
            TransportRoute(
                route_id="R_BRTS_1", operator_id="OP_BRTS", mode_id="BRTS", route_code="1",
                route_name="Alpha-Beta", corridor_name="Central", operational_section="Main",
                origin_stop_id="BRTS_A", destination_stop_id="BRTS_B", is_active=True,
                effective_from=date(2025, 1, 1), effective_to=None,
                data_origin="gtfs_community", source_record_id="SR-BRTS-01",
            ),
        ]
        self.route_stops = [
            {"route_id": "R_BRTS_1", "direction": "UP", "stop_sequence": 1, "stop_id": "BRTS_A",
             "cumulative_distance_km": Decimal("0.00"), "scheduled_segment_minutes": Decimal("0.00"), "is_estimated": False},
            {"route_id": "R_BRTS_1", "direction": "UP", "stop_sequence": 2, "stop_id": "BRTS_B",
             "cumulative_distance_km": Decimal("1.50"), "scheduled_segment_minutes": Decimal("6.00"), "is_estimated": False},
        ]
        self.timetables = [
            Timetable(
                timetable_id="TT_1", route_id="R_BRTS_1", day_type="DAILY", period_type="ALL_DAY",
                first_departure="06:00:00", last_departure="22:00:00", headway_minutes=Decimal("10.00"),
                effective_from=date(2025, 1, 1), effective_to=None, is_estimated=False, source_record_id="SR-BRTS-01",
            ),
        ]

    def list_stops(self, _conn, *, mode_id=None, interchanges_only=False):
        return [s for s in self.stops if (mode_id is None or s.mode_id == mode_id) and (not interchanges_only or s.is_interchange)]

    def list_routes(self, _conn, *, mode_id=None, active_only=False):
        return [r for r in self.routes if (mode_id is None or r.mode_id == mode_id) and (not active_only or r.is_active)]

    def list_route_stops(self, _conn, route_id: str, **_kwargs):
        return [r for r in self.route_stops if r["route_id"] == route_id]

    def list_timetables(self, _conn, *, route_id=None):
        return [t for t in self.timetables if route_id is None or t.route_id == route_id]


class _FakeFareDAO:
    def list_fare_rules(self, _conn, **_kwargs):
        return [
            FareRule(
                fare_rule_id="FR_1", mode_id="BRTS", rider_category="ADULT", metric_type="FLAT",
                from_zone=None, to_zone=None, min_value=None, max_value=None,
                base_fare_inr=Decimal("10.00"), smart_card_discount_pct=Decimal("0.00"),
                effective_from=date(2025, 1, 1), effective_to=None,
                review_status="PARTIALLY_VERIFIED", data_origin="gtfs_community", source_record_id="SR-BRTS-01",
            ),
        ]


class _FakeAdminDAO:
    def __init__(self, users: _FakeUserDAO) -> None:
        self.users = users
        self.audit: list[dict] = []

    def create_stop(self, _conn, stop: TransportStop, *, changed_by: str):
        self.audit.append({"table": "TransportStops", "record_id": stop.stop_id, "action": "INSERT", "changed_by": changed_by})
        return stop

    def create_timetable(self, _conn, tt: Timetable, *, changed_by: str):
        from routify.db.dao.admin_dao import AdminDAO
        AdminDAO._reject_extended_db_time(tt.first_departure, tt.last_departure)
        self.audit.append({"table": "Timetables", "record_id": tt.timetable_id, "action": "INSERT", "changed_by": changed_by})
        return tt

    def provision_admin_user(self, _conn, *, full_name: str, email: str, password_hash: str, provisioned_by_user_id: int):
        uid = self.users.next_id
        self.users.next_id += 1
        user = User(user_id=uid, full_name=full_name, email=email, password_hash=password_hash, role="admin")
        self.users.by_email[user.email] = user
        self.users.by_id[uid] = user
        self.audit.append({"table": "Users", "record_id": str(uid), "action": "PROVISION_ADMIN", "by": provisioned_by_user_id})
        return {"user_id": uid, "full_name": user.full_name, "email": user.email, "role": "admin", "is_active": True}

    def record_journey_history(self, _conn, **_kwargs):
        return 1


class _FakeFavouriteDAO:
    def __init__(self) -> None:
        self.items: list[dict] = []

    def list_for_authenticated_user(self, _conn, **_kwargs):
        return list(self.items)

    def save_favourite(self, _conn, *, origin_stop_id, destination_stop_id, label_name, route_id=None, **_kwargs):
        fid = len(self.items) + 1
        self.items.append({"favourite_id": fid, "origin_stop_id": origin_stop_id, "destination_stop_id": destination_stop_id, "label_name": label_name, "route_id": route_id})
        return fid

    def delete_favourite(self, _conn, favourite_id: int, **_kwargs):
        before = len(self.items)
        self.items = [i for i in self.items if i["favourite_id"] != favourite_id]
        return len(self.items) < before


class TestHTTPPrototypeSecurityAndContracts(unittest.TestCase):
    def setUp(self) -> None:
        self.now = [1_700_000_000]
        self.config = AppConfig(
            host="127.0.0.1",
            port=8000,
            session_idle_timeout_seconds=120,
            session_max_lifetime_seconds=300,
            max_request_bytes=4096,
            identity=IdentityAssertionConfig(
                key_id="test_unit",
                hmac_key_hex="0" * 64,
                default_ttl_seconds=60,
            ),
        )
        self.sessions = SessionStore(
            idle_timeout_seconds=self.config.session_idle_timeout_seconds,
            max_lifetime_seconds=self.config.session_max_lifetime_seconds,
            clock=lambda: self.now[0],
        )
        self.user_dao = _FakeUserDAO()
        self.admin_user = self.user_dao.seed("Root Admin", "admin@test.local", "AdminPass!123", "admin")
        self.admin_dao = _FakeAdminDAO(self.user_dao)
        self.transport_dao = _FakeTransportDAO()

        @contextmanager
        def fake_conn(profile: str):
            yield _FakeConn()

        self.handlers = RoutifyAPIHandlers(
            self.config,
            self.sessions,
            connection_factory=fake_conn,
            user_dao=self.user_dao,
            prefs_dao=_FakePrefsDAO(),
            transport_dao=self.transport_dao,
            fare_dao=_FakeFareDAO(),
            favourite_dao=_FakeFavouriteDAO(),
            admin_dao=self.admin_dao,
        )
        # Stub nonce_consumer config lookup strictly inside the isolated fake-DAO test.
        self.handlers._sign_assertion = lambda uid: (f"test-assertion-{uid}", None)
        self.server = create_server(
            config=self.config,
            handlers=self.handlers,
            sessions=self.sessions,
            host="127.0.0.1",
            port=0,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def _login(self, email: str, password: str) -> tuple[str, str]:
        status, headers, raw = _http_call(
            self.port, "POST", "/api/auth/login", body={"email": email, "password": password}
        )
        self.assertEqual(status, 200, raw.decode("utf-8", "replace"))
        self.assertIn("HttpOnly", headers["set-cookie"])
        self.assertIn("SameSite=Lax", headers["set-cookie"])
        cookie = _extract_cookie(headers["set-cookie"])
        data = json.loads(raw)
        self.assertNotIn("password_hash", json.dumps(data))
        self.assertEqual(headers["x-csrf-token"], data["csrf_token"])
        assert cookie is not None
        return cookie, data["csrf_token"]

    def test_default_bind_static_assets_and_path_traversal(self) -> None:
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        status, headers, body = _http_call(self.port, "GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers["content-type"])
        self.assertEqual(headers["x-content-type-options"], "nosniff")
        self.assertEqual(headers["x-frame-options"], "DENY")
        self.assertIn(b"Routify", body)

        status_js, headers_js, _ = _http_call(self.port, "GET", "/js/main.js")
        self.assertEqual(status_js, 200)
        self.assertIn("javascript", headers_js["content-type"])

        status_trav, _, _ = _http_call(self.port, "GET", "/%2e%2e/.env")
        self.assertIn(status_trav, (400, 403, 404))

    def test_oversized_malformed_and_cross_origin_requests_rejected(self) -> None:
        status, _, raw = _http_call(
            self.port, "POST", "/api/auth/login", raw_content_length=str(self.config.max_request_bytes + 10)
        )
        self.assertEqual(status, 413)
        self.assertEqual(json.loads(raw)["code"], "PAYLOAD_TOO_LARGE")

        status_bad, _, _ = _http_call(self.port, "POST", "/api/auth/login", body=b"{not-json")
        self.assertEqual(status_bad, 400)

        status_cors, _, _ = _http_call(
            self.port, "POST", "/api/auth/login",
            body={"email": "a@b.com", "password": "secretpassword"},
            headers={"Origin": "https://evil.example"},
        )
        self.assertEqual(status_cors, 403)

    def test_register_rbac_csrf_expiry_and_admin_provisioning(self) -> None:
        # Public signup attempting role=admin is rejected
        status_esc, _, _ = _http_call(
            self.port, "POST", "/api/auth/register",
            body={"full_name": "Attacker", "email": "att@test.local", "password": "ValidPassword1", "role": "admin"},
        )
        self.assertEqual(status_esc, 403)

        # Demographic commuter_type is rejected
        status_demo, _, _ = _http_call(
            self.port, "POST", "/api/auth/register",
            body={"full_name": "Demo User", "email": "d@test.local", "password": "ValidPassword1", "commuter_type": "student"},
        )
        self.assertEqual(status_demo, 422)

        # Valid commuter signup creates strictly commuter role
        status_ok, _, raw_ok = _http_call(
            self.port, "POST", "/api/auth/register",
            body={"full_name": "Commuter One", "email": "c1@test.local", "password": "ValidPassword1"},
        )
        self.assertEqual(status_ok, 201)
        self.assertEqual(json.loads(raw_ok)["user"]["role"], "commuter")

        # Unauthenticated protected access returns 401
        self.assertEqual(_http_call(self.port, "GET", "/api/profile")[0], 401)
        self.assertEqual(_http_call(self.port, "POST", "/api/admin/stops", body={})[0], 401)

        # Bad credentials return generic 401
        self.assertEqual(_http_call(self.port, "POST", "/api/auth/login", body={"email": "c1@test.local", "password": "wrong"})[0], 401)

        # Sign in as commuter
        c_cookie, c_csrf = self._login("c1@test.local", "ValidPassword1")

        # Missing CSRF rejected on state-changing endpoint
        status_nocsrf, _, _ = _http_call(
            self.port, "POST", "/api/favourites",
            body={"origin_stop_id": "BRTS_A", "destination_stop_id": "BRTS_B", "label_name": "Work"},
            headers={"Cookie": c_cookie},
        )
        self.assertEqual(status_nocsrf, 403)

        # Commuter blocked from admin endpoints and admin provisioning
        status_admin_blk, _, _ = _http_call(
            self.port, "POST", "/api/admin/users/provision-admin",
            body={"full_name": "New Admin", "email": "new@test.local", "password": "ValidPassword1"},
            headers={"Cookie": c_cookie, "X-CSRF-Token": c_csrf},
        )
        self.assertEqual(status_admin_blk, 403)

        # Invalid CSRF token rejected
        status_badcsrf, _, _ = _http_call(
            self.port, "POST", "/api/favourites",
            body={"origin_stop_id": "BRTS_A", "destination_stop_id": "BRTS_B", "label_name": "Work"},
            headers={"Cookie": c_cookie, "X-CSRF-Token": "wrong-token"},
        )
        self.assertEqual(status_badcsrf, 403)

        # Valid favourite CRUD with CSRF succeeds
        status_fav, _, raw_fav = _http_call(
            self.port, "POST", "/api/favourites",
            body={"origin_stop_id": "BRTS_A", "destination_stop_id": "BRTS_B", "label_name": "Work"},
            headers={"Cookie": c_cookie, "X-CSRF-Token": c_csrf},
        )
        self.assertEqual(status_fav, 201)
        fid = json.loads(raw_fav)["favourite_id"]
        self.assertEqual(
            _http_call(self.port, "DELETE", f"/api/favourites/{fid}", headers={"Cookie": c_cookie, "X-CSRF-Token": c_csrf})[0],
            200,
        )

        # Idle timeout expires session
        self.now[0] += self.config.session_idle_timeout_seconds + 1
        self.assertEqual(_http_call(self.port, "GET", "/api/profile", headers={"Cookie": c_cookie})[0], 401)

        # Admin login, provision second admin + audit record, reject extended GTFS TIME wrap
        a_cookie, a_csrf = self._login("admin@test.local", "AdminPass!123")
        status_prov, _, raw_prov = _http_call(
            self.port, "POST", "/api/admin/users/provision-admin",
            body={"full_name": "Second Admin", "email": "admin2@test.local", "password": "ValidPassword1"},
            headers={"Cookie": a_cookie, "X-CSRF-Token": a_csrf},
        )
        self.assertEqual(status_prov, 201)
        self.assertEqual(json.loads(raw_prov)["user"]["role"], "admin")
        self.assertTrue(any(row["action"] == "PROVISION_ADMIN" for row in self.admin_dao.audit))

        status_ext, _, _ = _http_call(
            self.port, "POST", "/api/admin/timetables",
            body={
                "timetable_id": "TT_EXT", "route_id": "R_BRTS_1", "day_type": "DAILY", "period_type": "ALL_DAY",
                "first_departure": "06:00:00", "last_departure": "25:30:00", "headway_minutes": "10",
                "effective_from": "2025-01-01", "source_record_id": "SR-BRTS-01",
            },
            headers={"Cookie": a_cookie, "X-CSRF-Token": a_csrf},
        )
        self.assertEqual(status_ext, 422)

        # Fare rule rejects openstreetmap origin
        status_osm_fare, _, _ = _http_call(
            self.port, "POST", "/api/admin/fares",
            body={
                "fare_rule_id": "FR_BAD", "mode_id": "METRO", "metric_type": "FLAT",
                "base_fare_inr": "10", "rider_category": "ADULT", "data_origin": "openstreetmap",
                "source_record_id": "SR-METRO-01", "review_status": "REQUIRES_REVIEW",
                "effective_from": "2025-01-01",
            },
            headers={"Cookie": a_cookie, "X-CSRF-Token": a_csrf},
        )
        self.assertEqual(status_osm_fare, 422)

        # Absolute lifetime expiry revokes active session
        self.now[0] += self.config.session_max_lifetime_seconds + 1
        self.assertEqual(_http_call(self.port, "GET", "/api/profile", headers={"Cookie": a_cookie})[0], 401)
        a_cookie, a_csrf = self._login("admin@test.local", "AdminPass!123")

        # Logout revokes session server-side
        self.assertEqual(
            _http_call(self.port, "POST", "/api/auth/logout", headers={"Cookie": a_cookie, "X-CSRF-Token": a_csrf})[0],
            200,
        )
        self.assertEqual(_http_call(self.port, "GET", "/api/profile", headers={"Cookie": a_cookie})[0], 401)

    def test_directory_nearby_planner_sqli_and_sanitized_500(self) -> None:
        # Directory filter + SQLi string stays safely parameterized
        status_sqli, _, raw_sqli = _http_call(self.port, "GET", "/api/stops?q=%27%20OR%20%271%27%3D%271")
        self.assertEqual(status_sqli, 200)
        self.assertEqual(json.loads(raw_sqli)["stops"], [])

        # Nearby candidate never claims verified pedestrian connectivity
        status_nb, _, raw_nb = _http_call(self.port, "GET", "/api/stops/nearby?stop_id=BRTS_A&radius_m=500")
        self.assertEqual(status_nb, 200)
        nb = json.loads(raw_nb)
        self.assertEqual(len(nb["candidates"]), 1)
        self.assertFalse(nb["candidates"][0]["is_verified_pedestrian_connection"])

        # Journey planner rejects identical origin/destination
        self.assertEqual(
            _http_call(self.port, "POST", "/api/journeys/plan", body={"origin_stop_id": "BRTS_A", "destination_stop_id": "BRTS_A", "period_type": "PEAK"})[0],
            422,
        )

        # Journey planner returns real Phase 6 output preserving provisional fare status & heuristic label
        status_plan, _, raw_plan = _http_call(
            self.port, "POST", "/api/journeys/plan",
            body={"origin_stop_id": "BRTS_A", "destination_stop_id": "BRTS_B", "period_type": "ALL_DAY", "query_date": "2025-02-01"},
        )
        self.assertEqual(status_plan, 200, raw_plan.decode("utf-8", "replace"))
        plan = json.loads(raw_plan)
        self.assertEqual(len(plan["alternatives"]), 1)
        alt = plan["alternatives"][0]
        self.assertIn(alt["fare_status"], ("PROVISIONAL", "PARTIALLY_VERIFIED"))
        self.assertIn("Heuristic Journey Stability Indicator", alt["stability_label"])

        # Unhandled exception leaks zero stack trace
        with patch.object(self.handlers, "dispatch", side_effect=RuntimeError("SECRET_DB_PASSWORD_LEAK")):
            status_500, _, raw_500 = _http_call(self.port, "GET", "/api/stops")
        self.assertEqual(status_500, 500)
        self.assertNotIn(b"SECRET_DB_PASSWORD_LEAK", raw_500)
        self.assertNotIn(b"Traceback", raw_500)


class TestLivePostgresAndDashboardIntegration(unittest.TestCase):
    """P12-T05 & P12-T06 end-to-end checks against live routify_db."""

    @classmethod
    def setUpClass(cls) -> None:
        load_dotenv_file(ROOT / ".env")
        cls.config = load_app_config(require_identity=True)
        cls.dba_cfg = load_db_config(profile="dba")
        cls.sessions = SessionStore()
        cls.handlers = RoutifyAPIHandlers(cls.config, cls.sessions)
        cls.server = create_server(config=cls.config, handlers=cls.handlers, sessions=cls.sessions, host="127.0.0.1", port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def test_end_to_end_commuter_admin_audit_and_dashboard_visibility(self) -> None:
        tag = uuid.uuid4().hex[:8]
        commuter_email = f"p12_c_{tag}@test.local"
        admin_email = f"p12_a_{tag}@test.local"
        new_admin_email = f"p12_a2_{tag}@test.local"
        stop_id = f"P12_TEST_{tag}"
        created_user_ids: list[int] = []
        source_record_id: str | None = None

        with managed_connection(self.dba_cfg) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT source_record_id FROM SourceRecords ORDER BY source_record_id LIMIT 1")
                row = cur.fetchone()
                self.assertIsNotNone(row, "SourceRecords must be populated for live integration test")
                source_record_id = row[0]
                cur.execute(
                    "INSERT INTO Users (full_name, email, password_hash, role, is_active) VALUES (%s, %s, %s, 'admin', TRUE) RETURNING user_id",
                    ("P12 Temp Admin", admin_email, hash_password("AdminTemp!123")),
                )
                created_user_ids.append(cur.fetchone()[0])
            conn.commit()

        try:
            # 1. Public commuter registration -> verify role='commuter' in PostgreSQL
            st, _, raw = _http_call(
                self.port, "POST", "/api/auth/register",
                body={"full_name": "P12 Temp Commuter", "email": commuter_email, "password": "CommuterTemp!123"},
            )
            self.assertEqual(st, 201, raw.decode("utf-8", "replace"))
            cuid = json.loads(raw)["user"]["user_id"]
            created_user_ids.append(cuid)

            # 2. Commuter login + RLS-enforced preference update + readback
            st, hdrs, raw = _http_call(
                self.port, "POST", "/api/auth/login",
                body={"email": commuter_email, "password": "CommuterTemp!123"},
            )
            self.assertEqual(st, 200)
            c_cookie = _extract_cookie(hdrs["set-cookie"])
            c_csrf = json.loads(raw)["csrf_token"]
            assert c_cookie is not None

            st, _, raw = _http_call(
                self.port, "PUT", "/api/preferences",
                body={
                    "weight_duration": "0.400", "weight_cost": "0.200", "weight_walking": "0.150",
                    "weight_transfers": "0.150", "weight_stability": "0.100",
                    "max_walk_distance_m": 600, "uses_smart_card": True,
                },
                headers={"Cookie": c_cookie, "X-CSRF-Token": c_csrf},
            )
            self.assertEqual(st, 200, raw.decode("utf-8", "replace"))
            self.assertEqual(json.loads(raw)["max_walk_distance_m"], 600)

            # 3. Admin login -> create synthetic test stop & provision second admin -> verify audit log
            st, hdrs, raw = _http_call(
                self.port, "POST", "/api/auth/login",
                body={"email": admin_email, "password": "AdminTemp!123"},
            )
            self.assertEqual(st, 200)
            a_cookie = _extract_cookie(hdrs["set-cookie"])
            a_csrf = json.loads(raw)["csrf_token"]
            assert a_cookie is not None

            st, _, raw = _http_call(
                self.port, "POST", "/api/admin/stops",
                body={
                    "stop_id": stop_id, "stop_name": f"P12 Synthetic {tag}", "mode_id": "BRTS",
                    "data_origin": "synthetic", "source_record_id": source_record_id,
                    "latitude": "23.025000", "longitude": "72.575000",
                },
                headers={"Cookie": a_cookie, "X-CSRF-Token": a_csrf},
            )
            self.assertEqual(st, 201, raw.decode("utf-8", "replace"))

            # Confirm immediate visibility in shared Streamlit analytics repository
            dash_stops = dashboard_repo.fetch_stops(("BRTS",), ("synthetic",))
            self.assertTrue(any(sid == stop_id for sid, _ in dash_stops))

            st, _, raw = _http_call(
                self.port, "POST", "/api/admin/users/provision-admin",
                body={"full_name": "P12 Temp Admin 2", "email": new_admin_email, "password": "AdminTemp!456"},
                headers={"Cookie": a_cookie, "X-CSRF-Token": a_csrf},
            )
            self.assertEqual(st, 201, raw.decode("utf-8", "replace"))
            created_user_ids.append(json.loads(raw)["user"]["user_id"])

            with managed_connection(self.dba_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT action_type FROM TransportAuditLog WHERE table_name = 'Users' AND action_type = 'PROVISION_ADMIN' AND new_summary LIKE %s",
                        (f"%{new_admin_email}%",),
                    )
                    self.assertIsNotNone(cur.fetchone())

            # 4. Live BRTS & Metro journey planning (guards against full-graph DFS timeout)
            st, _, raw = _http_call(
                self.port, "POST", "/api/journeys/plan",
                body={"origin_stop_id": "AMC_186", "destination_stop_id": "AMC_7", "period_type": "ALL_DAY"},
                headers={"Cookie": c_cookie},
            )
            self.assertEqual(st, 200, raw.decode("utf-8", "replace"))
            brts_plan = json.loads(raw)
            self.assertGreaterEqual(len(brts_plan["alternatives"]), 1)
            self.assertEqual(brts_plan["alternatives"][0]["fare_status"], "PROVISIONAL")
            self.assertIn("Heuristic Journey Stability Indicator", brts_plan["alternatives"][0]["stability_label"])

            st, _, raw = _http_call(
                self.port, "POST", "/api/journeys/plan",
                body={"origin_stop_id": "METRO_1", "destination_stop_id": "METRO_4", "period_type": "ALL_DAY"},
                headers={"Cookie": c_cookie},
            )
            self.assertEqual(st, 200, raw.decode("utf-8", "replace"))
            metro_alt = json.loads(raw)["alternatives"][0]
            self.assertEqual(metro_alt["fare_status"], "UNAVAILABLE")
            self.assertIsNone(metro_alt["total_fare_inr"])

            # 5. PostgreSQL unavailable returns sanitized 503 JSON
            bad_cfg = AppConfig(
                host="127.0.0.1",
                port=8000,
                _env_snapshot={
                    "ROUTIFY_DB_HOST": "127.0.0.1",
                    "ROUTIFY_DB_PORT": "54399",
                    "ROUTIFY_DB_NAME": "routify_db",
                    "ROUTIFY_DB_CONNECT_TIMEOUT": "1",
                    "ROUTIFY_ANALYTICS_DB_USER": "routify_analytics_app",
                    "ROUTIFY_ANALYTICS_DB_PASSWORD": "unused-test-value",
                },
            )
            bad_handlers = RoutifyAPIHandlers(bad_cfg, SessionStore())
            bad_resp = bad_handlers.dispatch(
                APIRequest(method="GET", path="/api/stops", query={}, body=None, session_token=None, csrf_header=None, origin=None, referer=None)
            )
            self.assertEqual(bad_resp.status, 503)
            self.assertEqual(bad_resp.payload["code"], "DATABASE_UNAVAILABLE")
            self.assertNotIn("unused-test-value", json.dumps(bad_resp.payload))
        finally:
            with managed_connection(self.dba_cfg) as conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM TransportAuditLog WHERE record_id = %s OR new_summary LIKE %s", (stop_id, f"%{new_admin_email}%"))
                    cur.execute("DELETE FROM TransportStops WHERE stop_id = %s", (stop_id,))
                    if created_user_ids:
                        cur.execute("DELETE FROM Users WHERE user_id = ANY(%s)", (created_user_ids,))
                conn.commit()


if __name__ == "__main__":
    unittest.main()
