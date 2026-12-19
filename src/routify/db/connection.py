"""PostgreSQL DB-API 2.0 connection manager with least-privilege profiles and signed identity context."""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Mapping

import psycopg

VALID_PROFILES = ("commuter", "admin", "analytics", "nonce_consumer", "dba")

_PROFILE_ENV_MAP = {
    "commuter": ("ROUTIFY_COMMUTER_DB_USER", "ROUTIFY_COMMUTER_DB_PASSWORD"),
    "admin": ("ROUTIFY_ADMIN_DB_USER", "ROUTIFY_ADMIN_DB_PASSWORD"),
    "analytics": ("ROUTIFY_ANALYTICS_DB_USER", "ROUTIFY_ANALYTICS_DB_PASSWORD"),
    "nonce_consumer": ("ROUTIFY_NONCE_CONSUMER_DB_USER", "ROUTIFY_NONCE_CONSUMER_DB_PASSWORD"),
    "dba": ("ROUTIFY_DBA_DB_USER", "ROUTIFY_DBA_DB_PASSWORD"),
}

_KEY_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_HEX_KEY_RE = re.compile(r"^[0-9a-f]{64,}$")


class DatabaseConfigError(RuntimeError):
    """Raised when required database environment variables are missing or invalid."""


class DatabaseConnectionError(RuntimeError):
    """Raised when a PostgreSQL connection fails (sanitized without secrets)."""


class IdentityAssertionError(RuntimeError):
    """Raised when an identity assertion cannot be signed or fails PostgreSQL verification."""


@dataclass(frozen=True)
class DatabaseConfig:
    host: str
    port: int
    dbname: str
    user: str
    password: str
    profile: str
    connect_timeout: int = 10


def load_dotenv_file(env_path: Path, override: bool = False) -> None:
    """Minimal stdlib .env loader (no python-dotenv dependency, never prints values)."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and ((val[0] == val[-1] == '"') or (val[0] == val[-1] == "'")):
            val = val[1:-1]
        if override or key not in os.environ:
            os.environ[key] = val


def load_db_config(
    profile: str = "commuter",
    env: Mapping[str, str] | None = None,
) -> DatabaseConfig:
    """Load PostgreSQL config for an explicit identity profile strictly from environment variables.

    Never falls back silently to the PostgreSQL superuser (`postgres`) or unrelated DB_NAME.
    """
    prof = (profile or "").strip().lower()
    if prof not in VALID_PROFILES:
        raise DatabaseConfigError(f"Unknown database profile {profile!r}; expected one of {VALID_PROFILES}.")

    src = os.environ if env is None else env
    user_key, pw_key = _PROFILE_ENV_MAP[prof]

    host = (src.get("ROUTIFY_DB_HOST") or "").strip()
    port_raw = (src.get("ROUTIFY_DB_PORT") or "5432").strip()
    dbname = (src.get("ROUTIFY_DB_NAME") or "").strip()
    user = (src.get(user_key) or "").strip()
    password = src.get(pw_key) or ""
    timeout_raw = (src.get("ROUTIFY_DB_CONNECT_TIMEOUT") or "10").strip()

    missing = []
    if not host:
        missing.append("ROUTIFY_DB_HOST")
    if not dbname:
        missing.append("ROUTIFY_DB_NAME")
    if not user:
        missing.append(user_key)
    if not password:
        missing.append(pw_key)
    if missing:
        raise DatabaseConfigError(
            f"Missing required environment variables for profile '{prof}': {', '.join(missing)}"
        )

    if prof in ("commuter", "admin", "analytics", "nonce_consumer") and user.lower() == "postgres":
        raise DatabaseConfigError(
            f"Profile '{prof}' must not connect as the PostgreSQL 'postgres' superuser."
        )

    try:
        port = int(port_raw)
        if not (1 <= port <= 65535):
            raise ValueError("port out of range")
    except ValueError as exc:
        raise DatabaseConfigError(f"Invalid ROUTIFY_DB_PORT value: {port_raw!r}") from exc

    try:
        connect_timeout = int(timeout_raw)
        if connect_timeout < 1:
            raise ValueError("timeout must be >= 1")
    except ValueError as exc:
        raise DatabaseConfigError(f"Invalid ROUTIFY_DB_CONNECT_TIMEOUT value: {timeout_raw!r}") from exc

    return DatabaseConfig(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
        profile=prof,
        connect_timeout=connect_timeout,
    )


def get_connection(
    config: DatabaseConfig | None = None,
    profile: str = "commuter",
    autocommit: bool = False,
) -> psycopg.Connection:
    """Open a PostgreSQL connection with sanitized error handling (never prints credentials)."""
    cfg = load_db_config(profile=profile) if config is None else config
    try:
        return psycopg.connect(
            host=cfg.host,
            port=cfg.port,
            dbname=cfg.dbname,
            user=cfg.user,
            password=cfg.password,
            connect_timeout=cfg.connect_timeout,
            autocommit=autocommit,
        )
    except psycopg.Error as exc:
        raise DatabaseConnectionError(
            f"Unable to connect to PostgreSQL database '{cfg.dbname}' at {cfg.host}:{cfg.port} "
            f"using profile '{cfg.profile}' as '{cfg.user}'."
        ) from exc


@contextmanager
def managed_connection(
    config: DatabaseConfig | None = None,
    profile: str = "commuter",
    autocommit: bool = False,
) -> Iterator[psycopg.Connection]:
    """Yield a PostgreSQL connection and guarantee closure on exit."""
    conn = get_connection(config=config, profile=profile, autocommit=autocommit)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(conn: psycopg.Connection) -> Iterator[psycopg.Connection]:
    """Execute a block inside an explicit COMMIT / ROLLBACK transaction boundary."""
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def sign_identity_assertion(
    user_id: int,
    ttl_seconds: int = 300,
    *,
    key_id: str | None = None,
    key_hex: str | None = None,
    issued_at: int | None = None,
    nonce: str | None = None,
) -> str:
    """Create a backend-signed HMAC-SHA256 identity assertion for PostgreSQL RLS verification.

    Format:
        v1:<key_id>:<user_id>:<issued_at_epoch>:<expires_at_epoch>:<nonce>:<signature_hex>

    Must be called ONLY after the backend has authenticated the user session.
    """
    if not isinstance(user_id, int) or isinstance(user_id, bool) or user_id <= 0:
        raise IdentityAssertionError("Authenticated user_id must be a positive integer.")
    if not isinstance(ttl_seconds, int) or ttl_seconds <= 0 or ttl_seconds > 3600:
        raise IdentityAssertionError("ttl_seconds must be between 1 and 3600.")

    kid = (key_id if key_id is not None else os.environ.get("ROUTIFY_IDENTITY_KEY_ID", "")).strip()
    khex = (key_hex if key_hex is not None else os.environ.get("ROUTIFY_IDENTITY_HMAC_KEY", "")).strip().lower()
    if not _KEY_ID_RE.fullmatch(kid):
        raise IdentityAssertionError("Invalid or missing ROUTIFY_IDENTITY_KEY_ID.")
    if not _HEX_KEY_RE.fullmatch(khex):
        raise IdentityAssertionError("Invalid or missing ROUTIFY_IDENTITY_HMAC_KEY (requires >= 64 hex chars).")

    iat = int(time.time()) if issued_at is None else int(issued_at)
    exp = iat + ttl_seconds
    n_hex = secrets.token_hex(16) if nonce is None else nonce.strip().lower()
    if not re.fullmatch(r"[0-9a-f]{32}", n_hex):
        raise IdentityAssertionError("nonce must be 32 lowercase hex characters.")

    payload = f"v1:{kid}:{user_id}:{iat}:{exp}:{n_hex}"
    sig_hex = hmac.new(bytes.fromhex(khex), payload.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload}:{sig_hex}"


def bind_signed_identity_assertion(
    conn: psycopg.Connection,
    assertion: str,
    *,
    consumer_config: DatabaseConfig | None = None,
) -> int:
    """Consume a signed HMAC-SHA256 assertion via the trusted nonce consumer and bind it.

    1. Reads target (pg_backend_pid(), pg_current_xact_id()) on `conn`.
    2. Fails closed unless the dedicated `nonce_consumer` identity configuration is present
       (never falls back to commuter, admin, or dba connections).
    3. Consumes the nonce permanently on an autocommit `routify_nonce_consumer` connection
       calling public.fn_consume_identity_assertion().
    4. Calls public.fn_bind_identity_assertion() on `conn`, which performs a read-only check
       against the pre-consumed nonce row and binds the GUC transaction-locally.

    Refuses raw integer user IDs and raises IdentityAssertionError on forged, malformed,
    expired, unconsumed, or replayed assertions without leaking secret key material.
    """
    if not isinstance(assertion, str) or not assertion.strip():
        raise IdentityAssertionError("A non-empty backend-signed identity assertion string is required.")
    clean_assertion = assertion.strip()

    try:
        consume_cfg = load_db_config(profile="nonce_consumer") if consumer_config is None else consumer_config
    except DatabaseConfigError as exc:
        raise IdentityAssertionError("Trusted nonce consumer configuration is missing or invalid.") from exc

    if consume_cfg.user.lower() == "postgres" or consume_cfg.profile != "nonce_consumer":
        raise IdentityAssertionError("Nonce consumption requires the dedicated non-superuser 'nonce_consumer' profile.")

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_backend_pid(), pg_current_xact_id()::TEXT")
            target_pid, target_txid = cur.fetchone()
    except psycopg.Error as exc:
        raise IdentityAssertionError("Unable to obtain current transaction binding context.") from exc

    # Commit nonce consumption independently via dedicated minimal-privilege identity
    try:
        with managed_connection(config=consume_cfg, autocommit=True) as consume_conn:
            with consume_conn.cursor() as ccur:
                ccur.execute(
                    "SELECT public.fn_consume_identity_assertion(%s, %s, %s)",
                    (clean_assertion, target_pid, target_txid),
                )
                ccur.fetchone()
    except psycopg.Error as exc:
        raise IdentityAssertionError("Trusted nonce consumer rejected or already consumed the identity assertion.") from exc

    try:
        with conn.cursor() as cur:
            cur.execute("SELECT public.fn_bind_identity_assertion(%s)", (clean_assertion,))
            verified_uid = cur.fetchone()[0]
    except psycopg.Error as exc:
        raise IdentityAssertionError("PostgreSQL rejected binding the identity assertion.") from exc

    if not isinstance(verified_uid, int) or verified_uid <= 0:
        raise IdentityAssertionError("PostgreSQL returned no verified identity for the assertion.")
    return verified_uid
