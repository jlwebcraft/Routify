"""Minimal shared validation helpers for Routify user domain models.

Contains only validators genuinely required by ``User`` and ``UserPreferences``.
Domain models must remain free of database, environment, and I/O dependencies.
"""
from __future__ import annotations

import base64
import binascii
import re
from datetime import date, datetime, time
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
_GTFS_TIME_RE = re.compile(r"^([0-9]+):([0-5][0-9]):([0-5][0-9])$")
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


def validate_aware_datetime(value: object, field_name: str) -> datetime:
    """Validate a timezone-aware Python ``datetime`` (rejects naive datetimes)."""
    dt = validate_datetime(value, field_name)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValidationError(f"{field_name} must be a timezone-aware datetime.")
    return dt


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


def validate_date(value: object, field_name: str, *, allow_none: bool = False) -> date | None:
    """Validate a strict ``datetime.date`` (rejecting ``datetime`` subclasses)."""
    if value is None and allow_none:
        return None
    if not isinstance(value, date) or isinstance(value, datetime):
        raise ValidationError(f"{field_name} must be a date instance.")
    return value


def validate_choice(value: object, field_name: str, allowed: tuple[str, ...]) -> str:
    """Validate membership in an explicit string allow-list."""
    if not isinstance(value, str) or value not in allowed:
        raise ValidationError(f"{field_name} must be one of {allowed}.")
    return value


def validate_optional_str(
    value: object,
    field_name: str,
    *,
    max_length: int | None = None,
) -> str | None:
    """Validate an optional string (returns ``None`` if ``None``; strips non-empty values)."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a string or None.")
    cleaned = value.strip()
    if not cleaned:
        return None
    if max_length is not None and len(cleaned) > max_length:
        raise ValidationError(f"{field_name} must be at most {max_length} characters.")
    return cleaned


def validate_decimal(
    value: object,
    field_name: str,
    *,
    allow_none: bool = False,
    minimum: Decimal | None = None,
    maximum: Decimal | None = None,
    max_scale: int | None = None,
) -> Decimal | None:
    """Validate an exact ``Decimal`` (rejects binary ``float``, ``bool``, ``NaN``, ``Infinity``)."""
    if value is None and allow_none:
        return None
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
    if minimum is not None and dec < minimum:
        raise ValidationError(f"{field_name} must be >= {minimum}.")
    if maximum is not None and dec > maximum:
        raise ValidationError(f"{field_name} must be <= {maximum}.")
    if max_scale is not None:
        exponent = dec.as_tuple().exponent
        if isinstance(exponent, int) and exponent < -max_scale:
            normalized = dec.normalize()
            norm_exp = normalized.as_tuple().exponent
            if isinstance(norm_exp, int) and norm_exp < -max_scale:
                raise ValidationError(f"{field_name} supports at most {max_scale} decimal places.")
    return dec


def validate_gtfs_time(value: object, field_name: str, *, allow_none: bool = False) -> str | None:
    """Validate a ``datetime.time`` or GTFS ``HH:MM:SS`` string without wrapping >= 24h.

    Extended GTFS service-day times such as ``25:30:00`` or ``30:00:00`` are
    syntactically valid and preserved verbatim without wrapping around midnight.
    """
    if value is None and allow_none:
        return None
    if isinstance(value, time):
        return f"{value.hour:02d}:{value.minute:02d}:{value.second:02d}"
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} must be a time object or HH:MM:SS string.")
    cleaned = value.strip()
    match = _GTFS_TIME_RE.fullmatch(cleaned)
    if not match:
        raise ValidationError(f"{field_name} must follow GTFS HH:MM:SS syntax (minutes/seconds 00-59).")
    hours, minutes, seconds = int(match.group(1)), int(match.group(2)), int(match.group(3))
    # Preserve extended hours (no wrapping, no arbitrary hour cap); normalize <2 digits to 2 digits
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def parse_gtfs_time_seconds(value: str) -> int:
    """Convert a validated GTFS ``HH:MM:SS`` string to seconds since service-day origin."""
    match = _GTFS_TIME_RE.fullmatch(value)
    if not match:
        raise ValidationError(f"Invalid GTFS time string: {value!r}.")
    hours, minutes, seconds = int(match.group(1)), int(match.group(2)), int(match.group(3))
    return hours * 3600 + minutes * 60 + seconds
