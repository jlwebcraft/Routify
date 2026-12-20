"""Routify localhost-only academic prototype HTTP/JSON API package (Phase 12)."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from routify.api.handlers import APIResponse, RoutifyAPIHandlers
    from routify.api.server import create_server, run_server
    from routify.api.sessions import SessionRecord, SessionStore


def __getattr__(name: str) -> Any:
    if name in ("APIResponse", "RoutifyAPIHandlers"):
        from routify.api import handlers
        return getattr(handlers, name)
    if name in ("create_server", "run_server"):
        from routify.api import server
        return getattr(server, name)
    if name in ("SessionRecord", "SessionStore"):
        from routify.api import sessions
        return getattr(sessions, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "APIResponse",
    "RoutifyAPIHandlers",
    "SessionRecord",
    "SessionStore",
    "create_server",
    "run_server",
]
