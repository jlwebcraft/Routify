# System Architecture — Routify

**Project:** Routify — Ahmedabad Multimodal Public Transport Journey Intelligence Platform  
**Design Style:** Layered Modular Monolith with Dual Presentation Interfaces & Shared Relational Database

---

## 1. High-Level Architecture Diagram

```
+-------------------------------------+       +-------------------------------------+
|   Commuter & Admin Web Interface    |       |   Streamlit Analytics Dashboard     |
| (HTML5 / CSS3 / Bootstrap 5 / ES6)  |       | (Streamlit + NumPy + Matplotlib)    |
+------------------+------------------+       +------------------+------------------+
                   | HTTP / JSON (127.0.0.1 only)                | Direct Python Imports
                   v                                             |
+-------------------------------------+                          |
|  Academic Prototype HTTP Bridge     |                          |
|  (http.server bound to 127.0.0.1)   |                          |
+------------------+------------------+                          |
                   |                                             |
                   +----------------------+----------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                         Shared Python Core Domain & Engines                       |
|                                                                                   |
|  +------------------------+  +------------------------+  +---------------------+  |
|  |   OOP Domain Models    |  | Data Structures (DSA)  |  |  Journey & Routing  |  |
|  | User (commuter/admin), |  | Cat A: Engine-Integrated  |  Engine (AMTS,      |  |
|  | Preferences, Stop,     |  | Cat B: Educational Demo|  |  BRTS, Metro, Walk, |  |
|  | Route, Segment, Fare   |  |  & Unit-Test Suite     |  |  Transfers, Scoring)|  |
|  +------------------------+  +------------------------+  +---------------------+  |
|                                                                                   |
|  +------------------------+  +------------------------+  +---------------------+  |
|  | NumPy Analytics Engine |  | Matplotlib Visualizer  |  |  Data Ingestion &   |  |
|  | Stats, Heuristic Stab.,|  | Strict Series Labels:  |  |  Validation Pipeline|  |
|  | Monthly Cost, Scenarios|  | Measured/Sched/Est/Syn |  |  Clean -> Normalize |  |
|  +------------------------+  +------------------------+  +---------------------+  |
+-----------------------------------------+-----------------------------------------+
                                          |
                                          v (Parameterized SQL / DB-API)
+-----------------------------------------------------------------------------------+
|                    Relational Database (PostgreSQL or MySQL)                      |
|                                                                                   |
|  Normalized 3NF/BCNF Tables | Views | Stored Procedures | Functions | Triggers    |
|  ACID Transactions (COMMIT / ROLLBACK / SAVEPOINT) | Audit Trails | RBAC Grants   |
+-----------------------------------------------------------------------------------+
```

---

## 2. Architectural Layers & Responsibilities

### Layer 1: Presentation Layer (Dual Interfaces)
1. **Commuter & Admin Web Portal (`frontend/`):**
   - **Technology:** HTML5, CSS3, Bootstrap 5, Vanilla JS ES6.
   - **Responsibilities:** Registration/login (`commuter` or `admin` role only—no demographic `commuter_type`), user profile & custom preference weights, origin/destination stop selection, multimodal journey comparison cards, stop directory & nearby connection explorer, journey history, favourite routes, and administrator CRUD forms for transport data.
   - **Constraint:** No client-side business calculation duplication; all authoritative journey scoring, fare lookups, and database mutations occur on the Python backend.
2. **Streamlit Analytics Dashboard (`dashboard/`):**
   - **Technology:** Streamlit, NumPy, Matplotlib.
   - **Responsibilities:** Interactive KPI summaries, Heuristic Journey Stability Indicator analysis (explicitly labeled heuristic/estimated), peak vs. off-peak analytics, monthly commuter expenditure estimator, Matplotlib chart gallery (strictly separating measured, scheduled, headway-estimated, and synthetic series), interactive DSA educational demonstration viewer, and deterministic scenario simulation.

### Layer 2: Academic Prototype HTTP/JSON Bridge (`src/routify/api/`)
- **Technology:** Python standard library (`http.server.ThreadingHTTPServer`, `json`, `urllib.parse`, `http.cookies`, `mimetypes`).
- **Scope Disclaimer:** Explicitly an **academic localhost prototype** (`127.0.0.1` default bind), **not** a production internet-facing web server.
- **Responsibilities:** Serves static frontend assets, exposes JSON `/api/*` endpoints, enforces authentication, role-based authorization (`commuter` vs. `admin`), request-size caps, CSRF protection, session expiry, and safe error responses.

### Layer 3: Core Domain, Data Structures & Analytics (`src/routify/`)
- **`models/`:** OOP entity hierarchy (`User` with `commuter`/`admin` roles, `UserPreferences`, `SourceRecord`, `TransportOperator`, `TransportMode`, `TransportStop`, `TransportRoute`, `RouteSegment`, `Journey`, `FareRule`).
- **`dsa/`:** 12 manually implemented Python data structures (no built-in `deque`/`heapq`/`dict` substitution), separated cleanly into two categories:
  - **Category A — Integrated into the Journey Engine (where technically appropriate):**
    1. `HashTable` — $O(1)$ average stop/route/fare-area lookup cache in the transit graph.
    2. `PriorityQueue` — min-priority queue driving Dijkstra/weighted shortest-path search.
    3. `MinHeap` — extracting top-$k$ lowest-duration or lowest-cost candidate journeys.
    4. `MaxHeap` — extracting top-$k$ highest composite-score route recommendations.
    5. `Queue` — breadth-first (minimum-hop/transfer) stop reachability exploration.
    6. `Stack` — shortest-path parent-pointer backtracking and comparison undo stack.
    7. `AVLTree` — self-balancing $O(\log n)$ sorted stop-name prefix/range index.
  - **Category B — Interactive Educational Demonstrations + Unit Tests (not artificially forced into transit business logic):**
    8. `SinglyLinkedList` — educational linear sequence demonstration + unit tests.
    9. `DoublyLinkedList` — educational bidirectional traversal demonstration + unit tests.
    10. `CircularLinkedList` — educational cyclic node-ring demonstration + unit tests (without falsely assuming BRTS routes are circular).
    11. `CircularQueue` — educational fixed-capacity ring-buffer demonstration + unit tests.
    12. `BinarySearchTree` — educational unbalanced BST comparison vs. `AVLTree` + unit tests.
- **`engine/`:** Deterministic multimodal journey builder (AMTS, BRTS, Metro, walking distance segments), duration/wait/transfer/fare calculators, configurable weighted preference scorer.
- **`analytics/`:** NumPy vectorized computation of mean, median, standard deviation, Heuristic Journey Stability Indicator, monthly expense projections, peak vs. off-peak comparisons, and scenario simulation; Matplotlib figure generators.
- **`pipeline/`:** Data ingestion, schema validation, coordinate bounds checking, duplicate detection, and database loading.

### Layer 4: Persistence Layer (`database/`)
- **Technology:** PostgreSQL or MySQL (selected and verified in Phase 3).
- **Responsibilities:** Enforces referential integrity, unique constraints, domain `CHECK` constraints, normalized relations (1NF → 2NF → 3NF → BCNF), analytical `VIEW`s, stored procedures/functions, audit `TRIGGER`s, and explicit transaction boundaries (`COMMIT`, `ROLLBACK`, `SAVEPOINT`).

---

## 3. Proposed Repository Directory Layout (Planned for Future Phases)

```text
Routify/
├── .agents/                    # Installed Gravitas skill (existing)
├── docs/                       # Architecture, data, DB, analytics & testing docs
├── data/                       # Created in Phase 1/2 (raw, external, processed, synthetic, exports)
├── database/                   # SQL schemas, migrations, seeds, procedures, triggers
├── src/                        # Python domain, DSA, routing, NumPy, Matplotlib, HTTP prototype
├── dashboard/                  # Streamlit analytics dashboard
├── frontend/                   # HTML5, CSS3, Bootstrap 5, Vanilla JS ES6
├── tests/                      # Unit, integration, DSA, SQL, HTTP security & E2E tests
├── .env.example                # Documented environment variable template (no real secrets)
├── .gitignore
├── README.md
├── requirements.txt
└── roadmap.md
```

---

## 4. HTTP Prototype Security & Reliability Requirements

Python's standard-library `http.server` is used strictly as an **academic prototype** and is **not production-ready for public internet deployment**. The development server must never be exposed publicly. Even as a localhost prototype, Phase 12 must enforce all 12 baseline security controls:

1. **Localhost-Only Default Binding:** Bind strictly to `127.0.0.1` by default; fail/warn loudly if configured otherwise.
2. **Parameterized SQL:** 100% bound parameters in DB-API queries; zero string interpolation of user input.
3. **Password Hashing:** Salted `hashlib.pbkdf2_hmac('sha256', ...)` with per-user random salt and `hmac.compare_digest`. *(Explicit caveat: PBKDF2 alone does **not** make an authentication system secure; it must be paired with session expiry, CSRF defenses, authorization checks, and secret protection.)*
4. **Secure Session Handling:** Cryptographically random session IDs (`secrets.token_urlsafe(32)`) stored server-side or HMAC-signed, delivered via `HttpOnly` and `SameSite=Lax` (or `Strict`) cookies.
5. **Session Expiration:** Enforce both idle timeout (e.g., `30 min`) and absolute maximum lifetime (e.g., `8 hours`) with server-side invalidation on logout.
6. **Authentication Checks:** Every protected `/api/*` route validates an active, unexpired session before executing domain logic.
7. **Authorization Checks & Administrator Provisioning Policy:**
   - **Public Registration:** `/api/auth/register` always creates a `commuter` account (`role = 'commuter'`), never accepts administrator role assignments from the browser or API request body, and rejects or ignores any client-supplied `role` field.
   - **Initial Administrator:** Created strictly via a controlled local setup/database-seeding procedure (no public administrator-registration endpoint exists).
   - **Subsequent Administrator Provisioning:** Only an authenticated existing administrator (`role == 'admin'`) can authorize another administrator account via an admin-only backend endpoint, with all authorization checks enforced server-side and every provisioning action recorded in `TransportAuditLog`.
   - **RBAC & Ownership:** Strict server-side RBAC enforcing `role == 'admin'` for `/api/admin/*` and ownership checks (`user_id == session.user_id`) for `/api/profile`, `/api/preferences`, `/api/history`, and `/api/favourites`.
8. **CSRF Considerations:** Validate `SameSite` cookie attributes plus a per-session CSRF token (`X-CSRF-Token` header) or strict `Origin`/`Referer` localhost verification on all state-changing `POST`/`PUT`/`DELETE` requests.
9. **Input Validation:** Strict schema, type, enum, coordinate-bounds, and positive-number validation at API boundaries before touching domain or DB layers.
10. **Request-Size Limits:** Enforce explicit `Content-Length` bounds (e.g., reject bodies `> 1 MB` with `413 Payload Too Large` and reject malformed/missing lengths on `POST`/`PUT`).
11. **Safe Error Handling:** Log detailed exceptions server-side only; return sanitized generic JSON error messages (`400`/`401`/`403`/`404`/`413`/`422`/`500`) without Python stack traces or SQL details.
12. **Credential Protection & Least-Privilege DB Identities:** Load database passwords and `ROUTIFY_SECRET_KEY` strictly from Git-ignored `.env` environment variables; never hardcode or commit credentials. Application profiles (`commuter` → `routify_commuter_app`, `admin` → `routify_admin_app`, `analytics` → `routify_analytics_app`, `nonce_consumer` → `routify_nonce_consumer`) run as `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS` PostgreSQL logins. The first three inherit strictly their corresponding group role (`routify_commuter_role`, `routify_admin_role`, `routify_analytics_ro`); `routify_nonce_consumer` is `NOINHERIT` with zero table grants and `EXECUTE` strictly on `public.fn_consume_identity_assertion(TEXT, INTEGER, TEXT)`.
13. **Cryptographically Authenticated DB Identity, Trusted Nonce Consumption & RLS:** Plain custom PostgreSQL session variables (e.g., `routify.current_user_id`) and unbound `routify.identity_assertion` strings do **not** provide authentication and return `NULL` from `public.fn_current_app_user_id()`. All 6 user-owned tables (`Users`, `UserPreferences`, `Journeys`, `JourneySegments`, `JourneyHistory`, `FavouriteRoutes`) enforce `ENABLE` + `FORCE ROW LEVEL SECURITY` using `public.fn_current_app_user_id()`, which requires (a) a valid unexpired HMAC-SHA256 assertion (`v1:<key_id>:<user_id>:<iat>:<exp>:<nonce>:<sig_hex>`) verified via `pgcrypto` in private schema `routify_internal` (owned by non-superuser `routify_auth_verifier`, `SECURITY DEFINER`, fixed `search_path = routify_internal, pg_catalog`), (b) an assigned transaction ID (`pg_current_xact_id_if_assigned()`), and (c) a pre-committed matching row in `routify_internal.consumed_identity_nonces` bound to the exact `(key_id, nonce, user_id, pg_backend_pid(), txid)`. `public.fn_consume_identity_assertion()` is executable **only** by the dedicated backend-held `routify_nonce_consumer` login (revoked from `PUBLIC`, `routify_commuter_role`, `routify_admin_role`, and `routify_analytics_ro`). `public.fn_bind_identity_assertion()` performs a read-only check with **no transactional `INSERT` fallback**—direct SQL calls with an unconsumed assertion fail with `28000 ASSERTION_NOT_CONSUMED` and cannot insert or roll back a nonce record. `bind_signed_identity_assertion()` fails closed if `profile="nonce_consumer"` is missing or misconfigured (never falling back to commuter/admin/dba), ensuring replay is rejected after `COMMIT`, after `ROLLBACK`, across connections, and under concurrent races (`28000 ASSERTION_REPLAY_DETECTED`), with bounded opportunistic purge of expired nonces (`purge_expired_nonces`). No signing function exists inside PostgreSQL. **Trust assumption:** the Python backend process holding `ROUTIFY_IDENTITY_HMAC_KEY` and `ROUTIFY_NONCE_CONSUMER_DB_*` is trusted; ordinary SQL sessions and frontend clients must never receive those credentials. *(Academic caveat: Routify remains a localhost-only academic prototype, not a production internet-facing deployment.)*

---

## 5. Post-Completion Enhancement: Location-Based Routing & Recommendations

- Added pure-Python modules without modifying the frozen 14-phase roadmap or PostgreSQL schema:
  - `src/routify/engine/location.py` — coordinate validation, Ahmedabad–Gandhinagar bounds, rate-limited/cached OSM Nominatim geocoding proxy (`GET /api/locations/search`), and mode-diverse Haversine candidate stop pre-filtering (never reported as walking distance).
  - `src/routify/engine/pedestrian.py` — layered pedestrian routing (`osm_valhalla_pedestrian` matrix → connected `osm_local_footway_network` Dijkstra → explicit `UNAVAILABLE`, never `0 m` or Haversine) plus strict Phase 2 `load_validated_interchanges()` (`4` eligible / `11` rejected).
  - `src/routify/engine/recommendations.py` — max-4 distinct categorized recommendations (`BEST_OVERALL`, `FASTEST`, `CHEAPEST`, `FEWEST_TRANSFERS`) reusing Phase 6 `JourneyScorer` verbatim with route-level deduplication and transparent `omitted_categories`.
- Static HTML responses emit `Referrer-Policy: strict-origin-when-cross-origin` (required by OSM tile usage policy) while `/api/*` responses retain `Referrer-Policy: same-origin`.
- See `docs/analysis/LOCATION_BASED_ROUTING_DESIGN.md` and `docs/analysis/RIDE_HAILING_API_FEASIBILITY.md` for full details.
