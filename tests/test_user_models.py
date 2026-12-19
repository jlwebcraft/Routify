"""Pure unit tests for Phase 4 Checkpoint B: User and UserPreferences domain models."""
from __future__ import annotations

import base64
import hashlib
import os
import sys
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.exceptions import ValidationError
from routify.models import ALLOWED_ROLES, User, UserPreferences
from routify.models import user as user_mod
from routify.security import PBKDF2_ITERATIONS, hash_password


def _make_weak_hash(password: str = "ValidPassword!123") -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 1_000, dklen=32)
    return f"pbkdf2_sha256$1000${base64.b64encode(salt).decode('ascii')}${base64.b64encode(dk).decode('ascii')}"


class TestUserModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sample_password = "RoutifyTestPassword!2026"
        cls.sample_hash = hash_password(cls.sample_password)
        cls.sample_time = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)

    def test_valid_commuter_and_admin_creation(self):
        commuter = User(
            full_name="  Aarav Mehta  ",
            email="  Aarav.Mehta@Example.COM ",
            password_hash=self.sample_hash,
            role="commuter",
            user_id=10,
            is_active=True,
            created_at=self.sample_time,
        )
        self.assertEqual(commuter.user_id, 10)
        self.assertEqual(commuter.full_name, "Aarav Mehta")
        self.assertEqual(commuter.email, "aarav.mehta@example.com")
        self.assertEqual(commuter.role, "commuter")
        self.assertTrue(commuter.is_commuter())
        self.assertFalse(commuter.is_admin())
        self.assertTrue(commuter.is_active)
        self.assertEqual(commuter.created_at, self.sample_time)

        admin = User(
            full_name="Priya Shah",
            email="priya@example.com",
            password_hash=self.sample_hash,
            role="admin",
        )
        self.assertIsNone(admin.user_id)
        self.assertEqual(admin.role, "admin")
        self.assertTrue(admin.is_admin())
        self.assertFalse(admin.is_commuter())
        self.assertIsNotNone(admin.created_at)
        self.assertEqual(ALLOWED_ROLES, ("commuter", "admin"))

    def test_invalid_roles_and_no_commuter_type(self):
        for bad_role in ("student", "working_professional", "general_commuter", "superuser", "ADMIN", "", None):
            with self.assertRaises(ValidationError):
                User("Valid Name", "user@example.com", self.sample_hash, role=bad_role)  # type: ignore[arg-type]

        user = User("Valid Name", "user@example.com", self.sample_hash, role="commuter")
        self.assertFalse(hasattr(user, "commuter_type"))
        self.assertNotIn("commuter_type", user.to_public_dict())

    def test_invalid_name_email_password_hash_ids_and_flags(self):
        for bad_name in ("", " ", "A", "  A  ", "X" * 121, 123, None):
            with self.assertRaises(ValidationError):
                User(bad_name, "user@example.com", self.sample_hash)  # type: ignore[arg-type]

        for bad_email in ("", "plain", "a@b", "@example.com", "a b@example.com", "a@b." + "c" * 255, None):
            with self.assertRaises(ValidationError):
                User("Valid Name", bad_email, self.sample_hash)  # type: ignore[arg-type]

        for bad_hash in ("", "not-a-hash", _make_weak_hash(), f"sha512${PBKDF2_ITERATIONS}$aa$bb", None):
            with self.assertRaises(ValidationError):
                User("Valid Name", "user@example.com", bad_hash)  # type: ignore[arg-type]

        for bad_uid in (0, -1, True, False, 1.5, "1"):
            with self.assertRaises(ValidationError):
                User("Valid Name", "user@example.com", self.sample_hash, user_id=bad_uid)  # type: ignore[arg-type]

        for bad_active in (1, 0, "true", None):
            with self.assertRaises(ValidationError):
                User("Valid Name", "user@example.com", self.sample_hash, is_active=bad_active)  # type: ignore[arg-type]

        with self.assertRaises(ValidationError):
            User("Valid Name", "user@example.com", self.sample_hash, created_at="2026-12-19")  # type: ignore[arg-type]

    def test_password_hash_encapsulation_and_role_immutability(self):
        user = User("Valid Name", "user@example.com", self.sample_hash, role="commuter", user_id=1)

        # No public password_hash getter
        self.assertFalse(hasattr(user, "password_hash"))
        # Hash absent from repr() and to_public_dict()
        self.assertNotIn(self.sample_hash, repr(user))
        pub = user.to_public_dict()
        self.assertNotIn("password_hash", pub)
        self.assertNotIn(self.sample_hash, str(pub))
        self.assertEqual(set(pub.keys()), {"user_id", "full_name", "email", "role", "is_active", "created_at"})

        # Returned dict cannot mutate model state
        pub["role"] = "admin"
        self.assertEqual(user.role, "commuter")

        # Role cannot be assigned publicly
        with self.assertRaises(AttributeError):
            user.role = "admin"  # type: ignore[misc]

    def test_verify_password_delegates_to_security_module(self):
        user = User("Valid Name", "user@example.com", self.sample_hash, role="commuter")
        self.assertTrue(user.verify_password(self.sample_password))
        self.assertFalse(user.verify_password("WrongPassword!2026"))

        with mock.patch.object(user_mod, "_security_verify_password", return_value=True) as mocked:
            self.assertTrue(user.verify_password("anything"))
            mocked.assert_called_once_with("anything", self.sample_hash)


class TestUserPreferencesModel(unittest.TestCase):
    def test_valid_defaults_and_boundary_sums(self):
        prefs = UserPreferences(user_id=7)
        self.assertEqual(prefs.user_id, 7)
        self.assertIsNone(prefs.preference_id)
        self.assertEqual(prefs.weight_duration, Decimal("0.300"))
        self.assertEqual(prefs.weight_cost, Decimal("0.250"))
        self.assertEqual(prefs.weight_walking, Decimal("0.150"))
        self.assertEqual(prefs.weight_transfers, Decimal("0.150"))
        self.assertEqual(prefs.weight_stability, Decimal("0.150"))
        self.assertEqual(prefs.max_walk_distance_m, 800)
        self.assertFalse(prefs.uses_smart_card)

        # Lower boundary sum 0.990
        low = UserPreferences(
            user_id=7,
            weight_duration=Decimal("0.290"),
            weight_cost=Decimal("0.250"),
            weight_walking=Decimal("0.150"),
            weight_transfers=Decimal("0.150"),
            weight_stability=Decimal("0.150"),
            max_walk_distance_m=1,
            uses_smart_card=True,
            preference_id=42,
        )
        self.assertEqual(low.max_walk_distance_m, 1)
        self.assertEqual(low.preference_id, 42)
        self.assertTrue(low.uses_smart_card)

        # Upper boundary sum 1.010 + max walk 5000 + str/int weight conversion to Decimal
        high = UserPreferences(
            user_id=7,
            weight_duration=1,
            weight_cost="0.005",  # type: ignore[arg-type]
            weight_walking=Decimal("0.005"),
            weight_transfers=0,
            weight_stability="0.000",  # type: ignore[arg-type]
            max_walk_distance_m=5000,
        )
        self.assertIsInstance(high.weight_duration, Decimal)
        self.assertIsInstance(high.weight_cost, Decimal)
        self.assertEqual(high.max_walk_distance_m, 5000)

    def test_weight_validation_and_float_rejection(self):
        # Negative and > 1
        with self.assertRaises(ValidationError):
            UserPreferences(
                user_id=1,
                weight_duration=Decimal("-0.010"),
                weight_cost=Decimal("0.410"),
                weight_walking=Decimal("0.200"),
                weight_transfers=Decimal("0.200"),
                weight_stability=Decimal("0.200"),
            )
        with self.assertRaises(ValidationError):
            UserPreferences(
                user_id=1,
                weight_duration=Decimal("1.001"),
                weight_cost=Decimal("0"),
                weight_walking=Decimal("0"),
                weight_transfers=Decimal("0"),
                weight_stability=Decimal("0"),
            )

        # Sum outside [0.990, 1.010]
        with self.assertRaises(ValidationError):
            UserPreferences(
                user_id=1,
                weight_duration=Decimal("0.289"),
                weight_cost=Decimal("0.250"),
                weight_walking=Decimal("0.150"),
                weight_transfers=Decimal("0.150"),
                weight_stability=Decimal("0.150"),
            )
        with self.assertRaises(ValidationError):
            UserPreferences(
                user_id=1,
                weight_duration=Decimal("0.311"),
                weight_cost=Decimal("0.250"),
                weight_walking=Decimal("0.150"),
                weight_transfers=Decimal("0.150"),
                weight_stability=Decimal("0.150"),
            )

        # Excess decimal precision (> 3 fractional digits) rejected without silent rounding
        with self.assertRaises(ValidationError):
            UserPreferences(
                user_id=1,
                weight_duration=Decimal("0.3001"),
                weight_cost=Decimal("0.2499"),
                weight_walking=Decimal("0.150"),
                weight_transfers=Decimal("0.150"),
                weight_stability=Decimal("0.150"),
            )

        # Binary float and bool explicitly rejected
        for bad_weight in (0.3, True, False, Decimal("NaN"), Decimal("Infinity"), "abc", ""):
            with self.assertRaises(ValidationError):
                UserPreferences(user_id=1, weight_duration=bad_weight)  # type: ignore[arg-type]

    def test_walk_distance_smart_card_ids_and_timestamps(self):
        for bad_walk in (0, -100, 5001, True, False, 800.0, "800"):
            with self.assertRaises(ValidationError):
                UserPreferences(user_id=1, max_walk_distance_m=bad_walk)  # type: ignore[arg-type]

        for bad_bool in (1, 0, "true", None):
            with self.assertRaises(ValidationError):
                UserPreferences(user_id=1, uses_smart_card=bad_bool)  # type: ignore[arg-type]

        for bad_id in (0, -5, True, False, "1", None):
            with self.assertRaises(ValidationError):
                UserPreferences(user_id=bad_id)  # type: ignore[arg-type]

        for bad_pref_id in (0, -1, True, False, "2"):
            with self.assertRaises(ValidationError):
                UserPreferences(user_id=1, preference_id=bad_pref_id)  # type: ignore[arg-type]

        with self.assertRaises(ValidationError):
            UserPreferences(user_id=1, updated_at="2026-12-19")  # type: ignore[arg-type]

    def test_returned_dicts_cannot_mutate_state_and_pure_domain(self):
        prefs = UserPreferences(user_id=3)
        w = prefs.weights_dict()
        w["weight_duration"] = Decimal("0.999")
        self.assertEqual(prefs.weight_duration, Decimal("0.300"))

        d = prefs.to_dict()
        d["max_walk_distance_m"] = 4000
        d["uses_smart_card"] = True
        self.assertEqual(prefs.max_walk_distance_m, 800)
        self.assertFalse(prefs.uses_smart_card)

        # Pure domain check: no psycopg or os.environ dependency inside models
        for mod_file in ("_validation.py", "user.py", "__init__.py"):
            src = (ROOT / "src" / "routify" / "models" / mod_file).read_text(encoding="utf-8")
            self.assertNotIn("psycopg", src)
            self.assertNotIn("os.environ", src)


if __name__ == "__main__":
    unittest.main()
