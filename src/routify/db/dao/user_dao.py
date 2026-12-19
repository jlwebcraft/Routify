"""User and UserPreferences DAOs (parameterized SQL, caller-owned transactions).

Grant & security alignment with Phase 3 PostgreSQL RBAC/RLS:
- ``routify_commuter_role`` has ``SELECT`` on public ``Users`` columns only (NO
  ``password_hash``, NO ``INSERT``, NO ``UPDATE``) with forced RLS.
- ``routify_admin_role`` has ``SELECT, INSERT, UPDATE`` on ``Users``.
- Public registration via ``UserDAO.create_commuter()`` ALWAYS hardcodes
  ``role = 'commuter'`` (no public admin provisioning).
- ``UserDAO.get_user_for_auth()`` returns ``None`` for inactive accounts and
  requires a backend ``admin``-profile connection to read ``password_hash``.
- ``UserPreferencesDAO`` enforces ownership strictly via signed identity + RLS.
"""
from __future__ import annotations

import psycopg

from routify.db.connection import DatabaseConfig
from routify.db.dao._base import resolve_verified_user_id, translate_db_error
from routify.exceptions import AuthorizationError, ValidationError
from routify.models._validation import (
    validate_bool,
    validate_email,
    validate_non_empty_str,
    validate_pbkdf2_hash_format,
    validate_positive_int,
)
from routify.models.user import User, UserPreferences

_PUBLIC_USER_COLS = "user_id, full_name, email, role, is_active, created_at"
_AUTH_USER_COLS = "user_id, full_name, email, password_hash, role, is_active, created_at"
_PREF_COLS = (
    "preference_id, user_id, weight_duration, weight_cost, weight_walking, "
    "weight_transfers, weight_stability, max_walk_distance_m, uses_smart_card, updated_at"
)


def _row_to_public_user(row: tuple) -> dict[str, object]:
    return {
        "user_id": row[0],
        "full_name": row[1],
        "email": row[2],
        "role": row[3],
        "is_active": row[4],
        "created_at": row[5],
    }


def _row_to_user_model(row: tuple) -> User:
    return User(
        user_id=row[0],
        full_name=row[1],
        email=row[2],
        password_hash=row[3],
        role=row[4],
        is_active=row[5],
        created_at=row[6],
    )


def _row_to_preferences(row: tuple) -> UserPreferences:
    walk_val = row[7]
    # PostgreSQL stores max_walk_distance_m as NUMERIC(6,2); domain model requires exact int
    walk_int = int(walk_val) if walk_val == int(walk_val) else walk_val
    return UserPreferences(
        preference_id=row[0],
        user_id=row[1],
        weight_duration=row[2],
        weight_cost=row[3],
        weight_walking=row[4],
        weight_transfers=row[5],
        weight_stability=row[6],
        max_walk_distance_m=walk_int,
        uses_smart_card=row[8],
        updated_at=row[9],
    )


class UserDAO:
    """Data access for PostgreSQL ``Users`` (caller owns connection & transaction)."""

    def get_by_id(
        self,
        conn: psycopg.Connection,
        user_id: int,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> dict[str, object] | None:
        """Fetch safe public user fields by ID (never returns ``password_hash``).

        When ``signed_assertion`` is provided, binds it inside the transaction
        first so commuter RLS applies cleanly.
        """
        uid = validate_positive_int(user_id, "user_id", allow_none=False)
        if signed_assertion is not None:
            resolve_verified_user_id(conn, signed_assertion=signed_assertion, consumer_config=consumer_config)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_PUBLIC_USER_COLS} FROM Users WHERE user_id = %s",
                    (uid,),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="UserDAO.get_by_id") from exc
        return None if row is None else _row_to_public_user(row)

    def get_by_email(
        self,
        conn: psycopg.Connection,
        email: str,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> dict[str, object] | None:
        """Fetch safe public user fields by normalized email (no ``password_hash``)."""
        norm_email = validate_email(email)
        if signed_assertion is not None:
            resolve_verified_user_id(conn, signed_assertion=signed_assertion, consumer_config=consumer_config)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_PUBLIC_USER_COLS} FROM Users WHERE email = %s",
                    (norm_email,),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="UserDAO.get_by_email") from exc
        return None if row is None else _row_to_public_user(row)

    def get_user_for_auth(self, conn: psycopg.Connection, email: str) -> User | None:
        """Load an active ``User`` model including private hash for backend login verification.

        Requires a connection holding ``SELECT`` on ``Users.password_hash``
        (``admin`` profile under current Phase 3 grants). Never returns inactive users.
        """
        norm_email = validate_email(email)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_AUTH_USER_COLS} FROM Users WHERE email = %s AND is_active = TRUE",
                    (norm_email,),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="UserDAO.get_user_for_auth") from exc
        return None if row is None else _row_to_user_model(row)

    def create_commuter(
        self,
        conn: psycopg.Connection,
        *,
        full_name: str,
        email: str,
        password_hash: str,
    ) -> dict[str, object]:
        """Insert a new ``commuter`` user (hardcoded role; never creates admins).

        Validates input through the ``User`` domain model before SQL execution.
        Requires a connection holding ``INSERT`` on ``Users`` (``admin`` profile
        under current Phase 3 grants).
        """
        validated_hash = validate_pbkdf2_hash_format(password_hash)
        new_user = User(full_name=full_name, email=email, password_hash=validated_hash, role="commuter")
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO Users (full_name, email, password_hash, role, is_active)
                    VALUES (%s, %s, %s, 'commuter', TRUE)
                    RETURNING {_PUBLIC_USER_COLS}
                    """,
                    (new_user.full_name, new_user.email, validated_hash),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="UserDAO.create_commuter") from exc
        return _row_to_public_user(row)

    def update_user_fields(
        self,
        conn: psycopg.Connection,
        user_id: int,
        *,
        full_name: str | None = None,
        is_active: bool | None = None,
    ) -> dict[str, object] | None:
        """Update permitted non-role, non-password user fields.

        Requires a connection holding ``UPDATE`` on ``Users`` (``admin`` profile
        under current Phase 3 grants).
        """
        uid = validate_positive_int(user_id, "user_id", allow_none=False)
        sets: list[str] = []
        params: list[object] = []

        if full_name is not None:
            sets.append("full_name = %s")
            params.append(validate_non_empty_str(full_name, "full_name", min_length=2, max_length=120))
        if is_active is not None:
            sets.append("is_active = %s")
            params.append(validate_bool(is_active, "is_active"))
        if not sets:
            raise ValidationError("At least one updatable field (full_name or is_active) is required.")

        params.append(uid)
        sql = f"UPDATE Users SET {', '.join(sets)} WHERE user_id = %s RETURNING {_PUBLIC_USER_COLS}"
        try:
            with conn.cursor() as cur:
                cur.execute(sql, tuple(params))
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="UserDAO.update_user_fields") from exc
        return None if row is None else _row_to_public_user(row)


class UserPreferencesDAO:
    """Ownership-enforced data access for PostgreSQL ``UserPreferences``."""

    def get_for_authenticated_user(
        self,
        conn: psycopg.Connection,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> UserPreferences | None:
        """Return preferences belonging strictly to the signed/bound authenticated user."""
        verified_uid = resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"SELECT {_PREF_COLS} FROM UserPreferences WHERE user_id = %s",
                    (verified_uid,),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="UserPreferencesDAO.get_for_authenticated_user") from exc
        return None if row is None else _row_to_preferences(row)

    def create(
        self,
        conn: psycopg.Connection,
        preferences: UserPreferences,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> UserPreferences:
        """Insert preferences strictly for the authenticated user (rejects mismatches)."""
        if not isinstance(preferences, UserPreferences):
            raise ValidationError("preferences must be a UserPreferences instance.")
        verified_uid = resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        if preferences.user_id != verified_uid:
            raise AuthorizationError("Cannot create preferences for a different user.")
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    INSERT INTO UserPreferences (
                        user_id, weight_duration, weight_cost, weight_walking,
                        weight_transfers, weight_stability, max_walk_distance_m, uses_smart_card
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {_PREF_COLS}
                    """,
                    (
                        verified_uid,
                        preferences.weight_duration,
                        preferences.weight_cost,
                        preferences.weight_walking,
                        preferences.weight_transfers,
                        preferences.weight_stability,
                        preferences.max_walk_distance_m,
                        preferences.uses_smart_card,
                    ),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="UserPreferencesDAO.create") from exc
        return _row_to_preferences(row)

    def update(
        self,
        conn: psycopg.Connection,
        preferences: UserPreferences,
        *,
        signed_assertion: str | None = None,
        consumer_config: DatabaseConfig | None = None,
    ) -> UserPreferences | None:
        """Update preferences strictly for the authenticated user (returns ``None`` if absent)."""
        if not isinstance(preferences, UserPreferences):
            raise ValidationError("preferences must be a UserPreferences instance.")
        verified_uid = resolve_verified_user_id(
            conn,
            signed_assertion=signed_assertion,
            consumer_config=consumer_config,
        )
        if preferences.user_id != verified_uid:
            raise AuthorizationError("Cannot update preferences for a different user.")
        try:
            with conn.cursor() as cur:
                cur.execute(
                    f"""
                    UPDATE UserPreferences
                    SET weight_duration = %s,
                        weight_cost = %s,
                        weight_walking = %s,
                        weight_transfers = %s,
                        weight_stability = %s,
                        max_walk_distance_m = %s,
                        uses_smart_card = %s,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = %s
                    RETURNING {_PREF_COLS}
                    """,
                    (
                        preferences.weight_duration,
                        preferences.weight_cost,
                        preferences.weight_walking,
                        preferences.weight_transfers,
                        preferences.weight_stability,
                        preferences.max_walk_distance_m,
                        preferences.uses_smart_card,
                        verified_uid,
                    ),
                )
                row = cur.fetchone()
        except psycopg.Error as exc:
            raise translate_db_error(exc, context="UserPreferencesDAO.update") from exc
        return None if row is None else _row_to_preferences(row)


__all__ = ["UserDAO", "UserPreferencesDAO"]
