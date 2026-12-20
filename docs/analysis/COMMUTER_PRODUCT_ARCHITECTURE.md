# Routify — Commuter Product Architecture

**Date:** 2026-12-20  
**Target:** Usability inspired by Moovit — **light theme only**, Ahmedabad-focused, original implementation on Routify's approved stack (Python 3.13.5, PostgreSQL 18.4, psycopg 3, stdlib `http.server`, HTML5/CSS3/Bootstrap 5/Vanilla ES6, Leaflet 1.9.4). Zero forbidden frameworks, zero ORMs, zero fabricated transit data.

---

## 1. High-Level System Architecture

```mermaid
flowchart LR
  subgraph Client["Browser (Vanilla ES6 + Bootstrap 5 + Leaflet 1.9.4)"]
    A["Screen A: Journey Search<br/>(Place / Map / GPS / Swap)"]
    B["Screen B: Recommendations<br/>(Max 4 distinct cards)"]
    C["Screen C: Journey Details<br/>(Vertical timeline + expandable stops)"]
    H["Account, History & Favourites"]
  end

  subgraph API["Python stdlib ThreadingHTTPServer (127.0.0.1:8000)"]
    S["api/server.py<br/>Security headers + static files"]
    R["api/handlers.py<br/>Auth / CSRF / Dispatch"]
    SES["api/sessions.py<br/>SHA-256 sessions + cached plans"]
  end

  subgraph Engine["Pure-Python Domain Engines"]
    LOC["location.py<br/>Nominatim proxy + stop pre-filter"]
    PED["pedestrian.py<br/>Valhalla matrix + local OSM fallback"]
    PLN["planner.py + graph.py<br/>Direct + 1x same-stop transfer"]
    SCR["scoring.py + calculators.py<br/>Phase 6 scorer & 4.5 km/h walk"]
    REC["recommendations.py<br/>Exact unrounded max-4 selector"]
    LEG["journey_legs.py (Slice 1 Implemented)<br/>Structured timeline legs & labels"]
  end

  subgraph Data["PostgreSQL 18.4 + External Open Data"]
    DB[("routify_db<br/>3,183 stops · 627 routes<br/>41,731 route-stops · RLS")]
    NOM["OSM Nominatim<br/>(explicit search only)"]
    VAL["FOSSGIS Valhalla<br/>(costing=pedestrian)"]
    OSM["Local OSM Footways CSV<br/>(14,526 nodes / 1,049 comps)"]
  end

  A & B & C & H -->|Same-origin /api/*| S --> R
  R --> SES
  R --> LOC & PED & PLN & SCR & REC & LEG
  LOC --> NOM
  PED --> VAL & OSM
  R --> DB
```

---

## 2. Three Primary Commuter Experiences

### Screen A — Journey Search (`planner.html`)
- Ordinary place/address search (explicit button or Enter — **never** keystroke autocomplete, respecting Nominatim policy).
- Direct map selection with draggable Origin / Destination markers (Leaflet `1.9.4` + OSM tiles).
- Explicit-permission browser geolocation (`navigator.geolocation`), never invoked on page load, never transmitted until submit.
- Clear Swap, Edit/Replace, and Clear actions; any endpoint change immediately invalidates previous results.
- Compact secondary toggle for canonical Stop-to-stop planning.

### Screen B — Journey Recommendations (Max 4 Distinct Cards)
- Replaces the current 8-column technical table.
- Shows **at most 4** genuinely distinct route sequences (often 1–3):
  1. **Best overall** (visually prominent top card)
  2. **Fastest** (exact unrounded finite minimum complete duration only)
  3. **Cheapest** (strictly `VERIFIED` INR fares only; omitted transparently when unavailable/provisional)
  4. **Fewest transfers** (lowest `transfer_count`)
- Each card shows only commuter-useful information:
  - Total duration (or `"Timing unavailable"`), total walking distance & time, transfer count, fare + plain-English confidence (`"Fare unavailable"`, `"Estimated fare"`, `"Verified fare"`).
  - Compact mode/route summary chain (e.g., `Walk 6m → AMTS 89/3 → BRTS 4U → Walk 8m`).
  - One-sentence plain-English reason (why this card earned its category).
  - Concise headway/service-window note when supported (e.g., `"Every ~12 min · First 06:00, Last 22:30 (scheduled)"`) — **never** invented live arrival times.
- Zero raw database IDs (`AMC_2886`), zero raw internal provenance keys (`osm_valhalla_pedestrian`), zero composite-score math tables.

### Screen C — Dedicated Vertical Journey Timeline (`journey_view.js`)
- Opens cleanly when a commuter clicks any recommendation card (or a saved journey in History).
- Driven **100% by backend `legs[]`** — the frontend never guesses or reconstructs legs from raw edges.
- Ordered timeline nodes:
  1. **Origin** (user-selected place/map label)
  2. **`ACCESS_WALK`** — `"Walk 6 min (460 m)"` to boarding stop name (dashed neutral line)
  3. **`RIDE` leg** — mode badge (`AMTS` / `BRTS` / `METRO`), route code & name, boarding stop name, expandable button **`Ride 9 stops · Show intermediate stops`**, alighting stop name, leg duration, headway note
  4. **`TRANSFER`** (only when `transfer_count == 1`) — `"Transfer at <stop name> · Wait ~11 min (est.) · Same-stop transfer"`
  5. **Second `RIDE` leg** (same structure)
  6. **`EGRESS_WALK`** — `"Walk 8 min (637 m)"` to destination label
  7. **Destination** (user-selected place/map label)
- Actions: Back to recommendations, Save to history (authenticated), Save to favourites (authenticated).

---

## 3. End-to-End Request & Data Flow

1. **Location Search:** User enters text + clicks Search → `GET /api/locations/search` → rate-limited cached Nominatim call → suggestions displayed with OSM attribution.
2. **Location Resolution:** On submit, `POST /api/journeys/plan` validates finite study-area coords, pre-filters up to `12` diverse candidate stops per end (Haversine pre-filter ONLY), and calls `PedestrianRouter` (1 batched Valhalla matrix call per end; fallback to connected local OSM footway graph; otherwise explicit `UNAVAILABLE`).
3. **Transit Planning:** Bounded direct (`0`-transfer) + same-stop `1`-transfer search across eligible boarding×alighting pairs using batched PostgreSQL `ANY(%s)` queries.
4. **Scoring & Selection:** Unrounded `access_min + egress_min` added exactly once to `JourneyPlan.total_duration_min` → ranked by Phase 6 `JourneyScorer` (unchanged stability formula) → `select_recommendations()` deduplicates by `(route_ids, modes, transfer_stops)` and selects max `4` exact winners.
5. **Structured Leg Assembly:** New pure `build_journey_legs()` collapses consecutive same-route `TransitEdge` hops into a single `RIDE` leg containing `stops_count`, `boarding_stop`, `alighting_stop`, `intermediate_stops[]`, and commuter-friendly labels — using already-loaded in-memory maps (`routes_by_id`, `stops_by_id`, `timetables`).
6. **Rendering:** Screen B renders cards from `recommendations[]`. Clicking a card renders Screen C from `recommendation.legs[]`.

---

## 4. History & Favourites Integration

- **Saving history:** `POST /api/history` stays server-verified via `SessionStore.cached_plans` (clients cannot tamper with durations, fares, or scores). Stores canonical `boarding_stop_id → alighting_stop_id` endpoints to preserve PostgreSQL FK integrity.
- **Viewing history:** `GET /api/history` returns enriched human-readable stop names & route codes (single batched stop lookup). Clicking any saved item calls `GET /api/history/<journey_id>` to open the exact same vertical timeline component (`journey_view.js`).
- **Favourites:** `GET /api/favourites` returns human-readable stop names + route code + `"Plan now"` action routing directly into Screen A/B pre-populated with those stops.
- **Security:** 100% RLS-enforced via signed identity assertions + nonce consumption; cross-user `GET /api/history/<id>` or `DELETE /api/favourites/<id>` strictly returns `404`.

---

## 5. Frontend Module Structure (Target — Minimal & Build-Free)

| File | Responsibility |
|---|---|
| `frontend/js/api.js` | Same-origin, CSRF-aware HTTP wrapper (unchanged core) |
| `frontend/js/ui.js` | Safe DOM helpers (`createEl`), banners, mode/fare/timing badge helpers |
| `frontend/js/auth.js` | Login, register, profile, preferences, logout, header session state |
| `frontend/js/planner.js` | Screen A (search, Leaflet map, geolocation, swap/clear) & Screen B (recommendation cards) |
| `frontend/js/journey_view.js` *(new)* | Screen C (reusable vertical journey timeline + expandable intermediate stops) |
| `frontend/js/history_favourites.js` *(new)* | Saved history list (opens `journey_view.js`) & favourites CRUD + `"Plan now"` |
| `frontend/js/directory.js` | Stop directory + routes catalog + expandable route stop-sequence viewer |
| `frontend/js/admin.js` | Audited admin CRUD (unchanged core) |
| `frontend/js/main.js` | Page bootstrapper & session-aware header update |
| `frontend/css/styles.css` | Restrained light-theme-only design system (walk/AMTS/BRTS/Metro tokens, cards, timeline) |
