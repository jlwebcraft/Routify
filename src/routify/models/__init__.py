"""Routify OOP domain models package (pure domain, zero database imports)."""
from routify.models.user import (
    ALLOWED_ROLES,
    MAX_WALK_DISTANCE_LIMIT_M,
    WEIGHT_SUM_MAX,
    WEIGHT_SUM_MIN,
    User,
    UserPreferences,
)

__all__ = [
    "ALLOWED_ROLES",
    "WEIGHT_SUM_MIN",
    "WEIGHT_SUM_MAX",
    "MAX_WALK_DISTANCE_LIMIT_M",
    "User",
    "UserPreferences",
]
