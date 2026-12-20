# Routify — Full-Stack Product Transformation Audit

**Audit date:** 2026-12-20  
**Repository:** `jlwebcraft/Routify` (`main`)  
**Verified Git `HEAD`:** `2ee4711dc9b59bd0430e506757c2613f323708f4` (`HEAD == origin/main`, clean tree)  
**Baseline test suite:** **`Ran 460 tests in 22.857s — OK`** (Gravitas `"verdict": "PASS"`; 2 pre-existing `ResourceWarning`s in `tests/test_metro_cleaning.py`)  
**Scope:** Audit and design only. No UI redesign, no application code edits, no new dependencies, no changes to frozen `roadmap.md`.

---

## Status Classification Key

- **Implemented:** Present and verified in repository code and tests.
- **Partially Implemented:** Foundation exists, but missing commuter-ready fields, UX, or contract completeness.
- **Missing:** Not present in current code; required for the target commuter product.
- **Technically Unsupported:** Outside current architecture/stack constraints or requires third-party credentials/SLAs not available.
- **Blocked by Unavailable Source Data:** Code supports honest representation, but underlying Ahmedabad transit/OSM data is absent or unverified.

---

## 1. Current Frontend Architecture

- **Stack:** HTML5, CSS3, Bootstrap `5.3.3` (jsDelivr CDN with SRI), Leaflet `1.9.4` (unpkg CDN with SRI, loaded strictly on `planner.html`), and native ES6 modules (`type="module"`). Zero build step, zero npm/`node_modules`, zero third-party JS frameworks.
- **Bootstrapping:** Every page loads a single `<script type="module" src="js/main.js">`. `bootstrap()` in `frontend/js/main.js` reads `document.body.dataset.page` and invokes only the matching initializer (`PAGE_INITIALIZERS`), plus `initCsrfFromMeta()` and `initLogoutControls()`.
- **Styling:** Single shared stylesheet `frontend/css/styles.css` (`11,437` bytes), light-theme-only (`color-scheme: light`), CSS custom properties (`--ink`, `--brand`, `--accent`, `--surface`, `--surface-soft`, `--border`, `--focus`), responsive breakpoints at `991.98px` and `575.98px`, `:focus-visible`, and `prefers-reduced-motion`.
- **DOM Safety:** Strict `createEl()` / `textContent` construction in `frontend/js/ui.js` (zero `innerHTML`, `eval`, `localStorage`, `sessionStorage`, or `console.log` — enforced by `tests/test_frontend_js.py`).
- **Assessment:** **Strong technical foundation**, currently styled as a form-and-table academic portal rather than a commuter-facing journey app (no reusable card/timeline/mode-badge component layer, raw database IDs and technical provenance strings surfaced directly in UI text).

---

## 2. Current Backend Architecture

- **HTTP layer:** Stdlib `http.server.ThreadingHTTPServer` in `src/routify/api/server.py` (localhost-only default `127.0.0.1:8000`, serves both `frontend/` and `/api/*` same-origin). Emits `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Cache-Control: no-store` on `/api/*`, and `Referrer-Policy: strict-origin-when-cross-origin` on static HTML (`same-origin` on `/api/*`).
- **Handler layer:** `src/routify/api/handlers.py` (`2,104` lines, `102,668` bytes) — monolithic dispatcher (`RoutifyAPIHandlers`) covering auth, profile/preferences, directory, routes, location search, location-based + stop-to-stop journey planning, history, favourites, and admin CRUD.
- **Session layer:** `src/routify/api/sessions.py` — thread-safe in-memory `SessionStore` storing SHA-256 digests of opaque session tokens, per-session CSRF tokens, idle (`1800s`) and absolute (`28800s`) expiration, and per-session `cached_plans` (`OrderedDict`, max `10` plans) so `POST /api/history` cannot accept client-fabricated fares/scores.
- **Domain/Engine layers (pure Python, zero DB imports):**
  - `src/routify/models/` (`transport.py`, `fare.py`, `journey.py`, `user.py`, `_validation.py`).
  - `src/routify/engine/` (`graph.py`, `calculators.py`, `planner.py`, `scoring.py`, `directory.py`, `location.py`, `pedestrian.py`, `recommendations.py`).
  - `src/routify/dsa/` (12 manually implemented data structures; `HashTable`, `AVLTree`, `MinHeap`, `MaxHeap` actively used by engine).
  - `src/routify/analytics/` & `src/routify/viz/` (Phase 7–8 NumPy/Matplotlib modules, used by Streamlit dashboard `dashboard/app.py`).
- **Data-access layer:** `src/routify/db/connection.py` + 6 parameterized DAOs (`TransportDAO`, `FareDAO`, `UserDAO`, `UserPreferencesDAO`, `JourneyDAO`, `FavouriteRouteDAO`, `AdminDAO`) over `psycopg[binary]==3.3.10` (zero ORM).

---

## 3. Existing Page Inventory (`frontend/*.html`)

| Page | `data-page` | Current Role | Status vs Target Product |
|---|---|---|---|
| `index.html` | `home` | Static preview landing page with Phase 10 disclaimer notice | Partially Implemented (still carries outdated "Phase 10 preview / API pending" notice) |
| `planner.html` | `planner` | Location search, Leaflet map, geolocation, swap/clear, stop-to-stop toggle, 8-column results table | Partially Implemented (missing card-based Screen B and vertical timeline Screen C) |
| `directory.html` | `directory` | Filterable stop directory table + 800 m nearby candidate lookup | Implemented (shows raw `stop_id`, `data_origin`, `source_record_id`) |
| `routes.html` | `routes` | Filterable routes/corridors/operational sections table | Partially Implemented (does not open route stop-sequence detail view) |
| `history.html` | `history` | Protected saved journey table (raw stop IDs, no detail expand) | Partially Implemented (no stop names, route summary, or timeline view) |
| `favourites.html` | `favourites` | Protected saved routes table with Delete button | Partially Implemented (no stop names or "Plan now" action) |
| `login.html` | `login` | Email/password form with show/hide password toggle | Implemented (no redirect to planner/profile after login) |
| `register.html` | `register` | Public `commuter` signup (no `role` or demographic fields) | Implemented |
| `profile.html` | `profile` | Account details, 5 preference weights, max walk limit, smart card, Sign out | Implemented |
| `admin.html` | `admin` | 4 transport CRUD forms (stop/route/timetable/fare) + Sign out | Implemented (still shows "Phase 10 static form layout" notice) |

---

## 4. Existing JavaScript Module Inventory (`frontend/js/*.js`)

| Module | Bytes | Key Exports | Assessment |
|---|---:|---|---|
| `main.js` | 1,349 | `bootstrap` | Clean page router via `body.dataset.page`. |
| `api.js` | 7,091 | `ApiError`, `getCsrfToken`, `setCsrfToken`, `clearCsrfToken`, `initCsrfFromMeta`, `apiGet/Post/Put/Patch/Delete` | Solid same-origin, CSRF-aware fetch wrapper. |
| `ui.js` | 9,757 | `createEl`, `ensureStatusRegion`, `showStatusBanner`, `setFieldError`, `enableInteractiveSubmit`, `enhancePasswordField`, `confirmAction`, `formatBackendError` | Good base; needs reusable commuter UI helpers (mode badge, stop-count label, timeline node). |
| `auth.js` | 14,258 | `validateLoginInput`, `validateRegistrationInput`, `validatePreferences`, `initLoginPage`, `initRegisterPage`, `initProfilePage`, `initLogoutControls` | Complete; add post-login navigation link/state awareness. |
| `directory.js` | 9,533 | `filterStops`, `filterRoutes`, `validateNearbyLookup`, `initDirectoryPage`, `initRoutesPage` | Complete; route detail sequence UI not yet wired to `/api/routes?route_id=`. |
| `admin.js` | 14,751 | `serviceTimeToSeconds`, `validateStop/Route/Timetable/FareRulePayload`, `initAdminPage` | Complete schema-aligned admin validation. |
| `planner.js` | 40,837 | `validatePlannerInput`, `validateLocationPlannerInput`, `formatRouteSummary`, `formatTransferNote`, `formatWalkCellText`, `formatRecommendationBadge`, `formatSegmentDetail`, `renderOmittedCategories`, `renderJourneyAlternatives`, `initPlannerPage`, `initHistoryPage`, `initFavouritesPage` | **Too large/monolithic** — mixes location/map, recommendation rendering, history, and favourites. Should split cleanly into planner/map, recommendations/timeline, and history/favourites helpers. |

---

## 5. Existing API Inventory (`src/routify/api/handlers.py`)

| Method & Path | Auth | Current Purpose |
|---|---|---|
| `POST /api/auth/register` | Public | Creates `commuter` account (`role='commuter'` forced; `403` on non-commuter role) |
| `POST /api/auth/login` | Public | Issues `HttpOnly; SameSite=Lax` cookie + `X-CSRF-Token` |
| `POST /api/auth/logout` | Session + CSRF | Revokes session, clears cookie |
| `GET/PUT /api/profile` | Session (+CSRF) | Reads/updates authenticated user's `full_name` |
| `GET/PUT /api/preferences` | Session (+CSRF) | RLS-enforced preference weights (`0.990–1.010`), `max_walk_distance_m`, `uses_smart_card` |
| `GET /api/stops` | Public | Filter stops (`mode`, `q`, `data_origin`) |
| `GET /api/stops/nearby` | Public | Haversine candidate stops (`is_verified_pedestrian_connection: false`) |
| `GET /api/routes` | Public | List routes or single route + `stops_by_direction` when `route_id` passed |
| `GET /api/locations/search` | Public | Explicit OSM Nominatim geocoding proxy (rate-limited ≥ `1.05s`, cached `256` entries) |
| `POST /api/journeys/plan` | Public / Session | `LOCATION` mode (Valhalla + local OSM walk) and `STOPS` mode (max `1` same-stop transfer) |
| `GET/POST /api/history` | Session (+CSRF) | List/save RLS-scoped journeys (save reads from session `cached_plans` or owned `journey_id`) |
| `GET/POST /api/favourites` | Session (+CSRF) | List/save RLS-scoped favourite routes (`sp_save_favourite_route`) |
| `DELETE /api/favourites/<id>` | Session + CSRF | Delete strictly owned favourite |
| `POST/PUT /api/admin/{stops,routes,timetables,fares}[/<id>]` | Admin + CSRF | Audited transport CRUD |
| `POST /api/admin/users/provision-admin` | Admin + CSRF | Subsequent admin provisioning + `TransportAuditLog` |

---

## 6. Existing Journey Response Structure (Gaps Identified)

Currently `POST /api/journeys/plan` returns:
- Top level: `input_mode`, `plan_id`, `period_type`, `origin_location`, `destination_location`, `walk_routing_summary`, `recommendations` (max 4), `alternatives`, `total_candidates_evaluated`, `omitted_categories`, `limitations`.
- Per recommendation: `plan_id`, `option_index`, `recommendation_category`, `recommendation_label`, `recommendation_reason`, `also_qualifies_for`, `also_qualifies_labels`, `boarding_stop_id/name`, `alighting_stop_id/name`, `access_walk`, `egress_walk`, `transfer_walk_m/min`, `walk_status`, `walking_duration_formula`, `transit_duration_min`, `modes`, `primary_route_id`, `route_ids`, `total_duration_min`, `total_walk_m/min`, `total_wait_min`, `transfer_count`, `transfer_kind`, `transfer_stops`, `transfer_time_basis`, `total_fare_inr`, `fare_status`, `composite_score`, `heuristic_stability_indicator`, `stability_label`, `segments`.
- **`segments[]` deficiency:** Each transit edge represents **one consecutive stop-to-stop hop** (`from_stop_id → to_stop_id`), **lacking**:
  - Grouped **transit ride legs** (one `RIDE` leg per boarded route with `stops_count`, `boarding_stop`, `alighting_stop`, `intermediate_stops[]`, `leg_duration_min`, `leg_distance_m`, `headway_minutes`, `wait_min`, `schedule_window`, `route_code`, `route_name`, `operator_name`, `direction`).
  - Human-readable stop names (`from_stop_name`, `to_stop_name`) on every hop/transfer/endpoint.
  - Explicit `TRANSFER` leg objects between transit legs (`transfer_stop`, `transfer_kind`, `transfer_instruction`, `transfer_wait_min`, `transfer_walk_m`, `timing_label`).
  - Explicit commuter-friendly labels (`timing_status`, `fare_label`, `walk_label`) decoupled from raw enum/DB strings.
  - Departure/arrival estimate fields (marked `null` / unavailable when timetable lacks exact trip departure times — never invented!).
  - Clean `GET /api/history/{journey_id}` endpoint to retrieve saved journey **details** (currently `GET /api/history` returns summary rows without `segments[]` or `legs[]`, and no stop names!).

---

## 7. Existing Database Entities Relevant to Journey Planning

From `database/01_schema.sql` (live verified counts in `routify_db`):

| Table | Live Rows / Coverage | Role |
|---|---|---|
| `Users` | Auth accounts | `user_id`, `full_name`, `email`, `password_hash`, `role` (`commuter`/`admin`), RLS-enforced |
| `UserPreferences` | Per-user | 5 weights (`chk_pref_weights_sum` `0.990–1.010`), `max_walk_distance_m`, `uses_smart_card`, RLS-enforced |
| `SourceRecords` | Provenance registry | Source metadata, URLs, checksums, `data_origin`, `verification_status` |
| `TransportOperators` | `AMTS`, `AJL`, `GMRC` | Operator names & short names |
| `TransportModes` | `AMTS`, `BRTS`, `METRO` | Mode names & `fallback_speed_kmph` |
| `TransportStops` | **`3,183`** (`AMTS: 2,936`, `BRTS: 193`, `METRO: 54` with **0 coords**) | Canonical stop IDs, names, coordinates, zones, `is_interchange` |
| `TransportRoutes` | **`627`** active (`AMTS: 474`, `BRTS: 149`, `METRO: 4`) | `route_code`, `route_name`, `corridor_name`, `operational_section`, effective dates |
| `RouteStops` | **`41,731`** (`8` AMTS rows `NULL` segment time) | Ordered stop sequences, cumulative distance, scheduled segment minutes |
| `Timetables` | **`623`** (`0` Metro!) | `day_type`, `period_type`, `first_departure`, `last_departure`, `headway_minutes`, `is_estimated` |
| `FareRules` | **`108,923`** (`BRTS: 108,870 PARTIALLY_VERIFIED`, `METRO: 53 REQUIRES_REVIEW`, `AMTS: 0`) | Metric-based Decimal INR rules + smart-card discount |
| `Journeys` | User-owned (RLS) | Saved journey totals (`total_duration_min NOT NULL` — **data-integrity caveat!**) |
| `JourneySegments` | User-owned (RLS) | Ordered `WALK`/`TRANSIT` segments referencing `TransportStops` & `TransportRoutes` |
| `JourneyHistory` | User-owned (RLS) | Links users to saved journeys |
| `FavouriteRoutes` | User-owned (RLS) | `route_id`, `origin_stop_id`, `destination_stop_id`, `label_name` |
| `JourneyAnalytics` | Aggregate table | Pre-computed analytics aggregates |
| `TransportAuditLog` | Admin audit | Append-only audit trail for admin mutations |

> **Critical DB finding (`handlers.py:1299` & `1740`):** `Journeys.total_duration_min` and `total_wait_min` are `NOT NULL` in `01_schema.sql`, so saving an incomplete-timing journey currently coerces `None → Decimal("0.00")` inside `cache_entries`! The target design must either keep incomplete-duration journeys explicitly flagged when persisted or add a nullable/status column if schema evolution is approved (see §16).

---

## 8. Current Authentication and Account Architecture

- **Password hashing:** Salted PBKDF2-HMAC-SHA256 (`routify.security`), `hmac.compare_digest`.
- **Sessions:** Server-side in-memory `SessionStore` (SHA-256 digest only), `HttpOnly; SameSite=Lax; Path=/` cookie `routify_session`.
- **CSRF:** Per-session random token sent via `X-CSRF-Token`, verified on every authenticated `POST`/`PUT`/`PATCH`/`DELETE`.
- **DB RLS:** All 6 user-owned tables enforce `ENABLE` + `FORCE ROW LEVEL SECURITY` via HMAC-SHA256 backend-signed identity assertions (`v1:...`) + single-use nonce consumption (`routify_nonce_consumer`).
- **Admin provisioning:** Public registration strictly creates `commuter`. Initial admin via local seed script (`database/seed_admin.py`); subsequent admins via `POST /api/admin/users/provision-admin` with `TransportAuditLog`.
- **Known UX gap:** Session state is not reflected in the shared header (e.g., showing signed-in user name / hiding Sign in & Register when authenticated / redirecting cleanly after login).

---

## 9. Missing Backend Capabilities

| Capability | Status | Relevant Module / Function |
|---|---|---|
| Grouped vertical-timeline `legs[]` (`ACCESS_WALK`, `RIDE`, `TRANSFER`, `EGRESS_WALK`) with `stops_count` & `intermediate_stops[]` | **Missing** | New pure builder `src/routify/engine/journey_legs.py` (called from `handlers.py`) |
| Human-readable `route_code`, `route_name`, `stop_name`, `direction` on every transit & transfer leg | **Missing** | `handlers.py` already fetches `routes_by_id` and `stops_by_id` — just not projected into legs |
| Commuter-facing labels (`timing_label`, `fare_label`, `walk_label`, `stability_label`) decoupled from raw internal strings | **Missing** | `journey_legs.py` + `recommendations.py` |
| `GET /api/history/<journey_id>` returning full saved journey legs + stop/route names | **Missing** | `handlers.py` + `JourneyDAO` (reuses `get_journey_segments` + batch lookups) |
| Enriched `GET /api/history` and `GET /api/favourites` with human-readable stop names & route codes | **Partially Implemented** | `handlers.py` (`_handle_get_history`, `_handle_get_favourites`) |
| Safe handling when saving incomplete-timing journeys (`None` duration coerced to `0.00` today) | **Partially Implemented** | `handlers.py:1299, 1740` + `01_schema.sql` (`total_duration_min NOT NULL`) |
| `GET /api/auth/me` (or header session-check) so UI knows signed-in name/role without triggering `401` console error on `/profile.html` | **Missing** | `handlers.py` (optional; or handle cleanly via `GET /api/profile` with `200 { authenticated: false }`? Keep `401` on protected `/api/profile`!) |
| Exact departure/arrival timestamps per trip | **Blocked by Unavailable Source Data** | `Timetables` holds `DAILY`/`ALL_DAY` headway windows (`first_departure`, `last_departure`, `headway_minutes`), NOT exact live/stop-time departures loaded in DB |
| Splitting monolithic `handlers.py` (`2,104` lines) into clean sub-modules (optional maintainability) | **Partially Implemented** | `src/routify/api/handlers.py` |
| Cross-stop pedestrian `TransferEdges` DB table | **Blocked / Deferred** | `4` approved Phase 2 OSM paths exist (`load_validated_interchanges()`), only `AMC_1222 → AMC_235` has both endpoints in `TransportStops` |

---

## 10. Missing Frontend Capabilities

| Capability | Status | Relevant File |
|---|---|---|
| **Screen A:** Streamlined commuter search (clean origin/dest inputs, inline map modal/panel, swap, clear, current location, zero technical wording) | **Partially Implemented** | `frontend/planner.html`, `frontend/js/planner.js` |
| **Screen B:** Card-based recommendations (max 4, prominent `BEST OVERALL` card, route number badges, mode pills, duration/walk/transfers/fare, plain-English reason — replacing 8-column technical table!) | **Missing** | `frontend/planner.html`, `frontend/js/planner.js`, `frontend/css/styles.css` |
| **Screen C:** Dedicated Journey Details view with **vertical timeline** (origin → walk → boarding stop → ride leg with expandable `Ride N stops · Show intermediate stops` → transfer instruction → next leg → final walk → destination) | **Missing** | New `frontend/js/journey_view.js` + `planner.html` detail panel (or `journey.html`) |
| Hiding raw internal IDs (`AMC_2886`, `osm_valhalla_pedestrian`, `PARTIALLY_VERIFIED`, `BOARDING_HEADWAY_WAIT_ONLY`) from commuter screens | **Missing** | `frontend/js/planner.js`, `directory.js` |
| Human-readable History & Favourites cards/rows with "View timeline" / "Plan again" actions | **Partially Implemented** | `history.html`, `favourites.html`, `planner.js` |
| Consistent light-theme commuter visual system (icons/badges for Walk, AMTS, BRTS, Metro; restrained spacing/typography; zero outdated "Phase 10 preview" notices) | **Missing** | `frontend/css/styles.css`, all commuter HTML pages |
| Post-login redirect + signed-in header state (show user name + Sign out, hide Sign in/Register) | **Missing** | `frontend/js/auth.js`, `main.js` |
| Interactive route stop-sequence viewer on `routes.html` (backend `GET /api/routes?route_id=` already exists!) | **Missing** | `frontend/js/directory.js`, `frontend/routes.html` |
| `favicon.ico` (eliminates cosmetic `404` console error on `/`) | **Missing** | `frontend/` |

---

## 11. Data-Quality Limitations (Real `routify_db` & External Sources)

1. **`AMTS` fares:** `0` verified fare rules → always `UNAVAILABLE` (shown as `"Fare unavailable"`, never `₹0`).
2. **`BRTS` fares:** `108,870` `PARTIALLY_VERIFIED` rules → `PROVISIONAL` (`smart_card_discount_pct = 0.00`); never labeled verified or eligible for `CHEAPEST`.
3. **`METRO` data:** `54` stations in `TransportStops` have **`0` coordinates**, **`0` `Timetables`**, and `53` `REQUIRES_REVIEW` fare rules. Metro cannot appear in coordinate-based nearby discovery until verified coordinates are loaded, and Metro durations/fares remain `UNAVAILABLE`.
4. **GTFS segment timing gaps:** `8` AMTS `RouteStops` rows have `NULL` `scheduled_segment_minutes` (causes `TOTAL=None` on affected paths such as `AMTS 77-1 → 142-1` in J4).
5. **Timetable granularity:** `Timetables` stores `DAILY`/`ALL_DAY` headway windows (`first_departure`, `last_departure`, `headway_minutes`), **not** live arrivals or exact scheduled stop-departure times.
6. **Local OSM walking extract:** `1,049` disconnected components (arterial roads excluded); offline fallback only covers connected footway islands.
7. **Nominatim coverage gap:** `"LJ University"` / `"Lok Jagruti University"` returned `0` results in Nominatim (users can pick campus coordinates directly on the map).
8. **Ride-hailing:** Excluded per `docs/analysis/RIDE_HAILING_API_FEASIBILITY.md` (Uber § II B prohibition, Ola invite-only, Rapido no public API, Bharat Taxi no self-serve consumer API).

---

## 12. Existing Functionality That Must Be Preserved

- All `460` passing regression tests (zero weakened assertions).
- Phase 6 `JourneyPlanner`, `JourneyScorer`, `PreferenceWeights`, `calculate_walking_duration(4.5 km/h)`, and `calculate_stability_indicator()` (unchanged stability formula).
- Exact unrounded finite-duration `FASTEST` comparison (`math.isfinite`, no display-rounding winners).
- `VERIFIED` / `PROVISIONAL` / `UNAVAILABLE` fare provenance rules & exact `Decimal` arithmetic.
- Max `1` same-stop transfer on canonical shared `stop_id`s; `4` approved / `11` rejected Phase 2 OSM interchanges.
- `max_candidates=12` batched Valhalla `sources_to_targets` matrix (fixes Kalupur Railway Station barrier detours).
- Rate-limited, cached Nominatim explicit search (`no` autocomplete) + OSM ODbL attribution.
- PostgreSQL RLS, HMAC-SHA256 identity assertions, single-use nonce consumption, CSRF, PBKDF2-HMAC-SHA256, `commuter`/`admin` RBAC, `TransportAuditLog`.
- Backward compatibility of `POST /api/journeys/plan` `STOPS` mode & `alternatives[]`.
- Frozen 14-phase `roadmap.md` and Streamlit analytics dashboard (`dashboard/app.py`).

---

## 13. Security Considerations

- Zero `innerHTML` / unsafe DOM sinks (all new timeline/card components must use `createEl` / `textContent` exclusively).
- Never expose internal DB credentials, stack traces, session tokens, HMAC keys, or raw exception text.
- Preserve `HttpOnly; SameSite=Lax`, `X-CSRF-Token`, `Content-Length` `413` cap, `Origin` loopback check, and strict parameterized SQL.
- Preserve `Referrer-Policy: strict-origin-when-cross-origin` on HTML (required by OSM tiles) and `same-origin` on `/api/*`.
- Never transmit browser geolocation before user initiates planning.

---

## 14. Performance Considerations

- Location-based planning currently runs in ~`1.5–2.3 s` (dominated by 2 batched Valhalla HTTP calls + Nominatim when uncached).
- Building `legs[]` (`stops_count`, `intermediate_stops[]`, `stop_name`, `route_code`, `route_name`) uses data **already fetched in memory** (`rs_by_route`, `stops_by_id`, `routes_by_id`) — **zero additional SQL queries!**
- Caching stays bounded in memory (`Nominatim`: `256` entries, `Valhalla`: `512` entries, `SessionStore`: `10` plans/session).
- `GET /api/history` enriches stop names via **one batched** `TransportDAO.list_stops_by_ids()` call (never N+1 queries!).

---

## 15–17. Proposed Architecture, API Contracts & Component Design

- **Full architecture:** See [COMMUTER_PRODUCT_ARCHITECTURE.md](COMMUTER_PRODUCT_ARCHITECTURE.md).
- **Full API contract:** See [COMMUTER_API_CONTRACT.md](COMMUTER_API_CONTRACT.md).
- **Key additions:**
  - **Backend:** Pure builder `src/routify/engine/journey_legs.py` transforming `JourneyPlan` + `stops_by_id` + `routes_by_id` + `timetables` + `access_walk`/`egress_walk` into commuter-ready ordered `legs[]` (`ACCESS_WALK`, `RIDE`, `TRANSFER`, `EGRESS_WALK`) with collapsible `intermediate_stops[]` and plain-language labels.
  - **Frontend:** Split `planner.js` cleanly into focused ES6 modules (`planner.js`, `journey_view.js`, `history_favourites.js`, shared commuter helpers in `ui.js`) using a cohesive light-theme CSS design system (`styles.css`) — **zero new libraries or build tools**.

---

## 18–20. Dependency-Aware Vertical-Slice Implementation Plan

Each slice ships **backend + API + frontend + tests together**:

### Slice 1 — Structured Journey Legs & Commuter Labels (Backend + Contract)
- **Objective:** Produce complete vertical-timeline `legs[]` from existing in-memory routing data with zero extra SQL.
- **Backend:** Create `src/routify/engine/journey_legs.py` (`build_journey_legs()`, plain-language label helpers for timing/fare/walk/stability, `service_window` from `Timetables` without fabricating trip departure times). Wire into both `LOCATION` and `STOPS` modes in `src/routify/api/handlers.py`.
- **API:** Add `legs[]`, `summary` (commuter labels), `route_summary`, and `service_window` to each item in `recommendations[]` (keep existing fields backward-compatible).
- **DB:** None.
- **Tests:** Unit tests for direct ride (`intermediate_stops[]`, `stops_count`), 1-transfer ride (`ACCESS_WALK → RIDE → TRANSFER → RIDE → EGRESS_WALK`), incomplete timing, unavailable/provisional fares, zero raw ID leakage in commuter display labels.
- **Dependencies:** None.
- **Acceptance criteria:** Frontend can render Screen B & Screen C purely from `recommendation.legs[]` without guessing or reconstructing legs.

### Slice 2 — Light-Theme Design System & Commuter Navigation Shell
- **Objective:** Replace outdated academic preview notices and establish consistent light-theme commuter typography, mode badges (`Walk`, `AMTS`, `BRTS`, `Metro`), buttons, spacing, card tokens, and signed-in header state (plus `favicon.ico`).
- **Frontend:** Refine `frontend/css/styles.css` (light-theme only, restrained styling, zero dark mode), update shared header/nav across commuter pages, add `GET /api/auth/session` (returns `{ authenticated, user: { full_name, email, role } | null }` with HTTP `200`, eliminating signed-out `401` console noise on account pages!).
- **Backend:** Add `GET /api/auth/session` in `handlers.py`.
- **DB:** None.
- **Tests:** Template checks + Node JS tests + isolated headless Chrome check across all 10 pages (zero `404`/`401` noise on load, zero overflow).
- **Dependencies:** None (parallelizable with Slice 1).
- **Acceptance criteria:** Every page shares consistent light-theme design, clean copy (no "Phase 10 pending"), and accurate signed-in/signed-out header controls.

### Slice 3 — Screen A & Screen B: Commuter Search & Recommendations Experience
- **Objective:** Transform `planner.html` + `planner.js` into a Moovit-usability commuter search (ordinary places, map picker modal/panel, current location, swap, clear, compact stop-to-stop fallback) + clean **card-based recommendations** (max 4, prominent `BEST OVERALL`, mode pills, route badges, duration, walk, transfers, fare confidence, plain-English reason — **replacing the 8-column technical table**).
- **Frontend:** Refactor `frontend/planner.html`, `frontend/js/planner.js` (keep pure helpers exported for existing tests!).
- **Backend/API:** Consumes Slice 1 `recommendations[]` (`legs[]`, `summary`, `omitted_categories`).
- **DB:** None.
- **Tests:** Update/add JS & template tests + live headless Chrome E2E across Paldi→GU, Vastral→Maninagar, Railway Station→LD College at `1280×800`, `360×800`, `390×844`, `430×932`.
- **Dependencies:** Slices 1 & 2.
- **Acceptance criteria:** Zero giant technical table, zero raw `stop_id` or provenance enum strings visible to commuters, max 4 distinct cards, prominent best option, honest unavailable/provisional states.

### Slice 4 — Screen C: Dedicated Vertical Journey Timeline View
- **Objective:** Clicking any recommendation opens a dedicated Journey Details experience with summary bar + vertical timeline (`Origin → Walk → Boarding stop → Ride N stops [Show intermediate stops] → Transfer instruction → Next leg → Final walk → Destination`).
- **Frontend:** Create `frontend/js/journey_view.js` rendering directly from `recommendation.legs[]`, with distinct visual tracks for Walk (dashed grey/neutral), AMTS, BRTS, and Metro, keyboard-accessible expandable `intermediate_stops`, Back button, and Save/Favourite actions.
- **Backend/API:** Already supplied by Slice 1.
- **DB:** None.
- **Tests:** Node unit tests for timeline rendering + headless Chrome test verifying expand/collapse of `Ride N stops · Show intermediate stops`, 1-transfer instructions, and unavailable fare/walk labels.
- **Dependencies:** Slices 1 & 3.
- **Acceptance criteria:** Complete journey details rendered purely from backend `legs[]`, zero raw IDs or technical JSON shown, responsive on `360px` mobile.

### Slice 5 — Saved History, Favourites & Route Details Integration
- **Objective:** Make saved journeys & favourites genuinely useful for returning commuters, with human-readable stop names, route codes, "View details" timeline on saved journeys, and "Plan again" on favourites. Also wire route stop-sequence inspection on `routes.html` (reusing existing `GET /api/routes?route_id=`).
- **Backend/API:** Enrich `GET /api/history` and `GET /api/favourites` with batched `stop_name` & `route_code` lookups; add `GET /api/history/<journey_id>` returning structured `legs[]` reconstructed from `JourneyDAO.get_journey_segments()`. Fix `cache_entries` handling of incomplete duration explicitly (document/flag `duration_available=false` or nullable migration if approved — **do not** hide `0.00` as a real duration!).
- **Frontend:** Extract `frontend/js/history_favourites.js`, upgrade `history.html`, `favourites.html`, and add expandable stop-sequence panel on `routes.html`.
- **DB:** Optional minimal migration *only if* approved to allow nullable `Journeys.total_duration_min` (otherwise display `"Timing incomplete"` whenever `stability_basis` or segment `duration_min` indicates missing data).
- **Tests:** Integration tests for `GET /api/history/<id>` RLS isolation (cross-user returns `404`), enriched stop names, route detail fetch, and headless Chrome E2E of signup → login → plan → save history → view timeline → save favourite → delete → logout → admin `403`.
- **Dependencies:** Slices 1, 2, 4.
- **Acceptance criteria:** Every commuter flow works end-to-end with zero RLS regressions and zero raw DB IDs exposed as primary labels.

### Slice 6 — Full Acceptance Regression & Hardening
- **Objective:** Run complete automated test suite, JS syntax/security checks, real Ahmedabad journey matrix, mobile screenshots (`360×800`, `390×844`, `430×932`), and external-service failure matrix.
- **Tests:** Full Gravitas Python suite (`460+` + new slice tests), Node ESM checks, isolated headless Chrome full authenticated + mobile walkthrough.
- **Dependencies:** Slices 1–5.
- **Acceptance criteria:** Zero regressions, zero console errors across all 10 pages, zero horizontal overflow, Gravitas `VERDICT: PASS`.
