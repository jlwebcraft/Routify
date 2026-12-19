"""Shared connection, transaction, identity, and error-mapping helpers for Routify DAOs.

Connection & Transaction Ownership Contract:
- Every DAO method accepts a caller-provided ``psycopg.Connection``.
- Low-level DAO methods NEVER call ``conn.commit()``, ``conn.rollback()``, or
  ``conn.close()`` so multi-DAO workflows remain composable inside a single
  ``with managed_connection(cfg) as conn: with transaction(conn): ...`` block.
- ``open_app_connection()`` is provided as a convenience wrapper that forbids
  ``dba`` and ``nonce_consumer`` profiles for ordinary application access.
- Identity-protected methods call ``resolve_verified_user_id()``:
  - If ``signed_assertion`` is provided, it invokes the existing
    ``bind_signed_identity_assertion()`` (independent nonce consumption).
  - If ``signed_assertion`` is omitted, it queries PostgreSQL
    ``public.fn_current_app_user_id()`` and fails closed with
    ``AuthenticationError`` unless a verified assertion is already bound to
    the current backend PID and transaction ID.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation

import psycopg

from routify.db.connection import (
    DatabaseConfig,
    IdentityAssertionError,
    bind_signed_identity_assertion,
    managed_connection,
    transaction,
)
from routify.exceptions import (
    AuthenticationError,
    AuthorizationError,
    DuplicateEntityError,
    FareNotAvailableError,
    RoutifyError,
    ValidationError,
)

APP_DAO_PROFILES: tuple[str, ...] = ("commuter", "admin", "analytics")


@contextmanager
def open_app_connection(
    profile: str = "commuter",
    *,
    config: DatabaseConfig | None = None,
) -> Iterator[psycopg.Connection]:
    """Open a managed PostgreSQL connection restricted to application profiles.

    Explicitly forbids ``dba`` and ``nonce_consumer`` profiles for ordinary DAOs.
    """
    prof = config.profile if config is not None else (profile or "").strip().lower()
    if prof not in APP_DAO_PROFILES:
        raise AuthorizationError(
            f"Profile {prof!r} is not permitted for ordinary application DAO operations; "
            f"expected one of {APP_DAO_PROFILES}."
        )
    with managed_connection(config=config, profile=prof) as conn:
        yield conn


def bind_authenticated_session(
    conn: psycopg.Connection,
    signed_assertion: str,
    *,
    consumer_config: DatabaseConfig | None = None,
) -> int:
    """Bind a backend-signed HMAC identity assertion inside the active transaction."""
    if not isinstance(signed_assertion, str) or not signed_assertion.strip():
        raise AuthenticationError("A non-empty backend-signed identity assertion is required.")
    try:
        return bind_signed_identity_assertion(
            conn,
            signed_assertion,
            consumer_config=consumer_config,
        )
    except IdentityAssertionError as exc:
        raise AuthenticationError("Signed identity assertion could not be verified or bound.") from exc


def require_bound_identity(conn: psycopg.Connection) -> int:
    """Verify PostgreSQL already holds a valid, nonce-bound identity for this transaction."""
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT public.fn_current_app_user_id()")
            row = cur.fetchone()
    except psycopg.Error as exc:
        raise translate_db_error(exc, context="verify bound identity") from exc
    uid = None if row is None else row[0]
    if not isinstance(uid, int) or isinstance(uid, bool) or uid <= 0:
        raise AuthenticationError("No verified signed identity assertion is bound to this transaction.")
    return uid


def resolve_verified_user_id(
    conn: psycopg.Connection,
    *,
    signed_assertion: str | None = None,
    consumer_config: DatabaseConfig | None = None,
) -> int:
    """Bind a supplied assertion or verify an already-bound transaction identity."""
    if signed_assertion is not None:
        return bind_authenticated_session(conn, signed_assertion, consumer_config=consumer_config)
    return require_bound_identity(conn)


def translate_db_error(exc: psycopg.Error, *, context: str) -> RoutifyError:
    """Translate PostgreSQL SQLSTATE errors into Routify domain exceptions cleanly."""
    sqlstate = getattr(exc, "sqlstate", None)
    message = str(exc)

    if sqlstate == "28000":
        return AuthenticationError(f"Authentication failed during {context}.")
    if sqlstate == "42501":
        return AuthorizationError(f"Permission denied during {context}.")
    if sqlstate == "23505":
        return DuplicateEntityError(f"Duplicate record conflict during {context}.")
    if sqlstate in ("23503", "23514", "22023", "22P02"):
        return ValidationError(f"Database constraint validation failed during {context}.")
    if sqlstate == "P0001":
        if "NO_APPLICABLE_FARE_RULE" in message:
            return FareNotAvailableError(f"No applicable fare rule exists for {context}.")
        if "DUPLICATE_FAVOURITE" in message:
            return DuplicateEntityError(f"Duplicate favourite route during {context}.")
        if "UNAUTHORIZED_USER_IMPERSONATION" in message:
            return AuthorizationError(f"Cross-user operation denied during {context}.")
        if "UNAUTHENTICATED" in message:
            return AuthenticationError(f"Authenticated identity required for {context}.")
        if "INVALID_" in message:
            return ValidationError(f"Invalid input rejected by database during {context}.")
    return RoutifyError(f"Database operation failed during {context}.")


def decimal_from_db(value: object) -> Decimal | None:
    """Preserve ``None`` or convert a DB numeric value to exact ``Decimal``."""
    if value is None:
        return None
    if isinstance(value, Decimal):
        return value
    if isinstance(value, bool):
        raise ValidationError("Boolean value cannot be converted to Decimal.")
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise ValidationError("Invalid numeric value returned from database.") from exc


__all__ = [
    "APP_DAO_PROFILES",
    "open_app_connection",
    "transaction",
    "bind_authenticated_session",
    "require_bound_identity",
    "resolve_verified_user_id",
    "translate_db_error",
    "decimal_from_db",
]
