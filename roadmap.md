# Routify — Master Development Roadmap

**Project:** Routify — Ahmedabad Multimodal Public Transport Journey Intelligence Platform  
**Institution:** Lok Jagruti University (LJU) — End-Semester Academic Project  
**Repository:** https://github.com/jlwebcraft/Routify (`main` branch)  
**Single Source of Truth:** All implementation phases, tasks, deliverables, verification gates, and engineering standards are governed by this roadmap.

---

## Core Project Rules & Engineering Standards

### Approved Technologies
- **Frontend:** HTML5, CSS3, Bootstrap 5, Vanilla JavaScript ES6
- **Python:** Python 3, NumPy, Matplotlib, Streamlit, Python Standard Library (including `http.server` localhost-only academic prototype JSON bridge)
- **Database:** PostgreSQL or MySQL (final engine verified in Phase 3)
- **Prohibited Stack:** React, Next.js, Node.js, Express, Flask, FastAPI, MongoDB, or undocumented frameworks

### Excluded Scope (Must Never Be Added)
- Civic issue reporting, community reporting, pedestrian infrastructure monitoring, footpath condition monitoring, accessibility scoring, accessibility intelligence, community feedback, user ratings/reviews, footpath improvement simulations, accessibility improvement simulations.
- OpenStreetMap walking-network data may be used **only** to calculate journey walking distances.
- User profiles use `commuter` and `admin` roles only—no `commuter_type` (`student` / `working professional` / `general commuter`) demographic/employment account categories.

### Engineering Standards
- Modular code with clear separation of responsibilities and meaningful naming conventions.
- Strict input validation and explicit exception handling across all layers.
- Unit testing, integration testing, security verification, and data validation before marking any task complete.
- Environment variables managed via `.env` (never committed); `.env.example` committed with placeholders only.
- No hardcoded credentials, API keys, unverified Metro operational constants, or fabricated claims about live transit performance.
- Git workflow: commit on `main` (unless a phase explicitly requires otherwise), never force-push, never overwrite remote commits, keep working tree clean after each verified milestone.

---

## Phase 0 — Project Foundation

- **Objective:** Initialize Gravitas governance, establish the Git repository and remote on `main`, conduct initial Ahmedabad transit data-source research and GTFS inspection, and produce all foundational architecture, data, database, analytics, and testing planning documents without starting application code.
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
- [x] `P00-T11`: Execute Phase 0 Final Audit: download and inspect actual `mdb-3131` / `croyla/amd-gtfs` GTFS contents, audit PTNA/Geofabrik/Overpass/AMTS/BRTS/GMRC availability strictly, remove unverified hardcoded Metro assumptions and `commuter_type` user categories, split DSA into engine-integrated vs. educational demos, document localhost HTTP prototype security and admin-provisioning controls, and formalize reproducible metric definitions with the Heuristic Journey Stability Indicator.

### Expected Files & Deliverables
- `.gitignore`, `README.md`, `roadmap.md`
- `docs/PROJECT_OVERVIEW.md`, `docs/TECH_STACK.md`, `docs/ARCHITECTURE.md`
- `docs/data/DATA_SOURCE_REGISTER.md`, `docs/data/DATA_ACQUISITION_PLAN.md`, `docs/data/DATA_PROCESSING_PLAN.md`, `docs/data/DATA_DICTIONARY.md`
- `docs/database/DB_DESIGN_PLAN.md`, `docs/analytics/ANALYTICS_METHODOLOGY.md`, `docs/testing/TESTING_STRATEGY.md`

### Verification Criteria
- Gravitas `doctor.py` executed and reported.
- `git branch --show-current` returns `main`; `git remote -v` points to `https://github.com/jlwebcraft/Routify.git` (or `routify.git` redirect).
- Automated file, phase, unique-ID, scope-exclusion, `commuter_type`-removal, and data-source consistency checks pass across all 13 files.

### Completion Conditions
All `P00-T01` through `P00-T11` checkboxes verified `[x]`, verified commit pushed to `origin/main`, and `git status` clean.

---

## Phase 1 — Data Research and Acquisition

- **Objective:** Audit and acquire verified public, open-geographical, and manually transcribed Ahmedabad public transport datasets for AMTS, BRTS, and Ahmedabad Metro in accordance with `docs/data/DATA_ACQUISITION_PLAN.md`.
- **Prerequisites:** Phase 0 complete.

### Acquisition Instructions
Follow strict collection priority: (1) official downloadable datasets, (2) verified official APIs, (3) OpenStreetMap (Geofabrik `.osm.pbf` or Overpass API under ODbL v1.0), (4) audited community GTFS (`mdb-3131` / `croyla/amd-gtfs`), (5) manual official-portal transcription & field verification, (6) synthetic demonstration data (Phase 2 only). Never perform unauthorized scraping or bypass TLS/security protections. Record every source snapshot in `source_records.csv`.

### Tasks
- [x] `P01-T01`: Create `data/raw/`, `data/external/`, `data/processed/`, `data/synthetic/`, and `data/exports/` directories with `.gitkeep` placeholders and `data/external/ATTRIBUTION.md` (ODbL v1.0).
- [x] `P01-T02`: Compare `croyla/amd-gtfs` `gtfs.zip` vs. `gtfs_compat.zip` (`mdb-3131`), isolate/exclude potentially obsolete `GTSL` routes from Ahmedabad scope, inspect BRTS GTFS Fares v2 (`fare_products.txt`, `fare_leg_rules.txt`), and document missing weekday/weekend `calendar.txt` splits in `docs/data/PHASE1_AUDIT_LOG.md` and `docs/data/PHASE1_GTFS_AUDIT.md`.
- [x] `P01-T03`: Cross-verify BRTS (`ahmedabadbrts.org` `/information/fare-chart/`, `/time-table/`, and pass PDFs) corridors, stations, operational timings, and fare slabs against `AJL` records in `mdb-3131` (evidencing `:8081` dynamic API timeout in `docs/data/PHASE1_BRTS_AUDIT.md`).
- [x] `P01-T04`: Inspect AMTS official portals (`amts.co.in` / `amdavadone.in` / `ahmedabadcity.gov.in/SP/AMTS`) using standard HTTPS; **conditionally** omit `data/raw/manual/amts_fares_manual.csv` because official AMTS portals remain inaccessible/untrusted, documenting full source-access evidence in `docs/data/PHASE1_AMTS_AUDIT.md` and `docs/data/PHASE1_AUDIT_LOG.md`.
- [x] `P01-T05`: Inspect `https://www.gujaratmetrorail.com/ahmedabad/` and official GMRC timetables/maps/notices (`w.e.f. 18.05.2026`); verify `54` operational stations across Lines 1–4 (`8` WIP stations excluded) and create `data/raw/manual/metro_manual_baseline.csv` + `docs/data/PHASE1_METRO_AUDIT.md`.
- [x] `P01-T06`: Acquire bounded Ahmedabad–Gandhinagar OSM transit (`445` elements) and walking-network geometry (`2,570` ways) via healthy `overpass.openstreetmap.fr` (`overpass-api.de` returned `502`, avoiding `1.6 GB` Geofabrik India PBF) strictly for journey walking-distance calculation, documenting in `docs/data/PHASE1_OSM_AUDIT.md` (PTNA Ahmedabad verified `UNAVAILABLE`).
- [x] `P01-T07`: Query OGD (`data.gov.in`) and IUDX (`api.catalogue.iudx.org.in`) catalogs for Ahmedabad transit datasets (confirming `UNAVAILABLE`) and update `docs/data/DATA_SOURCE_REGISTER.md` with evidence.
- [x] `P01-T08`: Verify `15` multimodal transfer hubs across AMTS, BRTS, and Metro using GTFS/OSM coordinates and OSM walking-network geometry, recording `OSM_NETWORK_DERIVED` vs `HAVERSINE_FALLBACK_ESTIMATE` in `data/raw/manual/interchange_hubs.csv`.
- [x] `P01-T09`: Generate SHA-256 provenance manifest (`data/MANIFEST.json`), `data/source_records.csv`, and complete `docs/data/PHASE1_AUDIT_LOG.md` explicitly distinguishing **verified records**, **partially verified records**, and **unavailable information**.

### Expected Files & Deliverables
- `data/raw/manual/interchange_hubs.csv`, `data/raw/manual/metro_manual_baseline.csv` *(AMTS `amts_fares_manual.csv` intentionally omitted due to official AMTS portal unavailability)*
- `data/external/ATTRIBUTION.md`, `data/raw/osm/ahmedabad_osm_transit.json`, `data/raw/osm/ahmedabad_osm_walking.json` (raw binaries Git-ignored)
- `data/source_records.csv`, `data/MANIFEST.json`
- `docs/data/PHASE1_GTFS_AUDIT.md`, `docs/data/PHASE1_BRTS_AUDIT.md`, `docs/data/PHASE1_AMTS_AUDIT.md`, `docs/data/PHASE1_METRO_AUDIT.md`, `docs/data/PHASE1_OSM_AUDIT.md`, `docs/data/PHASE1_AUDIT_LOG.md`, updated `docs/data/DATA_SOURCE_REGISTER.md`

### Verification Criteria
- Every acquired dataset has an entry in `data/MANIFEST.json` and `data/source_records.csv` with verified SHA-256 checksum and valid licence/unresolved-licence note.
- No fabricated or empty CSVs created; `PHASE1_AUDIT_LOG.md` clearly separates verified, partially verified, and unavailable sources, and Phase 1 does not claim complete AMTS or full BRTS live-timetable coverage where official APIs remain unreachable.
- All `.zip`, `.json` raw OSM, `.pdf`, `.jpg`, `.jpeg` raw binary datasets remain Git-ignored (`git status` clean of ignored raw binaries).

### Completion Conditions
All `P01-T01` through `P01-T09` verified `[x]` with genuine evidence, `PHASE1_AUDIT_LOG.md` complete, and Phase 1 milestone committed to `origin/main` (Phases 2–14 strictly `[ ]`).

---

## Phase 2 — Data Cleaning and Preparation

- **Objective:** Build a deterministic, Python-only cleaning and validation pipeline over immutable Phase 1 raw datasets (`data/raw/`), generating normalized processed datasets and manifests in `data/processed/` while preserving exact provenance, limitations, and verification records. *(Note: Synthetic commuter log generation under `P02-T06` is intentionally deferred so no `data/synthetic/` records are generated during the Phase 2 cleaning milestone; `src/routify/` application modules remain deferred until Phase 4.)*
- **Prerequisites:** Phase 1 complete.

### Processing Instructions
Preserve `data/raw/` immutably and verify all 13 Phase 1 SHA-256 checksums before cleaning. Isolate `AMTS` and `AJL` (excluding `GTSL` to a separate exclusion inventory), handle extended GTFS service-day times (`>= 24:00:00`) without 24-hour wrapping, quarantine orphaned `shapes.txt` records safely, separate BRTS GTFS Fares v2 rules, preserve official Metro baseline discrepancies without averaging or inventing departures, use OSM walking geometry strictly for walking distances, and validate all 15 transfer hubs with transparent `measurement_type` and `REQUIRES_REVIEW` flags.

### Tasks
- [x] `P02-T01`: Implement `scripts/data/validate_raw.py` to verify existence, byte size, SHA-256 checksums against `data/MANIFEST.json`, and provenance links in `data/source_records.csv` without mutating `data/raw/`.
- [x] `P02-T02`: Implement `scripts/data/clean_gtfs.py` (using `gtfs_compat.zip` baseline + `gtfs.zip` cross-check) for `AMTS`/`AJL` isolation, `GTSL` exclusion inventory, widened Ahmedabad–Gandhinagar stop screening (`22.80–23.36 N, 72.24–72.88 E`), extended GTFS time parsing (`parse_gtfs_time_seconds`), sequence/order checks, calendar limitation tagging, orphaned shape deduplication/quarantine, and BRTS GTFS Fares v2 auditing.
- [x] `P02-T03`: Implement `scripts/data/clean_metro.py` to validate the 57-row / 54-station operational Metro baseline, junction reuse, cumulative distance/time monotonicity, effective-date (`2026-05-18`) preservation, WIP exclusion, and source summary-vs-`get_fare` discrepancy logging (`REQUIRES_REVIEW`).
- [x] `P02-T04`: Implement `scripts/data/clean_osm.py` to deduplicate unique `(osm_type, osm_id)` transit elements, separate primary roles from overlapping tags, flag `< 25 m` spatial duplicate pairs, build GTFS/Metro matching confidence tiers without inventing IDs, and normalize the OSM walking graph (nodes, edges, components) strictly for walking-distance calculation.
- [x] `P02-T05`: Implement `scripts/data/validate_interchanges.py` to validate all 15 candidate transfer hubs against GTFS stops, OSM features, recalculated Haversine distances, and OSM walking graph paths, preserving `HAVERSINE_FALLBACK_ESTIMATE` vs `OSM_NETWORK_DERIVED` and flagging snap-dominated ratio anomalies (`REQUIRES_REVIEW`).
- [ ] `P02-T06`: Generate reproducible synthetic commuter journey logs (`data/synthetic/synthetic_journey_history.csv`, `scenario_presets.csv`) strictly tagged `data_origin = 'synthetic'` and non-demographic `preference_preset` (`BALANCED`, `LOW_COST`, `FASTEST`, `MIN_TRANSFER`). *(Intentionally deferred per Phase 2 no-synthetic boundary — keep unchecked `[ ]` until an explicitly authorized synthetic data milestone.)*
- [x] `P02-T07`: Implement `scripts/data/build_processed_manifest.py`, `scripts/data/run_phase2.py`, Phase 2 `unittest` suite (`tests/test_*.py`), and six Phase 2 markdown cleaning/audit reports (`docs/data/PHASE2_*.md`) verifying determinism and zero raw mutation.

### Expected Files & Deliverables
- `scripts/data/*.py` (`validate_raw.py`, `clean_gtfs.py`, `clean_metro.py`, `clean_osm.py`, `validate_interchanges.py`, `build_processed_manifest.py`, `run_phase2.py`)
- `data/processed/{gtfs,metro,osm,interchange,reports}/` + `data/processed/PROCESSED_MANIFEST.json`
- `tests/test_{raw_integrity,gtfs_cleaning,metro_cleaning,osm_cleaning,interchanges,phase2_pipeline}.py`
- `docs/data/PHASE2_{CLEANING_METHODOLOGY,GTFS_CLEANING_REPORT,METRO_CLEANING_REPORT,OSM_CLEANING_REPORT,INTERCHANGE_REPORT,AUDIT_LOG}.md`

### Verification Criteria
- `python -m unittest discover -s tests -p "test_*.py" -v` passes 100% of raw integrity, GTFS, Metro, OSM, interchange, and pipeline determinism/scope assertions.
- Consecutive runs of `python scripts/data/run_phase2.py` produce byte-identical SHA-256 checksums across all processed outputs while leaving all 13 `data/MANIFEST.json` raw files untouched.

### Completion Conditions
Cleaning tasks `P02-T01` through `P02-T05` and `P02-T07` verified and passing automated `unittest` validation (`P02-T06` synthetic dataset generation explicitly deferred and documented as `[ ]` unchecked).

---

## Phase 3 — Database Design and Implementation

- **Objective:** Select and verify the local relational DBMS (PostgreSQL or MySQL), design the normalized BCNF/3NF schema, implement constraints, views, stored procedures, functions, triggers, ACID transactions, indexes, RBAC roles, and load `data/processed/` cleanly.
- **Prerequisites:** Phase 2 complete.

### Tasks
- [x] `P03-T01`: Verify local PostgreSQL / MySQL installation, lock the DBMS choice in `docs/TECH_STACK.md` and `.env.example`, and pin the minimal Python DB-API driver in `requirements.txt`.
- [x] `P03-T02`: Author formal ER diagram, functional dependency analysis, and 1NF -> 2NF -> 3NF -> BCNF decomposition documentation in `docs/database/NORMALIZATION_PROOF.md`.
- [x] `P03-T03`: Write DDL script `database/01_schema.sql` creating all 16 normalized tables (`Users` with `commuter`/`admin` role only—no `commuter_type`, `UserPreferences`, `SourceRecords`, `TransportOperators`, `TransportModes` without `base_reliability_score`, `TransportStops`, `TransportRoutes` with corridor/section/effective-date columns, `RouteStops`, `Timetables`, `FareRules`, `Journeys`, `JourneySegments`, `JourneyHistory`, `FavouriteRoutes`, `JourneyAnalytics` with `measurement_type` and `heuristic_stability_indicator`, `TransportAuditLog`) with PKs, FKs, UNIQUE, NOT NULL, and CHECK constraints.
- [x] `P03-T04`: Write `database/02_views_and_indexes.sql` implementing analytical views (`vw_route_summary`, `vw_multimodal_interchanges`, `vw_user_monthly_expenditure`, `vw_peak_vs_offpeak_metrics`) and composite B-Tree indexes with `EXPLAIN` benchmarks.
- [x] `P03-T05`: Write `database/03_procedures_functions_triggers.sql` implementing stored procedures (`sp_record_journey_with_segments`, `sp_save_favourite_route`), fare calculation function (`fn_calculate_fare`), and audit triggers on `TransportRoutes` and `FareRules`.
- [x] `P03-T06`: Write `database/04_rbac_and_transactions.sql`, `database/05_security_rls_and_logins.sql`, `database/06_signed_identity_auth.sql`, `database/07_assertion_replay_protection.sql`, `database/08_trusted_nonce_consumer.sql`, `database/provision_logins.py`, `database/provision_signing_key.py`, `database/provision_nonce_consumer.py`, and controlled local initial-admin seeding script (`database/seed_admin.py`) configuring least-privilege group roles & dedicated logins (`routify_commuter_app`, `routify_admin_app`, `routify_analytics_app`, and `NOINHERIT` zero-table-grant `routify_nonce_consumer`), forced RLS on all 6 user-owned tables verified by single-use HMAC-SHA256 backend-signed identity assertions bound to `(backend_pid, txid)` with trusted server-side nonce consumption (`fn_consume_identity_assertion` executable strictly by `routify_nonce_consumer`; zero transactional `INSERT` fallback in `fn_bind_identity_assertion`; `pgcrypto` inside private `routify_internal` schema owned by non-superuser `routify_auth_verifier`), hardened procedure ownership checks, and ACID `COMMIT`, `ROLLBACK`, and `SAVEPOINT` workflows.
- [x] `P03-T07`: Implement `src/routify/db/loader.py` to load `data/processed/` and `data/synthetic/` using parameterized queries inside explicit transactions.
- [x] `P03-T08`: Write and run `tests/test_database.py` verifying DDL, negative constraint rejections, CRUD, joins, subqueries, views, procedures, functions, triggers, and transaction rollback.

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
- [x] `P04-T01`: Initialize `src/routify/` package layout (`config.py`, `exceptions.py`, `security.py`, `models/`, `db/`).
- [x] `P04-T02`: Implement environment-based configuration loader (`config.py`, delegating to `db/connection.py`) and PBKDF2-HMAC-SHA256 password hashing + `secrets` session token utilities (`security.py`, reused by `database/seed_admin.py`) using Python standard library.
- [x] `P04-T03`: Implement `User` (supporting `commuter` and `admin` roles only—no `commuter_type` demographic fields; read-only role and private password hash) and `UserPreferences` (`Decimal`, `NUMERIC(4,3)`) OOP classes with input validation and role encapsulation.
- [x] `P04-T04`: Implement `SourceRecord`, `TransportOperator`, `TransportMode`, `TransportStop` (paired nullable coordinates), `TransportRoute` (corridors/sections/effective-date revisions), `Timetable` (extended GTFS times preserved), and `FareRule` (`NUMERIC` schema bounds) OOP classes with polymorphic `BRTSFareCalculator` / `MetroFareCalculator` (`FareNotAvailableError` on missing fares; no fabricated AMTS calculator).
- [x] `P04-T05`: Implement `JourneySegment` (`ABC`), `WalkSegment`, `TransitSegment`, and `Journey` aggregate domain models (ordered continuous immutable tuple, exact `Decimal` SQL bounds, nullable fares, timezone-aware `created_at`).
- [x] `P04-T06`: Implement parameterized caller-owned DAO package `src/routify/db/dao/` (`UserDAO`, `UserPreferencesDAO`, `TransportDAO`, `FareDAO`, `JourneyDAO`, `FavouriteRouteDAO`) preserving Phase 3 signed identity assertions, trusted nonce consumption, RLS ownership, and caller-managed transactions (`COMMIT`/`ROLLBACK`). *(Note: separate `AdminDAO` transport CRUD was not created in Phase 4; admin-only `Users` operations live on `UserDAO` under explicit `admin` profile documentation, and full admin CRUD endpoints belong to Phases 10–12.)*
- [x] `P04-T07`: Write and execute modular Phase 4 test suites covering foundation/security, user/transport/fare/journey validation, inheritance/polymorphism, password hashing, DAO unit contracts, and live PostgreSQL 18.4 round-trips (`tests/test_phase4_foundation.py`, `tests/test_user_models.py`, `tests/test_transport_models.py`, `tests/test_journey_models.py`, `tests/test_dao_unit.py`, `tests/test_dao_integration.py` — 58 Phase 4 tests; 85/85 full suite passing).

### Expected Files & Deliverables
- `src/routify/config.py`, `src/routify/exceptions.py`, `src/routify/security.py`
- `src/routify/models/{__init__,_validation,user,transport,fare,journey}.py`
- `src/routify/db/dao/{__init__,_base,user_dao,transport_dao,fare_dao,journey_dao,favourite_dao}.py`
- `tests/test_{phase4_foundation,user_models,transport_models,journey_models,dao_unit,dao_integration}.py`

### Verification Criteria
- All 6 Phase 4 test suites (`58` tests) and the complete `test_*.py` regression suite (`85/85`) pass with 100% pass rate and explicit negative-validation tests.
- Gravitas doctor exits `0`; zero new dependencies (`psycopg[binary]==3.3.10` only); zero Phase 3 SQL migration changes; zero leaked secrets.

### Completion Conditions
All `P04-T01` through `P04-T07` verified complete on `main` (Checkpoints A–F: `f2e48f9`, `8ffbd13`, `947f635`, `ecfe34c`, `4d16b48`, `b1a2bf5`, plus Checkpoint F validation). Phase 5 has not been started.

---

## Phase 5 — Python Data Structures

- **Objective:** Manually implement all 12 required Python data structures from scratch (no wrapper shortcuts around built-in `deque`/`heapq`/`dict`), separating them honestly into **Category A (integrated into the journey engine where technically appropriate)** and **Category B (interactive educational demonstrations with unit tests)** without forcing artificial business mappings.
- **Prerequisites:** Phase 4 complete.

### Category A — Journey-Engine Integrated Structures
- [x] `P05-T01`: Implement `Stack` (`src/routify/dsa/stack.py`) — Engine application: shortest-path parent-pointer backtracking and comparison history undo stack.
- [x] `P05-T02`: Implement `Queue` (`src/routify/dsa/queue.py`) — Engine application: BFS unweighted hop-minimal stop reachability exploration.
- [x] `P05-T03`: Implement `PriorityQueue` (`src/routify/dsa/priority_queue.py`) — Engine application: Dijkstra / weighted multimodal journey search queue.
- [x] `P05-T04`: Implement `AVLTree` (`src/routify/dsa/avl_tree.py`) with `LL`/`RR`/`LR`/`RL` rotations — Engine application: self-balancing $O(\log n)$ sorted stop-name prefix/range index.
- [x] `P05-T05`: Implement `MinHeap` and `MaxHeap` (`src/routify/dsa/heaps.py`) — Engine application: top-$k$ lowest-duration/cost routes (`MinHeap`) and top-$k$ highest composite-score recommendations (`MaxHeap`).
- [x] `P05-T06`: Implement `HashTable` (`src/routify/dsa/hash_table.py`) with collision handling & dynamic resizing — Engine application: $O(1)$ average stop/route/fare-area lookup cache.

### Category B — Interactive Educational Demonstrations + Unit Tests
- [x] `P05-T07`: Implement `CircularQueue` (`src/routify/dsa/circular_queue.py`) — Educational fixed-capacity ring-buffer demonstration (enqueue/dequeue/wrap-around visualizer) + unit tests.
- [x] `P05-T08`: Implement `SinglyLinkedList` (`src/routify/dsa/singly_linked_list.py`) — Educational linear node-chain demonstration (insert, delete, reverse, search) + unit tests.
- [x] `P05-T09`: Implement `DoublyLinkedList` (`src/routify/dsa/doubly_linked_list.py`) — Educational bidirectional traversal demonstration + unit tests.
- [x] `P05-T10`: Implement `CircularLinkedList` (`src/routify/dsa/circular_linked_list.py`) — Educational cyclic node-ring traversal demonstration + unit tests (without falsely assuming BRTS routes are circular).
- [x] `P05-T11`: Implement `BinarySearchTree` (`src/routify/dsa/bst.py`) — Educational unbalanced BST vs. `AVLTree` height/traversal demonstration + unit tests.

### Algorithms, Documentation & Verification
- [x] `P05-T12`: Implement custom searching & sorting algorithms (`binary_search`, `merge_sort`, `quick_sort`) in `src/routify/dsa/algorithms.py` and document **implementation, operations, time complexity, space complexity, unit tests, and engine application vs. educational demo** for every structure in `docs/DSA_COMPLEXITY_ANALYSIS.md`.
- [x] `P05-T13`: Write and run comprehensive unit tests (`tests/test_dsa.py`) covering all 12 manually implemented data structures and 3 custom algorithms (edge cases, deterministic randomized reference-model comparisons, and structural invariants), plus deterministic educational demonstrations in `examples/dsa_demonstrations.py`. Category A journey-engine integration is deferred to Phase 6; interactive dashboard callbacks are deferred to the appropriate future dashboard phase.

### Expected Files & Deliverables
- `src/routify/dsa/*.py` (12 structures + search/sort algorithms)
- `docs/DSA_COMPLEXITY_ANALYSIS.md`
- `tests/test_dsa.py`
- `examples/dsa_demonstrations.py`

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
- [x] `P06-T01`: Implement `src/routify/engine/graph.py` constructing the multimodal transit graph (in-vehicle edges + `nearby_transfers` walking-distance edges) using Phase 5 Category A structures (`HashTable`, `PriorityQueue`, `Queue`, `Stack`).
- [x] `P06-T02`: Implement `src/routify/engine/calculators.py` for deterministic walking distance & duration ($4.5\text{ km/h}$ default), headway waiting time ($H/2$), transfer count, and mode-specific fare calculation (zone-pair, distance slab, station-count slab, verified Smart Card/NCMC discount).
- [x] `P06-T03`: Implement `src/routify/engine/planner.py` to generate top-$k$ distinct single-mode (AMTS-only, BRTS-only, Metro-only) and multimodal route alternatives between any origin and destination stop using `MinHeap`/`MaxHeap`; cover route generation, calculations, and data-integrity behavior in `tests/test_journey_planner.py`.
- [x] `P06-T04`: Implement `src/routify/engine/scoring.py` for configurable preference-weighted route normalization, `Heuristic Journey Stability Indicator` calculation (explicitly heuristic/estimated, handling missing/all-missing headways), and recommendation ranking.
- [x] `P06-T05`: Implement `src/routify/engine/directory.py` using `AVLTree` stop indexing for stop directory search, route-info lookup (AMTS/BRTS/Metro), and nearby multimodal connections within configurable radius.
- [x] `P06-T06`: Write and execute `tests/test_journey_engine.py` with an audited Ahmedabad Metro corridor reference and explicitly synthetic integrated fixtures verifying duration, walk, wait, transfers, fares, and preference sensitivity.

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

- **Objective:** Implement deterministic numerical and statistical analytics using NumPy in accordance with `docs/analytics/ANALYTICS_METHODOLOGY.md` and the approved contracts in this section. Preserve provenance and verification status; do not introduce unnecessary ML; keep scheduled, headway-estimated, measured, and synthetic observations separate; distinguish component bases and scenario outputs.
- **Prerequisites:** Phase 6 complete and formally closed. Phase 7 methodology/API contracts are documented; this does not mark any Phase 7 task complete.

### Approved Methodology and API Contracts

- **P07-D01 — Numeric handling:** `None` is missing and is not NaN; track it separately and never replace it with zero. NaN observations may be excluded and every result reports their excluded count. Reject positive/negative infinity and invalid types. An empty valid set returns unavailable, not zero. All returned statistics must be finite.
- **P07-D02 — Percentiles:** Use P25, P50, P75, P90, and P95 with NumPy `method="linear"` consistently.
- **P07-D03 — Analyst-defined time windows:** Configurable initial half-open service-day windows are morning peak `[07:00, 11:00)`, off-peak `[11:00, 17:00)`, and evening peak `[17:00, 21:00)`. They are not operator-defined or officially verified peak periods. Preserve GTFS service-day times beyond `24:00:00` without wrapping before cohort assignment; classify all other times as `OUTSIDE_DEFINED_WINDOWS`. Preserve provenance/measurement type and keep scheduled duration separate from headway-estimated wait. State aggregation grain (stop-pair, route, corridor, network); network weighting must be explicit and must not treat each trip record as an independent proxy for passenger experience.
- **P07-D04 — Expenditure:** Use exact `Decimal`. `daily_commuting_expenditure = one_way_fare × 2`; `weekly_expenditure = daily_commuting_expenditure × configurable commuting_days_per_week`; `monthly_expenditure = one_way_fare × 2 × configurable commuting_days_per_month` (default 24). Preserve fare status `VERIFIED`, `PROVISIONAL`, or `UNAVAILABLE`, provenance, and effective dates. Provisional totals remain separately labelled; unavailable fare produces unavailable expenditure; never use ₹0 as a missing fare or combine provisional amounts into a verified total. Apply only verified applicable discounts. Current AMTS fare is unavailable; community GTFS BRTS rules remain partially verified; Metro rules marked `REQUIRES_REVIEW` are not verified.
- **P07-D05 — Phase 6 scoring reuse:** Reuse `StabilityParameters`, `StabilityIndicator`, `calculate_stability_indicator`, `PreferenceWeights`, and `JourneyScorer` in `src/routify/engine/scoring.py`. Do not create a second stability formula or duplicate composite scoring. Any analytics wrapper delegates to Phase 6. Preserve label `Heuristic Journey Stability Indicator (Estimated — Not Live Reliability)` and existing defaults (`H_ref=10`, `H_fallback=20`, `alpha=10`, `beta=1`, `gamma=5`). Empirical reliability remains unavailable without verified observed-delay data.
- **P07-D06 — Scenario provenance:** Mark deterministic what-if outputs `SCENARIO`, separately from database `JourneyAnalytics.measurement_type` (`measured`, `scheduled`, `headway_estimated`, `synthetic`). Do not change the DB constraint under this task. Record scenario ID, baseline, changed/unchanged parameters, input provenance, assumptions, deterministic timestamp or ID, comparability, and per-metric availability. Never mutate ground-truth transit data.
- **P07-D07 — Walking-radius scenarios:** Change only eligible nearby walking-connection candidates. Do not alter stop coordinates or infer verified pedestrian paths from proximity. Preserve explicit-edge provenance; newly considered geographic candidates remain estimated/unverified. Recalculate deterministically, preserve baseline, and leave missing coordinates unavailable.
- **P07-D08 — Walking classification:** Keep overall journey measurement type distinct from component classification, Phase 6 `walk_estimated` duration basis, and walking-distance provenance. Preserve the Phase 6 explicit-distance calculator. The older Haversine × 1.25 fallback description is not the implemented calculator behavior and does not authorize changing Phase 6.
- **P07-D09 — Headway fallback:** Missing headway is never zero. Prefer applicable sourced scheduled headways; label derivations as estimates. Do not confuse walking-speed fallback with headway fallback, invent period/operator defaults, or reuse the stability fallback for waiting-time/statistical observations. Phase 6 waiting remains exactly `H/2` without an optional cap. Any new statistical fallback requires separate justification and approval.
- **P07-D10 — Empirical reliability:** No verified observed-delay or historical AVL dataset currently exists. Scheduled times and GTFS anomalies are not observed performance. Empirical reliability remains unavailable until an approved source, provenance contract, schema, and sufficient observations exist; do not fabricate delays or synthetic empirical scores.
- **Source limitations:** Community GTFS remains partially verified; its feed window is 2026-09-30 through 2027-03-29; underlying municipal data redistribution licensing remains unresolved and is not granted by the repository software licence. Preserve BRTS fare provenance, Metro review status, and AMTS fare unavailability. Do not change data verification statuses.

### Analytics Methodology Summary
Compute mean, median, sample standard deviation (`ddof=1` for `n>1`, `0.0` for `n=1`), and P25/P50/P75/P90/P95 linear percentiles over valid homogeneous vectors. Report NaN exclusions; distinguish missing from NaN; reject infinity and invalid types; return unavailable for empty-after-filtering inputs. Compare the three analyst-defined windows above while preserving service-day times and measurement type. Calculate configurable daily/weekly/monthly expenditure with exact Decimal and fare-status propagation. Reuse Phase 6 stability and scoring implementations. Generate explicit `SCENARIO` outputs without changing ground truth.

### Tasks
- [x] `P07-T01`: Implement `src/routify/analytics/numpy_stats.py` computing mean, median, standard deviation, and P25/P50/P75/P90/P95 using NumPy `method="linear"`; enforce homogeneous measurement type, separate missing/NaN counts, reject infinities and invalid types, and return unavailable for empty valid input.
- [x] `P07-T02`: Implement `src/routify/analytics/peak_comparison.py` comparing scheduled-duration and headway-estimated-wait series separately across configurable morning peak `[07:00, 11:00)`, off-peak `[11:00, 17:00)`, and evening peak `[17:00, 21:00)` windows; preserve extended service-day times and expose aggregation grain/weighting. (Completed for explicit stop-pair, route, and corridor groups; network aggregation remains unavailable pending a defined weighting contract.)
- [x] `P07-T03`: Implement `src/routify/analytics/expenditure.py` calculating one-way, round-trip daily, weekly, and monthly expenditure with configurable commute days and exact Decimal; preserve verified/provisional/unavailable fare status, provenance, effective dates, and verified discount applicability.
- [x] `P07-T04`: Implement `src/routify/analytics/reliability.py` as analytics-friendly delegation to Phase 6 stability/scoring APIs; do not duplicate either formula. Keep empirical reliability unavailable until its data prerequisites are approved and met.
- [x] `P07-T05`: Implement `src/routify/analytics/simulator.py` for deterministic headway, walking-radius, and preference-preset scenarios. Mark outputs `SCENARIO` separately from measurement type, preserve baseline/provenance/availability, and never mutate DB ground truth.
- [x] `P07-T06`: Add and run `tests/test_analytics_integration.py` covering cross-module statistics, time cohorts, Decimal expenditure and fare status, Phase 6 stability/scoring delegation, deterministic scenario provenance, availability-aware comparisons, and non-mutation invariants.

### Expected Files & Deliverables
- `src/routify/analytics/*.py`
- `tests/test_numpy_analytics.py` (existing P07-T01 through P07-T03 coverage)
- `tests/test_analytics_integration.py`

### Verification Criteria
- Existing focused tests for P07-T01 through P07-T04 and `tests/test_analytics_integration.py` pass their reference cases, numeric edge cases, classification/provenance separation, Phase 6 delegation, and scenario non-mutation assertions.
- No Phase 7 metric returns NaN/infinity or silently substitutes zero for missing inputs.
- Empirical reliability is unavailable with the current source inventory; heuristic stability and composite ranking delegate to Phase 6.

### Completion Conditions
All `P07-T01` through `P07-T06` are implemented and verified.

---

## Phase 8 — Matplotlib Visualizations

- **Objective:** Build clean, reusable Matplotlib chart generators powered by the Phase 7 NumPy engine, strictly separating and labeling `measured`, `scheduled`, `headway_estimated`, and `synthetic` data series.
- **Prerequisites:** Phase 7 complete.

### Tasks
- [x] `P08-T01`: Implement `src/routify/viz/charts.py` with consistent figure styling, non-interactive `Agg` backend safety, clear axis units (`minutes`, `₹ INR`, `meters`), and mandatory series provenance badges (`Scheduled` / `Headway-Estimated` / `Synthetic` / `Measured`).
- [x] `P08-T02`: Create journey breakdown stacked bar chart separating `Scheduled Ride`, `Headway-Estimated Wait`, and `Estimated Walk` components across route alternatives.
- [x] `P08-T03`: Create cost vs. duration Pareto scatter/tradeoff chart across AMTS, BRTS, Metro, and multimodal combinations with explicit basis subtitles.
- [x] `P08-T04`: Create peak vs. off-peak scheduled duration & headway-estimated waiting comparison grouped chart.
- [x] `P08-T05`: Create monthly expenditure comparison chart (Standard vs. Smart Card across configurable commute days) and `Heuristic Journey Stability Indicator` distribution plot (explicitly labeled heuristic/estimated; never blending synthetic runs into scheduled series unlabeled).
- [x] `P08-T06`: Write `tests/test_visualizations.py` verifying every chart function returns a valid `matplotlib.figure.Figure`, enforces series labels, and exports non-empty PNG output.

### Expected Files & Deliverables
- `src/routify/viz/charts.py`
- `tests/test_visualizations.py`

### Verification Criteria
- All visualization smoke tests pass and produce valid PNG artifacts in temporary test directories.

### Completion Conditions
All `P08-T01` through `P08-T06` verified.

---

## Phase 9 — Streamlit Analytics Dashboard

- **Objective:** Build the standalone Streamlit analytics, scenario simulation, and interactive DSA educational demonstration dashboard connected directly to the shared PostgreSQL/MySQL database and NumPy/Matplotlib engines.
- **Prerequisites:** Phases 3, 5, 7, and 8 complete.

### Tasks
- [x] `P09-T01`: Create `dashboard/app.py` multi-view Streamlit layout with sidebar filters (origin/destination, mode filter, `PEAK`/`OFF_PEAK`, smart card toggle, explicit `data_origin` selector keeping synthetic isolated from scheduled/measured).
- [x] `P09-T02`: Implement Overview KPI & Mode Performance view (total stops, active routes/sections, mean/median scheduled duration, Heuristic Journey Stability Indicators).
- [x] `P09-T03`: Implement Multimodal Route Comparison & Matplotlib Chart Gallery view embedding Phase 8 figures with strict series separation.
- [x] `P09-T04`: Implement Peak vs. Off-Peak & Monthly Expenditure Analyzer view across preference presets (`FASTEST`, `LOW_COST`, `MIN_TRANSFER`, `BALANCED`) and configurable monthly trip counts (no demographic user segmentation).
- [x] `P09-T05`: Implement Interactive Scenario Simulator view (headway change %, walk radius, preference weights) AND Interactive Category B Data Structures Demonstration view (`CircularQueue`, `SinglyLinkedList`, `DoublyLinkedList`, `CircularLinkedList`, `BinarySearchTree` vs. `AVLTree`).
- [x] `P09-T06`: Add explicit analytical disclaimer banner explaining deterministic schedule/headway methodology, `Heuristic Journey Stability Indicator` configurable design assumptions (not predicting live delays), and `data_origin` provenance badges.
- [x] `P09-T07`: Write and execute `tests/test_dashboard_smoke.py` verifying headless import, scenario callback execution, and DSA demo callbacks without runtime errors.

### Expected Files & Deliverables
- `dashboard/app.py`, `dashboard/components/*.py`
- `tests/test_dashboard_smoke.py`

### Verification Criteria
- Streamlit dashboard launches cleanly (`streamlit run dashboard/app.py`) and passes headless component smoke tests.

### Completion Conditions
All `P09-T01` through `P09-T07` verified.

---

## Phase 10 — HTML/CSS/Bootstrap Frontend

- **Objective:** Build the responsive commuter and administrator web UI using strictly HTML5, CSS3, and Bootstrap 5—implementing all approved commuter/admin views and zero excluded features or demographic account categories.
- **Prerequisites:** Phase 0 architecture complete.

### Tasks
- [x] `P10-T01`: Create shared Bootstrap 5 layout shell (`frontend/index.html`, `frontend/css/styles.css`) with navigation, role-aware header (`commuter`/`admin`), and responsive grid.
- [x] `P10-T02`: Implement authentication & profile pages (`frontend/login.html`, `frontend/register.html`, `frontend/profile.html`) with `full_name`, `email`, `password`, and custom journey preference weights only (zero `commuter_type` fields).
- [x] `P10-T03`: Implement Multimodal Journey Planner view (`frontend/planner.html`) with origin selection, destination selection, time-period toggle (`PEAK`/`OFF_PEAK`), smart-card checkbox, and route comparison cards/table (duration, walk distance, wait time, transfers, fare, `Heuristic Journey Stability Indicator (Estimated)`, recommendation badge).
- [x] `P10-T04`: Implement Transport Stop Directory & Route Information views (`frontend/directory.html`, `frontend/routes.html`) filtering AMTS, BRTS, and Ahmedabad Metro stops/corridors/sections and displaying nearby transport connections.
- [x] `P10-T05`: Implement Commuter Journey History & Favourite Routes views (`frontend/history.html`, `frontend/favourites.html`).
- [x] `P10-T06`: Implement Administrator Transport-Data Management view (`frontend/admin.html`) for creating/updating stops, routes, timetables, and fare rules (role-restricted).
- [x] `P10-T07`: Audit all HTML/CSS templates to confirm semantic HTML5, responsive Bootstrap 5 layout, and complete absence of React/Next.js, `commuter_type`, or excluded features.

### Expected Files & Deliverables
- `frontend/*.html`, `frontend/css/styles.css`

### Verification Criteria
- All HTML templates validate cleanly, render without console/layout errors across desktop and mobile viewports, and omit all excluded features and demographic categories.

### Completion Conditions
All `P10-T01` through `P10-T07` verified.

---

## Phase 11 — JavaScript Functionality

- **Objective:** Implement modular Vanilla JavaScript ES6 client logic for input validation, CSRF-aware API communication, dynamic route comparison rendering, preference weighting, history/favourites persistence, and admin CRUD interactions.
- **Prerequisites:** Phase 10 complete.

### Tasks
- [x] `P11-T01`: Implement `frontend/js/api.js` ES6 `fetch` wrapper with structured JSON error handling, `credentials: 'same-origin'`, and `X-CSRF-Token` header support.
- [x] `P11-T02`: Implement `frontend/js/auth.js` for registration, login, logout, profile updates, and preference weight validation (weights sum check & positive walk limits; zero `commuter_type` logic).
- [x] `P11-T03`: Implement `frontend/js/planner.js` for origin/destination stop autocomplete, `origin != destination` validation, displaying route alternatives, segment breakdown, duration, walking distance, waiting time, transfers, estimated expenses, and saving to history/favourites.
- [x] `P11-T04`: Implement `frontend/js/directory.js` for AMTS/BRTS/Metro stop filtering, corridor/section sequence display, and nearby connection lookup.
- [x] `P11-T05`: Implement `frontend/js/admin.js` for role-gated transport-data CRUD form validation and audit-friendly error messages.
- [x] `P11-T06`: Verify zero third-party JS frameworks (`React`, `Node.js` runtime dependencies) and clean browser console execution.

### Expected Files & Deliverables
- `frontend/js/*.js`

### Verification Criteria
- Client-side validation rejects empty or identical origin/destination inputs cleanly.
- All ES6 modules load cleanly without syntax or runtime errors.

### Completion Conditions
All `P11-T01` through `P11-T06` verified.

---

## Phase 12 — Application Integration

- **Objective:** Connect the HTML5/JS frontend to the Python domain/journey/DB layers via the **localhost-only academic prototype** `http.server` JSON bridge with full baseline security controls, and verify seamless co-operation with the Streamlit analytics dashboard through the shared database.
- **Prerequisites:** Phases 6, 9, 10, and 11 complete.

### Tasks
- [x] `P12-T01`: Implement `src/routify/api/server.py` using Python stdlib `http.server.ThreadingHTTPServer` bound strictly to `127.0.0.1` by default (documented academic prototype, never exposed publicly), enforcing request `Content-Length` size limits (`413 Payload Too Large`), sanitized JSON error handling (no stack traces), and static asset serving.
- [x] `P12-T02`: Implement auth/session endpoints (`/api/auth/register`, `/api/auth/login`, `/api/auth/logout`, `/api/profile`, `/api/preferences`) enforcing public registration as `role='commuter'` only (ignoring/rejecting client-supplied `role`), no public admin-signup endpoint, `HttpOnly` + `SameSite=Lax` cookies, CSRF token validation, idle + absolute session expiration, PBKDF2-HMAC-SHA256 hashing, and server-side RBAC.
- [x] `P12-T03`: Implement transit & journey endpoints (`/api/stops`, `/api/stops/nearby`, `/api/routes`, `/api/journeys/plan`, `/api/history`, `/api/favourites`) with strict schema/type/ownership validation and parameterized SQL.
- [x] `P12-T04`: Implement admin endpoints (`/api/admin/stops`, `/api/admin/routes`, `/api/admin/timetables`, `/api/admin/fares`, `/api/admin/users/provision-admin`) enforcing `role == 'admin'` server-side and recording transport edits and subsequent admin provisioning in `TransportAuditLog`.
- [x] `P12-T05`: Verify end-to-end integration: journeys planned or admin records updated in the HTML/JS web app immediately reflect in the shared database and Streamlit analytics dashboard.
- [x] `P12-T06`: Write and execute `tests/test_api_integration.py` verifying functional endpoints, localhost binding, `413` oversized-body rejection, expired session rejection, CSRF validation, public-registration `role='admin'` rejection/enforcement, admin-provisioning authorization & audit logging, `401`/`403` RBAC guards, `400`/`422` bad payload handling, and non-leaking error responses.

### Expected Files & Deliverables
- `src/routify/api/server.py`, `src/routify/api/handlers.py`
- `tests/test_api_integration.py`

### Verification Criteria
- `tests/test_api_integration.py` passes all functional, authorization, security, and validation test cases.
- Both interfaces (Web UI + Streamlit Dashboard) operate cleanly against the same database.

### Completion Conditions
All `P12-T01` through `P12-T06` verified.

---

## Phase 13 — Testing and Validation

- **Objective:** Execute full-system regression testing, HTTP prototype security verification, SQL performance checks, data-accuracy audits, and Gravitas verification gates across the entire codebase.
- **Prerequisites:** Phase 12 complete.

### Tasks
- [x] `P13-T01`: Run complete Python unit & integration test suite (`tests/test_data_validation.py`, `test_database.py`, `test_oop_models.py`, `test_dsa.py`, `test_journey_engine.py`, `test_numpy_analytics.py`, `test_visualizations.py`, `test_dashboard_smoke.py`, `test_api_integration.py`).
- [x] `P13-T02`: Run security and scope audit: parameterized SQL check, HTTP prototype security controls (localhost bind, session expiry, CSRF, `413` size limits, sanitized errors, public-registration `commuter`-only & admin-provisioning RBAC checks), `.env`/credential leak scan (`git diff` / `git ls-files`), zero `commuter_type` check, zero excluded features check, and forbidden-framework dependency check.
- [x] `P13-T03`: Verify deterministic accuracy of route comparisons on 5+ representative Ahmedabad commuter corridors against manual spreadsheet/hand calculations and `ANALYTICS_METHODOLOGY.md` reproducible test cases.
- [x] `P13-T04`: Verify database `EXPLAIN` query plans, transaction rollback recovery, and trigger audit logs under simulated admin edits.
- [x] `P13-T05`: Execute Gravitas verification runner (`verify.py` / `run-checks.sh`) and record exact pass counts (`0` failures, `0` skipped assertions).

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
- [x] `P14-T01`: Write complete reproducible installation & runbook in `README.md` and `docs/SETUP_GUIDE.md` (venv setup, DB initialization, `.env.example`, launching localhost Web Prototype + Streamlit Dashboard).
- [x] `P14-T02`: Document API contracts (`docs/API_REFERENCE.md`) and user/admin walkthroughs (`docs/USER_GUIDE.md`).
- [x] `P14-T03`: Prepare academic demonstration script & architecture summary (`docs/DEMO_GUIDE.md`) covering LJU evaluation criteria (OOP, Category A + Category B Data Structures, Normalized SQL/ACID, NumPy/Matplotlib/Streamlit, Frontend).
- [x] `P14-T04`: Perform final clean-clone verification in a fresh directory/environment to confirm setup instructions work end-to-end.
- [x] `P14-T05`: Audit `roadmap.md` completion checklist, commit final verified documentation, push to `origin/main`, and confirm clean working tree.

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

- [ ] All Phases 0–14 tasks completed and verified with executable evidence. *(All authorized tasks complete; `P02-T06` intentionally deferred per Phase 2 no-synthetic boundary.)*
- [x] AMTS, BRTS, and Ahmedabad Metro routes, corridors/sections, stops, timetables, fare revisions, and source records accurately documented with clear `data_origin` provenance.
- [x] Normalized PostgreSQL/MySQL schema (BCNF/3NF), views, procedures, functions, triggers, and ACID transactions verified (with `commuter`/`admin` roles only).
- [x] Python OOP models and all 12 manually implemented Data Structures (Category A engine-integrated + Category B educational demos) tested and documented.
- [x] Deterministic Journey Engine, NumPy Analytics (strictly separating measured/scheduled/headway-estimated/synthetic data), Matplotlib charts, and Streamlit Dashboard operational.
- [x] HTML5/CSS3/Bootstrap 5/Vanilla JS ES6 interface connected cleanly to localhost-only academic prototype bridge with all baseline security controls and zero prohibited frameworks.
- [x] Zero excluded features present anywhere in codebase or UI.
- [x] Zero credentials committed; clean Git repository pushed to `https://github.com/jlwebcraft/Routify`.
