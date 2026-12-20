"""Administrator CRUD DAO for transport catalog records and audit logging.

All methods require a caller-owned connection using the ``admin`` PostgreSQL
profile (``routify_admin_role``) inside an explicit transaction.
- ``TransportRoutes`` and ``FareRules`` audit entries are written automatically
  by PostgreSQL triggers (``audit_transport_routes``, ``audit_fare_rules``).
- ``TransportStops``, ``Timetables``, and admin-account provisioning write
  explicit append-only rows to ``TransportAuditLog`` inside the same transaction.
"""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import psycopg

from routify.db.dao._base import translate_db_error
from routify.db.dao.fare_dao import _FARE_COLS, _row_to_fare_rule
from routify.db.dao.transport_dao import (
    _ROUTE_COLS,
    _STOP_COLS,
    _TIMETABLE_COLS,
    _row_to_route,
    _row_to_stop,
    _row_to_timetable,
)
from routify.db.dao.user_dao import _PUBLIC_USER_COLS, _row_to_public_user
from routify.exceptions import ValidationError
from routify.models._validation import validate_pbkdf2_hash_format
from routify.models.fare import FareRule
from routify.models.transport import Timetable, TransportRoute, TransportStop
from routify.models.user import User


def _write_audit(
    conn: psycopg.Connection,
    *,
    table_name: str,
    record_id: str,
    action_type: str,
    changed_by: str,
    old_summary: dict[str, object] | None = None,
    new_summary: dict[str, object] | None = None,
) -> None:
    try:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO TransportAuditLog (
                    table_name, record_id, action_type, changed_by, old_summary, new_summary
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    table_name,
                    record_id,
                    action_type,
                    changed_by[:120],
                    None if old_summary is None else json.dumps(old_summary, default=str),
                    None if new_summary is None else json.dumps(new_summary, default=str),
                ),
            )
    except psycopg.Error as exc:
        raise translate_db_error(exc, context="AdminDAO._write_audit") from exc


class AdminDAO:
    """Parameterized admin writes for catalog tables and admin provisioning."""

    def create_stop(
        self,
        conn: psycopg.Connection,
        stop: TransportStop,
        *,
        changed_by: str,
    ) -> TransportStop:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO TransportStops (
                        stop_id, stop_name, mode_id, latitude, longitude,
                        zone_code, is_interchange, data_origin, source_record_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {_STOP_COLS}
                    """,
                    (
                        stop.stop_id,
                        stop.stop_name,
                        stop.mode_id,
                        stop.latitude,
                        stop.longitude,
                        stop.zone_code,
                        stop.is_interchange,
                        stop.data_origin,
                        stop.source_record_id,
                    ),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.create_stop") from exc
        created = _row_to_stop(row)
        _write_audit(
            conn,
            table_name="TransportStops",
            record_id=created.stop_id,
            action_type="INSERT",
            changed_by=changed_by,
            new_summary={
                "stop_id": created.stop_id,
                "mode_id": created.mode_id,
                "data_origin": created.data_origin,
                "source_record_id": created.source_record_id,
            },
        )
        return created

    def update_stop(
        self,
        conn: psycopg.Connection,
        stop: TransportStop,
        *,
        changed_by: str,
    ) -> TransportStop | None:
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_STOP_COLS} FROM TransportStops WHERE stop_id = %s",
                    (stop.stop_id,),
                )
                old_row = cur.fetchone()
                if old_row is None:
                    return None
                cur.execute(
                    f"""
                    UPDATE TransportStops
                    SET stop_name = %s,
                        mode_id = %s,
                        latitude = %s,
                        longitude = %s,
                        zone_code = %s,
                        is_interchange = %s,
                        data_origin = %s,
                        source_record_id = %s
                    WHERE stop_id = %s
                    RETURNING {_STOP_COLS}
                    """,
                    (
                        stop.stop_name,
                        stop.mode_id,
                        stop.latitude,
                        stop.longitude,
                        stop.zone_code,
                        stop.is_interchange,
                        stop.data_origin,
                        stop.source_record_id,
                        stop.stop_id,
                    ),
                )
                new_row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.update_stop") from exc
        old_stop = _row_to_stop(old_row)
        updated = _row_to_stop(new_row)
        _write_audit(
            conn,
            table_name="TransportStops",
            record_id=updated.stop_id,
            action_type="UPDATE",
            changed_by=changed_by,
            old_summary={"stop_name": old_stop.stop_name, "mode_id": old_stop.mode_id, "zone_code": old_stop.zone_code},
            new_summary={"stop_name": updated.stop_name, "mode_id": updated.mode_id, "zone_code": updated.zone_code},
        )
        return updated

    def create_route(self, conn: psycopg.Connection, route: TransportRoute) -> TransportRoute:
        """Insert a route (PostgreSQL trigger writes ``TransportAuditLog``)."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO TransportRoutes (
                        route_id, operator_id, mode_id, route_code, route_name,
                        corridor_name, operational_section, origin_stop_id, destination_stop_id,
                        is_active, effective_from, effective_to, data_origin, source_record_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {_ROUTE_COLS}
                    """,
                    (
                        route.route_id,
                        route.operator_id,
                        route.mode_id,
                        route.route_code,
                        route.route_name,
                        route.corridor_name,
                        route.operational_section,
                        route.origin_stop_id,
                        route.destination_stop_id,
                        route.is_active,
                        route.effective_from,
                        route.effective_to,
                        route.data_origin,
                        route.source_record_id,
                    ),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.create_route") from exc
        return _row_to_route(row)

    def update_route(self, conn: psycopg.Connection, route: TransportRoute) -> TransportRoute | None:
        """Update a route (PostgreSQL trigger writes ``TransportAuditLog``)."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    UPDATE TransportRoutes
                    SET operator_id = %s,
                        mode_id = %s,
                        route_code = %s,
                        route_name = %s,
                        corridor_name = %s,
                        operational_section = %s,
                        origin_stop_id = %s,
                        destination_stop_id = %s,
                        is_active = %s,
                        effective_from = %s,
                        effective_to = %s,
                        data_origin = %s,
                        source_record_id = %s
                    WHERE route_id = %s
                    RETURNING {_ROUTE_COLS}
                    """,
                    (
                        route.operator_id,
                        route.mode_id,
                        route.route_code,
                        route.route_name,
                        route.corridor_name,
                        route.operational_section,
                        route.origin_stop_id,
                        route.destination_stop_id,
                        route.is_active,
                        route.effective_from,
                        route.effective_to,
                        route.data_origin,
                        route.source_record_id,
                        route.route_id,
                    ),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.update_route") from exc
        return None if row is None else _row_to_route(row)

    def create_timetable(
        self,
        conn: psycopg.Connection,
        timetable: Timetable,
        *,
        changed_by: str,
    ) -> Timetable:
        self._reject_extended_db_time(timetable.first_departure, timetable.last_departure)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO Timetables (
                        timetable_id, route_id, day_type, period_type, first_departure,
                        last_departure, headway_minutes, effective_from, effective_to,
                        is_estimated, source_record_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {_TIMETABLE_COLS}
                    """,
                    (
                        timetable.timetable_id,
                        timetable.route_id,
                        timetable.day_type,
                        timetable.period_type,
                        timetable.first_departure,
                        timetable.last_departure,
                        timetable.headway_minutes,
                        timetable.effective_from,
                        timetable.effective_to,
                        timetable.is_estimated,
                        timetable.source_record_id,
                    ),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.create_timetable") from exc
        created = _row_to_timetable(row)
        _write_audit(
            conn,
            table_name="Timetables",
            record_id=created.timetable_id,
            action_type="INSERT",
            changed_by=changed_by,
            new_summary={
                "timetable_id": created.timetable_id,
                "route_id": created.route_id,
                "day_type": created.day_type,
                "period_type": created.period_type,
                "is_estimated": created.is_estimated,
            },
        )
        return created

    def update_timetable(
        self,
        conn: psycopg.Connection,
        timetable: Timetable,
        *,
        changed_by: str,
    ) -> Timetable | None:
        self._reject_extended_db_time(timetable.first_departure, timetable.last_departure)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_TIMETABLE_COLS} FROM Timetables WHERE timetable_id = %s",
                    (timetable.timetable_id,),
                )
                old_row = cur.fetchone()
                if old_row is None:
                    return None
                cur.execute(
                    f"""
                    UPDATE Timetables
                    SET route_id = %s,
                        day_type = %s,
                        period_type = %s,
                        first_departure = %s,
                        last_departure = %s,
                        headway_minutes = %s,
                        effective_from = %s,
                        effective_to = %s,
                        is_estimated = %s,
                        source_record_id = %s
                    WHERE timetable_id = %s
                    RETURNING {_TIMETABLE_COLS}
                    """,
                    (
                        timetable.route_id,
                        timetable.day_type,
                        timetable.period_type,
                        timetable.first_departure,
                        timetable.last_departure,
                        timetable.headway_minutes,
                        timetable.effective_from,
                        timetable.effective_to,
                        timetable.is_estimated,
                        timetable.source_record_id,
                        timetable.timetable_id,
                    ),
                )
                new_row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.update_timetable") from exc
        old_tt = _row_to_timetable(old_row)
        updated = _row_to_timetable(new_row)
        _write_audit(
            conn,
            table_name="Timetables",
            record_id=updated.timetable_id,
            action_type="UPDATE",
            changed_by=changed_by,
            old_summary={"headway_minutes": str(old_tt.headway_minutes), "is_estimated": old_tt.is_estimated},
            new_summary={"headway_minutes": str(updated.headway_minutes), "is_estimated": updated.is_estimated},
        )
        return updated

    def create_fare_rule(self, conn: psycopg.Connection, rule: FareRule) -> FareRule:
        """Insert a fare rule (PostgreSQL trigger writes ``TransportAuditLog``)."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO FareRules (
                        fare_rule_id, mode_id, rider_category, metric_type, from_zone,
                        to_zone, min_value, max_value, base_fare_inr, smart_card_discount_pct,
                        effective_from, effective_to, review_status, data_origin, source_record_id
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {_FARE_COLS}
                    """,
                    (
                        rule.fare_rule_id,
                        rule.mode_id,
                        rule.rider_category,
                        rule.metric_type,
                        rule.from_zone,
                        rule.to_zone,
                        rule.min_value,
                        rule.max_value,
                        rule.base_fare_inr,
                        rule.smart_card_discount_pct,
                        rule.effective_from,
                        rule.effective_to,
                        rule.review_status,
                        rule.data_origin,
                        rule.source_record_id,
                    ),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.create_fare_rule") from exc
        return _row_to_fare_rule(row)

    def update_fare_rule(self, conn: psycopg.Connection, rule: FareRule) -> FareRule | None:
        """Update a fare rule (PostgreSQL trigger writes ``TransportAuditLog``)."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    UPDATE FareRules
                    SET mode_id = %s,
                        rider_category = %s,
                        metric_type = %s,
                        from_zone = %s,
                        to_zone = %s,
                        min_value = %s,
                        max_value = %s,
                        base_fare_inr = %s,
                        smart_card_discount_pct = %s,
                        effective_from = %s,
                        effective_to = %s,
                        review_status = %s,
                        data_origin = %s,
                        source_record_id = %s
                    WHERE fare_rule_id = %s
                    RETURNING {_FARE_COLS}
                    """,
                    (
                        rule.mode_id,
                        rule.rider_category,
                        rule.metric_type,
                        rule.from_zone,
                        rule.to_zone,
                        rule.min_value,
                        rule.max_value,
                        rule.base_fare_inr,
                        rule.smart_card_discount_pct,
                        rule.effective_from,
                        rule.effective_to,
                        rule.review_status,
                        rule.data_origin,
                        rule.source_record_id,
                        rule.fare_rule_id,
                    ),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.update_fare_rule") from exc
        return None if row is None else _row_to_fare_rule(row)

    def provision_admin_user(
        self,
        conn: psycopg.Connection,
        *,
        full_name: str,
        email: str,
        password_hash: str,
        provisioned_by_user_id: int,
    ) -> dict[str, object]:
        """Create a subsequent admin account and record ``PROVISION_ADMIN`` audit row."""
        validated_hash = validate_pbkdf2_hash_format(password_hash)
        new_admin = User(full_name=full_name, email=email, password_hash=validated_hash, role="admin")
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO Users (full_name, email, password_hash, role, is_active)
                    VALUES (%s, %s, %s, 'admin', TRUE)
                    RETURNING {_PUBLIC_USER_COLS}
                    """,
                    (new_admin.full_name, new_admin.email, validated_hash),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.provision_admin_user") from exc
        created = _row_to_public_user(row)
        _write_audit(
            conn,
            table_name="Users",
            record_id=str(created["user_id"]),
            action_type="PROVISION_ADMIN",
            changed_by=f"user:{provisioned_by_user_id}",
            new_summary={
                "user_id": created["user_id"],
                "email": created["email"],
                "role": "admin",
                "provisioned_by_user_id": provisioned_by_user_id,
            },
        )
        return created

    def record_journey_history(
        self,
        conn: psycopg.Connection,
        *,
        user_id: int,
        journey_id: int,
        trip_frequency_per_month: int = 1,
        data_origin: str = "gtfs_community",
    ) -> int:
        """Append a ``JourneyHistory`` row on a commuter-profile RLS connection."""
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO JourneyHistory (user_id, journey_id, trip_frequency_per_month, data_origin)
                    VALUES (%s, %s, %s, %s)
                    RETURNING history_id
                    """,
                    (user_id, journey_id, trip_frequency_per_month, data_origin),
                )
                return int(cur.fetchone()[0])
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="AdminDAO.record_journey_history") from exc

    @staticmethod
    def _reject_extended_db_time(first_dep: str | None, last_dep: str | None) -> None:
        """Never silently wrap GTFS >= 24:00:00 into PostgreSQL TIME (00:00–23:59)."""
        for label, raw in (("first_departure", first_dep), ("last_departure", last_dep)):
            if raw is None:
                continue
            parts = raw.split(":")
            if len(parts) == 3 and parts[0].isdigit() and int(parts[0]) >= 24:
                raise ValidationError(
                    f"{label} {raw!r} exceeds 23:59:59; current PostgreSQL Timetables TIME column "
                    "cannot store extended GTFS service-day times without wrapping."
                )


__all__ = ["AdminDAO"]
