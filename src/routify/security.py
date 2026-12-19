"""Standard-library password hashing and session-token utilities for Routify.

Password hash format (compatible with ``database/seed_admin.py`` and PostgreSQL ``Users``):
    ``pbkdf2_sha256$<iterations>$<base64_salt>$<base64_derived_key>``

Policy:
- Algorithm: PBKDF2-HMAC-SHA256 (``hashlib.pbkdf2_hmac``).
- Salt: 16 cryptographically random bytes from ``secrets.token_bytes``.
- Iterations: ``PBKDF2_ITERATIONS = 260_000`` (verification rejects counts
  outside ``[MIN_PBKDF2_ITERATIONS, MAX_PBKDF2_ITERATIONS]``).
- Verification: constant-time digest comparison via ``hmac.compare_digest``.
  Malformed, tampered, weak, or unsupported hashes safely return ``False``.

Session token format:
- Raw token: URL-safe random string from ``secrets.token_urlsafe(nbytes)`` with
  ``nbytes >= 32`` (minimum 256 bits of entropy, >= 43 characters matching
  ``^[A-Za-z0-9_-]{43,256}$``).
- Storage digest: lowercase 64-char SHA-256 hex digest (store the digest,
  never the raw session token).
- Expiry: integer Unix epoch seconds (UTC). Expired tokens when ``now >= expires_at``.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import re
import secrets
import time
from dataclasses import dataclass, field

from routify.exceptions import ValidationError

HASH_ALGORITHM = "pbkdf2_sha256"
SALT_BYTES = 16
DERIVED_KEY_BYTES = 32
PBKDF2_ITERATIONS = 260_000
MIN_PBKDF2_ITERATIONS = 260_000
MAX_PBKDF2_ITERATIONS = 5_000_000

DEFAULT_TOKEN_BYTES = 32
MIN_TOKEN_BYTES = 32
DEFAULT_SESSION_TTL_SECONDS = 28_800
MAX_SESSION_TTL_SECONDS = 86_400 * 7

_TOKEN_RE = re.compile(r"^[A-Za-z0-9_-]{43,256}$")
_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")


def hash_password(plain_password: str) -> str:
    """Hash a password using salted PBKDF2-HMAC-SHA256 (stdlib only).

    Preserves exact seed format:
        ``pbkdf2_sha256$<iterations>$<base64_salt>$<base64_derived_key>``
    """
    if not isinstance(plain_password, str) or len(plain_password) == 0:
        raise ValidationError("Password must be a non-empty string.")
    salt = secrets.token_bytes(SALT_BYTES)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt,
        PBKDF2_ITERATIONS,
        dklen=DERIVED_KEY_BYTES,
    )
    salt_b64 = base64.b64encode(salt).decode("ascii")
    dk_b64 = base64.b64encode(dk).decode("ascii")
    return f"{HASH_ALGORITHM}${PBKDF2_ITERATIONS}${salt_b64}${dk_b64}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash.

    Returns ``False`` safely for invalid passwords, unsupported algorithms,
    weak/invalid iteration counts, malformed base64, or mismatched digests.
    """
    if not isinstance(plain_password, str) or len(plain_password) == 0:
        return False
    if not isinstance(stored_hash, str) or not stored_hash:
        return False

    parts = stored_hash.split("$")
    if len(parts) != 4:
        return False

    algorithm, iter_text, salt_b64, expected_b64 = parts
    if algorithm != HASH_ALGORITHM:
        return False
    if not iter_text.isascii() or not iter_text.isdigit():
        return False

    iterations = int(iter_text)
    if iterations < MIN_PBKDF2_ITERATIONS or iterations > MAX_PBKDF2_ITERATIONS:
        return False

    try:
        salt = base64.b64decode(salt_b64.encode("ascii"), validate=True)
        expected_dk = base64.b64decode(expected_b64.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError, binascii.Error):
        return False

    if len(salt) < SALT_BYTES or len(expected_dk) != DERIVED_KEY_BYTES:
        return False

    actual_dk = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt,
        iterations,
        dklen=DERIVED_KEY_BYTES,
    )
    return hmac.compare_digest(actual_dk, expected_dk)


@dataclass(frozen=True)
class SessionToken:
    """Generated opaque session token paired with its SHA-256 storage digest.

    Raw token values are redacted from ``__repr__`` to avoid accidental logging.
    """

    token: str = field(repr=False)
    token_hash: str
    issued_at: int
    expires_at: int

    def __repr__(self) -> str:
        return (
            f"SessionToken(token='<redacted>', token_hash={self.token_hash!r}, "
            f"issued_at={self.issued_at}, expires_at={self.expires_at})"
        )


def is_valid_session_token_format(token: str) -> bool:
    """Return ``True`` if ``token`` matches the URL-safe high-entropy format."""
    return isinstance(token, str) and bool(_TOKEN_RE.fullmatch(token))


def hash_session_token(token: str) -> str:
    """Return the lowercase SHA-256 hex digest of a valid session token."""
    if not is_valid_session_token_format(token):
        raise ValidationError("Invalid session token format.")
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def generate_session_token(
    ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS,
    *,
    nbytes: int = DEFAULT_TOKEN_BYTES,
    issued_at: int | None = None,
) -> SessionToken:
    """Generate a cryptographically random opaque session token with expiry metadata."""
    if (
        not isinstance(nbytes, int)
        or isinstance(nbytes, bool)
        or nbytes < MIN_TOKEN_BYTES
        or nbytes > 128
    ):
        raise ValidationError(f"nbytes must be an integer between {MIN_TOKEN_BYTES} and 128.")
    if (
        not isinstance(ttl_seconds, int)
        or isinstance(ttl_seconds, bool)
        or ttl_seconds <= 0
        or ttl_seconds > MAX_SESSION_TTL_SECONDS
    ):
        raise ValidationError(f"ttl_seconds must be an integer between 1 and {MAX_SESSION_TTL_SECONDS}.")

    if issued_at is None:
        iat = int(time.time())
    elif isinstance(issued_at, int) and not isinstance(issued_at, bool) and issued_at >= 0:
        iat = issued_at
    else:
        raise ValidationError("issued_at must be a non-negative integer Unix epoch.")

    raw_token = secrets.token_urlsafe(nbytes)
    token_hash = hash_session_token(raw_token)
    return SessionToken(
        token=raw_token,
        token_hash=token_hash,
        issued_at=iat,
        expires_at=iat + ttl_seconds,
    )


def is_token_expired(expires_at: int, *, now: int | None = None) -> bool:
    """Return ``True`` if ``expires_at`` is invalid or at/before ``now`` (UTC epoch)."""
    if not isinstance(expires_at, int) or isinstance(expires_at, bool):
        return True
    if now is None:
        current = int(time.time())
    elif isinstance(now, int) and not isinstance(now, bool):
        current = now
    else:
        return True
    return current >= expires_at


def verify_session_token(
    presented_token: str,
    expected_token_hash: str,
    expires_at: int,
    *,
    now: int | None = None,
) -> bool:
    """Verify a presented session token against its SHA-256 digest and expiry.

    Uses ``hmac.compare_digest`` and fails closed (returns ``False``) for
    malformed tokens, invalid expected digests, or expired timestamps.
    """
    if not is_valid_session_token_format(presented_token):
        return False
    if not isinstance(expected_token_hash, str) or not _SHA256_HEX_RE.fullmatch(expected_token_hash):
        return False
    if is_token_expired(expires_at, now=now):
        return False
    actual_hash = hashlib.sha256(presented_token.encode("ascii")).hexdigest()
    return hmac.compare_digest(actual_hash, expected_token_hash)


def mask_secret(value: str | None) -> str:
    """Mask sensitive values completely without leaking prefixes or lengths."""
    if not value:
        return "<unset>"
    return "<redacted>"


__all__ = [
    "HASH_ALGORITHM",
    "SALT_BYTES",
    "DERIVED_KEY_BYTES",
    "PBKDF2_ITERATIONS",
    "MIN_PBKDF2_ITERATIONS",
    "MAX_PBKDF2_ITERATIONS",
    "DEFAULT_TOKEN_BYTES",
    "MIN_TOKEN_BYTES",
    "DEFAULT_SESSION_TTL_SECONDS",
    "MAX_SESSION_TTL_SECONDS",
    "SessionToken",
    "hash_password",
    "verify_password",
    "is_valid_session_token_format",
    "hash_session_token",
    "generate_session_token",
    "is_token_expired",
    "verify_session_token",
    "mask_secret",
]
