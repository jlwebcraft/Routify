# Routify — Phase 13 Verification Report

**Date:** 2026-12-20  
**Repository:** `jlwebcraft/Routify` (`main` branch)  
**Baseline Commit:** `f339b19bab26e3c1c2acff368b890f4da6e35d93`  
**Environment:** Python `3.13.5`, PostgreSQL `18.4` (`routify_db`), `psycopg[binary]==3.3.10`, `numpy==2.1.3`, `matplotlib==3.10.0`, `streamlit==1.45.1`, Node `v24.11.1` (optional dev-time JS test runner only; zero Node project dependencies).

---

## 1. Test Suite Summary (`P13-T01` & `P13-T05`)

The repository organizes the roadmap's test categories across 43 `unittest` modules (`427` baseline tests + `4` new Phase 13 validation tests = **`431` total tests**):

| Domain | Test Modules |
|---|---|
| Data validation & Phase 1–2 pipeline | `test_raw_integrity.py`, `test_gtfs_cleaning.py`, `test_metro_cleaning.py`, `test_osm_cleaning.py`, `test_interchanges.py`, `test_phase2_pipeline.py` |
| Database, DAOs, RBAC, RLS & replay protection | `test_database.py`, `test_dao_unit.py`, `test_dao_integration.py` |
| OOP models & Phase 4 foundation | `test_phase4_foundation.py`, `test_user_models.py`, `test_transport_models.py`, `test_journey_models.py` |
| 12 manual DSA structures | `test_dsa.py`, `test_hash_table.py`, `test_priority_queue.py`, `test_heaps.py`, `test_queue.py`, `test_stack.py`, `test_avl_tree.py`, `test_singly_linked_list.py`, `test_doubly_linked_list.py`, `test_circular_linked_list.py`, `test_circular_queue.py`, `test_bst.py` |
| Journey & routing engine (Phase 6) | `test_journey_graph.py`, `test_journey_calculators.py`, `test_journey_planner.py`, `test_journey_scoring.py`, `test_journey_directory.py`, `test_journey_engine.py` |
| NumPy analytics & simulator (Phase 7) | `test_numpy_analytics.py`, `test_peak_comparison.py`, `test_expenditure.py`, `test_reliability_analytics.py`, `test_analytics_integration.py` |
| Matplotlib & Streamlit (Phases 8–9) | `test_visualizations.py`, `test_dashboard_smoke.py`, `test_dashboard_integration.py` |
| Frontend HTML/CSS & ES6 (Phases 10–11) | `test_frontend_templates.py`, `test_frontend_js.py` |
| Localhost HTTP bridge & security (Phase 12) | `test_api_integration.py` |
| Phase 13 validation | `test_phase13_validation.py` |

- **Final suite command:** `python .agents/skills/gravitas/scripts/verify.py --lang python --cmd "python -m unittest discover -s tests -p test_*.py" --json`
- **Observed result:** **431 tests passed, 0 failures, `VERDICT: PASS`** (see commit verification log for exact runtime).
- **Pre-existing warnings:** Two `ResourceWarning`s for unclosed CSV file handles in `tests/test_metro_cleaning.py` (lines 15–16).

---

## 2. Security & Scope Audit (`P13-T02`)

| Check | Result |
|---|---|
| Tracked files inspected | `233` tracked files |
| `.env` tracked by Git | `False` |
| Hardcoded secrets in `src/`, `dashboard/`, `frontend/` | `0` hits |
| Forbidden runtime imports (`flask`, `fastapi`, `django`, `pymongo`, `sqlalchemy`, `motor`, `express`) | `0` hits |
| Forbidden dependencies in `requirements.txt` | None (only comment mentions `no SQLAlchemy`) |
| Excluded features (`civic issue reporting`, `community reporting`, `footpath condition monitoring`, `accessibility scoring`, `user ratings and reviews`) | `0` hits |
| `commuter_type` in `frontend/*.html` | `0` hits |
| `commuter_type` in `database/*.sql` | Comment only (`database/01_schema.sql`: `-- NO commuter_type / demographic columns.`) |
| Parameterized SQL (`execute(f"...")` audit) | All `11` occurrences interpolate strictly module-level column constants or static `%s`-parameterized `where_sql` clauses; zero user-input interpolation |
| HTTP prototype controls (`test_api_integration.py`) | Localhost bind `127.0.0.1`, `413` size cap, bad JSON `400`, cross-origin `403`, path traversal guard, `HttpOnly; SameSite=Lax` cookie, `X-CSRF-Token`, idle & absolute session expiry, logout revocation, `role='admin'` signup blocked (`403`), admin-only provisioning + `PROVISION_ADMIN` audit log, sanitized `500` errors |

---

## 3. Methodology & 6-Corridor Deterministic Verification (`P13-T03`)

### `ANALYTICS_METHODOLOGY.md` Reference Cases (verified in `test_phase13_validation.py`)
- **Metric 1 (Walk):** `450 m` at `4.5 km/h` → `6.00 min`.
- **Metric 2 (Headway wait):** `H = 8` and `12 min` → `4.0 + 6.0 = 10.0 min` (exact `H/2`, no cap).
- **Metric 3 (Duration sum):** `6.0 + 4.0 + 22.5 = 32.50 min`.
- **Metric 5 (Decimal expenditure):** `₹10.00 + ₹13.50 = ₹23.50` one-way, `₹47.00` daily, `₹1,128.00` monthly at 24 days (`VERIFIED`).
- **Metric 6 (Stats & peak delta):** `[30, 35, 40, 55]` → mean `40.0`, median `37.5`, sample std `10.801234497346435`; peak `44` vs off-peak `40` → `+4.0 min`, `+10.0%`.

### Live Ahmedabad Corridors (`routify_db`, 4-stop UP slice, query date `2025-02-01`)

| Route ID | Mode | Stops | Hand-Summed Ride (min) | Planner Ride (min) | Wait | Heuristic Stability |
|---|---|---|---|---|---|---|
| `16-1` | AMTS | `AMC_8728 → AMC_5322` | `4.0` | `4.0` | `None` | `85.00` (`fallback_all_headways_missing`) |
| `202-1` | AMTS | `AMC_275 → AMC_1260` | `6.0` | `6.0` | `None` | `85.00` (`fallback_all_headways_missing`) |
| `12U-RO` | BRTS | `AMC_186 → AMC_7` | `4.0` | `4.0` | `None` | `85.00` (`fallback_all_headways_missing`) |
| `8U-BH` | BRTS | `AMC_332 → AMC_420` | `7.0` | `7.0` | `None` | `85.00` (`fallback_all_headways_missing`) |
| `METRO_LINE_1` | METRO | `METRO_1 → METRO_4` | `7.0` | `7.0` | `None` | `85.00` (`fallback_all_headways_missing`) |
| `METRO_LINE_2` | METRO | `METRO_19 → METRO_22` | `7.0` | `7.0` | `None` | `85.00` (`fallback_all_headways_missing`) |

*Note:* Missing applicable `2025-02-01` headways stay `wait=None` (never converted to zero). Heuristic stability matches `100 - 10*(0) - 1*(20-10) - 5*(1) = 85.00`.

---

## 4. Database Row Counts, `EXPLAIN`, Rollback & Trigger Audits (`P13-T04`)

- **Live table counts (`routify_db`):** `SourceRecords=13`, `TransportOperators=3`, `TransportModes=3`, `TransportStops=3183`, `TransportRoutes=627`, `RouteStops=41731`, `Timetables=623`, `FareRules=108923`, `JourneyAnalytics=0`.
- **`EXPLAIN (FORMAT JSON)` plans:**
  - `stops_by_mode` (`BRTS`): `Bitmap Heap Scan`, `Plan Rows=193`, `Total Cost=59.19`.
  - `active_routes_by_mode` (`AMTS`): `Seq Scan`, `Plan Rows=474`, `Total Cost=20.84`.
  - `route_stops_seq` (`16-1`, `UP`): `Sort`, `Plan Rows=115`, `Total Cost=238.38`.
  - `fares_by_mode_date` (`BRTS`, `2025-02-01`, `LIMIT 10`): `Limit`, `Plan Rows=1`, `Total Cost=8.31`.
- **Transaction & trigger verification:** `SAVEPOINT` + `ROLLBACK TO SAVEPOINT` recovered cleanly from a CHECK violation; simulated admin `INSERT`/`UPDATE` on `TransportRoutes` and `FareRules` emitted `["INSERT", "UPDATE"]` entries in `TransportAuditLog` via `audit_transport_routes` and `audit_fare_rules`; outer `ROLLBACK` left zero residual rows.

---

## 5. Static Analysis & Honest Limitations

- **`py_compile`:** passed (`exit 0`).
- **`node --check`:** passed across all 7 ES6 modules (`tests/test_frontend_js.py`).
- **`ruff`:** not installed in this environment (unavailable).
- **`mypy 1.14.1`:** executed in Phase 12 on `src/routify/api` and `src/routify/db/dao/admin_dao.py`; reported strict-optional warnings across existing Phase 3–6 modules and `handlers.py` (`exit 1`).
- **Browser DevTools automation:** unavailable in this agent environment (`DevToolsActivePort` missing); Phase 10 base page loading was manually confirmed by the user, while automated console/network inspection of interactive JS/API flows was not run.
- **Deployment boundary:** HTTP bridge remains strictly a **localhost-only academic prototype** (`127.0.0.1`); public exposure is out of scope.
- **Timetable extended times:** Current PostgreSQL `Timetables` departure columns are `TIME`, so GTFS values `>= 24:00:00` are rejected with `422` rather than wrapped modulo 24h.
- **AMTS/BRTS/Metro fare provenance:** AMTS fares remain unavailable, community GTFS BRTS fares remain provisional, and Metro DB fare rules marked `REQUIRES_REVIEW` are not promoted to verified.
