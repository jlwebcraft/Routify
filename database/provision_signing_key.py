#!/usr/bin/env python3
"""Local DBA utility to register/rotate the HMAC-SHA256 identity signing key in PostgreSQL.

Reads ROUTIFY_IDENTITY_KEY_ID and ROUTIFY_IDENTITY_HMAC_KEY from environment / Git-ignored .env
and writes the secret strictly into routify_internal.identity_signing_keys (unreadable by app roles).
Never prints, logs, or commits the signing key.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routify.db.connection import load_db_config, load_dotenv_file, managed_connection, transaction


def provision_signing_key(env_path: Path | None = None) -> str:
    if env_path is not None and env_path.is_file():
        load_dotenv_file(env_path)

    key_id = (os.environ.get("ROUTIFY_IDENTITY_KEY_ID") or "").strip()
    secret_hex = (os.environ.get("ROUTIFY_IDENTITY_HMAC_KEY") or "").strip().lower()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", key_id):
        raise RuntimeError("ROUTIFY_IDENTITY_KEY_ID must match ^[A-Za-z0-9_-]{1,32}$.")
    if not re.fullmatch(r"[0-9a-f]{64,}", secret_hex):
        raise RuntimeError("ROUTIFY_IDENTITY_HMAC_KEY must be at least 64 lowercase hex chars (256-bit key).")

    dba_cfg = load_db_config(profile="dba")
    with managed_connection(config=dba_cfg) as conn:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO routify_internal.identity_signing_keys (key_id, secret_hex, is_active, expires_at)
                    VALUES (%s, %s, TRUE, NULL)
                    ON CONFLICT (key_id) DO UPDATE
                    SET secret_hex = EXCLUDED.secret_hex,
                        is_active = TRUE,
                        expires_at = NULL
                    """,
                    (key_id, secret_hex),
                )
    return key_id


def main() -> int:
    env_file = ROOT / ".env"
    key_id = provision_signing_key(env_file if env_file.is_file() else None)
    print(f"IDENTITY SIGNING KEY PROVISIONED: key_id={key_id} (secret stored privately in routify_internal)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
