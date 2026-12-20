"""Read-only Transport catalog DAO mapped to Routify domain models.

Compatible with ``commuter``, ``admin``, and ``analytics`` PostgreSQL profiles.
Never fabricates missing coordinates, schedules, or route metadata.
"""
from __future__ import annotations

from datetime import date, time

import psycopg

from routify.db.dao._base import decimal_from_db, translate_db_error
from routify.models._validation import validate_choice, validate_non_empty_str
from routify.models.transport import (
    MODE_IDS,
    SourceRecord,
    Timetable,
    TransportMode,
    TransportOperator,
    TransportRoute,
    TransportStop,
)

_SOURCE_COLS = (
    "source_record_id, source_id, source_name, source_url, retrieved_at, "
    "effective_date, checksum_sha256, data_origin, verification_status, notes"
)
_OPERATOR_COLS = "operator_id, operator_name, short_name, website_url"
_MODE_COLS = "mode_id, mode_name, fallback_speed_kmph"
_STOP_COLS = (
    "stop_id, stop_name, mode_id, latitude, longitude, zone_code, "
    "is_interchange, data_origin, source_record_id"
)
_ROUTE_COLS = (
    "route_id, operator_id, mode_id, route_code, route_name, corridor_name, "
    "operational_section, origin_stop_id, destination_stop_id, is_active, "
    "effective_from, effective_to, data_origin, source_record_id"
)
_ROUTE_STOP_COLS = (
    "route_id, direction, stop_sequence, stop_id, cumulative_distance_km, "
    "scheduled_segment_minutes, is_estimated"
)
_TIMETABLE_COLS = (
    "timetable_id, route_id, day_type, period_type, first_departure, last_departure, "
    "headway_minutes, effective_from, effective_to, is_estimated, source_record_id"
)


def _format_db_time(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, time):
        return f"{value.hour:02d}:{value.minute:02d}:{value.second:02d}"
    return str(value)


def _row_to_source_record(row: tuple) -> SourceRecord:
    return SourceRecord(
        source_record_id=row[0],
        source_id=row[1],
        source_name=row[2],
        source_url=row[3],
        retrieved_at=row[4],
        effective_date=row[5],
        checksum_sha256=row[6].strip() if isinstance(row[6], str) else row[6],
        data_origin=row[7],
        verification_status=row[8],
        notes=row[9],
    )


def _row_to_operator(row: tuple) -> TransportOperator:
    return TransportOperator(
        operator_id=row[0],
        operator_name=row[1],
        short_name=row[2],
        website_url=row[3],
    )


def _row_to_mode(row: tuple) -> TransportMode:
    return TransportMode(
        mode_id=row[0],
        mode_name=row[1],
        fallback_speed_kmph=decimal_from_db(row[2]),
    )


def _row_to_stop(row: tuple) -> TransportStop:
    return TransportStop(
        stop_id=row[0],
        stop_name=row[1],
        mode_id=row[2],
        latitude=decimal_from_db(row[3]),
        longitude=decimal_from_db(row[4]),
        zone_code=row[5],
        is_interchange=row[6],
        data_origin=row[7],
        source_record_id=row[8],
    )


def _row_to_route(row: tuple) -> TransportRoute:
    return TransportRoute(
        route_id=row[0],
        operator_id=row[1],
        mode_id=row[2],
        route_code=row[3],
        route_name=row[4],
        corridor_name=row[5],
        operational_section=row[6],
        origin_stop_id=row[7],
        destination_stop_id=row[8],
        is_active=row[9],
        effective_from=row[10],
        effective_to=row[11],
        data_origin=row[12],
        source_record_id=row[13],
    )


def _row_to_timetable(row: tuple) -> Timetable:
    return Timetable(
        timetable_id=row[0],
        route_id=row[1],
        day_type=row[2],
        period_type=row[3],
        first_departure=_format_db_time(row[4]),
        last_departure=_format_db_time(row[5]),
        headway_minutes=decimal_from_db(row[6]),
        effective_from=row[7],
        effective_to=row[8],
        is_estimated=row[9],
        source_record_id=row[10],
    )


class TransportDAO:
    """Read-only data access for transport catalog tables (caller owns connection)."""

    def list_source_records(self, conn: psycopg.Connection) -> list[SourceRecord]:
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_SOURCE_COLS} FROM SourceRecords ORDER BY source_record_id")
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_source_records") from exc
        return [_row_to_source_record(r) for r in rows]

    def list_operators(self, conn: psycopg.Connection) -> list[TransportOperator]:
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_OPERATOR_COLS} FROM TransportOperators ORDER BY operator_id")
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_operators") from exc
        return [_row_to_operator(r) for r in rows]

    def get_operator_by_id(self, conn: psycopg.Connection, operator_id: str) -> TransportOperator | None:
        oid = validate_non_empty_str(operator_id, "operator_id", min_length=1, max_length=16)
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_OPERATOR_COLS} FROM TransportOperators WHERE operator_id = %s", (oid,))
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.get_operator_by_id") from exc
        return None if row is None else _row_to_operator(row)

    def list_modes(self, conn: psycopg.Connection) -> list[TransportMode]:
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_MODE_COLS} FROM TransportModes ORDER BY mode_id")
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_modes") from exc
        return [_row_to_mode(r) for r in rows]

    def get_mode_by_id(self, conn: psycopg.Connection, mode_id: str) -> TransportMode | None:
        mid = validate_choice(mode_id, "mode_id", MODE_IDS)
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_MODE_COLS} FROM TransportModes WHERE mode_id = %s", (mid,))
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.get_mode_by_id") from exc
        return None if row is None else _row_to_mode(row)

    def list_stops(
        self,
        conn: psycopg.Connection,
        *,
        mode_id: str | None = None,
        interchanges_only: bool = False,
    ) -> list[TransportStop]:
        clauses: list[str] = []
        params: list[object] = []
        if mode_id is not None:
            clauses.append("mode_id = %s")
            params.append(validate_choice(mode_id, "mode_id", MODE_IDS))
        if interchanges_only:
            clauses.append("is_interchange = TRUE")
        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_STOP_COLS} FROM TransportStops{where_sql} ORDER BY stop_id", tuple(params))
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_stops") from exc
        return [_row_to_stop(r) for r in rows]

    def get_stop_by_id(self, conn: psycopg.Connection, stop_id: str) -> TransportStop | None:
        sid = validate_non_empty_str(stop_id, "stop_id", min_length=1, max_length=40)
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_STOP_COLS} FROM TransportStops WHERE stop_id = %s", (sid,))
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.get_stop_by_id") from exc
        return None if row is None else _row_to_stop(row)

    def list_routes(
        self,
        conn: psycopg.Connection,
        *,
        mode_id: str | None = None,
        active_only: bool = False,
    ) -> list[TransportRoute]:
        clauses: list[str] = []
        params: list[object] = []
        if mode_id is not None:
            clauses.append("mode_id = %s")
            params.append(validate_choice(mode_id, "mode_id", MODE_IDS))
        if active_only:
            clauses.append("is_active = TRUE")
        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_ROUTE_COLS} FROM TransportRoutes{where_sql} ORDER BY route_id", tuple(params))
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_routes") from exc
        return [_row_to_route(r) for r in rows]

    def get_route_by_id(self, conn: psycopg.Connection, route_id: str) -> TransportRoute | None:
        rid = validate_non_empty_str(route_id, "route_id", min_length=1, max_length=48)
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_ROUTE_COLS} FROM TransportRoutes WHERE route_id = %s", (rid,))
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.get_route_by_id") from exc
        return None if row is None else _row_to_route(row)

    def list_route_stops(
        self,
        conn: psycopg.Connection,
        route_id: str,
        *,
        direction: str | None = None,
    ) -> list[dict[str, object]]:
        """Return ordered ``RouteStops`` projections (no dedicated Phase 4 model)."""
        rid = validate_non_empty_str(route_id, "route_id", min_length=1, max_length=48)
        clauses = ["route_id = %s"]
        params: list[object] = [rid]
        if direction is not None:
            clauses.append("direction = %s")
            params.append(validate_choice(direction, "direction", ("UP", "DOWN")))
        sql = (
            f"SELECT {_ROUTE_STOP_COLS} FROM RouteStops "
            f"WHERE {' AND '.join(clauses)} ORDER BY direction, stop_sequence"
        )
        try:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_route_stops") from exc
        return [
            {
                "route_id": r[0],
                "direction": r[1],
                "stop_sequence": r[2],
                "stop_id": r[3],
                "cumulative_distance_km": decimal_from_db(r[4]),
                "scheduled_segment_minutes": decimal_from_db(r[5]),
                "is_estimated": r[6],
            }
            for r in rows
        ]

    def list_timetables(
        self,
        conn: psycopg.Connection,
        *,
        route_id: str | None = None,
    ) -> list[Timetable]:
        clauses: list[str] = []
        params: list[object] = []
        if route_id is not None:
            clauses.append("route_id = %s")
            params.append(validate_non_empty_str(route_id, "route_id", min_length=1, max_length=48))
        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_TIMETABLE_COLS} FROM Timetables{where_sql} ORDER BY timetable_id", tuple(params))
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_timetables") from exc
        return [_row_to_timetable(r) for r in rows]

    def list_direct_candidate_route_ids(
        self,
        conn: psycopg.Connection,
        origin_stop_id: str,
        destination_stop_id: str,
        *,
        query_date: date | None = None,
    ) -> list[str]:
        """Return active route IDs containing both stops (ordered for direct travel).

        Includes Metro routes where only ``UP`` is stored so Phase 6 can infer
        symmetric ``DOWN`` traversal via ``infer_metro_reverse=True``.
        """
        orig = validate_non_empty_str(origin_stop_id, "origin_stop_id", min_length=1, max_length=40)
        dest = validate_non_empty_str(destination_stop_id, "destination_stop_id", min_length=1, max_length=40)
        sql = """
            SELECT DISTINCT r.route_id
            FROM TransportRoutes r
            JOIN RouteStops a ON a.route_id = r.route_id AND a.stop_id = %s
            JOIN RouteStops b ON b.route_id = r.route_id AND b.stop_id = %s
            WHERE r.is_active = TRUE
              AND (
                  (a.direction = b.direction AND a.stop_sequence < b.stop_sequence)
                  OR (r.mode_id = 'METRO' AND a.direction = 'UP' AND b.direction = 'UP' AND a.stop_sequence <> b.stop_sequence)
              )
        """
        params: list[object] = [orig, dest]
        if query_date is not None:
            sql += " AND r.effective_from <= %s AND (r.effective_to IS NULL OR r.effective_to >= %s)"
            params.extend([query_date, query_date])
        sql += " ORDER BY r.route_id"
        try:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                return [str(row[0]) for row in cur.fetchall()]
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_direct_candidate_route_ids") from exc

    def list_stops_by_ids(
        self,
        conn: psycopg.Connection,
        stop_ids: list[str] | tuple[str, ...] | set[str],
    ) -> dict[str, TransportStop]:
        """Batch-fetch specific stops keyed by ``stop_id``."""
        ids = sorted({validate_non_empty_str(s, "stop_id", min_length=1, max_length=40) for s in stop_ids})
        if not ids:
            return {}
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_STOP_COLS} FROM TransportStops WHERE stop_id = ANY(%s) ORDER BY stop_id",
                    (ids,),
                )
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_stops_by_ids") from exc
        return {row[0]: _row_to_stop(row) for row in rows}

    def list_routes_by_ids(
        self,
        conn: psycopg.Connection,
        route_ids: list[str] | tuple[str, ...] | set[str],
    ) -> dict[str, TransportRoute]:
        """Batch-fetch specific routes keyed by ``route_id``."""
        ids = sorted({validate_non_empty_str(r, "route_id", min_length=1, max_length=48) for r in route_ids})
        if not ids:
            return {}
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_ROUTE_COLS} FROM TransportRoutes WHERE route_id = ANY(%s) ORDER BY route_id",
                    (ids,),
                )
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_routes_by_ids") from exc
        return {row[0]: _row_to_route(row) for row in rows}

    def list_route_stops_batch(
        self,
        conn: psycopg.Connection,
        route_ids: list[str] | tuple[str, ...] | set[str],
    ) -> dict[str, list[dict[str, object]]]:
        """Batch-fetch ordered ``RouteStops`` projections grouped by ``route_id``."""
        ids = sorted({validate_non_empty_str(r, "route_id", min_length=1, max_length=48) for r in route_ids})
        if not ids:
            return {}
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {_ROUTE_STOP_COLS}
                    FROM RouteStops
                    WHERE route_id = ANY(%s)
                    ORDER BY route_id, direction, stop_sequence
                    """,
                    (ids,),
                )
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_route_stops_batch") from exc
        grouped: dict[str, list[dict[str, object]]] = {rid: [] for rid in ids}
        for r in rows:
            grouped[r[0]].append(
                {
                    "route_id": r[0],
                    "direction": r[1],
                    "stop_sequence": r[2],
                    "stop_id": r[3],
                    "cumulative_distance_km": decimal_from_db(r[4]),
                    "scheduled_segment_minutes": decimal_from_db(r[5]),
                    "is_estimated": r[6],
                }
            )
        return grouped

    def list_timetables_batch(
        self,
        conn: psycopg.Connection,
        route_ids: list[str] | tuple[str, ...] | set[str],
    ) -> dict[str, list[Timetable]]:
        """Batch-fetch ``Timetables`` grouped by ``route_id``."""
        ids = sorted({validate_non_empty_str(r, "route_id", min_length=1, max_length=48) for r in route_ids})
        if not ids:
            return {}
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {_TIMETABLE_COLS}
                    FROM Timetables
                    WHERE route_id = ANY(%s)
                    ORDER BY route_id, timetable_id
                    """,
                    (ids,),
                )
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_timetables_batch") from exc
        grouped: dict[str, list[Timetable]] = {rid: [] for rid in ids}
        for r in rows:
            grouped[r[1]].append(_row_to_timetable(r))
        return grouped

    def list_one_transfer_candidates(
        self,
        conn: psycopg.Connection,
        origin_stop_id: str,
        destination_stop_id: str,
        *,
        query_date: date | None = None,
        limit: int = 12,
    ) -> list[dict[str, object]]:
        """Find bounded same-stop one-transfer candidate route pairs via canonical ``stop_id``.

        Deduplicates by ``(r1_id, r2_id)`` selecting the shortest hop-count transfer
        stop, excludes origin/destination as transfer points, enforces directionality
        (allowing Metro ``UP`` reverse traversal), and never infers walking edges.
        """
        orig = validate_non_empty_str(origin_stop_id, "origin_stop_id", min_length=1, max_length=40)
        dest = validate_non_empty_str(destination_stop_id, "destination_stop_id", min_length=1, max_length=40)
        if orig == dest or limit < 1:
            return []
        capped_limit = min(int(limit), 25)
        date_clause_1 = ""
        date_clause_2 = ""
        if query_date is not None:
            date_clause_1 = " AND r1.effective_from <= %s AND (r1.effective_to IS NULL OR r1.effective_to >= %s)"
            date_clause_2 = " AND r2.effective_from <= %s AND (r2.effective_to IS NULL OR r2.effective_to >= %s)"

        sql = f"""
            WITH leg1 AS (
                SELECT DISTINCT
                    r1.route_id AS r1_id,
                    x1.stop_id AS xfer_stop_id,
                    ABS(x1.stop_sequence - o.stop_sequence) AS hops1
                FROM RouteStops o
                JOIN TransportRoutes r1 ON r1.route_id = o.route_id AND r1.is_active = TRUE{date_clause_1}
                JOIN RouteStops x1 ON x1.route_id = r1.route_id
                WHERE o.stop_id = %s
                  AND x1.stop_id <> %s
                  AND x1.stop_id <> %s
                  AND (
                      (o.direction = x1.direction AND o.stop_sequence < x1.stop_sequence)
                      OR (r1.mode_id = 'METRO' AND o.direction = 'UP' AND x1.direction = 'UP' AND o.stop_sequence <> x1.stop_sequence)
                  )
            ),
            leg2 AS (
                SELECT DISTINCT
                    r2.route_id AS r2_id,
                    x2.stop_id AS xfer_stop_id,
                    ABS(d.stop_sequence - x2.stop_sequence) AS hops2
                FROM RouteStops d
                JOIN TransportRoutes r2 ON r2.route_id = d.route_id AND r2.is_active = TRUE{date_clause_2}
                JOIN RouteStops x2 ON x2.route_id = r2.route_id
                WHERE d.stop_id = %s
                  AND x2.stop_id <> %s
                  AND x2.stop_id <> %s
                  AND (
                      (x2.direction = d.direction AND x2.stop_sequence < d.stop_sequence)
                      OR (r2.mode_id = 'METRO' AND x2.direction = 'UP' AND d.direction = 'UP' AND x2.stop_sequence <> d.stop_sequence)
                  )
            ),
            paired AS (
                SELECT
                    l1.r1_id,
                    l1.xfer_stop_id,
                    l2.r2_id,
                    l1.hops1 + l2.hops2 AS total_hops,
                    ROW_NUMBER() OVER (
                        PARTITION BY l1.r1_id, l2.r2_id
                        ORDER BY (l1.hops1 + l2.hops2) ASC, l1.xfer_stop_id ASC
                    ) AS rn
                FROM leg1 l1
                JOIN leg2 l2 ON l1.xfer_stop_id = l2.xfer_stop_id AND l1.r1_id <> l2.r2_id
            )
            SELECT r1_id, xfer_stop_id, r2_id, total_hops
            FROM paired
            WHERE rn = 1
            ORDER BY total_hops ASC, r1_id ASC, r2_id ASC, xfer_stop_id ASC
            LIMIT %s
        """
        # Build parameter order strictly matching SQL placeholder positions.
        ordered_params: list[object] = []
        if query_date is not None:
            ordered_params.extend([query_date, query_date])
        ordered_params.extend([orig, orig, dest])
        if query_date is not None:
            ordered_params.extend([query_date, query_date])
        ordered_params.extend([dest, orig, dest, capped_limit])
        try:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(ordered_params))
                return [
                    {
                        "r1_id": str(row[0]),
                        "xfer_stop_id": str(row[1]),
                        "r2_id": str(row[2]),
                        "total_hops": int(row[3]),
                    }
                    for row in cur.fetchall()
                ]
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="TransportDAO.list_one_transfer_candidates") from exc


__all__ = ["TransportDAO"]
