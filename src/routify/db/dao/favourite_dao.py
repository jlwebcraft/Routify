"""FavouriteRouteDAO wrapping ``public.sp_save_favourite_route`` and RLS-enforced CRUD."""
from __future__ import annotations

import psycopg

from routify.db.connection import DatabaseConfig
from routify.db.dao._base import resolve_verified_user_id, translate_db_error
from routify.exceptions import ValidationError
from routify.models._validation import validate_non_empty_str, validate_optional_str, validate_positive_int

_FAV_COLS = "favourite_id, user_id, route_id, origin_stop_id, destination_stop_id, label_name, created_at"


class FavouriteRouteDAO:
    """Ownership-enforced data access for PostgreSQL ``FavouriteRoutes``."""

    def save_favourite(
        self,
        conn: psycopg.Connection,
        *,
        origin_stop_id: str,
        destination_stop_id: str,
        label_name: str,
        route_id: str | None = None,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> int:
        """Save a favourite route via ``public.sp_save_favourite_route`` (ownership enforced)."""
        orig = validate_non_empty_str(origin_stop_id, "origin_stop_id", min_length=1, max_length=40)
        dest = validate_non_empty_str(destination_stop_id, "destination_stop_id", min_length=1, max_length=40)
        label = validate_non_empty_str(label_name, "label_name", min_length=1, max_length=100)
        rid = validate_optional_str(route_id, "route_id", max_length=48)

        resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "CALL public.sp_save_favourite_route(NULL, %s, %s, %s, %s, NULL)",
                    (rid, orig, dest, label),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="FavouriteRouteDAO.save_favourite") from exc
        if row is None or row[0] is None:
            raise ValidationError("Stored procedure did not return a favourite_id.")
        return int(row[0])

    def list_for_authenticated_user(
        self,
        conn: psycopg.Connection,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> list[dict[str, object]]:
        """Return favourites belonging strictly to the authenticated user."""
        verified_uid = resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    SELECT {_FAV_COLS}
                    FROM FavouriteRoutes
                    WHERE user_id = %s
                    ORDER BY created_at DESC, favourite_id DESC
                    """,
                    (verified_uid,),
                )
                rows = cur.fetchall()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="FavouriteRouteDAO.list_for_authenticated_user") from exc
        return [
            {
                "favourite_id": r[0],
                "user_id": r[1],
                "route_id": r[2],
                "origin_stop_id": r[3],
                "destination_stop_id": r[4],
                "label_name": r[5],
                "created_at": r[6],
            }
            for r in rows
        ]

    def delete_favourite(
        self,
        conn: psycopg.Connection,
        favourite_id: int,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> bool:
        """Delete a favourite belonging strictly to the authenticated user."""
        fid = validate_positive_int(favourite_id, "favourite_id", allow_none=False)
        verified_uid = resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM FavouriteRoutes WHERE favourite_id = %s AND user_id = %s",
                    (fid, verified_uid),
                )
                return cur.rowcount == 1
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="FavouriteRouteDAO.delete_favourite") from exc


__all__ = ["FavouriteRouteDAO"]
