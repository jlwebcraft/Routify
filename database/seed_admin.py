#!/usr/bin/env python3
"""Controlled local-only initial administrator seeding script for Routify.

Security rules:
  - Interactive password input via getpass (never hardcoded, never logged, never printed).
  - Refuses to overwrite an existing admin account accidentally.
  - PBKDF2-HMAC-SHA256 password hashing with random 16-byte per-user salt (260,000 iterations).
  - Writes a PROVISION_ADMIN entry into TransportAuditLog inside the same transaction.
  - Never exposed as a public HTTP endpoint.
"""
from __future__ import annotations

import base64
import getpass
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routify.db.connection import load_db_config, load_dotenv_file, managed_connection, transaction

PBKDF2_ITERATIONS = 260_000


def hash_password(plain_password: str) -> str:
    """Hash a password using salted PBKDF2-HMAC-SHA256 (stdlib only)."""
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${base64.b64encode(salt).decode('ascii')}${base64.b64encode(dk).decode('ascii')}"


def seed_initial_admin(full_name: str, email: str, password: str, profile: str = "admin") -> int:
    """Insert initial administrator account only if no admin currently exists.

    Uses the explicitly configured local 'admin' (or 'dba') identity — never 'commuter'.
    """
    if profile not in ("admin", "dba"):
        raise ValueError("Initial admin seeding requires 'admin' or 'dba' database profile.")
    clean_name = full_name.strip()
    clean_email = email.strip().lower()
    if len(clean_name) < 2:
        raise ValueError("Full name must be at least 2 characters.")
    if "@" not in clean_email or "." not in clean_email.split("@")[-1]:
        raise ValueError("Valid email address is required.")
    if len(password) < 12:
        raise ValueError("Administrator password must be at least 12 characters.")

    pw_hash = hash_password(password)
    cfg = load_db_config(profile=profile)
    with managed_connection(config=cfg) as conn:
        with transaction(conn):
            with conn.cursor() as cur:
                cur.execute("SELECT user_id, email FROM Users WHERE role = 'admin' LIMIT 1")
                existing = cur.fetchone()
                if existing is not None:
                    raise RuntimeError(
                        f"Initial administrator already exists (user_id={existing[0]}). "
                        "Refusing to overwrite; subsequent admins must be provisioned by an authenticated admin."
                    )

                cur.execute(
                    """
                    INSERT INTO Users (full_name, email, password_hash, role, is_active)
                    VALUES (%s, %s, %s, 'admin', TRUE)
                    RETURNING user_id
                    """,
                    (clean_name, clean_email, pw_hash),
                )
                admin_id = int(cur.fetchone()[0])

                cur.execute(
                    """
                    INSERT INTO TransportAuditLog (table_name, record_id, action_type, changed_by, old_summary, new_summary)
                    VALUES ('Users', %s, 'PROVISION_ADMIN', 'LOCAL_SEED_SCRIPT', NULL, %s)
                    """,
                    (str(admin_id), f"Initial admin account created for {clean_email}"),
                )
                return admin_id


def main() -> int:
    load_dotenv_file(ROOT / ".env")
    print("=== Routify Local Initial Administrator Setup ===")
    full_name = input("Admin full name: ").strip()
    email = input("Admin email: ").strip()
    pw1 = getpass.getpass("Admin password (min 12 chars, hidden): ")
    pw2 = getpass.getpass("Confirm admin password: ")
    if pw1 != pw2:
        print("ERROR: Passwords do not match.", file=sys.stderr)
        return 1
    try:
        admin_id = seed_initial_admin(full_name, email, pw1)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"SUCCESS: Initial administrator provisioned (user_id={admin_id}) and audited in TransportAuditLog.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
