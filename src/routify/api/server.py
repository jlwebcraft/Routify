"""Localhost-only academic prototype HTTP/JSON server using Python stdlib.

WARNING: Strictly for localhost academic demonstration (default bind ``127.0.0.1``).
Do NOT expose ``http.server`` directly to public networks.
"""
from __future__ import annotations

import json
import logging
import mimetypes
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from routify.api.handlers import APIRequest, APIResponse, RoutifyAPIHandlers, SESSION_COOKIE_NAME
from routify.api.sessions import SessionStore
from routify.config import AppConfig, PROJECT_ROOT, load_app_config

DEFAULT_FRONTEND_DIR = PROJECT_ROOT / "frontend"
_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_LOGGER = logging.getLogger("routify.api")


def _extract_session_cookie(cookie_header: str | None) -> str | None:
    if not cookie_header:
        return None
    jar = SimpleCookie()
    try:
        jar.load(cookie_header)
    except Exception:
        return None
    morsel = jar.get(SESSION_COOKIE_NAME)
    return morsel.value if morsel is not None else None


def _origin_matches_loopback(origin: str | None) -> bool:
    if not origin:
        return True
    parsed = urlparse(origin)
    if parsed.scheme not in ("http", "https"):
        return False
    return (parsed.hostname or "").lower() in _LOOPBACK_HOSTS


def create_server(
    *,
    config: AppConfig | None = None,
    handlers: RoutifyAPIHandlers | None = None,
    sessions: SessionStore | None = None,
    frontend_dir: Path | None = None,
    host: str | None = None,
    port: int | None = None,
) -> ThreadingHTTPServer:
    """Construct a configured ``ThreadingHTTPServer`` (default bind ``127.0.0.1``)."""
    cfg = load_app_config() if config is None else config
    bind_host = cfg.host if host is None else host
    bind_port = cfg.port if port is None else port
    if bind_host not in _LOOPBACK_HOSTS:
        _LOGGER.warning(
            "Routify HTTP bridge is an academic prototype intended for loopback only; binding to %s is discouraged.",
            bind_host,
        )

    session_store = sessions or SessionStore(
        idle_timeout_seconds=cfg.session_idle_timeout_seconds,
        max_lifetime_seconds=cfg.session_max_lifetime_seconds,
    )
    api_handlers = handlers or RoutifyAPIHandlers(cfg, session_store)
    static_root = (DEFAULT_FRONTEND_DIR if frontend_dir is None else Path(frontend_dir)).resolve()
    max_bytes = cfg.max_request_bytes

    class _RoutifyRequestHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            # Avoid logging query strings, headers, cookies, or credentials.
            _LOGGER.info("%s %s", self.command, urlparse(self.path).path)

        def _write_security_headers(self, *, is_api: bool) -> None:
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            # OSM tile servers require a valid Referer origin; keep strict same-origin for API JSON.
            self.send_header("Referrer-Policy", "same-origin" if is_api else "strict-origin-when-cross-origin")
            if is_api:
                self.send_header("Cache-Control", "no-store")

        def _send_json(self, resp: APIResponse) -> None:
            raw = b"" if resp.payload is None else json.dumps(resp.payload).encode("utf-8")
            self.send_response(resp.status)
            self._write_security_headers(is_api=True)
            if resp.payload is not None:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            if resp.set_cookie:
                self.send_header("Set-Cookie", resp.set_cookie)
            for key, value in resp.headers.items():
                self.send_header(key, value)
            self.end_headers()
            if raw:
                self.wfile.write(raw)

        def _read_json_body(self) -> tuple[dict[str, Any] | None, APIResponse | None]:
            length_header = self.headers.get("Content-Length")
            if self.command in ("POST", "PUT", "PATCH"):
                if length_header is None:
                    if self.headers.get("Transfer-Encoding"):
                        return None, APIResponse(
                            status=400,
                            payload={"code": "MISSING_CONTENT_LENGTH", "message": "Content-Length header is required."},
                        )
                    return {}, None
                try:
                    length = int(length_header)
                except ValueError:
                    return None, APIResponse(
                        status=400,
                        payload={"code": "INVALID_CONTENT_LENGTH", "message": "Invalid Content-Length header."},
                    )
                if length < 0:
                    return None, APIResponse(
                        status=400,
                        payload={"code": "INVALID_CONTENT_LENGTH", "message": "Content-Length cannot be negative."},
                    )
                if length > max_bytes:
                    # Drain up to nothing and close cleanly to prevent unbounded read.
                    self.close_connection = True
                    return None, APIResponse(
                        status=413,
                        payload={
                            "code": "PAYLOAD_TOO_LARGE",
                            "message": f"Request body exceeds the {max_bytes}-byte limit.",
                        },
                    )
                if length == 0:
                    return {}, None
                raw = self.rfile.read(length)
                try:
                    parsed = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    return None, APIResponse(
                        status=400,
                        payload={"code": "INVALID_JSON", "message": "Request body must be valid UTF-8 JSON."},
                    )
                if not isinstance(parsed, dict):
                    return None, APIResponse(
                        status=400,
                        payload={"code": "INVALID_JSON_OBJECT", "message": "Request body must be a JSON object."},
                    )
                return parsed, None
            return None, None

        def _handle_api(self) -> None:
            parsed_url = urlparse(self.path)
            origin = self.headers.get("Origin")
            if self.command in ("POST", "PUT", "PATCH", "DELETE") and not _origin_matches_loopback(origin):
                self._send_json(
                    APIResponse(
                        status=403,
                        payload={"code": "CROSS_ORIGIN_FORBIDDEN", "message": "Cross-origin state-changing requests are rejected."},
                    )
                )
                return

            body, err_resp = self._read_json_body()
            if err_resp is not None:
                self._send_json(err_resp)
                return

            req = APIRequest(
                method=self.command,
                path=unquote(parsed_url.path),
                query=parse_qs(parsed_url.query, keep_blank_values=False),
                body=body,
                session_token=_extract_session_cookie(self.headers.get("Cookie")),
                csrf_header=self.headers.get("X-CSRF-Token"),
                origin=origin,
                referer=self.headers.get("Referer"),
            )
            try:
                resp = api_handlers.dispatch(req)
            except Exception as exc:
                _LOGGER.error("Unhandled API exception type=%s path=%s", type(exc).__name__, parsed_url.path)
                resp = APIResponse(
                    status=500,
                    payload={"code": "INTERNAL_ERROR", "message": "An unexpected server error occurred."},
                )
            self._send_json(resp)

        def _handle_static(self) -> None:
            parsed_url = urlparse(self.path)
            rel_path = unquote(parsed_url.path).lstrip("/")
            if not rel_path:
                rel_path = "index.html"
            if "\\" in rel_path or "\x00" in rel_path:
                self._send_json(APIResponse(status=400, payload={"code": "INVALID_PATH", "message": "Invalid path."}))
                return
            candidate = (static_root / rel_path).resolve()
            try:
                candidate.relative_to(static_root)
            except ValueError:
                self._send_json(APIResponse(status=403, payload={"code": "FORBIDDEN", "message": "Path outside static root."}))
                return
            if not candidate.is_file():
                self._send_json(APIResponse(status=404, payload={"code": "NOT_FOUND", "message": "Resource not found."}))
                return
            content_type, _ = mimetypes.guess_type(str(candidate))
            if candidate.suffix == ".js":
                content_type = "text/javascript; charset=utf-8"
            elif candidate.suffix == ".css":
                content_type = "text/css; charset=utf-8"
            elif candidate.suffix == ".html":
                content_type = "text/html; charset=utf-8"
            elif candidate.suffix == ".svg":
                content_type = "image/svg+xml; charset=utf-8"
            data = candidate.read_bytes()
            self.send_response(200)
            self._write_security_headers(is_api=False)
            self.send_header("Content-Type", content_type or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            if urlparse(self.path).path.startswith("/api/"):
                self._handle_api()
            else:
                self._handle_static()

        def do_POST(self) -> None:  # noqa: N802
            if urlparse(self.path).path.startswith("/api/"):
                self._handle_api()
            else:
                self._send_json(APIResponse(status=405, payload={"code": "METHOD_NOT_ALLOWED", "message": "Method not allowed."}))

        def do_PUT(self) -> None:  # noqa: N802
            if urlparse(self.path).path.startswith("/api/"):
                self._handle_api()
            else:
                self._send_json(APIResponse(status=405, payload={"code": "METHOD_NOT_ALLOWED", "message": "Method not allowed."}))

        def do_PATCH(self) -> None:  # noqa: N802
            if urlparse(self.path).path.startswith("/api/"):
                self._handle_api()
            else:
                self._send_json(APIResponse(status=405, payload={"code": "METHOD_NOT_ALLOWED", "message": "Method not allowed."}))

        def do_DELETE(self) -> None:  # noqa: N802
            if urlparse(self.path).path.startswith("/api/"):
                self._handle_api()
            else:
                self._send_json(APIResponse(status=405, payload={"code": "METHOD_NOT_ALLOWED", "message": "Method not allowed."}))

    server = ThreadingHTTPServer((bind_host, bind_port), _RoutifyRequestHandler)
    server.daemon_threads = True
    return server


def run_server() -> None:
    """Start the localhost-only academic prototype server from environment config."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config = load_app_config()
    server = create_server(config=config)
    host, port = server.server_address[:2]
    _LOGGER.info("Routify academic prototype listening on http://%s:%s/ (localhost only)", host, port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        _LOGGER.info("Shutting down Routify server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_server()


__all__ = ["create_server", "run_server", "DEFAULT_FRONTEND_DIR"]
