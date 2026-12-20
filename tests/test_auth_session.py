"""Tests for Slice 2 GET /api/auth/session endpoint and session-state safety."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routify.api import RoutifyAPIHandlers, SessionStore
from routify.api.handlers import APIRequest
from routify.config import load_app_config


class TestAuthSessionEndpoint(unittest.TestCase):
    def _make(self, *, clock_ref: list[int] | None = None):
        now = clock_ref if clock_ref is not None else [1_700_000_000]
        store = SessionStore(
            idle_timeout_seconds=1800,
            max_lifetime_seconds=3600,
            clock=lambda: now[0],
        )
        cfg = load_app_config(env={}, load_dotenv=False)
        handlers = RoutifyAPIHandlers(cfg, store)
        return handlers, store, now

    def _req(self, token: str | None = None) -> APIRequest:
        return APIRequest("GET", "/api/auth/session", {}, None, token, None, None, None)

    def test_unauthenticated_returns_200_without_csrf_or_user(self) -> None:
        handlers, _, _ = self._make()
        resp = handlers.dispatch(self._req(None))
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.payload, {"authenticated": False, "user": None})
        self.assertNotIn("X-CSRF-Token", resp.headers)

    def test_authenticated_commuter_and_admin_no_sensitive_leakage(self) -> None:
        handlers, store, _ = self._make()
        tok_c, rec_c = store.create(user_id=42, role="commuter", email="asha@example.com", full_name="Asha Patel")
        resp_c = handlers.dispatch(self._req(tok_c))
        self.assertEqual(resp_c.status, 200)
        self.assertTrue(resp_c.payload["authenticated"])
        self.assertEqual(
            resp_c.payload["user"],
            {"full_name": "Asha Patel", "email": "asha@example.com", "role": "commuter"},
        )
        # CSRF token echoed strictly in header (for session restore after reload), never in JSON payload
        self.assertEqual(resp_c.headers.get("X-CSRF-Token"), rec_c.csrf_token)
        for forbidden in ("password", "password_hash", "token_hash", "csrf_token", "user_id"):
            self.assertNotIn(forbidden, resp_c.payload["user"])
            self.assertNotIn(forbidden, resp_c.payload)

        tok_a, _ = store.create(user_id=1, role="admin", email="admin@example.com", full_name="Admin User")
        resp_a = handlers.dispatch(self._req(tok_a))
        self.assertEqual(resp_a.status, 200)
        self.assertEqual(resp_a.payload["user"]["role"], "admin")

    def test_expired_invalid_and_revoked_sessions_return_unauthenticated(self) -> None:
        clock = [1_700_000_000]
        handlers, store, _ = self._make(clock_ref=clock)
        tok, rec = store.create(user_id=7, role="commuter", email="u@example.com", full_name="User Seven")

        # Polling /api/auth/session must NOT extend idle timeout (touch=False)
        clock[0] += 1000
        resp_mid = handlers.dispatch(self._req(tok))
        self.assertTrue(resp_mid.payload["authenticated"])
        self.assertEqual(rec.last_seen_at, 1_700_000_000)

        # Past idle timeout (1800s from original last_seen_at) -> unauthenticated
        clock[0] += 805
        resp_exp = handlers.dispatch(self._req(tok))
        self.assertEqual(resp_exp.status, 200)
        self.assertEqual(resp_exp.payload, {"authenticated": False, "user": None})

        # Invalid/malformed token -> unauthenticated
        resp_bad = handlers.dispatch(self._req("not-a-real-token!"))
        self.assertEqual(resp_bad.status, 200)
        self.assertEqual(resp_bad.payload, {"authenticated": False, "user": None})

        # Revoked on logout -> unauthenticated
        tok2, rec2 = store.create(user_id=8, role="commuter", email="v@example.com", full_name="User Eight")
        logout_resp = handlers.dispatch(APIRequest("POST", "/api/auth/logout", {}, None, tok2, rec2.csrf_token, None, None))
        self.assertEqual(logout_resp.status, 200)
        resp_after = handlers.dispatch(self._req(tok2))
        self.assertEqual(resp_after.payload, {"authenticated": False, "user": None})

    def test_absolute_lifetime_expiration(self) -> None:
        clock = [1_700_000_000]
        handlers, store, _ = self._make(clock_ref=clock)
        tok, _ = store.create(user_id=9, role="commuter", email="w@example.com", full_name="User Nine")
        # Touch repeatedly past max_lifetime_seconds=3600
        for _ in range(3):
            clock[0] += 1200
            store.get_valid(tok, touch=True)
        resp = handlers.dispatch(self._req(tok))
        self.assertEqual(resp.payload, {"authenticated": False, "user": None})


if __name__ == "__main__":
    unittest.main()
