#!/usr/bin/env python3
"""Local DBA utility to provision/rotate the minimal-privilege routify_nonce_consumer login.

Permissions held by routify_nonce_consumer:
  - CONNECT on routify_db
  - USAGE on schema public
  - EXECUTE on public.fn_consume_identity_assertion(TEXT, INTEGER, TEXT) ONLY
Zero table privileges, zero membership in app/admin/analytics roles, NOSUPERUSER, NOINHERIT, NOBYPASSRLS.
Password is read strictly from ROUTIFY_NONCE_CONSUMER_DB_PASSWORD (never printed or committed).
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routify.db.connection import load_db_config, load_dotenv_file, managed_connection, transaction


def provision_nonce_consumer(env_path: Path | None = None) -> str:
    if env_path is not None and env_path.is_file():
        load_dotenv_file(env_path)

    login_name = (os.environ.get("ROUTIFY_NONCE_CONSUMER_DB_USER") or "routify_nonce_consumer").strip()
    pw = os.environ.get("ROUTIFY_NONCE_CONSUMER_DB_PASSWORD", "")
    if login_name != "routify_nonce_consumer":
        raise RuntimeError("ROUTIFY_NONCE_CONSUMER_DB_USER must be 'routify_nonce_consumer'.")
    if len(pw) < 16:
        raise RuntimeError("ROUTIFY_NONCE_CONSUMER_DB_PASSWORD must be at least 16 characters.")

    dba_cfg = load_db_config(profile="dba")
    with managed_connection(config=dba_cfg) as conn:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (login_name,))
                exists = cur.fetchone() is not None
                if not exists:
                    cur.execute(
                        sql.SQL(
                            "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
                        ).format(sql.Identifier(login_name), sql.Literal(pw))
                    )
                else:
                    cur.execute(
                        sql.SQL(
                            "ALTER ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
                        ).format(sql.Identifier(login_name), sql.Literal(pw))
                    )
                cur.execute(
                    sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                        sql.Identifier(dba_cfg.dbname), sql.Identifier(login_name)
                    )
                )
    return login_name


def main() -> int:
    env_file = ROOT / ".env"
    role = provision_nonce_consumer(env_file if env_file.is_file() else None)
    print(f"TRUSTED NONCE CONSUMER LOGIN PROVISIONED: {role}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
