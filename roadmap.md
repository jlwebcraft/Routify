# Routify — Master Development Roadmap

**Project:** Routify — Ahmedabad Multimodal Public Transport Journey Intelligence Platform  
**Institution:** Lok Jagruti University (LJU) — End-Semester Academic Project  
**Repository:** https://github.com/jlwebcraft/routify (`main` branch)  
**Single Source of Truth:** All implementation phases, tasks, deliverables, verification gates, and engineering standards are governed by this roadmap.

---

## Core Project Rules & Engineering Standards

### Approved Technologies
- **Frontend:** HTML5, CSS3, Bootstrap 5, Vanilla JavaScript ES6
- **Python:** Python 3, NumPy, Matplotlib, Streamlit, Python Standard Library (including `http.server` JSON bridge)
- **Database:** PostgreSQL or MySQL (final engine verified in Phase 3)
- **Prohibited Stack:** React, Next.js, Node.js, Express, Flask, FastAPI, MongoDB, or undocumented frameworks

### Excluded Scope (Must Never Be Added)
- Civic issue reporting, community reporting, footpath condition monitoring, pedestrian accessibility scoring, accessibility intelligence, community feedback, user ratings/reviews, footpath improvement simulations, accessibility improvement simulations.

### Engineering Standards
- Modular code with clear separation of responsibilities and meaningful naming conventions.
- Strict input validation and explicit exception handling across all layers.
- Unit testing, integration testing, and data validation before marking any task complete.
- Environment variables managed via `.env` (never committed); `.env.example` committed with placeholders only.
- No hardcoded credentials, API keys, or fabricated claims about live transit performance.
- Git workflow: commit on `main` (unless a phase explicitly requires otherwise), never force-push, never overwrite remote commits, keep working tree clean after each verified milestone.

---

## Phase 0 — Project Foundation

- **Objective:** Initialize Gravitas governance, establish the Git repository and remote on `main`, conduct initial Ahmedabad transit data-source research, and produce all foundational architecture, data, database, analytics, and testing planning documents without starting application code.
- **Prerequisites:** Local workspace `C:\Programming\SEM3\Routify` with Gravitas skill installed (`.agents/skills/gravitas/`).

### Tasks
- [x] `P00-T01`: Read complete Gravitas skill documentation (`SKILL.md`, `task-contract.md`, `verification.md`, `reconnaissance.md`, `PROMPT-TEMPLATE.md`, `anti-rationalization.md`, `recovery.md`, `reasoning.md`) and run `doctor.py` + `detect_project.py`.
- [x] `P00-T02`: Inspect workspace state, verify remote repository reachability (`https://github.com/jlwebcraft/routify.git`), initialize Git on branch `main`, and configure `origin`.
- [x] `P00-T03`: Create `.gitignore` excluding Python virtual environments, `__pycache__`, `.env`, credentials, temporary files, generated caches, `.gravitas/`, and large raw/external dataset binaries.
- [x] `P00-T04`: Conduct genuine web and reachability research on AMTS, BRTS/Janmarg, Ahmedabad Metro (GMRC), OpenStreetMap (Overpass/Geofabrik/PTNA), OGD (`data.gov.in`), IUDX, and academic mobility sources.
- [x] `P00-T05`: Create `docs/PROJECT_OVERVIEW.md`, `docs/TECH_STACK.md`, and `docs/ARCHITECTURE.md` enforcing approved stack and explicit exclusions.
- [x] `P00-T06`: Create `docs/data/DATA_SOURCE_REGISTER.md`, `docs/data/DATA_ACQUISITION_PLAN.md`, `docs/data/DATA_PROCESSING_PLAN.md`, and `docs/data/DATA_DICTIONARY.md`.
- [x] `P00-T07`: Create `docs/database/DB_DESIGN_PLAN.md`, `docs/analytics/ANALYTICS_METHODOLOGY.md`, and `docs/testing/TESTING_STRATEGY.md`.
- [x] `P00-T08`: Create `README.md` and `roadmap.md` covering Phases 0–14 with unique task identifiers, verification gates, and completion criteria.
- [x] `P00-T09`: Verify all 13 documentation/configuration files exist, contain zero excluded features or unapproved stack items, and have unique `PXX-TXX` task IDs.
- [x] `P00-T10`: Verify Git configuration (`main` branch, `origin` URL), confirm no credentials are staged, and prepare the verified Phase 0 commit for `origin/main`.

### Expected Files & Deliverables
- `.gitignore`, `README.md`, `roadmap.md`
- `docs/PROJECT_OVERVIEW.md`, `docs/TECH_STACK.md`, `docs/ARCHITECTURE.md`
- `docs/data/DATA_SOURCE_REGISTER.md`, `docs/data/DATA_ACQUISITION_PLAN.md`, `docs/data/DATA_PROCESSING_PLAN.md`, `docs/data/DATA_DICTIONARY.md`
- `docs/database/DB_DESIGN_PLAN.md`, `docs/analytics/ANALYTICS_METHODOLOGY.md`, `docs/testing/TESTING_STRATEGY.md`

### Verification Criteria
- Gravitas `doctor.py` executed and reported.
- `git branch --show-current` returns `main`; `git remote -v` points to `https://github.com/jlwebcraft/routify.git`.
- Automated file, phase, unique-ID, and scope-exclusion checks pass on `roadmap.md` and `docs/`.

### Completion Conditions
All `P00-T01` through `P00-T10` checkboxes verified `[x]`, initial commit pushed to `origin/main`, and `git status` clean.

---

## Phase 1 — Data Research and Acquisition

- **Objective:** Audit and acquire verified public, open-geographical, and manually transcribed Ahmedabad public transport datasets for AMTS, BRTS, and Ahmedabad Metro in accordance with `docs/data/DATA_ACQUISITION_PLAN.md`.
- **Prerequisites:** Phase 0 complete.

### Acquisition Instructions
Follow strict collection priority: (1) official downloadable datasets, (2) verified official APIs, (3) OpenStreetMap (Overpass / Geofabrik `.osm.pbf` under ODbL v1.0), (4) audited community GTFS (`mdb-3131` / `croyla/amd-gtfs`), (5) manual transcription/field verification, (6) synthetic demonstration data (Phase 2 only). Never perform unauthorized scraping or bypass protections.

### Tasks
- [ ] `P01-T01`: Create `data/raw/`, `data/external/`, `data/processed/`, `data/synthetic/`, and `data/exports/` directories with `.gitkeep` placeholders and `data/external/ATTRIBUTION.md` (ODbL v1.0).
- [ ] `P01-T02`: Audit Mobility Database feed `mdb-3131` and `croyla/amd-gtfs` for license terms, freshness date, AMTS/BRTS route count, stop coordinates, and fare metadata; log findings in `docs/data/PHASE1_AUDIT_LOG.md`.
- [ ] `P01-T03`: Verify BRTS (`ahmedabadbrts.org`) corridors, major stations, operational timings, and distance/zone fare slabs against `mdb-3131`.
- [ ] `P01-T04`: Inspect AMTS official portal (`amts.co.in` / `amdavadone.in`) from a standard browser to verify fare slabs, concession rules, and trunk route listings; document any portal availability limitations.
- [ ] `P01-T05`: Transcribe official Ahmedabad Metro (`gujaratmetrorail.com`) Blue Line, Red Line, and Gandhinagar/GIFT City corridor stations, sequences, timings, headway bands, and fare slabs (`₹5`–`₹40`, NCMC 10% discount) into `data/raw/manual/metro_manual_baseline.csv`.
- [ ] `P01-T06`: Acquire OpenStreetMap geographical data for Ahmedabad–Gandhinagar (`lat 22.88–23.30, lon 72.40–72.75`) via verified Overpass `GET` query or Geofabrik India/Western Zone `.osm.pbf` extract clipped locally; extract bus stops, BRTS platforms, Metro stations, and road/footpath context into `data/external/`.
- [ ] `P01-T07`: Check OGD (`data.gov.in`) and IUDX (`iudx.org.in`) catalogs for any usable Ahmedabad transit reference datasets and update `DATA_SOURCE_REGISTER.md` statuses (`VERIFIED_AVAILABLE` / `UNAVAILABLE`).
- [ ] `P01-T08`: Conduct manual field/map verification of 10–15 key multimodal transfer hubs (e.g., Kalupur, Ranip, Vadaj, Paldi/APMC, Thaltej, Vastral, Motera, Iskcon, Nehrunagar, Maninagar) and record verified interchange walking distances in `data/raw/manual/interchange_hubs.csv`.
- [ ] `P01-T09`: Generate SHA-256 provenance manifest (`data/MANIFEST.json`) documenting exact source, URL, collection date, and license for every raw/external file.

### Expected Files & Deliverables
- `data/raw/manual/metro_manual_baseline.csv`, `data/raw/manual/interchange_hubs.csv`
- `data/external/ATTRIBUTION.md`, clipped Ahmedabad OSM transit stops extract
- `docs/data/PHASE1_AUDIT_LOG.md`, updated `docs/data/DATA_SOURCE_REGISTER.md`, `data/MANIFEST.json`

### Verification Criteria
- Every acquired dataset has an entry in `data/MANIFEST.json` with SHA-256 checksum and valid license note.
- Metro baseline covers all active corridors and official fare slabs verified against `gujaratmetrorail.com`.
- No large `.osm.pbf` or `.zip` raw archives tracked by Git (`git status` clean of ignored raw binaries).

### Completion Conditions
All `P01-T01` through `P01-T09` verified and audited without unauthorized scraping.

---

## Phase 2 — Data Cleaning and Preparation

- **Objective:** Transform raw and external transit data into validated, normalized CSVs in `data/processed/`, enforce strict schema and coordinate rules from `DATA_DICTIONARY.md`, and generate reproducible synthetic demonstration datasets in `data/synthetic/`.
- **Prerequisites:** Phase 1 complete.

### Processing Instructions
Preserve `data/raw/` immutably. Reject invalid coordinates outside Ahmedabad–Gandhinagar bounds (`22.85–23.35 N, 72.35–72.80 E`) to a quarantine log. Enforce contiguous `stop_sequence` (`1..N`), non-decreasing cumulative distances, explicit `is_estimated` flags for imputed headways, and `data_origin = 'synthetic'` for all generated demonstration logs.

### Tasks
- [ ] `P02-T01`: Implement `src/routify/pipeline/clean_stops.py` to normalize AMTS, BRTS, and Metro stop IDs, names, mode codes, and interchange flags.
- [ ] `P02-T02`: Implement coordinate bounds validation and same-mode spatial near-duplicate detection (`< 30 m`) with quarantine logging to `data/exports/quarantine_stops.csv`.
- [ ] `P02-T03`: Implement `src/routify/pipeline/clean_routes.py` to build canonical `transport_operators.csv`, `transport_modes.csv`, `transport_routes.csv`, and contiguous `route_stops.csv`.
- [ ] `P02-T04`: Implement `src/routify/pipeline/clean_schedules_fares.py` to produce `timetables.csv` (marking missing headways with `is_estimated=true`) and `fare_rules.csv` across AMTS, BRTS, and Metro.
- [ ] `P02-T05`: Implement `src/routify/pipeline/build_transfers.py` to compute multimodal `nearby_transfers.csv` within configurable walk radii (`<= 800 m`) using OSM/manual distances or Haversine with `1.25` circuity factor.
- [ ] `P02-T06`: Implement `src/routify/pipeline/generate_synthetic.py` using a fixed RNG seed (`42`) to generate `synthetic_users.csv`, `synthetic_journey_history.csv`, and `scenario_presets.csv` in `data/synthetic/` strictly tagged `data_origin='synthetic'`.
- [ ] `P02-T07`: Implement automated dataset validation script (`tests/test_data_validation.py`) verifying every rule in `DATA_DICTIONARY.md` and generating `data/processed/metadata.json`.

### Expected Files & Deliverables
- `src/routify/pipeline/*.py`
- `data/processed/*.csv` + `data/processed/metadata.json`
- `data/synthetic/*.csv`
- `tests/test_data_validation.py`

### Verification Criteria
- `python -m unittest tests/test_data_validation.py` passes 100% of schema, FK, coordinate, sequence, and provenance-isolation assertions.
- Zero `NaN` or out-of-bounds coordinates in `data/processed/transport_stops.csv`.

### Completion Conditions
All `P02-T01` through `P02-T07` verified and passing automated data validation tests.

---

## Phase 3 — Database Design and Implementation

- **Objective:** Select and verify the local relational DBMS (PostgreSQL or MySQL), design the normalized BCNF/3NF schema, implement constraints, views, stored procedures, functions, triggers, ACID transactions, indexes, RBAC roles, and load `data/processed/` cleanly.
- **Prerequisites:** Phase 2 complete.

### Tasks
- [ ] `P03-T01`: Verify local PostgreSQL / MySQL installation, lock the DBMS choice in `docs/TECH_STACK.md` and `.env.example`, and pin the minimal Python DB-API driver in `requirements.txt`.
- [ ] `P03-T02`: Author formal ER diagram, functional dependency analysis, and 1NF -> 2NF -> 3NF -> BCNF decomposition documentation in `docs/database/NORMALIZATION_PROOF.md`.
- [ ] `P03-T03`: Write DDL script `database/01_schema.sql` creating all 15 normalized tables (`Users`, `UserPreferences`, `TransportOperators`, `TransportModes`, `TransportStops`, `TransportRoutes`, `RouteStops`, `Timetables`, `FareRules`, `Journeys`, `JourneySegments`, `JourneyHistory`, `FavouriteRoutes`, `JourneyAnalytics`, `TransportAuditLog`) with PKs, FKs, UNIQUE, NOT NULL, and CHECK constraints.
- [ ] `P03-T04`: Write `database/02_views_and_indexes.sql` implementing analytical views (`vw_route_summary`, `vw_multimodal_interchanges`, `vw_user_monthly_expenditure`, `vw_peak_vs_offpeak_metrics`) and composite B-Tree indexes with `EXPLAIN` benchmarks.
- [ ] `P03-T05`: Write `database/03_procedures_functions_triggers.sql` implementing stored procedures (`sp_record_journey_with_segments`, `sp_save_favourite_route`), fare calculation function (`fn_calculate_fare`), and audit triggers on `TransportRoutes` and `FareRules`.
- [ ] `P03-T06`: Write `database/04_rbac_and_transactions.sql` configuring least-privilege roles (`routify_commuter_role`, `routify_admin_role`, `routify_analytics_ro`) and demonstrating ACID `COMMIT`, `ROLLBACK`, and `SAVEPOINT` workflows.
- [ ] `P03-T07`: Implement `src/routify/db/loader.py` to load `data/processed/` and `data/synthetic/` using parameterized queries inside explicit transactions.
- [ ] `P03-T08`: Write and run `tests/test_database.py` verifying DDL, negative constraint rejections, CRUD, joins, subqueries, views, procedures, functions, triggers, and transaction rollback.

### Expected Files & Deliverables
- `database/01_schema.sql`, `database/02_views_and_indexes.sql`, `database/03_procedures_functions_triggers.sql`, `database/04_rbac_and_transactions.sql`
- `docs/database/NORMALIZATION_PROOF.md`, `src/routify/db/connection.py`, `src/routify/db/loader.py`
- `.env.example`, `requirements.txt`, `tests/test_database.py`

### Verification Criteria
- All SQL scripts execute cleanly against a fresh database with zero errors.
- `tests/test_database.py` passes constraint, trigger audit-log, stored-procedure, and rollback assertions.
- Zero credentials committed to Git.

### Completion Conditions
All `P03-T01` through `P03-T08` verified against live local PostgreSQL/MySQL instance.

---

## Phase 4 — Python Foundation and OOP

- **Objective:** Build the Python package structure, configuration/logging/security utilities, database access objects (DAOs), and object-oriented domain entity hierarchy with clean encapsulation, inheritance, and polymorphism.
- **Prerequisites:** Phase 3 complete.

### Tasks
- [ ] `P04-T01`: Initialize `src/routify/` package layout (`config.py`, `exceptions.py`, `security.py`, `models/`, `db/`).
- [ ] `P04-T02`: Implement environment-based configuration loader (`config.py`) and PBKDF2-HMAC-SHA256 password hashing + constant-time verification (`security.py`) using Python standard library.
- [ ] `P04-T03`: Implement `User`, `CommuterProfile`, `AdminUser`, and `UserPreferences` OOP classes with input validation and role encapsulation.
- [ ] `P04-T04`: Implement `TransportOperator`, `TransportMode`, `TransportStop`, `TransportRoute`, `Timetable`, and `FareRule` OOP classes with polymorphic fare calculation methods per mode.
- [ ] `P04-T05`: Implement `JourneySegment` (`WalkSegment`, `TransitSegment`) and `Journey` aggregate domain models.
- [ ] `P04-T06`: Implement parameterized DAO classes (`UserDAO`, `TransportDAO`, `JourneyDAO`, `AdminDAO`) with explicit transaction context managers (`COMMIT`/`ROLLBACK`).
- [ ] `P04-T07`: Write and execute `tests/test_oop_models.py` covering validation failures, inheritance/polymorphism, password hashing, and DAO round-trips.

### Expected Files & Deliverables
- `src/routify/config.py`, `src/routify/exceptions.py`, `src/routify/security.py`
- `src/routify/models/*.py`, `src/routify/db/dao.py`
- `tests/test_oop_models.py`

### Verification Criteria
- `tests/test_oop_models.py` passes with 100% pass rate and explicit negative-validation tests.

### Completion Conditions
All `P04-T01` through `P04-T07` verified.

---

## Phase 5 — Python Data Structures

- **Objective:** Manually implement all 12 required Python data structures from scratch (no wrapper shortcuts around built-in `deque`/`heapq`/`dict` claiming manual implementation), document time complexities, verify with unit tests, and bind each to a concrete Routify domain application.
- **Prerequisites:** Phase 4 complete.

### Tasks
- [ ] `P05-T01`: Implement `Stack` (`src/routify/dsa/stack.py`) — Routify application: journey-builder route backtracking / undo comparison history.
- [ ] `P05-T02`: Implement `Queue` (`src/routify/dsa/queue.py`) — Routify application: BFS unweighted hop-minimal stop traversal.
- [ ] `P05-T03`: Implement `CircularQueue` (`src/routify/dsa/circular_queue.py`) — Routify application: cyclic timetable headway departure rotation buffer.
- [ ] `P05-T04`: Implement `PriorityQueue` (`src/routify/dsa/priority_queue.py`) — Routify application: Dijkstra / weighted multimodal journey ranking queue.
- [ ] `P05-T05`: Implement `SinglyLinkedList` (`src/routify/dsa/singly_linked_list.py`) — Routify application: unidirectional ordered route stop sequence chain.
- [ ] `P05-T06`: Implement `DoublyLinkedList` (`src/routify/dsa/doubly_linked_list.py`) — Routify application: bidirectional `UP`/`DOWN` corridor station navigation.
- [ ] `P05-T07`: Implement `CircularLinkedList` (`src/routify/dsa/circular_linked_list.py`) — Routify application: circular BRTS ring-route station loop traversal.
- [ ] `P05-T08`: Implement `BinarySearchTree` (`src/routify/dsa/bst.py`) — Routify application: alphabetical stop directory indexing and range lookup.
- [ ] `P05-T09`: Implement self-balancing `AVLTree` (`src/routify/dsa/avl_tree.py`) with `LL`/`RR`/`LR`/`RL` rotations — Routify application: balanced fare-slab / stop-score indexing with guaranteed $O(\log n)$ lookup.
- [ ] `P05-T10`: Implement `MinHeap` and `MaxHeap` (`src/routify/dsa/heaps.py`) — Routify application: top-$k$ fastest/cheapest routes (`MinHeap`) and top-$k$ highest-reliability routes (`MaxHeap`).
- [ ] `P05-T11`: Implement `HashTable` (`src/routify/dsa/hash_table.py`) with collision handling & dynamic resizing — Routify application: $O(1)$ average stop/route ID lookup cache.
- [ ] `P05-T12`: Implement custom searching & sorting algorithms (`binary_search`, `merge_sort`, `quick_sort`) in `src/routify/dsa/algorithms.py` and document Big-O time/space complexity in `docs/DSA_COMPLEXITY_ANALYSIS.md`.
- [ ] `P05-T13`: Write and run comprehensive unit tests (`tests/test_dsa.py`) covering insertion, deletion, search, traversal, edge cases, invariants, and Routify domain integration for all 12 structures.

### Expected Files & Deliverables
- `src/routify/dsa/*.py` (12 structures + search/sort algorithms)
- `docs/DSA_COMPLEXITY_ANALYSIS.md`
- `tests/test_dsa.py`

### Verification Criteria
- `tests/test_dsa.py` passes all edge-case, AVL balance, heap invariant, and hash-collision tests.
- Zero reliance on built-in `collections.deque`, `heapq`, or `queue.PriorityQueue` inside manual DSA modules.

### Completion Conditions
All `P05-T01` through `P05-T13` verified.

---

## Phase 6 — Transportation Journey Engine

- **Objective:** Build the deterministic multimodal routing, stop-directory, nearby-connection, fare, duration, waiting-time, transfer-counting, and weighted recommendation engine across AMTS, BRTS, and Ahmedabad Metro.
- **Prerequisites:** Phases 4 and 5 complete.

### Tasks
- [ ] `P06-T01`: Implement `src/routify/engine/graph.py` constructing the multimodal transit graph (in-vehicle edges + `nearby_transfers` walking edges) using Phase 5 custom `HashTable` and `PriorityQueue`/`MinHeap`.
- [ ] `P06-T02`: Implement `src/routify/engine/calculators.py` for deterministic walking distance & duration ($4.5\text{ km/h}$ default), headway waiting time ($H/2$), transfer count, and mode-specific fare calculation (including Smart Card / NCMC discount).
- [ ] `P06-T03`: Implement `src/routify/engine/planner.py` to generate top-$k$ distinct single-mode (AMTS-only, BRTS-only, Metro-only) and multimodal route alternatives between any origin and destination stop.
- [ ] `P06-T04`: Implement `src/routify/engine/scoring.py` for configurable preference-weighted route normalization, reliability indexing, and recommendation ranking.
- [ ] `P06-T05`: Implement `src/routify/engine/directory.py` for stop directory search, route-info lookup (AMTS/BRTS/Metro), and nearby multimodal connections within configurable radius.
- [ ] `P06-T06`: Write and execute `tests/test_journey_engine.py` with hand-verified Ahmedabad corridor fixtures (e.g., Sarkhej/LJU -> Thaltej/Kalupur/Ranip) verifying duration, walk, wait, transfers, fares, and preference sensitivity.

### Expected Files & Deliverables
- `src/routify/engine/*.py`
- `tests/test_journey_engine.py`

### Verification Criteria
- All route calculations match deterministic reference calculations within floating-point tolerance (`1e-4`).
- Origin == Destination and disconnected-stop edge cases raise clean domain validation errors.

### Completion Conditions
All `P06-T01` through `P06-T06` verified.

---

## Phase 7 — NumPy Analytics Engine

- **Objective:** Implement deterministic numerical and statistical analytics using NumPy in accordance with `docs/analytics/ANALYTICS_METHODOLOGY.md` (zero unnecessary ML models).
- **Prerequisites:** Phase 6 complete.

### Analytics Methodology Summary
Compute `np.mean`, `np.median`, `np.std`, peak vs. off-peak deltas, monthly commuting expenditure ($C_{\text{trip}} \times 2 \times D_{\text{month}}$), transfer penalties, reliability index clipping, and sensitivity matrices strictly from deterministic schedule/journey vectors, preserving `is_estimated` and `data_origin` provenance flags.

### Tasks
- [ ] `P07-T01`: Implement `src/routify/analytics/numpy_stats.py` computing mean, median, standard deviation, and percentile duration/cost/wait metrics across route sets.
- [ ] `P07-T02`: Implement `src/routify/analytics/peak_comparison.py` comparing `PEAK` vs. `OFF_PEAK` duration, waiting time, and reliability deltas per corridor and mode.
- [ ] `P07-T03`: Implement `src/routify/analytics/expenditure.py` calculating daily, weekly, and monthly commuting expenditure (standard ticket vs. Smart Card/NCMC vs. student pass scenarios).
- [ ] `P07-T04`: Implement `src/routify/analytics/reliability.py` computing deterministic route reliability and composite performance matrices with NumPy vectorization.
- [ ] `P07-T05`: Implement `src/routify/analytics/simulator.py` supporting deterministic "what-if" parameter perturbations (headway reduction, walk threshold change, preference weight shifts) without mutating DB ground truth.
- [ ] `P07-T06`: Write and run `tests/test_numpy_analytics.py` verifying statistical accuracy, single-element edge cases (`n=1`), zero-`NaN` invariants, and scenario simulation determinism.

### Expected Files & Deliverables
- `src/routify/analytics/*.py`
- `tests/test_numpy_analytics.py`

### Verification Criteria
- `tests/test_numpy_analytics.py` passes all numeric assertions.

### Completion Conditions
All `P07-T01` through `P07-T06` verified.

---

## Phase 8 — Matplotlib Visualizations

- **Objective:** Build clean, reusable, publication-quality Matplotlib chart generators powered by the Phase 7 NumPy engine for use in the Streamlit dashboard and exported academic reports.
- **Prerequisites:** Phase 7 complete.

### Tasks
- [ ] `P08-T01`: Implement `src/routify/viz/charts.py` with consistent figure styling, non-interactive `Agg` backend safety, clear axis units (`minutes`, `₹ INR`, `meters`), and provenance subtitles (`Schedule/Headway Estimate`).
- [ ] `P08-T02`: Create journey breakdown stacked bar chart (In-Vehicle vs. Waiting vs. Walking duration across route alternatives).
- [ ] `P08-T03`: Create cost vs. duration Pareto scatter/tradeoff chart across AMTS, BRTS, Metro, and multimodal combinations.
- [ ] `P08-T04`: Create peak vs. off-peak duration & waiting-time comparison grouped chart.
- [ ] `P08-T05`: Create monthly expenditure comparison chart (Standard vs. Smart Card across 22–26 days) and route reliability distribution plot.
- [ ] `P08-T06`: Write `tests/test_visualizations.py` verifying every chart function returns a valid `matplotlib.figure.Figure` and exports non-empty PNG output without warnings/errors.

### Expected Files & Deliverables
- `src/routify/viz/charts.py`
- `tests/test_visualizations.py`

### Verification Criteria
- All visualization smoke tests pass and produce valid PNG artifacts in temporary test directories.

### Completion Conditions
All `P08-T01` through `P08-T06` verified.

---

## Phase 9 — Streamlit Analytics Dashboard

- **Objective:** Build the standalone Streamlit analytics and scenario simulation dashboard connected directly to the shared PostgreSQL/MySQL database and NumPy/Matplotlib engines.
- **Prerequisites:** Phases 3, 7, and 8 complete.

### Tasks
- [ ] `P09-T01`: Create `dashboard/app.py` multi-view Streamlit layout with sidebar filters (origin/destination, mode filter, `PEAK`/`OFF_PEAK`, smart card toggle, dataset origin filter excluding/including synthetic).
- [ ] `P09-T02`: Implement Overview KPI & Mode Performance view (total stops, routes, mean/median duration, reliability scores).
- [ ] `P09-T03`: Implement Multimodal Route Comparison & Matplotlib Chart Gallery view embedding Phase 8 figures.
- [ ] `P09-T04`: Implement Peak vs. Off-Peak & Monthly Expenditure Analyzer view for student vs. professional commute frequencies.
- [ ] `P09-T05`: Implement Interactive Scenario Simulator view allowing live parameter sliders (headway change %, walk radius, preference weights $w_T, w_C, w_W, w_X, w_R$) with side-by-side baseline vs. simulated deltas.
- [ ] `P09-T06`: Add explicit analytical disclaimer banner noting deterministic headway/schedule basis and `data_origin` badges (`official` / `openstreetmap` / `manual_verified` / `synthetic`).
- [ ] `P09-T07`: Write and execute `tests/test_dashboard_smoke.py` verifying headless import and scenario callback execution without runtime errors.

### Expected Files & Deliverables
- `dashboard/app.py`, `dashboard/components/*.py`
- `tests/test_dashboard_smoke.py`

### Verification Criteria
- Streamlit dashboard launches cleanly (`streamlit run dashboard/app.py`) and passes headless component smoke tests.

### Completion Conditions
All `P09-T01` through `P09-T07` verified.

---

## Phase 10 — HTML/CSS/Bootstrap Frontend

- **Objective:** Build the responsive commuter and administrator web UI using strictly HTML5, CSS3, and Bootstrap 5—implementing all approved commuter/admin views and zero excluded features.
- **Prerequisites:** Phase 0 architecture complete (parallelizable with Phases 6–9 once API contracts are finalized).

### Tasks
- [ ] `P10-T01`: Create shared Bootstrap 5 layout shell (`frontend/index.html`, `frontend/css/styles.css`) with navigation, role-aware header, and responsive grid.
- [ ] `P10-T02`: Implement authentication & profile pages (`frontend/login.html`, `frontend/register.html`, `frontend/profile.html`) including commuter type and custom journey preference weights.
- [ ] `P10-T03`: Implement Multimodal Journey Planner view (`frontend/planner.html`) with origin selection, destination selection, time-period toggle (`PEAK`/`OFF_PEAK`), smart-card checkbox, and route comparison cards/table (duration, walk distance, wait time, transfers, fare, reliability, recommendation badge).
- [ ] `P10-T04`: Implement Transport Stop Directory & Route Information views (`frontend/directory.html`, `frontend/routes.html`) filtering AMTS, BRTS, and Ahmedabad Metro stops/lines and displaying nearby transport connections.
- [ ] `P10-T05`: Implement Commuter Journey History & Favourite Routes views (`frontend/history.html`, `frontend/favourites.html`).
- [ ] `P10-T06`: Implement Administrator Transport-Data Management view (`frontend/admin.html`) for creating/updating stops, routes, timetables, and fare rules (role-restricted).
- [ ] `P10-T07`: Audit all HTML/CSS templates to confirm semantic HTML5, responsive Bootstrap 5 layout, and complete absence of React/Next.js or excluded features.

### Expected Files & Deliverables
- `frontend/*.html`, `frontend/css/styles.css`

### Verification Criteria
- All HTML templates validate cleanly, render without console/layout errors across desktop and mobile viewports, and omit all excluded features.

### Completion Conditions
All `P10-T01` through `P10-T07` verified.

---

## Phase 11 — JavaScript Functionality

- **Objective:** Implement modular Vanilla JavaScript ES6 client logic for input validation, API communication, dynamic route comparison rendering, preference weighting, history/favourites persistence, and admin CRUD interactions.
- **Prerequisites:** Phase 10 complete.

### Tasks
- [ ] `P11-T01`: Implement `frontend/js/api.js` ES6 `fetch` wrapper with structured JSON error handling and auth cookie/session handling.
- [ ] `P11-T02`: Implement `frontend/js/auth.js` for registration, login, logout, profile updates, and preference weight validation (weights sum check & positive walk limits).
- [ ] `P11-T03`: Implement `frontend/js/planner.js` for origin/destination stop autocomplete, `origin != destination` validation, displaying route alternatives, segment breakdown, duration, walking distance, waiting time, transfers, estimated expenses, and saving to history/favourites.
- [ ] `P11-T04`: Implement `frontend/js/directory.js` for AMTS/BRTS/Metro stop filtering, route-stop sequence display, and nearby connection lookup.
- [ ] `P11-T05`: Implement `frontend/js/admin.js` for role-gated transport-data CRUD form validation and audit-friendly error messages.
- [ ] `P11-T06`: Verify zero third-party JS frameworks (`React`, `jQuery` plugins beyond Bootstrap 5 bundle if needed, `Node.js` runtime dependencies) and clean browser console execution.

### Expected Files & Deliverables
- `frontend/js/*.js`

### Verification Criteria
- Client-side validation rejects empty or identical origin/destination inputs cleanly.
- All ES6 modules load cleanly without syntax or runtime errors.

### Completion Conditions
All `P11-T01` through `P11-T06` verified.

---

## Phase 12 — Application Integration

- **Objective:** Connect the HTML5/JS frontend to the Python domain/journey/DB layers via a documented Python standard-library `http.server` JSON bridge, and verify seamless co-operation with the Streamlit analytics dashboard through the shared database.
- **Prerequisites:** Phases 6, 9, 10, and 11 complete.

### Tasks
- [ ] `P12-T01`: Implement `src/routify/api/server.py` using Python stdlib `http.server.ThreadingHTTPServer` serving `frontend/` static assets and JSON `/api/*` endpoints.
- [ ] `P12-T02`: Implement auth/session endpoints (`/api/auth/register`, `/api/auth/login`, `/api/auth/logout`, `/api/profile`, `/api/preferences`) with `HttpOnly` session cookies and server-side RBAC.
- [ ] `P12-T03`: Implement transit & journey endpoints (`/api/stops`, `/api/stops/nearby`, `/api/routes`, `/api/journeys/plan`, `/api/history`, `/api/favourites`).
- [ ] `P12-T04`: Implement admin endpoints (`/api/admin/stops`, `/api/admin/routes`, `/api/admin/timetables`, `/api/admin/fares`) enforcing `role == 'admin'` and SQL audit logging.
- [ ] `P12-T05`: Verify end-to-end integration: journeys planned or admin records updated in the HTML/JS web app immediately reflect in the shared database and Streamlit analytics dashboard.
- [ ] `P12-T06`: Write and execute `tests/test_api_integration.py` testing all endpoints, auth guards (`401`/`403`), bad payloads (`400`/`422`), and end-to-end route comparison responses.

### Expected Files & Deliverables
- `src/routify/api/server.py`, `src/routify/api/handlers.py`
- `tests/test_api_integration.py`

### Verification Criteria
- `tests/test_api_integration.py` passes all functional, authorization, and validation test cases.
- Both interfaces (Web UI + Streamlit Dashboard) operate cleanly against the same database.

### Completion Conditions
All `P12-T01` through `P12-T06` verified.

---

## Phase 13 — Testing and Validation

- **Objective:** Execute full-system regression testing, boundary/security verification, SQL performance checks, data-accuracy audits, and Gravitas verification gates across the entire codebase.
- **Prerequisites:** Phase 12 complete.

### Tasks
- [ ] `P13-T01`: Run complete Python unit & integration test suite (`tests/test_data_validation.py`, `test_database.py`, `test_oop_models.py`, `test_dsa.py`, `test_journey_engine.py`, `test_numpy_analytics.py`, `test_visualizations.py`, `test_dashboard_smoke.py`, `test_api_integration.py`).
- [ ] `P13-T02`: Run security and hygiene audit: parameterized SQL check, PBKDF2 auth check, `.env`/credential leak scan (`git diff` / `git ls-files`), and forbidden-framework dependency check.
- [ ] `P13-T03`: Verify deterministic accuracy of route comparisons on 5+ representative Ahmedabad commuter corridors against manual spreadsheet/hand calculations.
- [ ] `P13-T04`: Verify database `EXPLAIN` query plans, transaction rollback recovery, and trigger audit logs under simulated admin edits.
- [ ] `P13-T05`: Execute Gravitas verification runner (`verify.py` / `run-checks.sh`) and record exact pass counts (`0` failures, `0` skipped assertions).

### Expected Files & Deliverables
- `docs/testing/VERIFICATION_REPORT.md`

### Verification Criteria
- 100% of test suites pass after the final code edit (`VERDICT: PASS`).

### Completion Conditions
All `P13-T01` through `P13-T05` verified with recorded executable evidence.

---

## Phase 14 — Documentation and Final Delivery

- **Objective:** Finalize reproducible setup guides, user/admin manuals, academic presentation artifacts, clean Git history, and end-semester project demonstration readiness for Lok Jagruti University.
- **Prerequisites:** Phase 13 complete (`VERDICT: PASS`).

### Tasks
- [ ] `P14-T01`: Write complete reproducible installation & runbook in `README.md` and `docs/SETUP_GUIDE.md` (venv setup, DB initialization, `.env.example`, launching Web App + Streamlit Dashboard).
- [ ] `P14-T02`: Document API contracts (`docs/API_REFERENCE.md`) and user/admin walkthroughs (`docs/USER_GUIDE.md`).
- [ ] `P14-T03`: Prepare academic demonstration script & architecture summary (`docs/DEMO_GUIDE.md`) covering LJU evaluation criteria (OOP, 12 Data Structures, Normalized SQL/ACID, NumPy/Matplotlib/Streamlit, Frontend).
- [ ] `P14-T04`: Perform final clean-clone verification in a fresh directory/environment to confirm setup instructions work end-to-end.
- [ ] `P14-T05`: Audit `roadmap.md` completion checklist, commit final verified documentation, push to `origin/main`, and confirm clean working tree.

### Expected Files & Deliverables
- `docs/SETUP_GUIDE.md`, `docs/API_REFERENCE.md`, `docs/USER_GUIDE.md`, `docs/DEMO_GUIDE.md`
- Updated `README.md` and completed `roadmap.md`

### Verification Criteria
- Clean-clone setup test succeeds from scratch using only `README.md` / `SETUP_GUIDE.md` instructions.
- `git status` clean and `origin/main` synchronized.

### Completion Conditions
All `P14-T01` through `P14-T05` verified.

---

## Final Project Completion Checklist (End-of-Semester Gate)

- [ ] All Phases 0–14 tasks completed and verified with executable evidence.
- [ ] AMTS, BRTS, and Ahmedabad Metro routes, stops, timetables, and fares accurately documented with clear `data_origin` provenance.
- [ ] Normalized PostgreSQL/MySQL schema (BCNF/3NF), views, procedures, functions, triggers, and ACID transactions verified.
- [ ] Python OOP models and all 12 manually implemented Data Structures tested and integrated.
- [ ] Deterministic Journey Engine, NumPy Analytics, Matplotlib charts, and Streamlit Dashboard operational.
- [ ] HTML5/CSS3/Bootstrap 5/Vanilla JS ES6 interface connected cleanly without prohibited frameworks.
- [ ] Zero excluded features present anywhere in codebase or UI.
- [ ] Zero credentials committed; clean Git repository pushed to `https://github.com/jlwebcraft/routify`.
