#!/usr/bin/env python3
"""Local DBA utility to create/rotate least-privilege PostgreSQL LOGIN roles.

Identities provisioned (all NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS):
  - routify_commuter_app  -> INHERIT member of routify_commuter_role
  - routify_admin_app     -> INHERIT member of routify_admin_role
  - routify_analytics_app -> INHERIT member of routify_analytics_ro

Passwords are read strictly from environment variables (or a local Git-ignored .env file).
Passwords are never hardcoded, logged, or printed.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from psycopg import sql

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routify.db.connection import load_db_config, load_dotenv_file, managed_connection, transaction

LOGIN_SPECS = (
    ("routify_commuter_app", "routify_commuter_role", "ROUTIFY_COMMUTER_DB_PASSWORD"),
    ("routify_admin_app", "routify_admin_role", "ROUTIFY_ADMIN_DB_PASSWORD"),
    ("routify_analytics_app", "routify_analytics_ro", "ROUTIFY_ANALYTICS_DB_PASSWORD"),
)


def provision_logins(env_path: Path | None = None) -> list[str]:
    if env_path is not None and env_path.is_file():
        load_dotenv_file(env_path)

    dba_cfg = load_db_config(profile="dba")
    created_or_updated: list[str] = []

    with managed_connection(config=dba_cfg) as conn:
        with transaction(conn):
            with conn.cursor() as cur:
                for login_name, group_role, pw_env in LOGIN_SPECS:
                    pw = os.environ.get(pw_env, "")
                    if len(pw) < 16:
                        raise RuntimeError(f"Environment variable {pw_env} must be set with at least 16 characters.")

                    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (login_name,))
                    exists = cur.fetchone() is not None
                    if not exists:
                        cur.execute(
                            sql.SQL(
                                "CREATE ROLE {} LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
                            ).format(sql.Identifier(login_name), sql.Literal(pw))
                        )
                    else:
                        cur.execute(
                            sql.SQL(
                                "ALTER ROLE {} LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD {}"
                            ).format(sql.Identifier(login_name), sql.Literal(pw))
                        )

                    cur.execute(
                        sql.SQL("GRANT {} TO {}").format(
                            sql.Identifier(group_role), sql.Identifier(login_name)
                        )
                    )
                    cur.execute(
                        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
                            sql.Identifier(dba_cfg.dbname), sql.Identifier(login_name)
                        )
                    )
                    created_or_updated.append(f"{login_name}->{group_role}")
    return created_or_updated


def main() -> int:
    env_file = ROOT / ".env"
    results = provision_logins(env_file if env_file.is_file() else None)
    print("LOGIN ROLES PROVISIONED:", ", ".join(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
