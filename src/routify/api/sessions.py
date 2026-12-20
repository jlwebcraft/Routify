"""Thread-safe in-memory session & CSRF store for the localhost HTTP prototype.

Policy:
- Stores ONLY SHA-256 digests of opaque session tokens (never raw tokens).
- Enforces both idle timeout and absolute maximum lifetime.
- Generates independent per-session CSRF tokens verified with ``hmac.compare_digest``.
- Holds bounded server-computed journey plan caches so ``POST /api/history``
  cannot accept client-fabricated fares, durations, or composite scores.
"""
from __future__ import annotations

import hmac
import secrets
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable

from routify.security import (
    generate_session_token,
    hash_session_token,
    is_valid_session_token_format,
)

MAX_CACHED_PLANS_PER_SESSION = 10


@dataclass
class SessionRecord:
    """Server-side authenticated session record (raw token never stored)."""

    token_hash: str
    user_id: int
    role: str
    email: str
    csrf_token: str = field(repr=False)
    created_at: int
    last_seen_at: int
    expires_at: int
    full_name: str | None = None
    cached_plans: OrderedDict[str, list[dict[str, Any]]] = field(default_factory=OrderedDict, repr=False)

    def __repr__(self) -> str:
        return (
            f"SessionRecord(user_id={self.user_id}, role={self.role!r}, "
            f"created_at={self.created_at}, last_seen_at={self.last_seen_at}, expires_at={self.expires_at})"
        )

    def verify_csrf(self, candidate: str | None) -> bool:
        if not isinstance(candidate, str) or not candidate:
            return False
        return hmac.compare_digest(candidate, self.csrf_token)

    def store_plan(self, plan_id: str, options: list[dict[str, Any]]) -> None:
        self.cached_plans[plan_id] = options
        self.cached_plans.move_to_end(plan_id)
        while len(self.cached_plans) > MAX_CACHED_PLANS_PER_SESSION:
            self.cached_plans.popitem(last=False)

    def get_plan_option(self, plan_id: str, option_index: int) -> dict[str, Any] | None:
        options = self.cached_plans.get(plan_id)
        if not options or not isinstance(option_index, int) or isinstance(option_index, bool):
            return None
        if 0 <= option_index < len(options):
            return options[option_index]
        return None


class SessionStore:
    """In-memory session store with idle + absolute expiration (localhost prototype)."""

    def __init__(
        self,
        *,
        idle_timeout_seconds: int = 1800,
        max_lifetime_seconds: int = 28800,
        clock: Callable[[], int] | None = None,
    ) -> None:
        self._idle_timeout = idle_timeout_seconds
        self._max_lifetime = max_lifetime_seconds
        self._clock = (lambda: int(time.time())) if clock is None else clock
        self._lock = threading.Lock()
        self._sessions: dict[str, SessionRecord] = {}

    def create(self, *, user_id: int, role: str, email: str, full_name: str | None = None) -> tuple[str, SessionRecord]:
        """Issue a new opaque session token and CSRF token, returning ``(raw_token, record)``."""
        now = self._clock()
        token = generate_session_token(ttl_seconds=self._max_lifetime, issued_at=now)
        record = SessionRecord(
            token_hash=token.token_hash,
            user_id=user_id,
            role=role,
            email=email,
            csrf_token=secrets.token_urlsafe(32),
            created_at=now,
            last_seen_at=now,
            expires_at=token.expires_at,
            full_name=full_name,
        )
        with self._lock:
            self._prune_unlocked(now)
            self._sessions[token.token_hash] = record
        return token.token, record

    def get_valid(self, raw_token: str | None, *, touch: bool = True) -> SessionRecord | None:
        """Look up and validate an active, unexpired session (revokes expired entries)."""
        if not raw_token or not is_valid_session_token_format(raw_token):
            return None
        token_hash = hash_session_token(raw_token)
        now = self._clock()
        with self._lock:
            record = self._sessions.get(token_hash)
            if record is None:
                return None
            if not hmac.compare_digest(record.token_hash, token_hash):
                return None
            if self._is_expired(record, now):
                self._sessions.pop(token_hash, None)
                return None
            if touch:
                record.last_seen_at = now
            return record

    def revoke(self, raw_token: str | None) -> bool:
        """Invalidate a session server-side on logout."""
        if not raw_token or not is_valid_session_token_format(raw_token):
            return False
        token_hash = hash_session_token(raw_token)
        with self._lock:
            return self._sessions.pop(token_hash, None) is not None

    def active_count(self) -> int:
        now = self._clock()
        with self._lock:
            self._prune_unlocked(now)
            return len(self._sessions)

    def _is_expired(self, record: SessionRecord, now: int) -> bool:
        if now >= record.expires_at:
            return True
        if now - record.last_seen_at >= self._idle_timeout:
            return True
        return False

    def _prune_unlocked(self, now: int) -> None:
        expired = [key for key, rec in self._sessions.items() if self._is_expired(rec, now)]
        for key in expired:
            self._sessions.pop(key, None)


__all__ = ["SessionRecord", "SessionStore"]
