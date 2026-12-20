# Routify — Academic Demonstration Guide (LJU Evaluation)

A concise walkthrough mapping Routify's implemented architecture to Lok Jagruti University (LJU) end-semester evaluation criteria.

## 1. Architecture Summary

```text
HTML5/CSS3/Bootstrap 5/ES6 (frontend/) ──HTTP/JSON (127.0.0.1:8000)──► Python stdlib http.server (src/routify/api/)
                                                                                    │
Streamlit Dashboard (dashboard/) ────────Direct Python imports──────────────────────┼──► Shared Core (models, dsa, engine, analytics, viz)
                                                                                    ▼
                                                                    PostgreSQL 18.4 (routify_db, RBAC + RLS + Triggers)
```

## 2. Evaluation Criteria Mapping

| Criterion | Authoritative Location | What to Demonstrate |
|---|---|---|
| **OOP Domain Modeling** | `src/routify/models/` (`user.py`, `transport.py`, `fare.py`, `journey.py`) | Encapsulation (`User._password_hash` private with `verify_password()`), immutable dataclasses, inheritance (`JourneySegment` → `WalkSegment` / `TransitSegment`), exact `Decimal` validation |
| **DSA — Category A (Engine-Integrated, 7)** | `src/routify/dsa/` + `src/routify/engine/` | `HashTable` (`TransitGraph` indexes), `PriorityQueue` / `MinHeap` / `MaxHeap` (`JourneyPlanner` top-K & `JourneyScorer` ranking), `Queue` / `Stack` (BFS/path reconstruction), `AVLTree` (`StopDirectory` sorted O(log n) lookup) |
| **DSA — Category B (Educational Demos, 5)** | `src/routify/dsa/` + Streamlit *Scenarios & DSA* view | `SinglyLinkedList`, `DoublyLinkedList`, `CircularLinkedList`, `CircularQueue`, `BinarySearchTree` — tested and demonstrated without forcing them into transit logic |
| **Normalized SQL & ACID** | `database/01_schema.sql` – `08_trusted_nonce_consumer.sql` | 16 normalized 3NF/BCNF tables, views, stored procedures (`sp_record_journey_with_segments`, `sp_save_favourite_route`), `fn_calculate_fare`, triggers (`audit_transport_routes`, `audit_fare_rules`), `SAVEPOINT`/rollback, 5 least-privilege DB logins, forced RLS + HMAC-SHA256 replay-protected identity assertions |
| **NumPy, Matplotlib & Streamlit** | `src/routify/analytics/`, `src/routify/viz/charts.py`, `dashboard/app.py` | Strict separation of `measured`, `scheduled`, `headway_estimated`, and `synthetic` series; `ddof=1` std dev & `method="linear"` percentiles; `Decimal` expenditure; Heuristic Stability Indicator; deterministic what-if simulator |
| **Frontend & HTTP Bridge** | `frontend/`, `src/routify/api/` | Responsive Bootstrap 5 + native ES6 modules (zero React/Node/jQuery), safe DOM (`textContent`), in-memory CSRF, `HttpOnly; SameSite=Lax` cookie, `413` body cap, sanitized errors |

## 3. Suggested 5-Minute Live Demo Script

1. **Database & Security (`1 min`):** Show table counts (`3,183` stops, `627` routes, `41,731` route-stops, `108,923` fare rules) and `tests/test_phase13_validation.py` rollback/trigger audit verification.
2. **Journey Engine & Analytical Honesty (`1 min`):** Run `python -m routify.api.server`, open `http://127.0.0.1:8000/planner.html`, filter stops, and show a route comparison highlighting `fare_status` (`UNAVAILABLE` never becomes `₹0`) and the **Heuristic Journey Stability Indicator (Estimated — Not Live Reliability)**.
3. **Auth, RBAC & Admin Audit (`1 min`):** Register a commuter account (`role` always `commuter`), try accessing admin operations (`403`), sign in as seeded admin, and inspect `TransportAuditLog`.
4. **Analytics Dashboard (`1.5 min`):** Run `streamlit run dashboard/app.py`, walk through Overview KPIs, Matplotlib chart gallery, `Decimal` monthly expenditure, and the Scenarios & DSA tab.
5. **Verification Gate (`0.5 min`):** Show `docs/testing/VERIFICATION_REPORT.md` and run `python -m unittest tests.test_phase13_validation -v` (`VERDICT: PASS`, `431` total tests passing).

## 4. Key Academic Honesty Talking Points

- **No fabricated data:** AMTS fares remain unavailable; community GTFS BRTS fares stay provisional; Metro DB rules requiring review are never promoted to verified.
- **No ML theater:** No historical GPS/AVL delay dataset exists, so Routify uses deterministic analytics and explicitly labels heuristic stability as estimated (not empirical reliability).
- **No inferred pedestrian edges:** Haversine proximity identifies nearby *candidates* only; routing traverses explicit recorded edges.
- **Prototype boundary:** `http.server` bound to `127.0.0.1` is an academic localhost prototype, never a public production deployment.
