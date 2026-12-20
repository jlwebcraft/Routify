"""Read-only FareDAO wrapping ``FareRules`` queries and ``public.fn_calculate_fare()``.

Never duplicates database fare calculation logic and never converts missing
AMTS fare data into ``Decimal("0.00")`` (raises ``FareNotAvailableError``).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import psycopg

from routify.db.dao._base import decimal_from_db, translate_db_error
from routify.exceptions import FareNotAvailableError, ValidationError
from routify.models._validation import (
    validate_bool,
    validate_choice,
    validate_date,
    validate_decimal,
    validate_non_empty_str,
    validate_optional_str,
)
from routify.models.fare import RIDER_CATEGORIES, FareRule
from routify.models.transport import MODE_IDS

_FARE_COLS = (
    "fare_rule_id, mode_id, rider_category, metric_type, from_zone, to_zone, "
    "min_value, max_value, base_fare_inr, smart_card_discount_pct, effective_from, "
    "effective_to, review_status, data_origin, source_record_id"
)


def _row_to_fare_rule(row: tuple) -> FareRule:
    return FareRule(
        fare_rule_id=row[0],
        mode_id=row[1],
        rider_category=row[2],
        metric_type=row[3],
        from_zone=row[4],
        to_zone=row[5],
        min_value=decimal_from_db(row[6]),
        max_value=decimal_from_db(row[7]),
        base_fare_inr=decimal_from_db(row[8]),
        smart_card_discount_pct=decimal_from_db(row[9]),
        effective_from=row[10],
        effective_to=row[11],
        review_status=row[12],
        data_origin=row[13],
        source_record_id=row[14],
    )


class FareDAO:
    """Read-only access to ``FareRules`` and ``public.fn_calculate_fare()``."""

    def get_fare_rule_by_id(self, conn: psycopg.Connection, fare_rule_id: str) -> FareRule | None:
        frid = validate_non_empty_str(fare_rule_id, "fare_rule_id", min_length=1, max_length=80)
        try:
            with conn.cursor() as cur:
                cur.execute(f"SELECT {_FARE_COLS} FROM FareRules WHERE fare_rule_id = %s", (frid,))
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="FareDAO.get_fare_rule_by_id") from exc
        return None if row is None else _row_to_fare_rule(row)

    def list_fare_rules(
        self,
        conn: psycopg.Connection,
        *,
        mode_id: str | None = None,
        rider_category: str | None = None,
        limit: int | None = None,
    ) -> list[FareRule]:
        clauses: list[str] = []
        params: list[object] = []
        if mode_id is not None:
            clauses.append("mode_id = %s")
            params.append(validate_choice(mode_id, "mode_id", MODE_IDS))
        if rider_category is not None:
            clauses.append("rider_category = %s")
            params.append(validate_choice(rider_category, "rider_category", RIDER_CATEGORIES))
        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        limit_sql = ""
        if limit is not None:
            if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
                raise ValidationError("limit must be a positive integer.")
            limit_sql = " LIMIT %s"
            params.append(limit)
        sql = f"SELECT {_FARE_COLS} FROM FareRules{where_sql} ORDER BY fare_rule_id{limit_sql}"
        try:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="FareDAO.list_fare_rules") from exc
        return [_row_to_fare_rule(r) for r in rows]

    def list_relevant_fare_rules(
        self,
        conn: psycopg.Connection,
        *,
        mode_ids: tuple[str, ...],
        query_date: date,
        from_zone: str | None = None,
        to_zone: str | None = None,
    ) -> list[FareRule]:
        """Return active fare rules filtered to candidate modes, date, and optional OD zones."""
        if not mode_ids:
            return []
        validated_modes = [validate_choice(m, "mode_id", MODE_IDS) for m in mode_ids]
        qdate = validate_date(query_date, "query_date", allow_none=False)
        params: list[object] = [validated_modes, qdate, qdate]
        zone_clause = ""
        if from_zone and to_zone:
            fz = validate_optional_str(from_zone, "from_zone", max_length=40)
            tz = validate_optional_str(to_zone, "to_zone", max_length=40)
            zone_clause = " AND (metric_type <> 'ZONE_PAIR' OR (from_zone = %s AND to_zone = %s))"
            params.extend([fz, tz])
        else:
            zone_clause = " AND metric_type <> 'ZONE_PAIR'"
        sql = (
            f"SELECT {_FARE_COLS} FROM FareRules "
            "WHERE mode_id = ANY(%s) "
            "AND effective_from <= %s AND (effective_to IS NULL OR effective_to >= %s)"
            f"{zone_clause} ORDER BY fare_rule_id"
        )
        try:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="FareDAO.list_relevant_fare_rules") from exc
        return [_row_to_fare_rule(r) for r in rows]

    def list_fare_rules_for_zone_pairs(
        self,
        conn: psycopg.Connection,
        *,
        mode_ids: tuple[str, ...],
        query_date: date,
        zone_pairs: list[tuple[str, str]] | set[tuple[str, str]],
    ) -> list[FareRule]:
        """Batch-fetch active fare rules for candidate modes and exact OD zone pairs."""
        if not mode_ids:
            return []
        validated_modes = [validate_choice(m, "mode_id", MODE_IDS) for m in mode_ids]
        qdate = validate_date(query_date, "query_date", allow_none=False)
        pairs = sorted({(validate_optional_str(a, "from_zone", max_length=40), validate_optional_str(b, "to_zone", max_length=40)) for a, b in zone_pairs if a and b})
        params: list[object] = [validated_modes, qdate, qdate]
        if pairs:
            pair_sql = " OR ".join("(from_zone = %s AND to_zone = %s)" for _ in pairs)
            for a, b in pairs:
                params.extend([a, b])
            zone_clause = f" AND (metric_type <> 'ZONE_PAIR' OR ({pair_sql}))"
        else:
            zone_clause = " AND metric_type <> 'ZONE_PAIR'"
        sql = (
            f"SELECT {_FARE_COLS} FROM FareRules "
            "WHERE mode_id = ANY(%s) "
            "AND effective_from <= %s AND (effective_to IS NULL OR effective_to >= %s)"
            f"{zone_clause} ORDER BY fare_rule_id"
        )
        try:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="FareDAO.list_fare_rules_for_zone_pairs") from exc
        return [_row_to_fare_rule(r) for r in rows]

    def calculate_fare(
        self,
        conn: psycopg.Connection,
        *,
        mode_id: str,
        query_date: date,
        metric_value: Decimal | int | str | None = None,
        uses_smart_card: bool = False,
        from_zone: str | None = None,
        to_zone: str | None = None,
        rider_category: str = "ADULT",
    ) -> Decimal:
        """Delegate authoritative fare resolution directly to ``public.fn_calculate_fare()``."""
        mid = validate_choice(mode_id, "mode_id", MODE_IDS)
        qdate = validate_date(query_date, "query_date", allow_none=False)
        mv = validate_decimal(metric_value, "metric_value", allow_none=True, minimum=Decimal("0"), max_scale=2)
        smart_card = validate_bool(uses_smart_card, "uses_smart_card")
        fz = validate_optional_str(from_zone, "from_zone", max_length=40)
        tz = validate_optional_str(to_zone, "to_zone", max_length=40)
        cat = validate_choice(rider_category, "rider_category", RIDER_CATEGORIES)

        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT public.fn_calculate_fare(%s, %s, %s, %s, %s, %s, %s)",
                    (mid, mv, smart_card, fz, tz, cat, qdate),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="FareDAO.calculate_fare") from exc

        result = None if row is None else decimal_from_db(row[0])
        if result is None:
            raise FareNotAvailableError(f"No applicable {mid} fare returned for {qdate}.")
        return result


__all__ = ["FareDAO"]
