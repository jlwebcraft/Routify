"""PostgreSQL DB-API 2.0 connection manager reading strictly from environment variables."""
from __future__ import annotations

import os
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator, Mapping

import psycopg


class DatabaseConfigError(RuntimeError):
    """Raised when required database environment variables are missing or invalid."""


class DatabaseConnectionError(RuntimeError):
    """Raised when a PostgreSQL connection fails (sanitized without secrets)."""


@dataclass(frozen=True)
class DatabaseConfig:
    host: str
    port: int
    dbname: str
    user: str
    password: str
    connect_timeout: int = 10


def load_db_config(env: Mapping[str, str] | None = None) -> DatabaseConfig:
    """Load PostgreSQL connection settings exclusively from environment variables.

    Prefers ROUTIFY_DB_* variables; allows fallback to DB_HOST/DB_PORT/DB_USERNAME/DB_PASSWORD
    for shared local PostgreSQL service credentials, while requiring ROUTIFY_DB_NAME explicitly
    so unrelated local databases (e.g., supply_chain_db) are never targeted accidentally.
    """
    src = os.environ if env is None else env

    host = (src.get("ROUTIFY_DB_HOST") or src.get("DB_HOST") or "").strip()
    port_raw = (src.get("ROUTIFY_DB_PORT") or src.get("DB_PORT") or "5432").strip()
    dbname = (src.get("ROUTIFY_DB_NAME") or "").strip()
    user = (src.get("ROUTIFY_DB_USER") or src.get("DB_USERNAME") or "").strip()
    password = src.get("ROUTIFY_DB_PASSWORD") if "ROUTIFY_DB_PASSWORD" in src else src.get("DB_PASSWORD")
    timeout_raw = (src.get("ROUTIFY_DB_CONNECT_TIMEOUT") or "10").strip()

    missing = []
    if not host:
        missing.append("ROUTIFY_DB_HOST")
    if not dbname:
        missing.append("ROUTIFY_DB_NAME")
    if not user:
        missing.append("ROUTIFY_DB_USER")
    if not password:
        missing.append("ROUTIFY_DB_PASSWORD")
    if missing:
        raise DatabaseConfigError(f"Missing required database environment variables: {', '.join(missing)}")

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
        connect_timeout=connect_timeout,
    )


def get_connection(config: DatabaseConfig | None = None, autocommit: bool = False) -> psycopg.Connection:
    """Open a PostgreSQL connection with sanitized error handling (never prints credentials)."""
    cfg = load_db_config() if config is None else config
    try:
        conn = psycopg.connect(
            host=cfg.host,
            port=cfg.port,
            dbname=cfg.dbname,
            user=cfg.user,
            password=cfg.password,
            connect_timeout=cfg.connect_timeout,
            autocommit=autocommit,
        )
        return conn
    except psycopg.Error as exc:
        raise DatabaseConnectionError(
            f"Unable to connect to PostgreSQL database '{cfg.dbname}' at {cfg.host}:{cfg.port} as '{cfg.user}'."
        ) from exc


@contextmanager
def managed_connection(config: DatabaseConfig | None = None, autocommit: bool = False) -> Iterator[psycopg.Connection]:
    """Yield a PostgreSQL connection and guarantee closure on exit."""
    conn = get_connection(config=config, autocommit=autocommit)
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
