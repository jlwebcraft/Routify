"""Framework-free JSON API handlers for Routify Phase 12 (localhost prototype).

Reuses authoritative domain layers verbatim:
- Auth/hashing: ``routify.security``
- Persistence & RLS: ``routify.db.connection`` + ``routify.db.dao.*``
- Routing/directory/scoring: ``routify.engine.*``
Never duplicates fare, duration, transfer, or composite-scoring formulas.
"""
from __future__ import annotations

import math
import re
import secrets
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Iterator, Mapping

from routify.api.sessions import SessionRecord, SessionStore
from routify.config import AppConfig
from routify.db.connection import (
    DatabaseConfig,
    DatabaseConfigError,
    DatabaseConnectionError,
    IdentityAssertionError,
    managed_connection,
    sign_identity_assertion,
    transaction,
)
from routify.db.dao.admin_dao import AdminDAO
from routify.db.dao.fare_dao import FareDAO
from routify.db.dao.favourite_dao import FavouriteRouteDAO
from routify.db.dao.journey_dao import JourneyDAO
from routify.db.dao.transport_dao import TransportDAO
from routify.db.dao.user_dao import UserDAO, UserPreferencesDAO
from routify.engine.directory import StopDirectory, _haversine_m
from routify.engine.graph import RouteStopRecord, TransitGraph
from routify.engine.journey_legs import build_journey_legs, build_journey_summary
from routify.engine.location import (
    GeocodingUnavailableError,
    NominatimGeocoder,
    OSM_ATTRIBUTION,
    find_nearby_stop_candidates,
    parse_geo_location,
)
from routify.engine.pedestrian import (
    PROVENANCE_SAME_STOP,
    PedestrianRouter,
    PedestrianWalkResult,
)
from routify.engine.planner import JourneyPlan, JourneyPlanner
from routify.engine.recommendations import select_recommendations
from routify.engine.scoring import JourneyScorer, PreferenceWeights
from routify.exceptions import (
    AuthenticationError,
    AuthorizationError,
    DuplicateEntityError,
    EntityNotFoundError,
    ValidationError,
)
from routify.models._validation import validate_choice, validate_date, validate_email, validate_non_empty_str
from routify.models.fare import RIDER_CATEGORIES, FareRule
from routify.models.journey import Journey, TransitSegment, WalkSegment
from routify.models.transport import DATA_ORIGINS, DAY_TYPES, MODE_IDS, PERIOD_TYPES, Timetable, TransportRoute, TransportStop
from routify.models.user import UserPreferences
from routify.security import hash_password

SESSION_COOKIE_NAME = "routify_session"
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_SAFE_FAV_DELETE_RE = re.compile(r"^/api/favourites/([0-9]+)$")
_ADMIN_ID_RE = re.compile(r"^/api/admin/(stops|routes|timetables|fares)/([^/]+)$")


@dataclass(frozen=True)
class APIRequest:
    """Normalized incoming HTTP request passed to handlers."""

    method: str
    path: str
    query: Mapping[str, list[str]]
    body: Mapping[str, Any] | None
    session_token: str | None
    csrf_header: str | None
    origin: str | None
    referer: str | None


@dataclass(frozen=True)
class APIResponse:
    """Structured JSON response returned by handlers."""

    status: int
    payload: dict[str, Any] | None
    headers: dict[str, str] = field(default_factory=dict)
    set_cookie: str | None = None


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def _query_first(query: Mapping[str, list[str]], key: str) -> str | None:
    values = query.get(key)
    if not values:
        return None
    val = values[0].strip()
    return val if val else None


def _parse_date_field(raw: Any, field_name: str, *, required: bool = False) -> date | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise ValidationError(f"{field_name} is required (YYYY-MM-DD).")
        return None
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if not isinstance(raw, str) or not _DATE_RE.fullmatch(raw.strip()):
        raise ValidationError(f"{field_name} must use YYYY-MM-DD format.")
    try:
        return date.fromisoformat(raw.strip())
    except ValueError as exc:
        raise ValidationError(f"{field_name} is not a valid calendar date.") from exc


def _parse_decimal_field(raw: Any, field_name: str, *, required: bool = False) -> Decimal | None:
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        if required:
            raise ValidationError(f"{field_name} is required.")
        return None
    if isinstance(raw, bool):
        raise ValidationError(f"{field_name} must be a decimal number, not a boolean.")
    try:
        dec = Decimal(str(raw).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValidationError(f"{field_name} must be a valid decimal number.") from exc
    if not dec.is_finite():
        raise ValidationError(f"{field_name} must be finite.")
    return dec


def _parse_bool_field(raw: Any, field_name: str, *, default: bool = False) -> bool:
    if raw is None:
        return default
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, str) and raw.strip().lower() in ("true", "false"):
        return raw.strip().lower() == "true"
    raise ValidationError(f"{field_name} must be a boolean.")


def _error_response(status: int, code: str, message: str, details: Any = None) -> APIResponse:
    body: dict[str, Any] = {"code": code, "message": message}
    if details is not None:
        body["details"] = _json_safe(details)
    return APIResponse(status=status, payload=body)


def _cookie_header(token: str, *, max_age: int) -> str:
    return f"{SESSION_COOKIE_NAME}={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={max_age}"


def _clear_cookie_header() -> str:
    return f"{SESSION_COOKIE_NAME}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"


def _serialize_stop(stop: TransportStop) -> dict[str, Any]:
    return {
        "stop_id": stop.stop_id,
        "stop_name": stop.stop_name,
        "mode_id": stop.mode_id,
        "latitude": _json_safe(stop.latitude),
        "longitude": _json_safe(stop.longitude),
        "zone_code": stop.zone_code,
        "is_interchange": stop.is_interchange,
        "data_origin": stop.data_origin,
        "source_record_id": stop.source_record_id,
    }


def _serialize_route(route: TransportRoute) -> dict[str, Any]:
    return {
        "route_id": route.route_id,
        "operator_id": route.operator_id,
        "mode_id": route.mode_id,
        "route_code": route.route_code,
        "route_name": route.route_name,
        "corridor_name": route.corridor_name,
        "operational_section": route.operational_section,
        "origin_stop_id": route.origin_stop_id,
        "destination_stop_id": route.destination_stop_id,
        "is_active": route.is_active,
        "effective_from": _json_safe(route.effective_from),
        "effective_to": _json_safe(route.effective_to),
        "data_origin": route.data_origin,
        "source_record_id": route.source_record_id,
    }


def _serialize_timetable(tt: Timetable) -> dict[str, Any]:
    return {
        "timetable_id": tt.timetable_id,
        "route_id": tt.route_id,
        "day_type": tt.day_type,
        "period_type": tt.period_type,
        "first_departure": tt.first_departure,
        "last_departure": tt.last_departure,
        "headway_minutes": _json_safe(tt.headway_minutes),
        "effective_from": _json_safe(tt.effective_from),
        "effective_to": _json_safe(tt.effective_to),
        "is_estimated": tt.is_estimated,
        "source_record_id": tt.source_record_id,
    }


def _serialize_fare_rule(rule: FareRule) -> dict[str, Any]:
    return {
        "fare_rule_id": rule.fare_rule_id,
        "mode_id": rule.mode_id,
        "rider_category": rule.rider_category,
        "metric_type": rule.metric_type,
        "from_zone": rule.from_zone,
        "to_zone": rule.to_zone,
        "min_value": _json_safe(rule.min_value),
        "max_value": _json_safe(rule.max_value),
        "base_fare_inr": _json_safe(rule.base_fare_inr),
        "smart_card_discount_pct": _json_safe(rule.smart_card_discount_pct),
        "effective_from": _json_safe(rule.effective_from),
        "effective_to": _json_safe(rule.effective_to),
        "review_status": rule.review_status,
        "data_origin": rule.data_origin,
        "source_record_id": rule.source_record_id,
    }


def _serialize_preferences(prefs: UserPreferences | None, user_id: int) -> dict[str, Any]:
    if prefs is None:
        return {
            "user_id": user_id,
            "weight_duration": "0.300",
            "weight_cost": "0.250",
            "weight_walking": "0.150",
            "weight_transfers": "0.150",
            "weight_stability": "0.150",
            "max_walk_distance_m": 800,
            "uses_smart_card": False,
            "is_default": True,
        }
    return {
        "preference_id": prefs.preference_id,
        "user_id": prefs.user_id,
        "weight_duration": _json_safe(prefs.weight_duration),
        "weight_cost": _json_safe(prefs.weight_cost),
        "weight_walking": _json_safe(prefs.weight_walking),
        "weight_transfers": _json_safe(prefs.weight_transfers),
        "weight_stability": _json_safe(prefs.weight_stability),
        "max_walk_distance_m": prefs.max_walk_distance_m,
        "uses_smart_card": prefs.uses_smart_card,
        "updated_at": _json_safe(prefs.updated_at),
        "is_default": False,
    }


class RoutifyAPIHandlers:
    """Route dispatcher implementing all approved Phase 12 roadmap endpoints."""

    def __init__(
        self,
        config: AppConfig,
        sessions: SessionStore,
        *,
        connection_factory: Callable[..., Any] | None = None,
        user_dao: UserDAO | None = None,
        prefs_dao: UserPreferencesDAO | None = None,
        transport_dao: TransportDAO | None = None,
        fare_dao: FareDAO | None = None,
        journey_dao: JourneyDAO | None = None,
        favourite_dao: FavouriteRouteDAO | None = None,
        admin_dao: AdminDAO | None = None,
        geocoder: NominatimGeocoder | None = None,
        pedestrian_router: PedestrianRouter | None = None,
    ) -> None:
        self._config = config
        self._sessions = sessions
        self._connection_factory = connection_factory
        self._users = user_dao or UserDAO()
        self._prefs = prefs_dao or UserPreferencesDAO()
        self._transport = transport_dao or TransportDAO()
        self._fares = fare_dao or FareDAO()
        self._journeys = journey_dao or JourneyDAO()
        self._favourites = favourite_dao or FavouriteRouteDAO()
        self._admin = admin_dao or AdminDAO()
        self._geocoder = geocoder or NominatimGeocoder()
        self._pedestrian = pedestrian_router or PedestrianRouter()

    @contextmanager
    def _open_conn(self, profile: str) -> Iterator[Any]:
        if self._connection_factory is not None:
            with self._connection_factory(profile=profile) as conn:
                yield conn
            return
        db_cfg = self._config.db_config(profile=profile)
        with managed_connection(config=db_cfg) as conn:
            yield conn

    def _sign_assertion(self, user_id: int) -> tuple[str, DatabaseConfig | None]:
        identity = self._config.identity
        if identity is None:
            # Delegate to environment defaults if not explicitly loaded into AppConfig.
            assertion = sign_identity_assertion(user_id)
            return assertion, None
        assertion = sign_identity_assertion(
            user_id,
            ttl_seconds=identity.default_ttl_seconds,
            key_id=identity.key_id,
            key_hex=identity.hmac_key_hex,
        )
        consumer_cfg = self._config.db_config(profile="nonce_consumer")
        return assertion, consumer_cfg

    def _require_auth(self, req: APIRequest) -> tuple[SessionRecord | None, APIResponse | None]:
        session = self._sessions.get_valid(req.session_token, touch=True)
        if session is None:
            return None, _error_response(401, "UNAUTHENTICATED", "Authentication is required.")
        return session, None

    def _require_csrf(self, req: APIRequest, session: SessionRecord) -> APIResponse | None:
        if req.method in ("POST", "PUT", "PATCH", "DELETE"):
            if not session.verify_csrf(req.csrf_header):
                return _error_response(403, "CSRF_INVALID", "Missing or invalid X-CSRF-Token header.")
        return None

    def _require_admin(self, req: APIRequest) -> tuple[SessionRecord | None, APIResponse | None]:
        session, err = self._require_auth(req)
        if err is not None:
            return None, err
        assert session is not None
        csrf_err = self._require_csrf(req, session)
        if csrf_err is not None:
            return None, csrf_err
        if session.role != "admin":
            return None, _error_response(403, "FORBIDDEN", "Administrator access is required.")
        return session, None

    def _with_csrf_header(self, session: SessionRecord | None, resp: APIResponse) -> APIResponse:
        if session is None:
            return resp
        headers = dict(resp.headers)
        headers["X-CSRF-Token"] = session.csrf_token
        return APIResponse(status=resp.status, payload=resp.payload, headers=headers, set_cookie=resp.set_cookie)

    def dispatch(self, req: APIRequest) -> APIResponse:
        """Dispatch an incoming ``/api/*`` request with sanitized exception mapping."""
        session = self._sessions.get_valid(req.session_token, touch=False)
        try:
            resp = self._route(req)
            if session is not None and req.path != "/api/auth/logout":
                resp = self._with_csrf_header(session, resp)
            return resp
        except ValidationError as exc:
            return _error_response(422, "VALIDATION_ERROR", str(exc))
        except DuplicateEntityError as exc:
            return _error_response(409, "CONFLICT", str(exc))
        except EntityNotFoundError as exc:
            return _error_response(404, "NOT_FOUND", str(exc))
        except AuthenticationError as exc:
            return _error_response(401, "UNAUTHENTICATED", str(exc))
        except AuthorizationError as exc:
            return _error_response(403, "FORBIDDEN", str(exc))
        except (DatabaseConfigError, DatabaseConnectionError):
            return _error_response(
                503,
                "DATABASE_UNAVAILABLE",
                "The database service is currently unavailable. Please try again later.",
            )
        except IdentityAssertionError:
            return _error_response(
                401,
                "IDENTITY_VERIFICATION_FAILED",
                "Unable to verify authenticated session identity.",
            )

    def _route(self, req: APIRequest) -> APIResponse:
        method, path = req.method, req.path

        # --- Auth & session endpoints (P12-T02) ---
        if path == "/api/auth/register" and method == "POST":
            return self._handle_register(req)
        if path == "/api/auth/login" and method == "POST":
            return self._handle_login(req)
        if path == "/api/auth/logout" and method == "POST":
            return self._handle_logout(req)
        if path == "/api/auth/session" and method == "GET":
            return self._handle_get_session(req)
        if path == "/api/profile":
            if method == "GET":
                return self._handle_get_profile(req)
            if method == "PUT":
                return self._handle_update_profile(req)
        if path == "/api/preferences":
            if method == "GET":
                return self._handle_get_preferences(req)
            if method == "PUT":
                return self._handle_update_preferences(req)

        # --- Transit & journey endpoints (P12-T03 + location-based enhancement) ---
        if path == "/api/locations/search" and method == "GET":
            return self._handle_search_locations(req)
        if path == "/api/stops" and method == "GET":
            return self._handle_list_stops(req)
        if path == "/api/stops/nearby" and method == "GET":
            return self._handle_nearby_stops(req)
        if path == "/api/routes" and method == "GET":
            return self._handle_list_routes(req)
        if path == "/api/journeys/plan" and method == "POST":
            return self._handle_plan_journeys(req)
        if path == "/api/history":
            if method == "GET":
                return self._handle_get_history(req)
            if method == "POST":
                return self._handle_save_history(req)
        if path == "/api/favourites":
            if method == "GET":
                return self._handle_get_favourites(req)
            if method == "POST":
                return self._handle_save_favourite(req)
        fav_match = _SAFE_FAV_DELETE_RE.fullmatch(path)
        if fav_match and method == "DELETE":
            return self._handle_delete_favourite(req, int(fav_match.group(1)))

        # --- Admin endpoints (P12-T04) ---
        if path == "/api/admin/users/provision-admin" and method == "POST":
            return self._handle_provision_admin(req)
        if path == "/api/admin/stops" and method == "POST":
            return self._handle_admin_stop(req, stop_id=None)
        if path == "/api/admin/routes" and method == "POST":
            return self._handle_admin_route(req, route_id=None)
        if path == "/api/admin/timetables" and method == "POST":
            return self._handle_admin_timetable(req, timetable_id=None)
        if path == "/api/admin/fares" and method == "POST":
            return self._handle_admin_fare(req, fare_rule_id=None)
        admin_match = _ADMIN_ID_RE.fullmatch(path)
        if admin_match and method == "PUT":
            resource, record_id = admin_match.group(1), admin_match.group(2)
            if resource == "stops":
                return self._handle_admin_stop(req, stop_id=record_id)
            if resource == "routes":
                return self._handle_admin_route(req, route_id=record_id)
            if resource == "timetables":
                return self._handle_admin_timetable(req, timetable_id=record_id)
            if resource == "fares":
                return self._handle_admin_fare(req, fare_rule_id=record_id)

        return _error_response(404, "NOT_FOUND", "API endpoint not found.")

    # ------------------------------------------------------------------
    # Auth / Profile / Preferences
    # ------------------------------------------------------------------
    def _require_json_object(self, req: APIRequest) -> Mapping[str, Any]:
        if not isinstance(req.body, Mapping):
            raise ValidationError("A JSON object request body is required.")
        if "commuter_type" in req.body:
            raise ValidationError("Demographic field 'commuter_type' is not permitted.")
        return req.body

    def _handle_register(self, req: APIRequest) -> APIResponse:
        body = self._require_json_object(req)
        # Strictly reject any client attempt to assign non-commuter role on public signup.
        if "role" in body and body["role"] not in (None, "", "commuter"):
            return _error_response(
                403,
                "ROLE_ASSIGNMENT_FORBIDDEN",
                "Public registration strictly creates commuter accounts.",
            )
        full_name = validate_non_empty_str(body.get("full_name"), "full_name", min_length=2, max_length=120)
        email = validate_email(body.get("email"))
        password = body.get("password")
        if not isinstance(password, str) or len(password) < 8:
            raise ValidationError("Password must be at least 8 characters.")

        pw_hash = hash_password(password)
        with self._open_conn("admin") as conn:
            with transaction(conn):
                created = self._users.create_commuter(
                    conn,
                    full_name=full_name,
                    email=email,
                    password_hash=pw_hash,
                )
        return APIResponse(status=201, payload={"user": _json_safe(created)})

    def _handle_login(self, req: APIRequest) -> APIResponse:
        body = self._require_json_object(req)
        email_raw = body.get("email")
        password = body.get("password")
        if not isinstance(email_raw, str) or not isinstance(password, str) or not password:
            return _error_response(401, "INVALID_CREDENTIALS", "Invalid email or password.")
        try:
            email = validate_email(email_raw)
        except ValidationError:
            return _error_response(401, "INVALID_CREDENTIALS", "Invalid email or password.")

        with self._open_conn("admin") as conn:
            user = self._users.get_user_for_auth(conn, email)

        if user is None or not user.verify_password(password):
            return _error_response(401, "INVALID_CREDENTIALS", "Invalid email or password.")

        raw_token, session = self._sessions.create(
            user_id=user.user_id,
            role=user.role,
            email=user.email,
            full_name=user.full_name,
        )
        return APIResponse(
            status=200,
            payload={
                "user": {
                    "user_id": user.user_id,
                    "full_name": user.full_name,
                    "email": user.email,
                    "role": user.role,
                },
                "csrf_token": session.csrf_token,
            },
            headers={"X-CSRF-Token": session.csrf_token},
            set_cookie=_cookie_header(raw_token, max_age=self._config.session_max_lifetime_seconds),
        )

    def _handle_logout(self, req: APIRequest) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        csrf_err = self._require_csrf(req, session)
        if csrf_err is not None:
            return csrf_err
        self._sessions.revoke(req.session_token)
        return APIResponse(
            status=200,
            payload={"ok": True, "message": "Signed out."},
            set_cookie=_clear_cookie_header(),
        )

    def _handle_get_session(self, req: APIRequest) -> APIResponse:
        """Return safe auth-state summary (HTTP 200 always; never touches idle TTL)."""
        session = self._sessions.get_valid(req.session_token, touch=False)
        if session is None:
            return APIResponse(status=200, payload={"authenticated": False, "user": None})
        return APIResponse(
            status=200,
            payload={
                "authenticated": True,
                "user": {
                    "full_name": session.full_name,
                    "email": session.email,
                    "role": session.role,
                },
            },
        )

    def _handle_get_profile(self, req: APIRequest) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        profile = "admin" if session.role == "admin" else "commuter"
        with self._open_conn(profile) as conn:
            if profile == "commuter":
                assertion, consumer_cfg = self._sign_assertion(session.user_id)
                user = self._users.get_by_id(
                    conn,
                    session.user_id,
                    signed_assertion=assertion,
                    consumer_config=consumer_cfg,
                )
            else:
                user = self._users.get_by_id(conn, session.user_id)
        if user is None:
            return _error_response(404, "NOT_FOUND", "Account not found.")
        return APIResponse(status=200, payload=_json_safe(user))

    def _handle_update_profile(self, req: APIRequest) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        csrf_err = self._require_csrf(req, session)
        if csrf_err is not None:
            return csrf_err

        body = self._require_json_object(req)
        full_name = validate_non_empty_str(body.get("full_name"), "full_name", min_length=2, max_length=120)
        with self._open_conn("admin") as conn:
            with transaction(conn):
                updated = self._users.update_user_fields(conn, session.user_id, full_name=full_name)
        if updated is None:
            return _error_response(404, "NOT_FOUND", "Account not found.")
        session.full_name = full_name
        return APIResponse(status=200, payload=_json_safe(updated))

    def _handle_get_preferences(self, req: APIRequest) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        assertion, consumer_cfg = self._sign_assertion(session.user_id)
        with self._open_conn("commuter") as conn:
            with transaction(conn):
                prefs = self._prefs.get_for_authenticated_user(
                    conn,
                    signed_assertion=assertion,
                    consumer_config=consumer_cfg,
                )
        return APIResponse(status=200, payload=_serialize_preferences(prefs, session.user_id))

    def _handle_update_preferences(self, req: APIRequest) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        csrf_err = self._require_csrf(req, session)
        if csrf_err is not None:
            return csrf_err

        body = self._require_json_object(req)
        walk_raw = body.get("max_walk_distance_m")
        walk_dec = _parse_decimal_field(walk_raw, "max_walk_distance_m", required=True)
        assert walk_dec is not None
        if walk_dec != int(walk_dec):
            raise ValidationError("max_walk_distance_m must be an integer number of metres.")

        model = UserPreferences(
            user_id=session.user_id,
            weight_duration=_parse_decimal_field(body.get("weight_duration"), "weight_duration", required=True),
            weight_cost=_parse_decimal_field(body.get("weight_cost"), "weight_cost", required=True),
            weight_walking=_parse_decimal_field(body.get("weight_walking"), "weight_walking", required=True),
            weight_transfers=_parse_decimal_field(body.get("weight_transfers"), "weight_transfers", required=True),
            weight_stability=_parse_decimal_field(body.get("weight_stability"), "weight_stability", required=True),
            max_walk_distance_m=int(walk_dec),
            uses_smart_card=_parse_bool_field(body.get("uses_smart_card"), "uses_smart_card", default=False),
        )

        assertion_get, consumer_cfg = self._sign_assertion(session.user_id)
        with self._open_conn("commuter") as conn:
            with transaction(conn):
                existing = self._prefs.get_for_authenticated_user(
                    conn,
                    signed_assertion=assertion_get,
                    consumer_config=consumer_cfg,
                )
                if existing is None:
                    saved = self._prefs.create(conn, model)
                else:
                    saved = self._prefs.update(conn, model)
        return APIResponse(status=200, payload=_serialize_preferences(saved, session.user_id))

    # ------------------------------------------------------------------
    # Transit Catalog & Journey Planning
    # ------------------------------------------------------------------
    def _handle_list_stops(self, req: APIRequest) -> APIResponse:
        mode = _query_first(req.query, "mode")
        q = (_query_first(req.query, "q") or "").lower()
        origin = _query_first(req.query, "data_origin")
        if mode is not None:
            mode = validate_choice(mode.upper(), "mode", MODE_IDS)
        if origin is not None:
            origin = validate_choice(origin.lower(), "data_origin", DATA_ORIGINS)

        with self._open_conn("analytics") as conn:
            stops = self._transport.list_stops(conn, mode_id=mode)

        filtered = []
        for stop in stops:
            if origin is not None and stop.data_origin != origin:
                continue
            if q and q not in f"{stop.stop_id} {stop.stop_name} {stop.zone_code or ''}".lower():
                continue
            filtered.append(_serialize_stop(stop))
        return APIResponse(status=200, payload={"stops": filtered})

    def _handle_nearby_stops(self, req: APIRequest) -> APIResponse:
        stop_id = _query_first(req.query, "stop_id")
        if not stop_id:
            raise ValidationError("stop_id query parameter is required.")
        radius_raw = _query_first(req.query, "radius_m") or "800"
        try:
            radius = float(radius_raw)
        except ValueError as exc:
            raise ValidationError("radius_m must be a finite number.") from exc
        if not math.isfinite(radius) or radius <= 0 or radius > 5000:
            raise ValidationError("radius_m must be > 0 and <= 5000.")
        mode_id = _query_first(req.query, "mode_id")
        if mode_id is not None:
            mode_id = validate_choice(mode_id.upper(), "mode_id", MODE_IDS)

        with self._open_conn("analytics") as conn:
            stops = self._transport.list_stops(conn)

        directory = StopDirectory(stops)
        result = directory.find_nearby_connections(stop_id, radius_m=radius, mode_id=mode_id)
        return APIResponse(
            status=200,
            payload={
                "status": result.status,
                "origin_stop": _serialize_stop(result.origin_stop),
                "radius_m": result.radius_m,
                "distance_method": result.distance_method,
                "candidates": [
                    {
                        "stop_id": c.nearby_stop.stop_id,
                        "stop_name": c.nearby_stop.stop_name,
                        "mode_id": c.nearby_stop.mode_id,
                        "distance_m": round(c.distance_m, 2),
                        "data_origin": c.nearby_stop.data_origin,
                        "relationship": c.relationship,
                        "is_verified_pedestrian_connection": c.is_verified_pedestrian_connection,
                    }
                    for c in result.candidates
                ],
            },
        )

    def _handle_list_routes(self, req: APIRequest) -> APIResponse:
        mode = _query_first(req.query, "mode")
        q = (_query_first(req.query, "q") or "").lower()
        section = (_query_first(req.query, "operational_section") or "").lower()
        origin = _query_first(req.query, "data_origin")
        route_id = _query_first(req.query, "route_id")

        if mode is not None:
            mode = validate_choice(mode.upper(), "mode", MODE_IDS)
        if origin is not None:
            origin = validate_choice(origin.lower(), "data_origin", DATA_ORIGINS)

        with self._open_conn("analytics") as conn:
            routes = self._transport.list_routes(conn, mode_id=mode)
            if route_id is not None:
                stops = self._transport.list_stops(conn)
                rs_rows = self._transport.list_route_stops(conn, route_id)
                records = [
                    RouteStopRecord(
                        route_id=r["route_id"],
                        direction=r["direction"],
                        stop_sequence=r["stop_sequence"],
                        stop_id=r["stop_id"],
                        cumulative_distance_km=r["cumulative_distance_km"],
                        scheduled_segment_minutes=r["scheduled_segment_minutes"],
                        is_estimated=r["is_estimated"],
                    )
                    for r in rs_rows
                ]
                info = StopDirectory(stops, routes=routes, route_stops=records).get_route_info(route_id, mode_id=mode)
                return APIResponse(
                    status=200 if info.status != "NOT_FOUND" else 404,
                    payload={
                        "status": info.status,
                        "detail": info.detail,
                        "route": None if info.route is None else _serialize_route(info.route),
                        "stops_by_direction": {
                            direction: [
                                {
                                    "stop_sequence": e.record.stop_sequence,
                                    "stop_id": e.record.stop_id,
                                    "stop_name": None if e.stop is None else e.stop.stop_name,
                                    "cumulative_distance_km": _json_safe(e.record.cumulative_distance_km),
                                    "scheduled_segment_minutes": _json_safe(e.record.scheduled_segment_minutes),
                                    "is_estimated": e.record.is_estimated,
                                }
                                for e in entries
                            ]
                            for direction, entries in info.stops_by_direction.items()
                        },
                    },
                )

        filtered = []
        for route in routes:
            if origin is not None and route.data_origin != origin:
                continue
            if section and section not in f"{route.operational_section or ''} {route.corridor_name or ''}".lower():
                continue
            if q and q not in f"{route.route_id} {route.route_code} {route.route_name} {route.corridor_name or ''}".lower():
                continue
            filtered.append(_serialize_route(route))
        return APIResponse(status=200, payload={"routes": filtered})

    def _handle_search_locations(self, req: APIRequest) -> APIResponse:
        q = _query_first(req.query, "q")
        if not q:
            raise ValidationError("q query parameter is required.")
        limit_raw = _query_first(req.query, "limit") or "5"
        try:
            limit = int(limit_raw)
        except ValueError as exc:
            raise ValidationError("limit must be an integer between 1 and 6.") from exc
        try:
            places, from_cache = self._geocoder.search(q, limit=limit)
        except GeocodingUnavailableError:
            return _error_response(
                503,
                "GEOCODING_UNAVAILABLE",
                "Location search service is currently unavailable. Select a point directly on the map or try again.",
            )
        return APIResponse(
            status=200,
            payload={
                "status": "AVAILABLE" if places else "NO_RESULTS",
                "provider": "OSM Nominatim",
                "attribution": OSM_ATTRIBUTION,
                "cached": from_cache,
                "locations": [p.to_dict() for p in places],
            },
        )

    def _plan_stop_pair_location(
        self,
        req: APIRequest,
        body: Mapping[str, Any],
    ) -> APIResponse:
        """Plan location-based multimodal journeys with genuine pedestrian access & egress."""
        if "origin_location" not in body or "destination_location" not in body:
            raise ValidationError("Both origin_location and destination_location are required for location-based planning.")
        origin_loc = parse_geo_location(body.get("origin_location"), "origin_location")
        dest_loc = parse_geo_location(body.get("destination_location"), "destination_location")
        if _haversine_m((origin_loc.latitude, origin_loc.longitude), (dest_loc.latitude, dest_loc.longitude)) < 15.0:
            raise ValidationError("Destination location must be distinct from origin location.")

        period = validate_choice(str(body.get("period_type") or "ALL_DAY").upper(), "period_type", PERIOD_TYPES)
        uses_smart_card = _parse_bool_field(body.get("uses_smart_card"), "uses_smart_card", default=False)
        query_date = _parse_date_field(body.get("query_date"), "query_date", required=False) or date.today()
        max_transfers_raw = body.get("max_transfers", 1)
        if isinstance(max_transfers_raw, bool) or not isinstance(max_transfers_raw, int) or max_transfers_raw not in (0, 1):
            raise ValidationError("max_transfers must be 0 or 1.")
        max_transfers = max_transfers_raw

        max_walk_raw = body.get("max_walk_m", 1000)
        if isinstance(max_walk_raw, bool) or not isinstance(max_walk_raw, (int, float)):
            raise ValidationError("max_walk_m must be a finite number between 50 and 3000.")
        max_walk_m = float(max_walk_raw)
        if not math.isfinite(max_walk_m) or max_walk_m < 50.0 or max_walk_m > 3000.0:
            raise ValidationError("max_walk_m must be between 50 and 3000 metres.")

        with self._open_conn("analytics") as conn:
            all_stops = self._transport.list_stops(conn)

        origin_cands = find_nearby_stop_candidates(
            origin_loc, all_stops, max_straight_line_m=max_walk_m * 1.15, max_candidates=12
        )
        dest_cands = find_nearby_stop_candidates(
            dest_loc, all_stops, max_straight_line_m=max_walk_m * 1.15, max_candidates=12
        )

        # Resolve genuine pedestrian access & egress distances (never Haversine or 0 m!).
        origin_walks = self._pedestrian.one_to_many(
            (origin_loc.latitude, origin_loc.longitude),
            [(float(c.stop.latitude), float(c.stop.longitude)) for c in origin_cands],
        ) if origin_cands else []
        dest_walks = self._pedestrian.many_to_one(
            [(float(c.stop.latitude), float(c.stop.longitude)) for c in dest_cands],
            (dest_loc.latitude, dest_loc.longitude),
        ) if dest_cands else []

        boarding_eligible: list[tuple[TransportStop, PedestrianWalkResult]] = []
        access_unavailable = 0
        access_too_far = 0
        for cand, walk in zip(origin_cands, origin_walks):
            if not walk.is_available:
                access_unavailable += 1
            elif (walk.distance_m or 0.0) <= max_walk_m:
                boarding_eligible.append((cand.stop, walk))
            else:
                access_too_far += 1
        boarding_eligible.sort(key=lambda item: (item[1].distance_m or 0.0, item[0].stop_id))
        boarding_eligible = boarding_eligible[:4]

        alighting_eligible: list[tuple[TransportStop, PedestrianWalkResult]] = []
        egress_unavailable = 0
        egress_too_far = 0
        for cand, walk in zip(dest_cands, dest_walks):
            if not walk.is_available:
                egress_unavailable += 1
            elif (walk.distance_m or 0.0) <= max_walk_m:
                alighting_eligible.append((cand.stop, walk))
            else:
                egress_too_far += 1
        alighting_eligible.sort(key=lambda item: (item[1].distance_m or 0.0, item[0].stop_id))
        alighting_eligible = alighting_eligible[:4]

        walk_summary = {
            "max_walk_m": round(max_walk_m, 1),
            "origin_candidates_checked": len(origin_cands),
            "origin_accessible_stops": len(boarding_eligible),
            "origin_unavailable_paths": access_unavailable,
            "origin_exceeded_max_walk": access_too_far,
            "destination_candidates_checked": len(dest_cands),
            "destination_accessible_stops": len(alighting_eligible),
            "destination_unavailable_paths": egress_unavailable,
            "destination_exceeded_max_walk": egress_too_far,
            "access_stops": [
                {
                    "stop_id": s.stop_id,
                    "stop_name": s.stop_name,
                    "mode_id": s.mode_id,
                    "walk": w.to_dict(),
                }
                for s, w in boarding_eligible
            ],
            "egress_stops": [
                {
                    "stop_id": s.stop_id,
                    "stop_name": s.stop_name,
                    "mode_id": s.mode_id,
                    "walk": w.to_dict(),
                }
                for s, w in alighting_eligible
            ],
        }

        if not boarding_eligible or not alighting_eligible:
            empty_sel = select_recommendations([])
            return APIResponse(
                status=200,
                payload={
                    "input_mode": "LOCATION",
                    "plan_id": secrets.token_urlsafe(12),
                    "period_type": period,
                    "origin_location": origin_loc.to_dict(),
                    "destination_location": dest_loc.to_dict(),
                    "walk_routing_summary": walk_summary,
                    "recommendations": [],
                    "alternatives": [],
                    "total_candidates_evaluated": 0,
                    "omitted_categories": list(empty_sel.omitted_categories),
                    "limitations": (
                        "No genuine pedestrian access/egress path was available within the configured walking limit "
                        f"({int(max_walk_m)} m) for at least one endpoint. Straight-line Haversine distance is never "
                        "substituted as walking distance."
                    ),
                },
            )

        access_map = {s.stop_id: w for s, w in boarding_eligible}
        egress_map = {s.stop_id: w for s, w in alighting_eligible}

        # Batch-query candidate routes across all eligible (boarding, alighting) pairs.
        pair_candidates: list[tuple[str, str]] = [
            (b.stop_id, a.stop_id)
            for b, _ in boarding_eligible
            for a, _ in alighting_eligible
            if b.stop_id != a.stop_id
        ]

        supports_batched = all(
            hasattr(self._transport, name)
            for name in (
                "list_direct_candidate_route_ids",
                "list_one_transfer_candidates",
                "list_routes_by_ids",
                "list_route_stops_batch",
                "list_timetables_batch",
                "list_stops_by_ids",
            )
        )

        augmented_plans: list[tuple[JourneyPlan, PedestrianWalkResult, PedestrianWalkResult]] = []
        timetables: list[Timetable] = []
        used_tt_ids: set[str] = set()
        seen_identities: set[tuple[Any, ...]] = set()

        def _add_tts(tts: list[Timetable]) -> None:
            for tt in tts:
                if tt.timetable_id not in used_tt_ids:
                    used_tt_ids.add(tt.timetable_id)
                    timetables.append(tt)

        if supports_batched and pair_candidates:
            direct_by_pair: dict[tuple[str, str], list[str]] = {}
            xfer_by_pair: dict[tuple[str, str], list[dict[str, object]]] = {}
            all_route_ids: set[str] = set()
            needed_stop_ids: set[str] = set(access_map.keys()) | set(egress_map.keys())

            with self._open_conn("analytics") as conn:
                for b_id, a_id in pair_candidates:
                    d_ids = self._transport.list_direct_candidate_route_ids(conn, b_id, a_id, query_date=query_date)
                    direct_by_pair[(b_id, a_id)] = d_ids
                    all_route_ids.update(d_ids)
                    # Only fetch 1-transfer pairs if fewer than 2 direct routes exist for this pair (keeps queries bounded).
                    if max_transfers >= 1 and len(d_ids) < 2:
                        xp = self._transport.list_one_transfer_candidates(
                            conn, b_id, a_id, query_date=query_date, limit=4
                        )
                        xfer_by_pair[(b_id, a_id)] = xp
                        for p in xp:
                            all_route_ids.add(str(p["r1_id"]))
                            all_route_ids.add(str(p["r2_id"]))
                            needed_stop_ids.add(str(p["xfer_stop_id"]))
                    else:
                        xfer_by_pair[(b_id, a_id)] = []

                if all_route_ids:
                    routes_by_id = self._transport.list_routes_by_ids(conn, all_route_ids)
                    rs_by_route = self._transport.list_route_stops_batch(conn, all_route_ids)
                    tt_by_route = self._transport.list_timetables_batch(conn, all_route_ids)
                    for route in routes_by_id.values():
                        needed_stop_ids.add(route.origin_stop_id)
                        needed_stop_ids.add(route.destination_stop_id)
                    for rows in rs_by_route.values():
                        for row in rows:
                            needed_stop_ids.add(str(row["stop_id"]))
                    stops_by_id = self._transport.list_stops_by_ids(conn, needed_stop_ids)

                    candidate_modes = sorted({r.mode_id for r in routes_by_id.values()})
                    zone_pairs: set[tuple[str, str]] = set()
                    for b_id, a_id in pair_candidates:
                        bs = stops_by_id.get(b_id)
                        as_ = stops_by_id.get(a_id)
                        if bs and as_ and bs.zone_code and as_.zone_code:
                            zone_pairs.add((bs.zone_code, as_.zone_code))
                        for p in xfer_by_pair.get((b_id, a_id), []):
                            xs = stops_by_id.get(str(p["xfer_stop_id"]))
                            if not xs:
                                continue
                            if bs and bs.zone_code and xs.zone_code:
                                zone_pairs.add((bs.zone_code, xs.zone_code))
                            if as_ and as_.zone_code and xs.zone_code:
                                zone_pairs.add((xs.zone_code, as_.zone_code))
                    fare_rules = self._fares.list_fare_rules_for_zone_pairs(
                        conn,
                        mode_ids=tuple(candidate_modes),
                        query_date=query_date,
                        zone_pairs=zone_pairs,
                    )
                else:
                    routes_by_id, rs_by_route, tt_by_route, stops_by_id, fare_rules = {}, {}, {}, {}, []

            graph_cache: dict[str, tuple[TransitGraph | None, list[Timetable]]] = {}

            def _get_graph(rid: str) -> tuple[TransitGraph | None, list[Timetable]]:
                if rid not in graph_cache:
                    route = routes_by_id.get(rid)
                    recs = [
                        RouteStopRecord(
                            route_id=rs["route_id"],
                            direction=rs["direction"],
                            stop_sequence=rs["stop_sequence"],
                            stop_id=rs["stop_id"],
                            cumulative_distance_km=rs["cumulative_distance_km"],
                            scheduled_segment_minutes=rs["scheduled_segment_minutes"],
                            is_estimated=rs["is_estimated"],
                        )
                        for rs in rs_by_route.get(rid, [])
                    ]
                    if route is None or not recs:
                        graph_cache[rid] = (None, [])
                    else:
                        req_stops = {rec.stop_id for rec in recs} | {route.origin_stop_id, route.destination_stop_id}
                        models = [stops_by_id[sid] for sid in req_stops if sid in stops_by_id]
                        graph_cache[rid] = (
                            TransitGraph.build(
                                stops=models,
                                routes=[route],
                                route_stops=recs,
                                transfers=(),
                                infer_metro_reverse=True,
                                allow_fallback_transfers=False,
                            ),
                            tt_by_route.get(rid, []),
                        )
                return graph_cache[rid]

            for b_id, a_id in pair_candidates:
                w_acc = access_map[b_id]
                w_egr = egress_map[a_id]
                walk_m = (w_acc.distance_m or 0.0) + (w_egr.distance_m or 0.0)
                walk_min = (w_acc.duration_min or 0.0) + (w_egr.duration_min or 0.0)

                def _augment(plan: JourneyPlan) -> JourneyPlan:
                    total_dur = None if plan.total_duration_min is None else plan.total_duration_min + walk_min
                    return replace(
                        plan,
                        walking_distance_m=plan.walking_distance_m + walk_m,
                        walking_duration_min=plan.walking_duration_min + walk_min,
                        total_duration_min=total_dur,
                    )

                for rid in direct_by_pair.get((b_id, a_id), []):
                    g, tts = _get_graph(rid)
                    if g is None:
                        continue
                    try:
                        found = JourneyPlanner(g).plan(
                            b_id,
                            a_id,
                            k=1,
                            timetables=tts,
                            fare_rules=fare_rules,
                            query_date=query_date,
                            period_type=period,
                            uses_smart_card=uses_smart_card,
                            card_type="NCMC" if uses_smart_card else "NONE",
                        )
                    except (EntityNotFoundError, ValidationError):
                        continue
                    _add_tts(tts)
                    for plan in found:
                        ident = (b_id, a_id, plan.route_identity)
                        if ident not in seen_identities:
                            seen_identities.add(ident)
                            augmented_plans.append((_augment(plan), w_acc, w_egr))

                for p in xfer_by_pair.get((b_id, a_id), []):
                    r1_id, xfer_id, r2_id = str(p["r1_id"]), str(p["xfer_stop_id"]), str(p["r2_id"])
                    g1, tts1 = _get_graph(r1_id)
                    g2, tts2 = _get_graph(r2_id)
                    if g1 is None or g2 is None:
                        continue
                    try:
                        l1 = JourneyPlanner(g1).plan(
                            b_id, xfer_id, k=1, timetables=tts1, fare_rules=fare_rules,
                            query_date=query_date, period_type=period, uses_smart_card=uses_smart_card,
                            card_type="NCMC" if uses_smart_card else "NONE",
                        )
                        l2 = JourneyPlanner(g2).plan(
                            xfer_id, a_id, k=1, timetables=tts2, fare_rules=fare_rules,
                            query_date=query_date, period_type=period, uses_smart_card=uses_smart_card,
                            card_type="NCMC" if uses_smart_card else "NONE",
                        )
                    except (EntityNotFoundError, ValidationError):
                        continue
                    leg1, leg2 = l1[0], l2[0]
                    s1 = {b_id} | {e.to_stop_id for e in leg1.segments}
                    s2 = {xfer_id} | {e.to_stop_id for e in leg2.segments}
                    if (s1 & s2) != {xfer_id}:
                        continue
                    cg = TransitGraph.build(
                        stops=[stops_by_id[sid] for sid in (s1 | s2) if sid in stops_by_id],
                        routes=[], route_stops=[], transfers=(),
                        infer_metro_reverse=False, allow_fallback_transfers=False,
                    )
                    built = JourneyPlanner(cg)._build_result(
                        origin=b_id, destination=a_id,
                        edges=leg1.segments + leg2.segments,
                        timetables=tuple(tts1) + tuple(tts2),
                        fare_rules=tuple(fare_rules),
                        query_date=query_date, day_type="DAILY", period_type=period,
                        rider_category=None, uses_smart_card=uses_smart_card,
                        card_type="NCMC" if uses_smart_card else "NONE",
                        is_cross_phase_metro=False, walking_speed_kmph=4.5,
                    )
                    if built.transfer_count != 1:
                        continue
                    ident = (b_id, a_id, built.route_identity)
                    if ident not in seen_identities:
                        seen_identities.add(ident)
                        _add_tts(tts1)
                        _add_tts(tts2)
                        augmented_plans.append((_augment(built), w_acc, w_egr))

        weights = PreferenceWeights()
        session = self._sessions.get_valid(req.session_token, touch=False)
        if session is not None:
            try:
                assertion, consumer_cfg = self._sign_assertion(session.user_id)
                with self._open_conn("commuter") as conn:
                    with transaction(conn):
                        prefs = self._prefs.get_for_authenticated_user(
                            conn, signed_assertion=assertion, consumer_config=consumer_cfg
                        )
                        if prefs is not None:
                            weights = PreferenceWeights.from_user_preferences(prefs)
            except (DatabaseConfigError, DatabaseConnectionError, IdentityAssertionError):
                pass

        just_plans = [t[0] for t in augmented_plans]
        walk_lookup = {id(t[0]): (t[1], t[2]) for t in augmented_plans}
        scorer = JourneyScorer(weights=weights)
        scored = scorer.rank(just_plans, timetables=timetables, query_date=query_date, period_type=period) if just_plans else ()

        plan_id = secrets.token_urlsafe(12)
        all_alternatives: list[dict[str, Any]] = []
        cache_entries: list[dict[str, Any]] = []
        stops_map = {s.stop_id: s for s in all_stops}
        stop_name_lookup = {s.stop_id: s.stop_name for s in all_stops}
        loc_routes_by_id: dict[str, TransportRoute] = routes_by_id if (supports_batched and pair_candidates) else {}

        for idx, item in enumerate(scored):
            plan = item.journey
            w_acc, w_egr = walk_lookup[id(plan)]
            origin_label = origin_loc.label or f"{origin_loc.latitude:.5f}, {origin_loc.longitude:.5f}"
            dest_label = dest_loc.label or f"{dest_loc.latitude:.5f}, {dest_loc.longitude:.5f}"

            access_seg = {
                "segment_order": 1,
                "segment_type": "WALK",
                "walk_kind": "ACCESS",
                "route_id": None,
                "mode_id": None,
                "from_stop_id": origin_label,
                "to_stop_id": plan.origin_stop_id,
                "to_stop_name": stop_name_lookup.get(plan.origin_stop_id),
                "duration_min": round(w_acc.duration_min or 0.0, 2),
                "distance_m": round(w_acc.distance_m or 0.0, 1),
                "wait_min": None,
                "duration_basis": "walk_estimated",
                "walk_provenance": w_acc.provenance,
            }
            segments_out: list[dict[str, Any]] = [access_seg]
            segments_db: list[dict[str, Any]] = []
            transit_dur_sum = 0.0
            transit_dur_complete = True

            for order_offset, edge in enumerate(plan.segments, start=1):
                is_walk = edge.edge_type == "WALK"
                if is_walk:
                    seg_dur = edge.walk_duration_min
                    seg_dist_m = edge.walk_distance_m
                    api_basis = "walk_estimated"
                    db_basis = "walk_estimated"
                else:
                    seg_dur = edge.duration_min
                    seg_dist_m = (edge.distance_km or 0.0) * 1000.0 if edge.distance_km is not None else 0.0
                    api_basis = edge.duration_basis
                    db_basis = "scheduled" if edge.duration_basis == "scheduled" else "headway_estimated"
                    if seg_dur is None:
                        transit_dur_complete = False
                    else:
                        transit_dur_sum += seg_dur
                segments_out.append({
                    "segment_order": order_offset + 1,
                    "segment_type": edge.edge_type,
                    "route_id": None if is_walk else edge.route_id,
                    "mode_id": None if is_walk else edge.mode_id,
                    "from_stop_id": edge.from_stop_id,
                    "to_stop_id": edge.to_stop_id,
                    "duration_min": _json_safe(seg_dur),
                    "distance_m": round(seg_dist_m, 2),
                    "wait_min": None,
                    "duration_basis": api_basis,
                })
                segments_db.append({
                    "segment_order": order_offset,
                    "segment_type": edge.edge_type,
                    "route_id": None if is_walk else edge.route_id,
                    "from_stop_id": edge.from_stop_id,
                    "to_stop_id": edge.to_stop_id,
                    "duration_min": Decimal(str(round(seg_dur or 0.0, 2))).quantize(Decimal("0.01")),
                    "distance_m": Decimal(str(round(seg_dist_m or 0.0, 2))).quantize(Decimal("0.01")),
                    "wait_min": Decimal("0.00"),
                    "fare_inr": None,
                    "duration_basis": db_basis,
                })

            egress_seg = {
                "segment_order": len(segments_out) + 1,
                "segment_type": "WALK",
                "walk_kind": "EGRESS",
                "route_id": None,
                "mode_id": None,
                "from_stop_id": plan.destination_stop_id,
                "from_stop_name": stop_name_lookup.get(plan.destination_stop_id),
                "to_stop_id": dest_label,
                "duration_min": round(w_egr.duration_min or 0.0, 2),
                "distance_m": round(w_egr.distance_m or 0.0, 1),
                "wait_min": None,
                "duration_basis": "walk_estimated",
                "walk_provenance": w_egr.provenance,
            }
            segments_out.append(egress_seg)

            transfer_stops: list[str] = []
            prev_route_id: str | None = None
            for edge in plan.segments:
                if edge.edge_type != "WALK":
                    if prev_route_id is not None and edge.route_id != prev_route_id:
                        transfer_stops.append(edge.from_stop_id)
                    prev_route_id = edge.route_id

            total_dur = None if plan.total_duration_min is None else round(plan.total_duration_min, 2)
            total_wait = None if plan.waiting_duration_min is None else round(plan.waiting_duration_min, 2)
            fare_val = plan.fare_amount_inr if plan.fare_status in ("VERIFIED", "PROVISIONAL") else None
            legs_out = list(
                build_journey_legs(
                    plan,
                    stops_by_id=stops_map,
                    routes_by_id=loc_routes_by_id,
                    timetables=timetables,
                    query_date=query_date,
                    day_type="DAILY",
                    period_type=period,
                    access_walk=w_acc,
                    egress_walk=w_egr,
                    origin_label=origin_label,
                    destination_label=dest_label,
                )
            )
            summary_out = build_journey_summary(
                plan,
                legs_out,
                walk_status="AVAILABLE",
                total_duration_min=plan.total_duration_min,
                total_walk_m=plan.walking_distance_m,
                total_walk_min=plan.walking_duration_min,
                fare_status=plan.fare_status,
                fare_amount_inr=fare_val,
            )

            all_alternatives.append({
                "plan_id": plan_id,
                "option_index": idx,
                "boarding_stop_id": plan.origin_stop_id,
                "boarding_stop_name": stop_name_lookup.get(plan.origin_stop_id),
                "alighting_stop_id": plan.destination_stop_id,
                "alighting_stop_name": stop_name_lookup.get(plan.destination_stop_id),
                "access_walk": w_acc.to_dict(),
                "egress_walk": w_egr.to_dict(),
                "transfer_walk_m": 0.0,
                "transfer_walk_min": 0.0,
                "walk_status": "AVAILABLE",
                "walking_duration_formula": "(distance_km / 4.5) * 60",
                "transit_duration_min": round(transit_dur_sum, 2) if transit_dur_complete else None,
                "modes": list(plan.modes),
                "primary_route_id": plan.route_ids[0] if plan.route_ids else None,
                "route_ids": list(plan.route_ids),
                "total_duration_min": total_dur,
                "_exact_total_duration_min": plan.total_duration_min,
                "total_walk_m": round(plan.walking_distance_m, 1),
                "total_walk_min": round(plan.walking_duration_min, 2),
                "total_wait_min": total_wait,
                "transfer_count": plan.transfer_count,
                "transfer_kind": "SAME_STOP" if plan.transfer_count > 0 else "DIRECT",
                "transfer_stops": transfer_stops,
                "transfer_time_basis": "BOARDING_HEADWAY_WAIT_ONLY" if plan.transfer_count > 0 else None,
                "total_fare_inr": _json_safe(fare_val),
                "fare_status": plan.fare_status,
                "composite_score": _json_safe(round(float(item.composite_score), 2)),
                "heuristic_stability_indicator": _json_safe(round(float(item.stability.score), 2)),
                "stability_label": item.stability.label,
                "summary": summary_out,
                "legs": legs_out,
                "segments": segments_out,
            })
            cache_entries.append({
                "origin_stop_id": plan.origin_stop_id,
                "destination_stop_id": plan.destination_stop_id,
                "period_type": period,
                "total_duration_min": Decimal(str(total_dur if total_dur is not None else 0)).quantize(Decimal("0.01")),
                "total_walk_m": Decimal(str(round(plan.walking_distance_m, 2))).quantize(Decimal("0.01")),
                "total_wait_min": Decimal(str(total_wait if total_wait is not None else 0)).quantize(Decimal("0.01")),
                "transfer_count": plan.transfer_count,
                "total_fare_inr": None if plan.fare_status != "VERIFIED" or plan.fare_amount_inr is None else plan.fare_amount_inr,
                "composite_score": Decimal(str(round(float(item.composite_score), 2))).quantize(Decimal("0.01")),
                "heuristic_stability_indicator": Decimal(str(round(float(item.stability.score), 2))).quantize(Decimal("0.01")),
                "stability_basis": "heuristic_estimated_headway",
                "segments": segments_db,
            })

        if session is not None and cache_entries:
            session.store_plan(plan_id, cache_entries)

        selection = select_recommendations(all_alternatives)
        return APIResponse(
            status=200,
            payload={
                "input_mode": "LOCATION",
                "plan_id": plan_id,
                "period_type": period,
                "origin_location": origin_loc.to_dict(),
                "destination_location": dest_loc.to_dict(),
                "walk_routing_summary": walk_summary,
                "recommendations": list(selection.recommendations),
                "alternatives": list(selection.recommendations),
                "total_candidates_evaluated": len(all_alternatives),
                "omitted_categories": list(selection.omitted_categories),
                "limitations": (
                    "Access and egress walking distances use genuine pedestrian routing (Valhalla OSM pedestrian matrix "
                    "or connected local OSM footway graph) at 4.5 km/h; straight-line Haversine distance is never reported "
                    "as walking distance. Transit routing evaluates direct (0-transfer) and bounded same-stop (1-transfer) "
                    "journeys on canonical shared stop IDs only. Stability is a heuristic estimate, not observed reliability."
                ),
            },
        )

    def _handle_plan_journeys(self, req: APIRequest) -> APIResponse:
        body = self._require_json_object(req)
        if "origin_location" in body or "destination_location" in body:
            return self._plan_stop_pair_location(req, body)
        origin_id = validate_non_empty_str(body.get("origin_stop_id"), "origin_stop_id", max_length=40)
        dest_id = validate_non_empty_str(body.get("destination_stop_id"), "destination_stop_id", max_length=40)
        if origin_id == dest_id:
            raise ValidationError("Destination stop must be different from origin stop.")
        period = validate_choice(str(body.get("period_type") or "ALL_DAY").upper(), "period_type", PERIOD_TYPES)
        uses_smart_card = _parse_bool_field(body.get("uses_smart_card"), "uses_smart_card", default=False)
        query_date = _parse_date_field(body.get("query_date"), "query_date", required=False) or date.today()
        max_transfers_raw = body.get("max_transfers", 1)
        if isinstance(max_transfers_raw, bool) or not isinstance(max_transfers_raw, int) or max_transfers_raw not in (0, 1):
            raise ValidationError("max_transfers must be 0 or 1.")
        max_transfers = max_transfers_raw

        supports_batched = all(
            hasattr(self._transport, name)
            for name in (
                "get_stop_by_id",
                "list_direct_candidate_route_ids",
                "list_one_transfer_candidates",
                "list_routes_by_ids",
                "list_route_stops_batch",
                "list_timetables_batch",
                "list_stops_by_ids",
            )
        )

        plans: list[JourneyPlan] = []
        timetables: list[Timetable] = []
        seen_identities: set[tuple[tuple[object, ...], ...]] = set()

        if supports_batched:
            with self._open_conn("analytics") as conn:
                origin_stop = self._transport.get_stop_by_id(conn, origin_id)
                dest_stop = self._transport.get_stop_by_id(conn, dest_id)
                if origin_stop is None:
                    raise EntityNotFoundError(f"Unknown origin stop_id {origin_id!r}.")
                if dest_stop is None:
                    raise EntityNotFoundError(f"Unknown destination stop_id {dest_id!r}.")

                direct_ids = self._transport.list_direct_candidate_route_ids(
                    conn, origin_id, dest_id, query_date=query_date
                )
                transfer_pairs = (
                    self._transport.list_one_transfer_candidates(
                        conn, origin_id, dest_id, query_date=query_date, limit=12
                    )
                    if max_transfers >= 1
                    else []
                )
                all_route_ids = set(direct_ids)
                transfer_stop_ids = {origin_id, dest_id}
                for pair in transfer_pairs:
                    all_route_ids.add(str(pair["r1_id"]))
                    all_route_ids.add(str(pair["r2_id"]))
                    transfer_stop_ids.add(str(pair["xfer_stop_id"]))

                if all_route_ids:
                    routes_by_id = self._transport.list_routes_by_ids(conn, all_route_ids)
                    rs_by_route = self._transport.list_route_stops_batch(conn, all_route_ids)
                    tt_by_route = self._transport.list_timetables_batch(conn, all_route_ids)
                    needed_stop_ids = set(transfer_stop_ids)
                    for route in routes_by_id.values():
                        needed_stop_ids.add(route.origin_stop_id)
                        needed_stop_ids.add(route.destination_stop_id)
                    for rows in rs_by_route.values():
                        for row in rows:
                            needed_stop_ids.add(str(row["stop_id"]))
                    stops_by_id = self._transport.list_stops_by_ids(conn, needed_stop_ids)

                    candidate_modes = sorted({r.mode_id for r in routes_by_id.values()})
                    zone_pairs: set[tuple[str, str]] = set()
                    if origin_stop.zone_code and dest_stop.zone_code:
                        zone_pairs.add((origin_stop.zone_code, dest_stop.zone_code))
                    for pair in transfer_pairs:
                        xstop = stops_by_id.get(str(pair["xfer_stop_id"]))
                        if xstop is None:
                            continue
                        if origin_stop.zone_code and xstop.zone_code:
                            zone_pairs.add((origin_stop.zone_code, xstop.zone_code))
                        if xstop.zone_code and dest_stop.zone_code:
                            zone_pairs.add((xstop.zone_code, dest_stop.zone_code))

                    fare_rules = self._fares.list_fare_rules_for_zone_pairs(
                        conn,
                        mode_ids=tuple(candidate_modes),
                        query_date=query_date,
                        zone_pairs=zone_pairs,
                    )
                else:
                    routes_by_id = {}
                    rs_by_route = {}
                    tt_by_route = {}
                    stops_by_id = {}
                    fare_rules = []

            def _route_records(route_id: str) -> list[RouteStopRecord]:
                return [
                    RouteStopRecord(
                        route_id=rs["route_id"],
                        direction=rs["direction"],
                        stop_sequence=rs["stop_sequence"],
                        stop_id=rs["stop_id"],
                        cumulative_distance_km=rs["cumulative_distance_km"],
                        scheduled_segment_minutes=rs["scheduled_segment_minutes"],
                        is_estimated=rs["is_estimated"],
                    )
                    for rs in rs_by_route.get(route_id, [])
                ]

            def _build_single_route_graph(route_id: str) -> tuple[TransitGraph | None, list[Timetable]]:
                route = routes_by_id.get(route_id)
                records = _route_records(route_id)
                if route is None or not records:
                    return None, []
                req_stops = {rec.stop_id for rec in records} | {route.origin_stop_id, route.destination_stop_id}
                models = [stops_by_id[sid] for sid in req_stops if sid in stops_by_id]
                graph = TransitGraph.build(
                    stops=models,
                    routes=[route],
                    route_stops=records,
                    transfers=(),
                    infer_metro_reverse=True,
                    allow_fallback_transfers=False,
                )
                return graph, tt_by_route.get(route_id, [])

            # Cache single-route graphs across direct and 1-transfer candidates.
            graph_cache: dict[str, tuple[TransitGraph | None, list[Timetable]]] = {}

            def _get_route_graph(route_id: str) -> tuple[TransitGraph | None, list[Timetable]]:
                if route_id not in graph_cache:
                    graph_cache[route_id] = _build_single_route_graph(route_id)
                return graph_cache[route_id]

            used_tt_ids: set[str] = set()

            def _add_timetables(tts: list[Timetable]) -> None:
                for tt in tts:
                    if tt.timetable_id not in used_tt_ids:
                        used_tt_ids.add(tt.timetable_id)
                        timetables.append(tt)

            # 1. Direct single-route journeys (0 transfers)
            for rid in direct_ids:
                graph, tts = _get_route_graph(rid)
                if graph is None:
                    continue
                try:
                    found = JourneyPlanner(graph).plan(
                        origin_id,
                        dest_id,
                        k=3,
                        timetables=tts,
                        fare_rules=fare_rules,
                        query_date=query_date,
                        period_type=period,
                        uses_smart_card=uses_smart_card,
                        card_type="NCMC" if uses_smart_card else "NONE",
                    )
                except (EntityNotFoundError, ValidationError):
                    continue
                _add_timetables(tts)
                for plan in found:
                    if plan.route_identity not in seen_identities:
                        seen_identities.add(plan.route_identity)
                        plans.append(plan)

            # 2. Bounded same-stop 1-transfer journeys (exactly 1 route change)
            for pair in transfer_pairs:
                r1_id = str(pair["r1_id"])
                xfer_id = str(pair["xfer_stop_id"])
                r2_id = str(pair["r2_id"])
                g1, tts1 = _get_route_graph(r1_id)
                g2, tts2 = _get_route_graph(r2_id)
                if g1 is None or g2 is None:
                    continue
                try:
                    leg1_list = JourneyPlanner(g1).plan(
                        origin_id,
                        xfer_id,
                        k=1,
                        timetables=tts1,
                        fare_rules=fare_rules,
                        query_date=query_date,
                        period_type=period,
                        uses_smart_card=uses_smart_card,
                        card_type="NCMC" if uses_smart_card else "NONE",
                    )
                    leg2_list = JourneyPlanner(g2).plan(
                        xfer_id,
                        dest_id,
                        k=1,
                        timetables=tts2,
                        fare_rules=fare_rules,
                        query_date=query_date,
                        period_type=period,
                        uses_smart_card=uses_smart_card,
                        card_type="NCMC" if uses_smart_card else "NONE",
                    )
                except (EntityNotFoundError, ValidationError):
                    continue
                leg1, leg2 = leg1_list[0], leg2_list[0]
                leg1_stops = {origin_id} | {e.to_stop_id for e in leg1.segments}
                leg2_stops = {xfer_id} | {e.to_stop_id for e in leg2.segments}
                # Enforce simple cycle-free path sharing only the transfer stop.
                if (leg1_stops & leg2_stops) != {xfer_id}:
                    continue
                combined_edges = leg1.segments + leg2.segments
                combined_tts = tuple(tts1) + tuple(tts2)
                combined_stop_ids = leg1_stops | leg2_stops
                combined_graph = TransitGraph.build(
                    stops=[stops_by_id[sid] for sid in combined_stop_ids if sid in stops_by_id],
                    routes=[],
                    route_stops=[],
                    transfers=(),
                    infer_metro_reverse=False,
                    allow_fallback_transfers=False,
                )
                built = JourneyPlanner(combined_graph)._build_result(
                    origin=origin_id,
                    destination=dest_id,
                    edges=combined_edges,
                    timetables=combined_tts,
                    fare_rules=tuple(fare_rules),
                    query_date=query_date,
                    day_type="DAILY",
                    period_type=period,
                    rider_category=None,
                    uses_smart_card=uses_smart_card,
                    card_type="NCMC" if uses_smart_card else "NONE",
                    is_cross_phase_metro=False,
                    walking_speed_kmph=4.5,
                )
                if built.transfer_count != 1:
                    continue
                if built.route_identity not in seen_identities:
                    seen_identities.add(built.route_identity)
                    _add_timetables(tts1)
                    _add_timetables(tts2)
                    plans.append(built)
        else:
            # Isolated fake-DAO fallback path used by unit tests without batched DAO helpers.
            with self._open_conn("analytics") as conn:
                all_active = self._transport.list_routes(conn, active_only=True)
                routes_by_id = {r.route_id: r for r in all_active}
                stops_by_id = {s.stop_id: s for s in self._transport.list_stops(conn)}
                route_records_map: dict[str, list[RouteStopRecord]] = {}
                tts_map: dict[str, list[Timetable]] = {}
                for r in all_active:
                    rs_rows = self._transport.list_route_stops(conn, r.route_id)
                    route_records_map[r.route_id] = [
                        RouteStopRecord(
                            route_id=rs["route_id"],
                            direction=rs["direction"],
                            stop_sequence=rs["stop_sequence"],
                            stop_id=rs["stop_id"],
                            cumulative_distance_km=rs["cumulative_distance_km"],
                            scheduled_segment_minutes=rs["scheduled_segment_minutes"],
                            is_estimated=rs["is_estimated"],
                        )
                        for rs in rs_rows
                    ]
                    tts_map[r.route_id] = self._transport.list_timetables(conn, route_id=r.route_id)
                fare_rules = self._fares.list_fare_rules(conn) if all_active else []
            for r in all_active:
                recs = route_records_map[r.route_id]
                if not recs:
                    continue
                needed_ids = {rec.stop_id for rec in recs} | {r.origin_stop_id, r.destination_stop_id}
                if origin_id not in needed_ids or dest_id not in needed_ids:
                    continue
                graph = TransitGraph.build(
                    stops=[stops_by_id[sid] for sid in needed_ids if sid in stops_by_id],
                    routes=[r],
                    route_stops=recs,
                    transfers=(),
                    infer_metro_reverse=True,
                    allow_fallback_transfers=False,
                )
                try:
                    found = JourneyPlanner(graph).plan(
                        origin_id,
                        dest_id,
                        k=3,
                        timetables=tts_map[r.route_id],
                        fare_rules=fare_rules,
                        query_date=query_date,
                        period_type=period,
                        uses_smart_card=uses_smart_card,
                        card_type="NCMC" if uses_smart_card else "NONE",
                    )
                except (EntityNotFoundError, ValidationError):
                    continue
                timetables.extend(tts_map[r.route_id])
                for plan in found:
                    if plan.route_identity not in seen_identities:
                        seen_identities.add(plan.route_identity)
                        plans.append(plan)

        weights = PreferenceWeights()
        session = self._sessions.get_valid(req.session_token, touch=False)
        if session is not None:
            try:
                assertion, consumer_cfg = self._sign_assertion(session.user_id)
                with self._open_conn("commuter") as conn:
                    with transaction(conn):
                        prefs = self._prefs.get_for_authenticated_user(
                            conn, signed_assertion=assertion, consumer_config=consumer_cfg
                        )
                        if prefs is not None:
                            weights = PreferenceWeights.from_user_preferences(prefs)
            except (DatabaseConfigError, DatabaseConnectionError, IdentityAssertionError):
                pass

        scorer = JourneyScorer(weights=weights)
        scored = scorer.rank(plans, timetables=timetables, query_date=query_date, period_type=period) if plans else ()

        plan_id = secrets.token_urlsafe(12)
        alternatives: list[dict[str, Any]] = []
        cache_entries: list[dict[str, Any]] = []
        for idx, item in enumerate(scored):
            plan = item.journey
            segments_out = []
            segments_db = []
            for order, edge in enumerate(plan.segments, start=1):
                is_walk = edge.edge_type == "WALK"
                if is_walk:
                    seg_dur = edge.walk_duration_min
                    seg_dist_m = edge.walk_distance_m
                    api_basis = "walk_estimated"
                    db_basis = "walk_estimated"
                else:
                    seg_dur = edge.duration_min
                    seg_dist_m = (edge.distance_km or 0.0) * 1000.0 if edge.distance_km is not None else 0.0
                    api_basis = edge.duration_basis
                    db_basis = "scheduled" if edge.duration_basis == "scheduled" else "headway_estimated"
                seg_dict = {
                    "segment_order": order,
                    "segment_type": edge.edge_type,
                    "route_id": None if is_walk else edge.route_id,
                    "mode_id": None if is_walk else edge.mode_id,
                    "from_stop_id": edge.from_stop_id,
                    "to_stop_id": edge.to_stop_id,
                    "duration_min": _json_safe(seg_dur),
                    "distance_m": round(seg_dist_m, 2),
                    "wait_min": 0,
                    "duration_basis": api_basis,
                }
                segments_out.append(seg_dict)
                segments_db.append({
                    "segment_order": order,
                    "segment_type": edge.edge_type,
                    "route_id": None if is_walk else edge.route_id,
                    "from_stop_id": edge.from_stop_id,
                    "to_stop_id": edge.to_stop_id,
                    "duration_min": Decimal(str(round(seg_dur or 0.0, 2))).quantize(Decimal("0.01")),
                    "distance_m": Decimal(str(round(seg_dist_m or 0.0, 2))).quantize(Decimal("0.01")),
                    "wait_min": Decimal("0.00"),
                    "fare_inr": None,
                    "duration_basis": db_basis,
                })

            total_dur = None if plan.total_duration_min is None else round(plan.total_duration_min, 2)
            total_wait = None if plan.waiting_duration_min is None else round(plan.waiting_duration_min, 2)
            fare_val = plan.fare_amount_inr if plan.fare_status in ("VERIFIED", "PROVISIONAL") else None
            rec_label = "Recommended" if item.ranking_position == 1 else f"Rank #{item.ranking_position}"
            transfer_stops: list[str] = []
            prev_route_id: str | None = None
            for edge in plan.segments:
                if edge.edge_type != "WALK":
                    if prev_route_id is not None and edge.route_id != prev_route_id:
                        transfer_stops.append(edge.from_stop_id)
                    prev_route_id = edge.route_id
            walk_status_val = PROVENANCE_SAME_STOP if plan.walking_distance_m == 0.0 else "AVAILABLE"
            legs_out = list(
                build_journey_legs(
                    plan,
                    stops_by_id=stops_by_id,
                    routes_by_id=routes_by_id,
                    timetables=timetables,
                    query_date=query_date,
                    day_type="DAILY",
                    period_type=period,
                )
            )
            summary_out = build_journey_summary(
                plan,
                legs_out,
                walk_status=walk_status_val,
                total_duration_min=plan.total_duration_min,
                total_walk_m=plan.walking_distance_m,
                total_walk_min=plan.walking_duration_min,
                fare_status=plan.fare_status,
                fare_amount_inr=fare_val,
            )
            alternatives.append({
                "plan_id": plan_id,
                "option_index": idx,
                "recommendation": rec_label,
                "modes": list(plan.modes),
                "primary_route_id": plan.route_ids[0] if plan.route_ids else None,
                "route_ids": list(plan.route_ids),
                "total_duration_min": total_dur,
                "_exact_total_duration_min": plan.total_duration_min,
                "total_walk_m": round(plan.walking_distance_m, 2),
                "total_walk_min": round(plan.walking_duration_min, 2),
                "walk_status": walk_status_val,
                "total_wait_min": total_wait,
                "transfer_count": plan.transfer_count,
                "transfer_kind": "SAME_STOP" if plan.transfer_count > 0 else "DIRECT",
                "transfer_stops": transfer_stops,
                "transfer_time_basis": "BOARDING_HEADWAY_WAIT_ONLY" if plan.transfer_count > 0 else None,
                "total_fare_inr": _json_safe(fare_val),
                "fare_status": plan.fare_status,
                "composite_score": _json_safe(round(float(item.composite_score), 2)),
                "heuristic_stability_indicator": _json_safe(round(float(item.stability.score), 2)),
                "stability_label": item.stability.label,
                "summary": summary_out,
                "legs": legs_out,
                "segments": segments_out,
            })
            cache_entries.append({
                "origin_stop_id": plan.origin_stop_id,
                "destination_stop_id": plan.destination_stop_id,
                "period_type": period,
                "total_duration_min": Decimal(str(total_dur if total_dur is not None else 0)).quantize(Decimal("0.01")),
                "total_walk_m": Decimal(str(round(plan.walking_distance_m, 2))).quantize(Decimal("0.01")),
                "total_wait_min": Decimal(str(total_wait if total_wait is not None else 0)).quantize(Decimal("0.01")),
                "transfer_count": plan.transfer_count,
                "total_fare_inr": None if plan.fare_status != "VERIFIED" or plan.fare_amount_inr is None else plan.fare_amount_inr,
                "composite_score": Decimal(str(round(float(item.composite_score), 2))).quantize(Decimal("0.01")),
                "heuristic_stability_indicator": Decimal(str(round(float(item.stability.score), 2))).quantize(Decimal("0.01")),
                "stability_basis": "heuristic_estimated_headway",
                "segments": segments_db,
            })

        if session is not None and cache_entries:
            session.store_plan(plan_id, cache_entries)

        selection = select_recommendations(alternatives)
        for alt in alternatives:
            alt.pop("_exact_total_duration_min", None)
        return APIResponse(
            status=200,
            payload={
                "input_mode": "STOPS",
                "plan_id": plan_id,
                "period_type": period,
                "recommendations": list(selection.recommendations),
                "total_candidates_evaluated": len(alternatives),
                "omitted_categories": list(selection.omitted_categories),
                "alternatives": alternatives,
                "limitations": (
                    "Evaluates direct (0-transfer) and bounded same-stop (1-transfer) journeys on canonical shared stop IDs only. "
                    "No cross-stop walking links are inferred from proximity, and transfer time equals expected destination boarding wait (H/2) only. "
                    "Stability is a heuristic estimate, not observed reliability."
                ),
            },
        )

    # ------------------------------------------------------------------
    # History & Favourites (Authenticated + RLS-enforced)
    # ------------------------------------------------------------------
    def _handle_get_history(self, req: APIRequest) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        assertion, consumer_cfg = self._sign_assertion(session.user_id)
        with self._open_conn("commuter") as conn:
            with transaction(conn):
                journeys = self._journeys.list_journeys_for_authenticated_user(
                    conn, signed_assertion=assertion, consumer_config=consumer_cfg, limit=50
                )
        return APIResponse(
            status=200,
            payload={
                "history": [
                    {
                        "journey_id": j.journey_id,
                        "origin_stop_id": j.origin_stop_id,
                        "destination_stop_id": j.destination_stop_id,
                        "period_type": j.period_type,
                        "total_duration_min": _json_safe(j.total_duration_min),
                        "total_walk_m": _json_safe(j.total_walk_m),
                        "total_wait_min": _json_safe(j.total_wait_min),
                        "transfer_count": j.transfer_count,
                        "total_fare_inr": _json_safe(j.total_fare_inr),
                        "fare_status": "VERIFIED" if j.total_fare_inr is not None else "UNAVAILABLE",
                        "composite_score": _json_safe(j.composite_score),
                        "heuristic_stability_indicator": _json_safe(j.heuristic_stability_indicator),
                        "data_origin": "recorded_journey",
                        "created_at": _json_safe(j.created_at),
                    }
                    for j in journeys
                ]
            },
        )

    def _handle_save_history(self, req: APIRequest) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        csrf_err = self._require_csrf(req, session)
        if csrf_err is not None:
            return csrf_err

        body = self._require_json_object(req)
        plan_id = body.get("plan_id")
        option_index = body.get("option_index")
        journey_id_raw = body.get("journey_id")

        assertion, consumer_cfg = self._sign_assertion(session.user_id)
        with self._open_conn("commuter") as conn:
            with transaction(conn):
                if plan_id is not None and option_index is not None:
                    cached = session.get_plan_option(str(plan_id), option_index)
                    if cached is None:
                        return _error_response(404, "PLAN_NOT_FOUND", "Plan option expired or not found in session.")
                    segs = tuple(
                        WalkSegment(
                            segment_order=s["segment_order"],
                            route_id=None,
                            from_stop_id=s["from_stop_id"],
                            to_stop_id=s["to_stop_id"],
                            duration_min=s["duration_min"],
                            distance_m=s["distance_m"],
                            wait_min=s["wait_min"],
                            fare_inr=s["fare_inr"],
                            duration_basis=s["duration_basis"],
                        )
                        if s["segment_type"] == "WALK"
                        else TransitSegment(
                            segment_order=s["segment_order"],
                            route_id=s["route_id"],
                            from_stop_id=s["from_stop_id"],
                            to_stop_id=s["to_stop_id"],
                            duration_min=s["duration_min"],
                            distance_m=s["distance_m"],
                            wait_min=s["wait_min"],
                            fare_inr=s["fare_inr"],
                            duration_basis=s["duration_basis"],
                        )
                        for s in cached["segments"]
                    )
                    journey = Journey(
                        user_id=session.user_id,
                        origin_stop_id=cached["origin_stop_id"],
                        destination_stop_id=cached["destination_stop_id"],
                        period_type=cached["period_type"],
                        total_duration_min=cached["total_duration_min"],
                        total_walk_m=cached["total_walk_m"],
                        total_wait_min=cached["total_wait_min"],
                        transfer_count=cached["transfer_count"],
                        total_fare_inr=cached["total_fare_inr"],
                        composite_score=cached["composite_score"],
                        heuristic_stability_indicator=cached["heuristic_stability_indicator"],
                        stability_basis=cached["stability_basis"],
                        segments=segs,
                    )
                    journey_id = self._journeys.record_journey(
                        conn, journey, signed_assertion=assertion, consumer_config=consumer_cfg
                    )
                elif isinstance(journey_id_raw, int) and not isinstance(journey_id_raw, bool) and journey_id_raw > 0:
                    existing = self._journeys.get_journey_by_id(
                        conn, journey_id_raw, signed_assertion=assertion, consumer_config=consumer_cfg
                    )
                    if existing is None:
                        return _error_response(404, "NOT_FOUND", "Journey not found for this account.")
                    journey_id = journey_id_raw
                else:
                    raise ValidationError("Provide either (plan_id, option_index) or an existing owned journey_id.")

                history_id = self._admin.record_journey_history(
                    conn,
                    user_id=session.user_id,
                    journey_id=journey_id,
                    trip_frequency_per_month=1,
                    data_origin="gtfs_community",
                )

        return APIResponse(status=201, payload={"history_id": history_id, "journey_id": journey_id})

    def _handle_get_favourites(self, req: APIRequest) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        assertion, consumer_cfg = self._sign_assertion(session.user_id)
        with self._open_conn("commuter") as conn:
            with transaction(conn):
                items = self._favourites.list_for_authenticated_user(
                    conn, signed_assertion=assertion, consumer_config=consumer_cfg
                )
        return APIResponse(status=200, payload={"favourites": _json_safe(items)})

    def _handle_save_favourite(self, req: APIRequest) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        csrf_err = self._require_csrf(req, session)
        if csrf_err is not None:
            return csrf_err
        body = self._require_json_object(req)
        assertion, consumer_cfg = self._sign_assertion(session.user_id)
        with self._open_conn("commuter") as conn:
            with transaction(conn):
                fav_id = self._favourites.save_favourite(
                    conn,
                    origin_stop_id=body.get("origin_stop_id"),
                    destination_stop_id=body.get("destination_stop_id"),
                    label_name=body.get("label_name"),
                    route_id=body.get("route_id"),
                    signed_assertion=assertion,
                    consumer_config=consumer_cfg,
                )
        return APIResponse(status=201, payload={"favourite_id": fav_id})

    def _handle_delete_favourite(self, req: APIRequest, favourite_id: int) -> APIResponse:
        session, err = self._require_auth(req)
        if err is not None:
            return err
        assert session is not None
        csrf_err = self._require_csrf(req, session)
        if csrf_err is not None:
            return csrf_err
        assertion, consumer_cfg = self._sign_assertion(session.user_id)
        with self._open_conn("commuter") as conn:
            with transaction(conn):
                deleted = self._favourites.delete_favourite(
                    conn, favourite_id, signed_assertion=assertion, consumer_config=consumer_cfg
                )
        if not deleted:
            return _error_response(404, "NOT_FOUND", "Favourite route not found for this account.")
        return APIResponse(status=200, payload={"deleted": True, "favourite_id": favourite_id})

    # ------------------------------------------------------------------
    # Administrator CRUD & Admin Provisioning (P12-T04)
    # ------------------------------------------------------------------
    def _handle_provision_admin(self, req: APIRequest) -> APIResponse:
        session, err = self._require_admin(req)
        if err is not None:
            return err
        assert session is not None
        body = self._require_json_object(req)
        full_name = validate_non_empty_str(body.get("full_name"), "full_name", min_length=2, max_length=120)
        email = validate_email(body.get("email"))
        password = body.get("password")
        if not isinstance(password, str) or len(password) < 8:
            raise ValidationError("Password must be at least 8 characters.")

        pw_hash = hash_password(password)
        with self._open_conn("admin") as conn:
            with transaction(conn):
                created = self._admin.provision_admin_user(
                    conn,
                    full_name=full_name,
                    email=email,
                    password_hash=pw_hash,
                    provisioned_by_user_id=session.user_id,
                )
        return APIResponse(status=201, payload={"user": _json_safe(created)})

    def _handle_admin_stop(self, req: APIRequest, *, stop_id: str | None) -> APIResponse:
        session, err = self._require_admin(req)
        if err is not None:
            return err
        assert session is not None
        body = self._require_json_object(req)
        stop = TransportStop(
            stop_id=stop_id or body.get("stop_id"),
            stop_name=body.get("stop_name"),
            mode_id=body.get("mode_id"),
            latitude=_parse_decimal_field(body.get("latitude"), "latitude"),
            longitude=_parse_decimal_field(body.get("longitude"), "longitude"),
            zone_code=body.get("zone_code") or None,
            is_interchange=_parse_bool_field(body.get("is_interchange"), "is_interchange", default=False),
            data_origin=body.get("data_origin"),
            source_record_id=body.get("source_record_id"),
        )
        with self._open_conn("admin") as conn:
            with transaction(conn):
                if stop_id is None:
                    saved = self._admin.create_stop(conn, stop, changed_by=f"user:{session.user_id}")
                    return APIResponse(status=201, payload={"stop": _serialize_stop(saved)})
                saved = self._admin.update_stop(conn, stop, changed_by=f"user:{session.user_id}")
                if saved is None:
                    return _error_response(404, "NOT_FOUND", "Stop not found.")
                return APIResponse(status=200, payload={"stop": _serialize_stop(saved)})

    def _handle_admin_route(self, req: APIRequest, *, route_id: str | None) -> APIResponse:
        session, err = self._require_admin(req)
        if err is not None:
            return err
        body = self._require_json_object(req)
        route = TransportRoute(
            route_id=route_id or body.get("route_id"),
            operator_id=body.get("operator_id"),
            mode_id=body.get("mode_id"),
            route_code=body.get("route_code"),
            route_name=body.get("route_name"),
            corridor_name=body.get("corridor_name") or None,
            operational_section=body.get("operational_section") or None,
            origin_stop_id=body.get("origin_stop_id"),
            destination_stop_id=body.get("destination_stop_id"),
            is_active=_parse_bool_field(body.get("is_active"), "is_active", default=True),
            effective_from=_parse_date_field(body.get("effective_from"), "effective_from", required=True),
            effective_to=_parse_date_field(body.get("effective_to"), "effective_to", required=False),
            data_origin=body.get("data_origin"),
            source_record_id=body.get("source_record_id"),
        )
        with self._open_conn("admin") as conn:
            with transaction(conn):
                if route_id is None:
                    saved = self._admin.create_route(conn, route)
                    return APIResponse(status=201, payload={"route": _serialize_route(saved)})
                saved = self._admin.update_route(conn, route)
                if saved is None:
                    return _error_response(404, "NOT_FOUND", "Route not found.")
                return APIResponse(status=200, payload={"route": _serialize_route(saved)})

    def _handle_admin_timetable(self, req: APIRequest, *, timetable_id: str | None) -> APIResponse:
        session, err = self._require_admin(req)
        if err is not None:
            return err
        assert session is not None
        body = self._require_json_object(req)
        tt = Timetable(
            timetable_id=timetable_id or body.get("timetable_id"),
            route_id=body.get("route_id"),
            day_type=validate_choice(str(body.get("day_type") or "").upper(), "day_type", DAY_TYPES),
            period_type=validate_choice(str(body.get("period_type") or "").upper(), "period_type", PERIOD_TYPES),
            first_departure=body.get("first_departure") or None,
            last_departure=body.get("last_departure") or None,
            headway_minutes=_parse_decimal_field(body.get("headway_minutes"), "headway_minutes"),
            effective_from=_parse_date_field(body.get("effective_from"), "effective_from", required=True),
            effective_to=_parse_date_field(body.get("effective_to"), "effective_to", required=False),
            is_estimated=_parse_bool_field(body.get("is_estimated"), "is_estimated", default=False),
            source_record_id=body.get("source_record_id"),
        )
        with self._open_conn("admin") as conn:
            with transaction(conn):
                if timetable_id is None:
                    saved = self._admin.create_timetable(conn, tt, changed_by=f"user:{session.user_id}")
                    return APIResponse(status=201, payload={"timetable": _serialize_timetable(saved)})
                saved = self._admin.update_timetable(conn, tt, changed_by=f"user:{session.user_id}")
                if saved is None:
                    return _error_response(404, "NOT_FOUND", "Timetable not found.")
                return APIResponse(status=200, payload={"timetable": _serialize_timetable(saved)})

    def _handle_admin_fare(self, req: APIRequest, *, fare_rule_id: str | None) -> APIResponse:
        session, err = self._require_admin(req)
        if err is not None:
            return err
        body = self._require_json_object(req)
        rule = FareRule(
            fare_rule_id=fare_rule_id or body.get("fare_rule_id"),
            mode_id=body.get("mode_id"),
            rider_category=validate_choice(str(body.get("rider_category") or "ADULT").upper(), "rider_category", RIDER_CATEGORIES),
            metric_type=body.get("metric_type"),
            from_zone=body.get("from_zone") or None,
            to_zone=body.get("to_zone") or None,
            min_value=_parse_decimal_field(body.get("min_value"), "min_value"),
            max_value=_parse_decimal_field(body.get("max_value"), "max_value"),
            base_fare_inr=_parse_decimal_field(body.get("base_fare_inr"), "base_fare_inr", required=True),
            smart_card_discount_pct=_parse_decimal_field(body.get("smart_card_discount_pct"), "smart_card_discount_pct") or Decimal("0.00"),
            effective_from=_parse_date_field(body.get("effective_from"), "effective_from", required=True),
            effective_to=_parse_date_field(body.get("effective_to"), "effective_to", required=False),
            review_status=body.get("review_status"),
            data_origin=body.get("data_origin"),
            source_record_id=body.get("source_record_id"),
        )
        with self._open_conn("admin") as conn:
            with transaction(conn):
                if fare_rule_id is None:
                    saved = self._admin.create_fare_rule(conn, rule)
                    return APIResponse(status=201, payload={"fare_rule": _serialize_fare_rule(saved)})
                saved = self._admin.update_fare_rule(conn, rule)
                if saved is None:
                    return _error_response(404, "NOT_FOUND", "Fare rule not found.")
                return APIResponse(status=200, payload={"fare_rule": _serialize_fare_rule(saved)})


__all__ = ["APIRequest", "APIResponse", "RoutifyAPIHandlers", "SESSION_COOKIE_NAME"]
