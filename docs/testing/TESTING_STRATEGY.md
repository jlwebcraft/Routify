# Testing & Verification Strategy — Routify

**Verification Standard:** Governed by the installed Gravitas framework ([SKILL.md](../../.agents/skills/gravitas/SKILL.md) and [verification.md](../../.agents/skills/gravitas/references/verification.md)).  
**Core Rule:** No criterion is marked complete without observed passing output from an executable test or deterministic validator run after the final edit.

---

## 1. Testing Layers

### Layer 1: Data Validation Tests (Phase 2)
- Verify coordinate bounding-box checks reject out-of-city points.
- Verify route-stop sequences are strictly contiguous (`1..N`) with non-decreasing cumulative distances.
- Verify `source_records.csv` provenance links and `effective_from`/`effective_to` date invariants across routes, timetables, and fare revisions.
- Verify zero mixing between `data/processed/` and `data/synthetic/` (`data_origin` invariants).

### Layer 2: Database & SQL Integration Tests (Phase 3)
- Verify DDL creation cleanly builds all normalized tables (including `SourceRecords`, `TransportAuditLog`, and `Users` without any `commuter_type` column).
- Test negative constraints: invalid mode IDs, negative fares, duplicate emails, out-of-range coordinates, and invalid effective-date ranges must fail with DB constraint errors.
- Test `COMMIT`, `ROLLBACK`, and `SAVEPOINT` transaction behavior (verify partial multi-segment insert rolls back cleanly on failure).
- Verify `TransportAuditLog` triggers record `INSERT`/`UPDATE`/`DELETE` events on `TransportRoutes` and `FareRules`, and audit entries record admin-account provisioning.

### Layer 3: Python OOP & Data Structures Unit Tests (Phases 4–5)
- **OOP Tests:** Inheritance, encapsulation, validation errors on invalid `Stop`/`Route`/`Journey` instantiation, polymorphic fare calculation, and verification that `User` models contain `role` (`commuter`/`admin`) without demographic `commuter_type`.
- **12 Manual Data Structures Tests (`tests/test_dsa.py`):**
  Every structure across **Category A (Journey Engine Integrated)** (`HashTable`, `PriorityQueue`, `MinHeap`, `MaxHeap`, `Queue`, `Stack`, `AVLTree`) and **Category B (Interactive Educational Demonstrations)** (`SinglyLinkedList`, `DoublyLinkedList`, `CircularLinkedList`, `CircularQueue`, `BinarySearchTree`) tested for:
  - Empty-structure edge cases (underflow exceptions / `None` returns)
  - Insertion, deletion, search, and traversal order invariants
  - `AVLTree` self-balancing rotations (`LL`, `RR`, `LR`, `RL`) and balance factor `|bf| <= 1`
  - Heap ordering property after repeated push/pop
  - `HashTable` collision handling & dynamic resizing
  - Verification that Category A structures integrate cleanly into the journey engine and Category B structures run cleanly in the educational demonstration interface.

### Layer 4: Journey Engine, NumPy Analytics & Matplotlib Tests (Phases 6–8)
- Deterministic calculation tests matching every reproducible test case in [ANALYTICS_METHODOLOGY.md](../analytics/ANALYTICS_METHODOLOGY.md):
  - Walk time, wait time (`H / 2`), transfer count, fare slabs, smart-card discount, monthly expenditure, `Heuristic Journey Stability Indicator` (both all-headways-known and all-headways-unavailable fallback cases), and composite scoring.
  - Zero-transfer single-mode vs. multimodal transfer journey comparison.
  - Verification that no mode receives an arbitrary pre-assigned static reliability advantage and that no indicator claims to predict live delays.
- NumPy statistical tests: mean, median, std-dev, peak/off-peak delta, handling `n = 1` edge cases, missing-value flags without `NaN` propagation, and strict separation of `measured`, `scheduled`, `headway_estimated`, and `synthetic` vectors.
- Matplotlib smoke tests: verify chart functions return valid `Figure` objects with explicit series/provenance labels (never blending synthetic and scheduled series unlabeled) and save non-empty PNG output.

### Layer 5: HTTP Prototype Security, Frontend & Streamlit Tests (Phases 9–13)

- **Phase 10 Static Template Tests (`tests/test_frontend_templates.py`):**
  - Confirm all ten approved HTML pages and the shared stylesheet exist.
  - Parse each page for balanced structural tags, one primary heading, semantic landmarks, responsive viewport metadata, existing local links, unique IDs, and labels connected to controls.
  - Verify registration/profile/planner/admin fields against the approved account and transport contracts, including provenance and GTFS extended service-day text inputs.
  - Verify the shared CSS includes tablet/mobile breakpoints, keyboard focus styling and reduced-motion handling.
  - Audit for prohibited frameworks, excluded features and demographic account categories.
  - Visually inspect representative pages at desktop and mobile widths when a browser runtime is available; unavailable browser access must be reported and must not be claimed as a visual pass.
- **Phase 11 Vanilla ES6 Module Tests (`tests/test_frontend_js.py`):**
  - Confirm all seven ES6 modules exist under `frontend/js/` with zero `package.json` or `node_modules` artifacts.
  - Verify relative ES6 imports resolve, with zero third-party JS frameworks, zero unsafe DOM sinks (`innerHTML`, `eval`, etc.), zero `localStorage`/`sessionStorage` token storage, and zero fabricated transit datasets.
  - Run `node --check` syntax verification and executable ESM assertions against `api.js`, `auth.js`, `planner.js`, `directory.js`, and `admin.js` (when a local `node` binary is present; zero Node runtime dependency).
- **HTTP Prototype Security Tests (`tests/test_api_integration.py`):**
  - Default bind address verified as `127.0.0.1` (localhost-only).
  - Oversized payloads exceeding configured `Content-Length` limit rejected with `413 Payload Too Large`.
  - Unauthenticated requests return `401`, non-admin access to `/api/admin/*` returns `403`, expired sessions rejected cleanly.
  - **Account Provisioning Security Tests:**
    - Public `/api/auth/register` with `role: "admin"` (or any non-commuter `role`) in payload must either reject with `400`/`403` or ignore the supplied field and strictly create a `commuter` account (`role == 'commuter'` asserted in DB).
    - Verify no public admin-registration endpoint exists.
    - Unauthenticated or `commuter`-role requests to the subsequent-admin provisioning endpoint return `401`/`403`.
    - Authenticated `admin` provisioning of another admin succeeds server-side and writes a `PROVISION_ADMIN` audit record to `TransportAuditLog`.
  - CSRF protection (`SameSite` cookie + CSRF header/token validation) verified on state-changing `POST`/`PUT`/`DELETE` endpoints.
  - Safe error handling verified (no Python stack traces leaked in HTTP error responses); parameterized SQL verified against injection payloads.
- **Frontend ES6 & Streamlit Tests:**
  - Verify registration/profile forms contain no `commuter_type` demographic dropdowns.
  - Verify `origin != destination` validation and zero excluded features across HTML/JS/Streamlit views.
  - Verify Streamlit headless import and scenario callback execution.

---

## 2. Verification Rules & Anti-Theater Guardrails

- **No Test Theater:** Every test must assert meaningful behavior and be capable of failing when logic is broken.
- **Environment & Security Checks:**
  - Verify `.env` and credentials are never tracked by Git (`git status`, `git diff`).
  - Verify no unapproved dependencies (`react`, `flask`, `fastapi`, `express`, `mongodb`, etc.) exist in `requirements.txt` or source imports.
- **Regression Discipline:** Record baseline pass counts before edits; after edits, full relevant suite must pass with `0` skipped/relaxed assertions before claiming `VERDICT: PASS`.
- **Location-Based Routing & Recommendation Tests (`tests/test_location_routing.py`):**
  - Coordinate validation (valid, `NaN`/`Inf`/`bool`/string/missing, out-of-study-area, identical points), mode-diverse nearby candidate discovery, Nominatim caching/rate-limiting/`503` handling.
  - Pedestrian routing (Valhalla matrix with exact `4.5 km/h` duration, offline local OSM fallback, explicit `UNAVAILABLE` never `0 m` or Haversine, strict `4` eligible / `11` rejected Phase 2 interchange enforcement).
  - Recommendation selection (`BEST_OVERALL`, `FASTEST`, `CHEAPEST`, `FEWEST_TRANSFERS`), superficial adjacent-stop deduplication, `VERIFIED`-only fare policy, complete-timing-only `FASTEST`, and access/egress walk inclusion.
