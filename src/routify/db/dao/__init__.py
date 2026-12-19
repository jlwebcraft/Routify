"""Routify PostgreSQL Data Access Object (DAO) package (zero ORM, parameterized SQL).

Package layout:
- ``_base.py`` — caller-owned connection/transaction contract, profile guard,
  signed-identity assertion binding, and SQLSTATE exception translation.
- ``user_dao.py`` — ``UserDAO`` and ``UserPreferencesDAO``.
- ``transport_dao.py`` — read-only ``TransportDAO``.
- ``fare_dao.py`` — read-only ``FareDAO`` wrapping ``public.fn_calculate_fare()``.
- ``journey_dao.py`` — ``JourneyDAO`` wrapping ``sp_record_journey_with_segments``.
- ``favourite_dao.py`` — ``FavouriteRouteDAO`` wrapping ``sp_save_favourite_route``.

Transaction ownership:
Every DAO method takes a caller-provided ``psycopg.Connection`` and never calls
``commit()``, ``rollback()``, or ``close()``. Use ``open_app_connection()`` and
``transaction()`` at the service/caller boundary.
"""
from routify.db.dao._base import (
    APP_DAO_PROFILES,
    bind_authenticated_session,
    open_app_connection,
    require_bound_identity,
    resolve_verified_user_id,
    transaction,
)
from routify.db.dao.fare_dao import FareDAO
from routify.db.dao.favourite_dao import FavouriteRouteDAO
from routify.db.dao.journey_dao import JourneyDAO
from routify.db.dao.transport_dao import TransportDAO
from routify.db.dao.user_dao import UserDAO, UserPreferencesDAO

__all__ = [
    "APP_DAO_PROFILES",
    "open_app_connection",
    "transaction",
    "bind_authenticated_session",
    "require_bound_identity",
    "resolve_verified_user_id",
    "UserDAO",
    "UserPreferencesDAO",
    "TransportDAO",
    "FareDAO",
    "JourneyDAO",
    "FavouriteRouteDAO",
]
