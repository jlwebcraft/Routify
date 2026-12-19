"""Unit tests for Phase 4 Checkpoint A: package foundation, config, security & exceptions."""
from __future__ import annotations

import base64
import hashlib
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify import config as cfg_mod
from routify.config import (
    AppConfig,
    IdentityAssertionConfig,
    load_app_config,
    load_env_once,
    load_identity_config,
)
from routify.db.connection import (
    DatabaseConfig,
    DatabaseConfigError as ConnDatabaseConfigError,
    DatabaseConnectionError as ConnDatabaseConnectionError,
    IdentityAssertionError as ConnIdentityAssertionError,
)
from routify.exceptions import (
    AuthenticationError,
    AuthorizationError,
    DatabaseConfigError,
    DatabaseConnectionError,
    DuplicateEntityError,
    EntityNotFoundError,
    FareNotAvailableError,
    IdentityAssertionError,
    RoutifyError,
    ValidationError,
)
from routify.security import (
    DERIVED_KEY_BYTES,
    HASH_ALGORITHM,
    PBKDF2_ITERATIONS,
    SALT_BYTES,
    SessionToken,
    generate_session_token,
    hash_password,
    hash_session_token,
    is_token_expired,
    is_valid_session_token_format,
    mask_secret,
    verify_password,
    verify_session_token,
)

_DUMMY_HMAC_KEY = "a" * 64


def _load_seed_admin():
    spec = importlib.util.spec_from_file_location("seed_admin", ROOT / "database" / "seed_admin.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestConfig(unittest.TestCase):
    def test_valid_env_configuration_and_db_delegation(self):
        env = {
            "ROUTIFY_ENV": "test",
            "ROUTIFY_DEBUG": "true",
            "ROUTIFY_LOG_LEVEL": "debug",
            "ROUTIFY_HOST": "127.0.0.1",
            "ROUTIFY_PORT": "8123",
            "ROUTIFY_SESSION_IDLE_TIMEOUT_SECONDS": "900",
            "ROUTIFY_SESSION_MAX_LIFETIME_SECONDS": "3600",
            "ROUTIFY_MAX_REQUEST_BYTES": "524288",
            "ROUTIFY_IDENTITY_KEY_ID": "k1",
            "ROUTIFY_IDENTITY_HMAC_KEY": _DUMMY_HMAC_KEY,
            "ROUTIFY_IDENTITY_TTL_SECONDS": "120",
            "ROUTIFY_DB_HOST": "127.0.0.1",
            "ROUTIFY_DB_PORT": "5432",
            "ROUTIFY_DB_NAME": "routify_db",
            "ROUTIFY_COMMUTER_DB_USER": "routify_commuter_app",
            "ROUTIFY_COMMUTER_DB_PASSWORD": "dummy-test-password-placeholder",
        }
        cfg = load_app_config(env=env, require_identity=True)
        self.assertIsInstance(cfg, AppConfig)
        self.assertEqual(cfg.env, "test")
        self.assertTrue(cfg.debug)
        self.assertEqual(cfg.log_level, "DEBUG")
        self.assertEqual(cfg.port, 8123)
        self.assertIsInstance(cfg.identity, IdentityAssertionConfig)
        self.assertEqual(cfg.identity.key_id, "k1")
        self.assertEqual(cfg.identity.default_ttl_seconds, 120)

        db_cfg = cfg.db_config(profile="commuter")
        self.assertIsInstance(db_cfg, DatabaseConfig)
        self.assertEqual(db_cfg.user, "routify_commuter_app")
        self.assertEqual(db_cfg.dbname, "routify_db")

    def test_missing_required_settings_rejected(self):
        with self.assertRaises(ValidationError):
            load_app_config(env={}, require_identity=True)
        with self.assertRaises(ValidationError):
            load_identity_config(env={"ROUTIFY_IDENTITY_KEY_ID": "k1"}, required=True)
        with self.assertRaises(ValidationError):
            load_identity_config(env={"ROUTIFY_IDENTITY_HMAC_KEY": _DUMMY_HMAC_KEY}, required=True)
        cfg = load_app_config(env={}, require_identity=False)
        self.assertIsNone(cfg.identity)
        with self.assertRaises(DatabaseConfigError):
            cfg.db_config(profile="commuter")

    def test_invalid_numeric_boolean_and_enum_values(self):
        for bad_env in (
            {"ROUTIFY_DEBUG": "maybe"},
            {"ROUTIFY_PORT": "not-a-number"},
            {"ROUTIFY_PORT": "70000"},
            {"ROUTIFY_PORT": "0"},
            {"ROUTIFY_ENV": "staging"},
            {"ROUTIFY_LOG_LEVEL": "VERBOSE"},
            {"ROUTIFY_SESSION_IDLE_TIMEOUT_SECONDS": "10"},
            {"ROUTIFY_SESSION_IDLE_TIMEOUT_SECONDS": "5000", "ROUTIFY_SESSION_MAX_LIFETIME_SECONDS": "1000"},
            {"ROUTIFY_MAX_REQUEST_BYTES": "100"},
            {"ROUTIFY_IDENTITY_KEY_ID": "bad key!"},
            {"ROUTIFY_IDENTITY_HMAC_KEY": "abcd"},
            {"ROUTIFY_IDENTITY_TTL_SECONDS": "9999"},
        ):
            with self.assertRaises(ValidationError, msg=f"Expected failure for {list(bad_env.keys())}"):
                load_app_config(env=bad_env)

    def test_secret_masking_in_repr_and_safe_dict(self):
        secret_key = "f" * 64
        cfg = load_app_config(
            env={
                "ROUTIFY_IDENTITY_KEY_ID": "k9",
                "ROUTIFY_IDENTITY_HMAC_KEY": secret_key,
            },
            require_identity=True,
        )
        self.assertNotIn(secret_key, repr(cfg))
        self.assertNotIn(secret_key, repr(cfg.identity))
        self.assertNotIn(secret_key, str(cfg.to_safe_dict()))
        self.assertEqual(cfg.to_safe_dict()["identity"]["hmac_key_hex"], "<redacted>")
        self.assertEqual(mask_secret("topsecret"), "<redacted>")
        self.assertEqual(mask_secret(""), "<unset>")
        self.assertEqual(mask_secret(None), "<unset>")

    def test_load_env_once_no_overwrite_and_no_repeat(self):
        test_key = "_ROUTIFY_TEST_ONCE_VAR"
        existing_key = "_ROUTIFY_TEST_EXISTING_VAR"
        old_test = os.environ.pop(test_key, None)
        old_existing = os.environ.get(existing_key)
        os.environ[existing_key] = "keep-me"
        try:
            with tempfile.TemporaryDirectory() as td:
                env_file = Path(td) / ".env"
                env_file.write_text(
                    f"{test_key}=first_value\n{existing_key}=overwrite_attempt\n",
                    encoding="utf-8",
                )
                loaded = load_env_once(env_file)
                self.assertEqual(loaded, env_file.resolve())
                self.assertEqual(os.environ.get(test_key), "first_value")
                self.assertEqual(os.environ.get(existing_key), "keep-me")

                # Modify file and call again without override: must NOT re-read or overwrite
                env_file.write_text(f"{test_key}=second_value\n", encoding="utf-8")
                os.environ.pop(test_key, None)
                load_env_once(env_file)
                self.assertIsNone(os.environ.get(test_key))
                cfg_mod._LOADED_ENV_FILES.discard(env_file.resolve())
        finally:
            os.environ.pop(test_key, None)
            if old_test is not None:
                os.environ[test_key] = old_test
            if old_existing is None:
                os.environ.pop(existing_key, None)
            else:
                os.environ[existing_key] = old_existing


class TestPasswordHashing(unittest.TestCase):
    def test_hash_format_iterations_and_unique_salts(self):
        h1 = hash_password("SecurePassphrase!2026")
        h2 = hash_password("SecurePassphrase!2026")
        self.assertNotEqual(h1, h2)

        for h in (h1, h2):
            parts = h.split("$")
            self.assertEqual(len(parts), 4)
            self.assertEqual(parts[0], HASH_ALGORITHM)
            self.assertEqual(int(parts[1]), PBKDF2_ITERATIONS)
            self.assertEqual(len(base64.b64decode(parts[2], validate=True)), SALT_BYTES)
            self.assertEqual(len(base64.b64decode(parts[3], validate=True)), DERIVED_KEY_BYTES)

    def test_verify_password_accepts_match_and_rejects_wrong(self):
        stored = hash_password("CorrectHorseBatteryStaple!")
        self.assertTrue(verify_password("CorrectHorseBatteryStaple!", stored))
        self.assertFalse(verify_password("WrongPassword!", stored))
        self.assertFalse(verify_password("", stored))
        self.assertFalse(verify_password(None, stored))  # type: ignore[arg-type]

    def test_hash_password_rejects_empty_or_non_string(self):
        with self.assertRaises(ValidationError):
            hash_password("")
        with self.assertRaises(ValidationError):
            hash_password(12345)  # type: ignore[arg-type]

    def test_verify_password_rejects_malformed_tampered_weak_or_unsupported(self):
        pw = "ValidPassword!2026"
        valid = hash_password(pw)
        alg, iters, salt_b64, dk_b64 = valid.split("$")

        # Tamper derived key byte
        raw_dk = bytearray(base64.b64decode(dk_b64))
        raw_dk[0] ^= 0xFF
        tampered = f"{alg}${iters}${salt_b64}${base64.b64encode(bytes(raw_dk)).decode('ascii')}"
        self.assertFalse(verify_password(pw, tampered))

        # Weak iteration count (1,000 < 260,000)
        salt = os.urandom(SALT_BYTES)
        weak_dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, 1_000, dklen=DERIVED_KEY_BYTES)
        weak_hash = (
            f"{HASH_ALGORITHM}$1000$"
            f"{base64.b64encode(salt).decode('ascii')}$"
            f"{base64.b64encode(weak_dk).decode('ascii')}"
        )
        self.assertFalse(verify_password(pw, weak_hash))

        # Malformed / unsupported variants
        for bad_hash in (
            "",
            "not-a-hash",
            f"sha512${iters}${salt_b64}${dk_b64}",
            f"{alg}$abc${salt_b64}${dk_b64}",
            f"{alg}$-260000${salt_b64}${dk_b64}",
            f"{alg}$99999999${salt_b64}${dk_b64}",
            f"{alg}${iters}$!!!notbase64!!!${dk_b64}",
            f"{alg}${iters}${base64.b64encode(b'short').decode('ascii')}${dk_b64}",
            f"{alg}${iters}${salt_b64}${base64.b64encode(b'short').decode('ascii')}",
            None,
        ):
            self.assertFalse(verify_password(pw, bad_hash))  # type: ignore[arg-type]

    def test_seed_admin_reuses_security_hash_format(self):
        seed_mod = _load_seed_admin()
        self.assertIs(seed_mod.hash_password, hash_password)
        self.assertEqual(seed_mod.PBKDF2_ITERATIONS, PBKDF2_ITERATIONS)

        # Simulate legacy seeded hash produced directly via hashlib (pre-Phase 4 format)
        salt = os.urandom(16)
        pw = "SeededAdminPass!2026"
        dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, 260_000)
        legacy_hash = (
            f"pbkdf2_sha256$260000$"
            f"{base64.b64encode(salt).decode('ascii')}$"
            f"{base64.b64encode(dk).decode('ascii')}"
        )
        self.assertTrue(verify_password(pw, legacy_hash))
        self.assertFalse(verify_password("WrongSeededPass!2026", legacy_hash))


class TestSessionTokens(unittest.TestCase):
    def test_generation_entropy_uniqueness_and_redaction(self):
        t1 = generate_session_token(ttl_seconds=600, issued_at=1_700_000_000)
        t2 = generate_session_token(ttl_seconds=600, issued_at=1_700_000_000)
        self.assertIsInstance(t1, SessionToken)
        self.assertNotEqual(t1.token, t2.token)
        self.assertNotEqual(t1.token_hash, t2.token_hash)
        self.assertGreaterEqual(len(t1.token), 43)
        self.assertTrue(is_valid_session_token_format(t1.token))
        self.assertEqual(t1.expires_at, 1_700_000_600)
        self.assertEqual(t1.token_hash, hash_session_token(t1.token))
        self.assertNotIn(t1.token, repr(t1))

    def test_validation_and_expiry_checks(self):
        tok = generate_session_token(ttl_seconds=300, issued_at=1_700_000_000)
        self.assertFalse(is_token_expired(tok.expires_at, now=1_700_000_299))
        self.assertTrue(is_token_expired(tok.expires_at, now=1_700_000_300))
        self.assertTrue(is_token_expired(tok.expires_at, now=1_700_000_500))
        self.assertTrue(is_token_expired("not-an-int"))  # type: ignore[arg-type]

        self.assertTrue(verify_session_token(tok.token, tok.token_hash, tok.expires_at, now=1_700_000_100))
        self.assertFalse(verify_session_token(tok.token, tok.token_hash, tok.expires_at, now=1_700_000_300))

        other = generate_session_token(ttl_seconds=300, issued_at=1_700_000_000)
        self.assertFalse(verify_session_token(other.token, tok.token_hash, tok.expires_at, now=1_700_000_100))

    def test_invalid_inputs_fail_safely(self):
        for bad_nbytes in (0, 8, 31, 256, True):
            with self.assertRaises(ValidationError):
                generate_session_token(nbytes=bad_nbytes)
        for bad_ttl in (0, -10, 86_400 * 30, False):
            with self.assertRaises(ValidationError):
                generate_session_token(ttl_seconds=bad_ttl)

        tok = generate_session_token(ttl_seconds=300, issued_at=1_700_000_000)
        for bad_token in ("", "short", "bad token with spaces" * 3, "a$b" * 20, None):
            self.assertFalse(is_valid_session_token_format(bad_token))  # type: ignore[arg-type]
            self.assertFalse(verify_session_token(bad_token, tok.token_hash, tok.expires_at, now=1_700_000_050))  # type: ignore[arg-type]
            with self.assertRaises(ValidationError):
                hash_session_token(bad_token)  # type: ignore[arg-type]

        for bad_digest in ("", "not-hex", "0" * 63, "G" * 64, None):
            self.assertFalse(verify_session_token(tok.token, bad_digest, tok.expires_at, now=1_700_000_050))  # type: ignore[arg-type]


class TestExceptions(unittest.TestCase):
    def test_hierarchy_and_db_reexports(self):
        for cls in (
            ValidationError,
            AuthenticationError,
            AuthorizationError,
            FareNotAvailableError,
            EntityNotFoundError,
            DuplicateEntityError,
        ):
            self.assertTrue(issubclass(cls, RoutifyError))
            self.assertTrue(issubclass(cls, Exception))

        self.assertIs(DatabaseConfigError, ConnDatabaseConfigError)
        self.assertIs(DatabaseConnectionError, ConnDatabaseConnectionError)
        self.assertIs(IdentityAssertionError, ConnIdentityAssertionError)
        self.assertTrue(issubclass(DatabaseConfigError, RuntimeError))
        self.assertTrue(issubclass(DatabaseConnectionError, RuntimeError))
        self.assertTrue(issubclass(IdentityAssertionError, RuntimeError))


if __name__ == "__main__":
    unittest.main()
