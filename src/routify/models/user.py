"""User and UserPreferences domain models for Routify.

Strictly mirrors PostgreSQL ``Users`` and ``UserPreferences`` tables in
``database/01_schema.sql``:
- Supported roles: ``("commuter", "admin")`` only (no ``commuter_type`` or
  demographic classifications).
- Password hash is strictly encapsulated (private attribute, no public getter,
  excluded from ``repr()`` and ``to_public_dict()``).
- Preference weights use exact ``Decimal`` arithmetic compatible with
  PostgreSQL ``NUMERIC(4,3)``; binary ``float`` inputs are explicitly rejected.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal

from routify.exceptions import ValidationError
from routify.models._validation import (
    validate_bool,
    validate_bounded_int,
    validate_datetime,
    validate_email,
    validate_non_empty_str,
    validate_pbkdf2_hash_format,
    validate_positive_int,
    validate_weight_decimal,
)
from routify.security import verify_password as _security_verify_password

ALLOWED_ROLES: tuple[str, ...] = ("commuter", "admin")
WEIGHT_SUM_MIN = Decimal("0.990")
WEIGHT_SUM_MAX = Decimal("1.010")
MAX_WALK_DISTANCE_LIMIT_M = 5000


class User:
    """Domain entity mapped to PostgreSQL ``Users``.

    Role and password hash are encapsulated:
    - ``role`` is exposed only as a read-only property (no public setter).
    - ``password_hash`` is stored privately in ``_password_hash`` with no public
      getter, and is never included in ``repr()`` or ``to_public_dict()``.
    """

    __slots__ = (
        "_user_id",
        "_full_name",
        "_email",
        "_password_hash",
        "_role",
        "_is_active",
        "_created_at",
    )

    def __init__(
        self,
        full_name: str,
        email: str,
        password_hash: str,
        role: str = "commuter",
        *,
        user_id: int | None = None,
        is_active: bool = True,
        created_at: datetime | None = None,
    ) -> None:
        self._user_id = validate_positive_int(user_id, "user_id", allow_none=True)
        self._full_name = validate_non_empty_str(full_name, "full_name", min_length=2, max_length=120)
        self._email = validate_email(email)
        self._password_hash = validate_pbkdf2_hash_format(password_hash)

        if not isinstance(role, str) or role not in ALLOWED_ROLES:
            raise ValidationError(f"role must be one of {ALLOWED_ROLES}.")
        self._role = role

        self._is_active = validate_bool(is_active, "is_active")
        self._created_at = (
            datetime.now(timezone.utc)
            if created_at is None
            else validate_datetime(created_at, "created_at")
        )

    @property
    def user_id(self) -> int | None:
        return self._user_id

    @property
    def full_name(self) -> str:
        return self._full_name

    @property
    def email(self) -> str:
        return self._email

    @property
    def role(self) -> str:
        """Read-only user role (``'commuter'`` or ``'admin'``)."""
        return self._role

    @property
    def is_active(self) -> bool:
        return self._is_active

    @property
    def created_at(self) -> datetime:
        return self._created_at

    def is_admin(self) -> bool:
        return self._role == "admin"

    def is_commuter(self) -> bool:
        return self._role == "commuter"

    def verify_password(self, plain_password: str) -> bool:
        """Verify plaintext password by delegating to ``routify.security.verify_password``."""
        return _security_verify_password(plain_password, self._password_hash)

    def to_public_dict(self) -> dict[str, object]:
        """Return safe public user fields without ever exposing ``password_hash``."""
        return {
            "user_id": self._user_id,
            "full_name": self._full_name,
            "email": self._email,
            "role": self._role,
            "is_active": self._is_active,
            "created_at": self._created_at,
        }

    def __repr__(self) -> str:
        return (
            f"User(user_id={self._user_id!r}, full_name={self._full_name!r}, "
            f"email={self._email!r}, role={self._role!r}, "
            f"is_active={self._is_active!r}, created_at={self._created_at!r})"
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, User):
            return NotImplemented
        return (
            self._user_id == other._user_id
            and self._full_name == other._full_name
            and self._email == other._email
            and self._role == other._role
            and self._is_active == other._is_active
            and self._created_at == other._created_at
            and self._password_hash == other._password_hash
        )


@dataclass(frozen=True)
class UserPreferences:
    """Immutable domain entity mapped to PostgreSQL ``UserPreferences``.

    Exact SQL column names are preserved for all 5 configurable weights
    (``NUMERIC(4,3)``) summing within ``[0.990, 1.010]``.
    Binary ``float`` inputs are explicitly rejected to avoid rounding drift.
    """

    user_id: int
    weight_duration: Decimal = Decimal("0.300")
    weight_cost: Decimal = Decimal("0.250")
    weight_walking: Decimal = Decimal("0.150")
    weight_transfers: Decimal = Decimal("0.150")
    weight_stability: Decimal = Decimal("0.150")
    max_walk_distance_m: int = 800
    uses_smart_card: bool = False
    preference_id: int | None = None
    updated_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))

    def __post_init__(self) -> None:
        uid = validate_positive_int(self.user_id, "user_id", allow_none=False)
        pref_id = validate_positive_int(self.preference_id, "preference_id", allow_none=True)

        w_dur = validate_weight_decimal(self.weight_duration, "weight_duration")
        w_cost = validate_weight_decimal(self.weight_cost, "weight_cost")
        w_walk = validate_weight_decimal(self.weight_walking, "weight_walking")
        w_trans = validate_weight_decimal(self.weight_transfers, "weight_transfers")
        w_stab = validate_weight_decimal(self.weight_stability, "weight_stability")

        total = w_dur + w_cost + w_walk + w_trans + w_stab
        if total < WEIGHT_SUM_MIN or total > WEIGHT_SUM_MAX:
            raise ValidationError(
                f"Preference weights must sum between {WEIGHT_SUM_MIN} and {WEIGHT_SUM_MAX} (got {total})."
            )

        max_walk = validate_bounded_int(
            self.max_walk_distance_m,
            "max_walk_distance_m",
            minimum=1,
            maximum=MAX_WALK_DISTANCE_LIMIT_M,
        )
        smart_card = validate_bool(self.uses_smart_card, "uses_smart_card")
        updated = validate_datetime(self.updated_at, "updated_at")

        object.__setattr__(self, "user_id", uid)
        object.__setattr__(self, "preference_id", pref_id)
        object.__setattr__(self, "weight_duration", w_dur)
        object.__setattr__(self, "weight_cost", w_cost)
        object.__setattr__(self, "weight_walking", w_walk)
        object.__setattr__(self, "weight_transfers", w_trans)
        object.__setattr__(self, "weight_stability", w_stab)
        object.__setattr__(self, "max_walk_distance_m", max_walk)
        object.__setattr__(self, "uses_smart_card", smart_card)
        object.__setattr__(self, "updated_at", updated)

    def weights_dict(self) -> dict[str, Decimal]:
        """Return a fresh copy of the 5 preference weights as exact ``Decimal`` values."""
        return {
            "weight_duration": self.weight_duration,
            "weight_cost": self.weight_cost,
            "weight_walking": self.weight_walking,
            "weight_transfers": self.weight_transfers,
            "weight_stability": self.weight_stability,
        }

    def to_dict(self) -> dict[str, object]:
        """Return a fresh dictionary representation that cannot mutate internal state."""
        return {
            "preference_id": self.preference_id,
            "user_id": self.user_id,
            **self.weights_dict(),
            "max_walk_distance_m": self.max_walk_distance_m,
            "uses_smart_card": self.uses_smart_card,
            "updated_at": self.updated_at,
        }
