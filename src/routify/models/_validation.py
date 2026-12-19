"""Minimal shared validation helpers for Routify user domain models.

Contains only validators genuinely required by ``User`` and ``UserPreferences``.
Domain models must remain free of database, environment, and I/O dependencies.
"""
from __future__ import annotations

import base64
import binascii
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation

from routify.exceptions import ValidationError
from routify.security import (
    DERIVED_KEY_BYTES,
    HASH_ALGORITHM,
    MAX_PBKDF2_ITERATIONS,
    MIN_PBKDF2_ITERATIONS,
    SALT_BYTES,
)

# Mirrors PostgreSQL Users.email CHECK: '^[^@\s]+@[^@\s]+\.[^@\s]+$'
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_MAX_WEIGHT_SCALE = 3


def validate_positive_int(
    value: object,
    field_name: str,
    *,
    allow_none: bool = False,
) -> int | None:
    """Validate a strict positive ``int`` (explicitly rejecting ``bool``)."""
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field_name} must be a positive integer.")
    if value <= 0:
        raise ValidationError(f"{field_name} must be greater than zero.")
    return value


def validate_bounded_int(
    value: object,
    field_name: str,
    *,
    minimum: int,
    maximum: int,
) -> int:
    """Validate a strict ``int`` within ``[minimum, maximum]`` (rejects ``bool`` and ``float``)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationError(f"{field_name} must be an integer.")
    if value < minimum or value > maximum:
        raise ValidationError(f"{field_name} must be between {minimum} and {maximum}.")
    return value


def validate_bool(value: object, field_name: str) -> bool:
    """Validate a genuine Python ``bool``."""
    if not isinstance(value, bool):
        raise ValidationError(f"{field_name} must be a boolean.")
    return value


def validate_datetime(value: object, field_name: str) -> datetime:
    """Validate a Python ``datetime`` instance."""
    if not isinstance(value, datetime):
        raise ValidationError(f"{field_name} must be a datetime instance.")
    return value


def validate_non_empty_str(
    value: object,
    field_name: str,
    *,
    min_length: int = 1,
    max_length: int | None = None,
) -> str:
    """Strip and validate a string's minimum and optional maximum length."""
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string.")
    cleaned = value.strip()
    if len(cleaned) < min_length:
        raise ValidationError(f"{field_name} must contain at least {min_length} non-whitespace characters.")
    if max_length is not None and len(cleaned) > max_length:
        raise ValidationError(f"{field_name} must be at most {max_length} characters.")
    return cleaned


def validate_email(value: object) -> str:
    """Normalize (strip + lowercase) and validate email syntax against DB constraint."""
    if not isinstance(value, str):
        raise ValidationError("email must be a string.")
    normalized = value.strip().lower()
    if len(normalized) > 255 or not _EMAIL_RE.fullmatch(normalized):
        raise ValidationError("email must be a valid email address.")
    return normalized


def validate_pbkdf2_hash_format(value: object) -> str:
    """Validate stored PBKDF2-HMAC-SHA256 hash format and iteration policy.

    Matches ``routify.security.hash_password`` format:
        ``pbkdf2_sha256$<iterations>$<base64_salt>$<base64_derived_key>``
    """
    if not isinstance(value, str) or not value.strip():
        raise ValidationError("password_hash must be a valid PBKDF2-HMAC-SHA256 hash string.")
    parts = value.split("$")
    if len(parts) != 4:
        raise ValidationError("password_hash has invalid structure.")
    algorithm, iter_text, salt_b64, dk_b64 = parts
    if algorithm != HASH_ALGORITHM:
        raise ValidationError("password_hash uses an unsupported algorithm.")
    if not iter_text.isascii() or not iter_text.isdigit():
        raise ValidationError("password_hash iteration count is invalid.")
    iterations = int(iter_text)
    if iterations < MIN_PBKDF2_ITERATIONS or iterations > MAX_PBKDF2_ITERATIONS:
        raise ValidationError("password_hash iteration count is outside the permitted policy range.")
    try:
        salt = base64.b64decode(salt_b64.encode("ascii"), validate=True)
        dk = base64.b64decode(dk_b64.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError, binascii.Error) as exc:
        raise ValidationError("password_hash contains invalid base64 encoding.") from exc
    if len(salt) < SALT_BYTES or len(dk) != DERIVED_KEY_BYTES:
        raise ValidationError("password_hash salt or derived key length is invalid.")
    return value


def validate_weight_decimal(value: object, field_name: str) -> Decimal:
    """Validate a preference weight as exact ``Decimal`` compatible with ``NUMERIC(4,3)``.

    Explicit input policy:
    - Accepts ``Decimal``, ``int`` (non-``bool``), or numeric ``str``.
    - **Rejects binary ``float`` and ``bool``** to prevent IEEE-754 rounding ambiguity.
    - Rejects ``NaN`` / ``Infinity``, values outside ``[0, 1]``, and values with more
      than 3 decimal places (never silently rounds or normalizes user weights).
    """
    if isinstance(value, (bool, float)):
        raise ValidationError(
            f"{field_name} must be a Decimal, integer, or numeric string (binary float and bool are rejected)."
        )
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            raise ValidationError(f"{field_name} must be a valid decimal value.")
        try:
            dec = Decimal(stripped)
        except InvalidOperation as exc:
            raise ValidationError(f"{field_name} must be a valid decimal value.") from exc
    else:
        raise ValidationError(f"{field_name} must be a Decimal, integer, or numeric string.")

    if not dec.is_finite():
        raise ValidationError(f"{field_name} must be a finite decimal value.")
    if dec < Decimal("0") or dec > Decimal("1"):
        raise ValidationError(f"{field_name} must be between 0 and 1.")

    # Reject excess fractional digits (> 3) without silently rounding
    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -_MAX_WEIGHT_SCALE:
        normalized = dec.normalize()
        norm_exp = normalized.as_tuple().exponent
        if isinstance(norm_exp, int) and norm_exp < -_MAX_WEIGHT_SCALE:
            raise ValidationError(f"{field_name} supports at most {_MAX_WEIGHT_SCALE} decimal places (NUMERIC(4,3)).")
    return dec
