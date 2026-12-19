"""Routify application exception hierarchy.

Domain and application errors inherit from ``RoutifyError``.
Existing database exceptions defined in ``routify.db.connection`` are
re-exported directly without altering their inheritance or callers.
"""
from __future__ import annotations

from routify.db.connection import (
    DatabaseConfigError,
    DatabaseConnectionError,
    IdentityAssertionError,
)


class RoutifyError(Exception):
    """Base class for all Routify domain and application exceptions."""


class ValidationError(RoutifyError):
    """Raised when input data, configuration values, or domain invariants are invalid."""


class AuthenticationError(RoutifyError):
    """Raised when credentials or session tokens cannot be authenticated."""


class AuthorizationError(RoutifyError):
    """Raised when an authenticated actor lacks permission for an operation."""


class FareNotAvailableError(RoutifyError):
    """Raised when no verified applicable fare rule exists (never fabricate INR 0)."""


class EntityNotFoundError(RoutifyError):
    """Raised when a requested domain entity does not exist."""


class DuplicateEntityError(RoutifyError):
    """Raised when creating an entity violates uniqueness constraints."""


__all__ = [
    "RoutifyError",
    "ValidationError",
    "AuthenticationError",
    "AuthorizationError",
    "FareNotAvailableError",
    "EntityNotFoundError",
    "DuplicateEntityError",
    "DatabaseConfigError",
    "DatabaseConnectionError",
    "IdentityAssertionError",
]
