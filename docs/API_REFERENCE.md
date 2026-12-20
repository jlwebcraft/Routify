# Routify API Reference — Phase 12 (Localhost Academic Prototype)

> **Security notice:** The HTTP/JSON bridge (`src/routify/api/server.py`) uses Python standard-library `http.server.ThreadingHTTPServer` bound strictly to `127.0.0.1` by default. It is an academic localhost prototype and must **not** be exposed directly to public networks.

## Starting the server

Ensure PostgreSQL 18.4 is running and `.env` is configured (see `.env.example`, never committed). Then run:

```powershell
$env:PYTHONPATH = "src"
python -m routify.api.server
```

Default URL: `http://127.0.0.1:8000/`. Static frontend files are served from `frontend/` alongside `/api/*`.

## Authentication, Sessions, and CSRF

- Session cookie: `routify_session` (`HttpOnly; SameSite=Lax; Path=/`).
- Tokens are stored server-side as SHA-256 digests only, with both idle timeout (`ROUTIFY_SESSION_IDLE_TIMEOUT_SECONDS`, default `1800s`) and absolute lifetime (`ROUTIFY_SESSION_MAX_LIFETIME_SECONDS`, default `28800s`).
- All state-changing authenticated requests (`POST`, `PUT`, `PATCH`, `DELETE`) require the per-session `X-CSRF-Token` header (issued on login and echoed on authenticated responses).
- Public registration (`POST /api/auth/register`) strictly creates `role='commuter'` accounts and rejects non-commuter `role` values (`403`) or `commuter_type` (`422`).
- Password hashing uses salted PBKDF2-HMAC-SHA256 (`routify.security`), and user-owned DB tables enforce PostgreSQL RLS via backend-signed HMAC-SHA256 identity assertions and single-use nonce consumption (`routify_nonce_consumer`).

## Endpoints

| Group | Method & Path | Auth | Notes |
|---|---|---|---|
| Auth | `POST /api/auth/register` | Public | Creates `commuter` only (`201`, `403` on non-commuter role, `409` duplicate email) |
| Auth | `POST /api/auth/login` | Public | Sets `routify_session` cookie + returns `{ user, csrf_token }` |
| Auth | `POST /api/auth/logout` | Session + CSRF | Revokes session server-side, clears cookie |
| Profile | `GET /api/profile` | Session | Reads authenticated user's public fields (never `password_hash`) |
| Profile | `PUT /api/profile` | Session + CSRF | Updates `full_name` only for authenticated user |
| Preferences | `GET /api/preferences` | Session | RLS-enforced read (returns defaults with `is_default: true` if unset) |
| Preferences | `PUT /api/preferences` | Session + CSRF | Validates weights sum (`0.990–1.010`) and walk limit (`1–5000`) |
| Directory | `GET /api/stops` | Public | Filters: `mode`, `q`, `data_origin` |
| Directory | `GET /api/stops/nearby` | Public | Params: `stop_id`, `radius_m` (`<= 5000`), optional `mode_id`; coordinate candidates only (`is_verified_pedestrian_connection: false`) |
| Directory | `GET /api/routes` | Public | Filters: `mode`, `q`, `operational_section`, `data_origin`, optional `route_id` (includes stop sequence) |
| Locations | `GET /api/locations/search` | Public | Explicit user-triggered OSM Nominatim geocoding proxy (`q` 2–120 chars, `limit` 1–6, bounded to Ahmedabad–Gandhinagar, rate-limited ≥ 1.05 s, cached, `© OpenStreetMap contributors, ODbL v1.0`). Returns `503 GEOCODING_UNAVAILABLE` if unreachable. |
| Planner | `POST /api/journeys/plan` | Public / Session | Supports both **location mode** (`origin_location`, `destination_location`, `max_walk_m`) with genuine pedestrian access/egress (`osm_valhalla_pedestrian` / `osm_local_footway_network` / `UNAVAILABLE`) and backward-compatible **stop mode** (`origin_stop_id`, `destination_stop_id`). Returns curated `recommendations` (max 4: `BEST_OVERALL`, `FASTEST`, `CHEAPEST`, `FEWEST_TRANSFERS`), `omitted_categories`, and `total_candidates_evaluated` while reusing Phase 6 `JourneyPlanner` and `JourneyScorer`. |
| History | `GET /api/history` | Session | Lists RLS-scoped persisted journeys |
| History | `POST /api/history` | Session + CSRF | Persists `{ plan_id, option_index }` from server-cached plan or owned `{ journey_id }` |
| Favourites | `GET /api/favourites` | Session | Lists RLS-scoped saved routes |
| Favourites | `POST /api/favourites` | Session + CSRF | Calls `sp_save_favourite_route` (`201`, `409` duplicate) |
| Favourites | `DELETE /api/favourites/<id>` | Session + CSRF | Deletes strictly owned favourite (`200` / `404`) |
| Admin | `POST /api/admin/stops`, `PUT /api/admin/stops/<id>` | Admin + CSRF | Writes `TransportAuditLog` entry explicitly |
| Admin | `POST /api/admin/routes`, `PUT /api/admin/routes/<id>` | Admin + CSRF | Audited by PostgreSQL trigger `audit_transport_routes` |
| Admin | `POST /api/admin/timetables`, `PUT /api/admin/timetables/<id>` | Admin + CSRF | Writes `TransportAuditLog`; rejects GTFS `>= 24:00:00` cleanly (`422`) rather than wrapping into SQL `TIME` |
| Admin | `POST /api/admin/fares`, `PUT /api/admin/fares/<id>` | Admin + CSRF | Audited by PostgreSQL trigger `audit_fare_rules`; rejects `openstreetmap` origin |
| Admin | `POST /api/admin/users/provision-admin` | Admin + CSRF | Provisions subsequent `admin` account and logs `PROVISION_ADMIN` in `TransportAuditLog` |

## Common Error Codes

- `400`: Malformed JSON, missing/invalid `Content-Length` (when `Transfer-Encoding` is set), invalid path.
- `401`: Missing/expired session, invalid login credentials, identity assertion failure.
- `403`: Missing/invalid `X-CSRF-Token`, cross-origin state change, non-admin accessing `/api/admin/*`, public signup requesting non-commuter role.
- `404`: Unknown resource or API route.
- `409`: Duplicate unique entity (e.g., email or favourite).
- `413`: Request body exceeds `ROUTIFY_MAX_REQUEST_BYTES` (default `1 MB`).
- `422`: Schema/domain validation failure (including `commuter_type`, bad weights, `origin == destination`, extended GTFS `TIME`).
- `500` / `503`: Sanitized internal or database-unavailable error (no stack traces or secrets leaked).
