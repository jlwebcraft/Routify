"""Environment-based application configuration for Routify (stdlib only).

Configuration loading policy:
- Reuses ``load_dotenv_file``, ``load_db_config``, and ``DatabaseConfig`` from
  ``routify.db.connection`` (single database configuration loader).
- ``load_env_once()`` avoids repeatedly re-parsing the same ``.env`` file and
  never overwrites already-set environment variables unless ``override=True``.
- Secret fields (HMAC signing key, database passwords) are never exposed in
  ``__repr__`` or ``to_safe_dict()``.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from routify.db.connection import (
    DatabaseConfig,
    DatabaseConfigError,
    VALID_PROFILES,
    load_db_config,
    load_dotenv_file,
)
from routify.exceptions import ValidationError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"

_VALID_ENVS = ("development", "local", "test", "production")
_VALID_LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
_KEY_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
_HEX_KEY_RE = re.compile(r"^[0-9a-f]{64,}$")

_LOADED_ENV_FILES: set[Path] = set()


def _parse_bool(raw: str | None, *, default: bool, name: str) -> bool:
    if raw is None or raw.strip() == "":
        return default
    val = raw.strip().lower()
    if val in ("true", "1", "yes", "on"):
        return True
    if val in ("false", "0", "no", "off"):
        return False
    raise ValidationError(f"Invalid boolean value for {name}.")


def _parse_int(
    raw: str | None,
    *,
    default: int,
    name: str,
    minimum: int,
    maximum: int | None = None,
) -> int:
    if raw is None or raw.strip() == "":
        return default
    text = raw.strip()
    try:
        value = int(text)
    except ValueError as exc:
        raise ValidationError(f"Invalid integer value for {name}.") from exc
    if value < minimum or (maximum is not None and value > maximum):
        bound = f">= {minimum}" if maximum is None else f"between {minimum} and {maximum}"
        raise ValidationError(f"{name} must be {bound}.")
    return value


def load_env_once(env_path: Path | None = None, *, override: bool = False) -> Path | None:
    """Load a ``.env`` file once per resolved path without clobbering existing vars.

    Delegates directly to ``routify.db.connection.load_dotenv_file``.
    """
    target = (DEFAULT_ENV_PATH if env_path is None else Path(env_path)).resolve()
    if not target.is_file():
        return None
    if target in _LOADED_ENV_FILES and not override:
        return target
    load_dotenv_file(target, override=override)
    _LOADED_ENV_FILES.add(target)
    return target


@dataclass(frozen=True)
class IdentityAssertionConfig:
    """Configuration for backend-signed PostgreSQL identity assertions.

    The raw HMAC key is excluded from ``repr()`` and safe dictionary exports.
    """

    key_id: str
    hmac_key_hex: str = field(repr=False)
    default_ttl_seconds: int = 300

    def __post_init__(self) -> None:
        if not isinstance(self.key_id, str) or not _KEY_ID_RE.fullmatch(self.key_id):
            raise ValidationError("ROUTIFY_IDENTITY_KEY_ID must match [A-Za-z0-9_-]{1,32}.")
        if not isinstance(self.hmac_key_hex, str) or not _HEX_KEY_RE.fullmatch(self.hmac_key_hex.lower()):
            raise ValidationError("ROUTIFY_IDENTITY_HMAC_KEY must be at least 64 lowercase hex characters.")
        if (
            not isinstance(self.default_ttl_seconds, int)
            or isinstance(self.default_ttl_seconds, bool)
            or not (1 <= self.default_ttl_seconds <= 3600)
        ):
            raise ValidationError("ROUTIFY_IDENTITY_TTL_SECONDS must be between 1 and 3600.")

    def __repr__(self) -> str:
        return (
            f"IdentityAssertionConfig(key_id={self.key_id!r}, "
            f"hmac_key_hex='<redacted>', default_ttl_seconds={self.default_ttl_seconds})"
        )

    def to_safe_dict(self) -> dict[str, object]:
        return {
            "key_id": self.key_id,
            "hmac_key_hex": "<redacted>",
            "default_ttl_seconds": self.default_ttl_seconds,
        }


@dataclass(frozen=True)
class AppConfig:
    """Immutable application settings container (secrets redacted in repr)."""

    env: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    host: str = "127.0.0.1"
    port: int = 8000
    session_idle_timeout_seconds: int = 1800
    session_max_lifetime_seconds: int = 28800
    max_request_bytes: int = 1_048_576
    identity: IdentityAssertionConfig | None = field(default=None, repr=False)
    _env_snapshot: Mapping[str, str] | None = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.env not in _VALID_ENVS:
            raise ValidationError(f"ROUTIFY_ENV must be one of {_VALID_ENVS}.")
        if self.log_level not in _VALID_LOG_LEVELS:
            raise ValidationError(f"ROUTIFY_LOG_LEVEL must be one of {_VALID_LOG_LEVELS}.")
        if not isinstance(self.host, str) or not self.host.strip():
            raise ValidationError("ROUTIFY_HOST must be a non-empty string.")
        if not (1 <= self.port <= 65535):
            raise ValidationError("ROUTIFY_PORT must be between 1 and 65535.")
        if self.session_idle_timeout_seconds < 60:
            raise ValidationError("ROUTIFY_SESSION_IDLE_TIMEOUT_SECONDS must be >= 60.")
        if self.session_max_lifetime_seconds < self.session_idle_timeout_seconds:
            raise ValidationError(
                "ROUTIFY_SESSION_MAX_LIFETIME_SECONDS must be >= ROUTIFY_SESSION_IDLE_TIMEOUT_SECONDS."
            )
        if self.max_request_bytes < 1024:
            raise ValidationError("ROUTIFY_MAX_REQUEST_BYTES must be >= 1024.")

    def db_config(self, profile: str = "commuter") -> DatabaseConfig:
        """Delegate database configuration lookup strictly to ``routify.db.connection``."""
        return load_db_config(profile=profile, env=self._env_snapshot)

    def __repr__(self) -> str:
        identity_repr = repr(self.identity) if self.identity is not None else "None"
        return (
            f"AppConfig(env={self.env!r}, debug={self.debug!r}, log_level={self.log_level!r}, "
            f"host={self.host!r}, port={self.port}, "
            f"session_idle_timeout_seconds={self.session_idle_timeout_seconds}, "
            f"session_max_lifetime_seconds={self.session_max_lifetime_seconds}, "
            f"max_request_bytes={self.max_request_bytes}, identity={identity_repr})"
        )

    def to_safe_dict(self) -> dict[str, object]:
        return {
            "env": self.env,
            "debug": self.debug,
            "log_level": self.log_level,
            "host": self.host,
            "port": self.port,
            "session_idle_timeout_seconds": self.session_idle_timeout_seconds,
            "session_max_lifetime_seconds": self.session_max_lifetime_seconds,
            "max_request_bytes": self.max_request_bytes,
            "identity": self.identity.to_safe_dict() if self.identity is not None else None,
        }


def load_identity_config(
    env: Mapping[str, str] | None = None,
    *,
    required: bool = True,
) -> IdentityAssertionConfig | None:
    """Load and validate HMAC identity-assertion settings from environment."""
    src = os.environ if env is None else env
    key_id = (src.get("ROUTIFY_IDENTITY_KEY_ID") or "").strip()
    hmac_key = (src.get("ROUTIFY_IDENTITY_HMAC_KEY") or "").strip().lower()
    ttl = _parse_int(
        src.get("ROUTIFY_IDENTITY_TTL_SECONDS"),
        default=300,
        name="ROUTIFY_IDENTITY_TTL_SECONDS",
        minimum=1,
        maximum=3600,
    )

    if not key_id and not hmac_key:
        if required:
            raise ValidationError(
                "Missing required environment variables: ROUTIFY_IDENTITY_KEY_ID, ROUTIFY_IDENTITY_HMAC_KEY."
            )
        return None
    if not key_id or not hmac_key:
        missing = "ROUTIFY_IDENTITY_KEY_ID" if not key_id else "ROUTIFY_IDENTITY_HMAC_KEY"
        raise ValidationError(f"Missing required environment variable: {missing}.")

    return IdentityAssertionConfig(key_id=key_id, hmac_key_hex=hmac_key, default_ttl_seconds=ttl)


def load_app_config(
    env: Mapping[str, str] | None = None,
    *,
    env_path: Path | None = None,
    load_dotenv: bool = True,
    require_identity: bool = False,
) -> AppConfig:
    """Build a validated ``AppConfig`` from environment variables.

    When ``env`` is provided explicitly, ``os.environ`` and ``.env`` files are
    not read or mutated.
    """
    if env is None and load_dotenv:
        load_env_once(env_path)
    src = os.environ if env is None else env
    snapshot = dict(env) if env is not None else None

    app_env = (src.get("ROUTIFY_ENV") or "development").strip().lower()
    debug = _parse_bool(src.get("ROUTIFY_DEBUG"), default=False, name="ROUTIFY_DEBUG")
    log_level = (src.get("ROUTIFY_LOG_LEVEL") or "INFO").strip().upper()
    host = (src.get("ROUTIFY_HOST") or "127.0.0.1").strip()
    port = _parse_int(src.get("ROUTIFY_PORT"), default=8000, name="ROUTIFY_PORT", minimum=1, maximum=65535)
    idle_s = _parse_int(
        src.get("ROUTIFY_SESSION_IDLE_TIMEOUT_SECONDS"),
        default=1800,
        name="ROUTIFY_SESSION_IDLE_TIMEOUT_SECONDS",
        minimum=60,
    )
    max_s = _parse_int(
        src.get("ROUTIFY_SESSION_MAX_LIFETIME_SECONDS"),
        default=28800,
        name="ROUTIFY_SESSION_MAX_LIFETIME_SECONDS",
        minimum=60,
    )
    max_bytes = _parse_int(
        src.get("ROUTIFY_MAX_REQUEST_BYTES"),
        default=1_048_576,
        name="ROUTIFY_MAX_REQUEST_BYTES",
        minimum=1024,
    )
    identity = load_identity_config(src, required=require_identity)

    return AppConfig(
        env=app_env,
        debug=debug,
        log_level=log_level,
        host=host,
        port=port,
        session_idle_timeout_seconds=idle_s,
        session_max_lifetime_seconds=max_s,
        max_request_bytes=max_bytes,
        identity=identity,
        _env_snapshot=snapshot,
    )


__all__ = [
    "PROJECT_ROOT",
    "DEFAULT_ENV_PATH",
    "VALID_PROFILES",
    "DatabaseConfig",
    "DatabaseConfigError",
    "IdentityAssertionConfig",
    "AppConfig",
    "load_env_once",
    "load_identity_config",
    "load_app_config",
    "load_db_config",
]
