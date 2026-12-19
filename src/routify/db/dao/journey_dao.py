"""JourneyDAO wrapping ``sp_record_journey_with_segments`` and RLS-enforced reads.

Security & Integrity:
- Never persists a journey on behalf of an arbitrary caller-supplied user ID.
- Binds/verifies signed identity inside the transaction before calling PostgreSQL.
- Uses ``Journey.to_procedure_segments_payload()`` verbatim with parameterized SQL.
- Reconstructs concrete ``WalkSegment`` / ``TransitSegment`` instances in ``segment_order``.
- Preserves nullable ``total_fare_inr`` / segment ``fare_inr`` without coercion to ``0.00``.
"""
from __future__ import annotations

import json

import psycopg

from routify.db.connection import DatabaseConfig
from routify.db.dao._base import decimal_from_db, resolve_verified_user_id, translate_db_error
from routify.exceptions import AuthorizationError, ValidationError
from routify.models._validation import validate_positive_int
from routify.models.journey import Journey, JourneySegment, TransitSegment, WalkSegment

_JOURNEY_COLS = (
    "journey_id, user_id, origin_stop_id, destination_stop_id, period_type, "
    "total_duration_min, total_walk_m, total_wait_min, transfer_count, total_fare_inr, "
    "composite_score, heuristic_stability_indicator, stability_basis, created_at"
)
_SEGMENT_COLS = (
    "segment_id, journey_id, segment_order, segment_type, route_id, from_stop_id, "
    "to_stop_id, duration_min, distance_m, wait_min, fare_inr, duration_basis"
)


def _row_to_segment(row: tuple) -> JourneySegment:
    seg_type = row[3]
    common = dict(
        segment_id=row[0],
        journey_id=row[1],
        segment_order=row[2],
        from_stop_id=row[5],
        to_stop_id=row[6],
        duration_min=decimal_from_db(row[7]),
        distance_m=decimal_from_db(row[8]),
        wait_min=decimal_from_db(row[9]),
        fare_inr=decimal_from_db(row[10]),
        duration_basis=row[11],
    )
    if seg_type == "WALK":
        return WalkSegment(route_id=row[4], **common)
    if seg_type == "TRANSIT":
        return TransitSegment(route_id=row[4], **common)
    raise ValidationError(f"Unsupported segment_type returned from database: {seg_type!r}.")


def _row_to_journey(row: tuple, segments: tuple[JourneySegment, ...]) -> Journey:
    return Journey(
        journey_id=row[0],
        user_id=row[1],
        origin_stop_id=row[2],
        destination_stop_id=row[3],
        period_type=row[4],
        total_duration_min=decimal_from_db(row[5]),
        total_walk_m=decimal_from_db(row[6]),
        total_wait_min=decimal_from_db(row[7]),
        transfer_count=row[8],
        total_fare_inr=decimal_from_db(row[9]),
        composite_score=decimal_from_db(row[10]),
        heuristic_stability_indicator=decimal_from_db(row[11]),
        stability_basis=row[12],
        created_at=row[13],
        segments=segments,
    )


class JourneyDAO:
    """Ownership-enforced persistence and retrieval for ``Journey`` aggregates."""

    def record_journey(
        self,
        conn: psycopg.Connection,
        journey: Journey,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> int:
        """Persist a validated ``Journey`` via ``public.sp_record_journey_with_segments``."""
        if not isinstance(journey, Journey):
            raise ValidationError("journey must be a Journey instance.")
        verified_uid = resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        if journey.user_id is not None and journey.user_id != verified_uid:
            raise AuthorizationError("Cannot record a journey for a different user.")

        segments_json = json.dumps(journey.to_procedure_segments_payload())
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CALL public.sp_record_journey_with_segments(
                        NULL, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, NULL
                    )
                    """,
                    (
                        journey.origin_stop_id,
                        journey.destination_stop_id,
                        journey.period_type,
                        journey.total_duration_min,
                        journey.total_walk_m,
                        journey.total_wait_min,
                        journey.transfer_count,
                        journey.total_fare_inr,
                        journey.composite_score,
                        journey.heuristic_stability_indicator,
                        journey.stability_basis,
                        segments_json,
                    ),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="JourneyDAO.record_journey") from exc
        if row is None or row[0] is None:
            raise ValidationError("Stored procedure did not return a journey_id.")
        return int(row[0])

    def get_journey_segments(
        self,
        conn: psycopg.Connection,
        journey_id: int,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> tuple[JourneySegment, ...]:
        """Fetch ordered ``WalkSegment`` / ``TransitSegment`` objects visible under RLS."""
        jid = validate_positive_int(journey_id, "journey_id", allow_none=False)
        resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {_SEGMENT_COLS}
                    FROM JourneySegments
                    WHERE journey_id = %s
                    ORDER BY segment_order ASC
                    """,
                    (jid,),
                )
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="JourneyDAO.get_journey_segments") from exc
        return tuple(_row_to_segment(r) for r in rows)

    def get_journey_by_id(
        self,
        conn: psycopg.Connection,
        journey_id: int,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> Journey | None:
        """Fetch a ``Journey`` aggregate owned by the authenticated user (``None`` otherwise)."""
        jid = validate_positive_int(journey_id, "journey_id", allow_none=False)
        verified_uid = resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_JOURNEY_COLS} FROM Journeys WHERE journey_id = %s AND user_id = %s",
                    (jid, verified_uid),
                )
                jrow = cur.fetchone()
                if jrow is None:
                    return None
                cur.execute(
                    f"""
                    SELECT {_SEGMENT_COLS}
                    FROM JourneySegments
                    WHERE journey_id = %s
                    ORDER BY segment_order ASC
                    """,
                    (jid,),
                )
                srows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="JourneyDAO.get_journey_by_id") from exc
        return _row_to_journey(jrow, tuple(_row_to_segment(r) for r in srows))

    def list_journeys_for_authenticated_user(
        self,
        conn: psycopg.Connection,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
        limit: int = 50,
    ) -> list[Journey]:
        """List recent journeys owned by the authenticated user (with ordered segments)."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0 or limit > 500:
            raise ValidationError("limit must be an integer between 1 and 500.")
        verified_uid = resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {_JOURNEY_COLS}
                    FROM Journeys
                    WHERE user_id = %s
                    ORDER BY created_at DESC, journey_id DESC
                    LIMIT %s
                    """,
                    (verified_uid, limit),
                )
                jrows = cur.fetchall()
                if not jrows:
                    return []
                jids = [r[0] for r in jrows]
                cur.execute(
                    f"""
                    SELECT {_SEGMENT_COLS}
                    FROM JourneySegments
                    WHERE journey_id = ANY(%s)
                    ORDER BY journey_id ASC, segment_order ASC
                    """,
                    (jids,),
                )
                srows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="JourneyDAO.list_journeys_for_authenticated_user") from exc

        segs_by_journey: dict[int, list[JourneySegment]] = {jid: [] for jid in jids}
        for sr in srows:
            segs_by_journey[sr[1]].append(_row_to_segment(sr))
        return [_row_to_journey(jr, tuple(segs_by_journey[jr[0]])) for jr in jrows]


__all__ = ["JourneyDAO"]
