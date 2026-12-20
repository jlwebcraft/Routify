# Routify — Ahmedabad Multimodal Public Transport Journey Intelligence Platform

**Academic Project:** End-Semester Project, Lok Jagruti University (LJU)  
**Repository:** https://github.com/jlwebcraft/Routify  
**Current Status:** Phases 0–14 Complete (`P02-T06` intentionally deferred per no-synthetic boundary) + Post-Completion Location-Based Routing & Recommendations · **452 Tests Passing (`VERDICT: PASS`)**

---

## 1. What Routify Is

**Routify** is a deterministic public transportation journey comparison and numerical analytics platform built for commuters in **Ahmedabad, Gujarat, India**. It evaluates single-mode and multimodal journeys across Ahmedabad's three primary public transit systems:

- **AMTS** (Ahmedabad Municipal Transport Service)
- **BRTS / Janmarg** (Ahmedabad Janmarg Limited)
- **Ahmedabad Metro** (Gujarat Metro Rail Corporation — corridors, operational sections, timetables, and fare revisions verified from official GMRC sources in Phase 1)

---

## 2. Problem Addressed

Ahmedabad commuters currently rely on fragmented operator portals without a unified analytical tool to compare multimodal journeys across AMTS, BRTS, and Metro side-by-side. Routify computes and compares:

- Total journey duration (scheduled ride time + walking + headway waiting)
- Walking distance within a journey and between connecting public transport stops
- Deterministic headway-based waiting time
- Number of transfers
- Single-trip ticket expenses & monthly commuting expenditure
- Composite route performance score & Heuristic Journey Stability Indicator *(heuristic/estimated, not live reliability)*
- Peak vs. off-peak commuting patterns

> **Analytical Honesty:** Routify uses deterministic schedule, headway, and geospatial calculations. Estimated durations, waiting times, and the Heuristic Journey Stability Indicator are derived from documented timetables and configurable assumptions—never misrepresented as live GPS telemetry, actual delay predictions, or empirical on-time performance. Measured, scheduled, headway-estimated, and synthetic series are always kept strictly separated.

---

## 3. Target Audience & Account Provisioning Policy

- **Target Audience:** College students, young professionals, and daily commuters in Ahmedabad.
- **Account Roles:** `commuter` and `admin` only (no mandatory `commuter_type` / employment / demographic profile categories). Public registration strictly creates `commuter` accounts only; the initial `admin` is provisioned via controlled local database seeding, and subsequent `admin` accounts can only be authorized by an existing authenticated `admin` with backend audit logging. Commuters customize preference weights directly.

---

## 4. Planned Core Features

- User registration, authentication, profile management, and Commuter/Admin roles
- Multimodal journey planner & side-by-side route comparison across AMTS, BRTS, and Metro
- Duration, walking distance, waiting time, transfer count, fare, and monthly expenditure calculators
- Configurable user preference weights, route recommendations, journey history, and favourite routes
- Transport-stop directory and nearby multimodal connection discovery
- Python OOP domain layer + 12 manually implemented Python data structures (split cleanly into journey-engine integrations and interactive educational demonstrations)
- Normalized relational database (PostgreSQL or MySQL) with views, stored procedures, functions, triggers, ACID transactions, and source-revision history
- NumPy statistical analytics engine + Matplotlib visualizations + interactive Streamlit dashboard with scenario simulation

---

## 5. Approved Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | HTML5, CSS3, Bootstrap 5, Vanilla JavaScript ES6 |
| **Backend & Analytics** | Python 3, Python Standard Library (`http.server` localhost-only academic prototype bridge), NumPy, Matplotlib, Streamlit |
| **Database** | PostgreSQL 18.4 (`routify_db`, `psycopg[binary]==3.3.10`, zero ORM) |
| **Testing & QA** | Python `unittest` / approved test runner, SQL verification tests, HTTP prototype security tests, Gravitas reliability workflow |

Explicitly excluded technologies: React, Next.js, Node.js, Express, Flask, FastAPI, MongoDB.

---

## 6. Phase 9 Streamlit Dashboard

Install the approved dependencies with `python -m pip install -r requirements.txt`, configure the PostgreSQL analytics profile using the existing `ROUTIFY_DB_*` and `ROUTIFY_ANALYTICS_DB_*` environment variables, then launch with `streamlit run dashboard/app.py`. The application performs read-only, parameterized queries using the analytics profile. Missing database configuration and connection failures are reported without exposing credential values.

The dashboard provides Overview, Routes & charts, Peak & expenditure, and Scenarios & DSA views. Filters explicitly select transport mode, period, endpoints, smart-card use, and `data_origin`; synthetic records are excluded by default. Route comparisons call the Phase 6 planner using actual route-stop, timetable, and eligible fare-rule records. Since the schema has no verified pedestrian transfer-edge source, it compares only same-route paths and explains when cross-route multimodal paths are unavailable. It does not infer walking connections from geographic proximity.

Fare totals use the Phase 6 fare calculator and Phase 7 Decimal expenditure API. VERIFIED, PROVISIONAL, and UNAVAILABLE statuses remain distinct; AMTS fares with no eligible verified source remain unavailable, and smart-card discounts are applied only when explicitly selected and permitted by verified rules. One-way, round-trip daily, weekly, and monthly amounts state the configured commuting-day assumptions.

The chart gallery embeds the Phase 8 journey-breakdown, cost-duration, monthly expenditure, and heuristic-stability figures. Measured, scheduled, headway-estimated, and synthetic series stay separate. Stored PEAK/OFF_PEAK aggregate rows are not converted into invented timestamp observations. The Heuristic Journey Stability Indicator is a configurable design heuristic, not an empirical reliability score or live-delay prediction. Scenario outputs are deterministic what-if results and do not mutate source records. Preference scenarios include the approved profiles and custom duration, cost, walking, transfer, and stability weights, normalized by the existing Phase 6 scorer.

## 7. Phases 10–11 Web Frontend (HTML5/CSS3/Bootstrap 5 & Vanilla ES6)

The responsive commuter and administrator web UI is in `frontend/`, with modular Vanilla JavaScript ES6 client logic in `frontend/js/`. It covers sign-in, commuter registration (with password confirmation and zero role/demographic fields), profile/preferences (live weight-sum checks), journey planning (stop filter autocomplete, `origin != destination` validation, expandable segments, fare-status preservation), stop directory, route/corridor filtering, history, favourites, and schema-aligned administrator forms with confirmation dialogs. Client-side requests use a same-origin, in-memory CSRF-aware `fetch` wrapper targeting `/api/*`; when no Phase 12 localhost API is running, forms report clearly that nothing was saved or authenticated.

Preview locally (static UI only) with `python -m http.server 8766 --bind 127.0.0.1 --directory frontend` and open `http://127.0.0.1:8766/`, or run the **Phase 12 localhost-only academic prototype server** (serving both `frontend/` and `/api/*` against PostgreSQL 18.4) with:

```powershell
$env:PYTHONPATH = "src"
python -m routify.api.server
```

Then open `http://127.0.0.1:8000/`. Bootstrap CSS is loaded from jsDelivr; zero third-party JS frameworks, ORMs, or Node.js runtime dependencies are included. See [docs/FRONTEND_GUIDE.md](docs/FRONTEND_GUIDE.md) and [docs/API_REFERENCE.md](docs/API_REFERENCE.md) for module inventory, endpoints, auth/CSRF rules, and security boundaries.

## 8. Project Setup & Documentation Index

Start with [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md) for step-by-step installation, PostgreSQL 18.4 initialization, `.env` configuration, and launching both interfaces.

- **Master Development Roadmap:** [roadmap.md](roadmap.md)
- **Setup & Operations Runbook:** [docs/SETUP_GUIDE.md](docs/SETUP_GUIDE.md)
- **API Reference (Phase 12):** [docs/API_REFERENCE.md](docs/API_REFERENCE.md)
- **User & Administrator Guide:** [docs/USER_GUIDE.md](docs/USER_GUIDE.md)
- **Academic Demo Guide (LJU):** [docs/DEMO_GUIDE.md](docs/DEMO_GUIDE.md)
- **Frontend Guide (Phases 10–11):** [docs/FRONTEND_GUIDE.md](docs/FRONTEND_GUIDE.md)
- **Phase 13 Verification Report:** [docs/testing/VERIFICATION_REPORT.md](docs/testing/VERIFICATION_REPORT.md)
- **Location-Based Routing Design:** [docs/analysis/LOCATION_BASED_ROUTING_DESIGN.md](docs/analysis/LOCATION_BASED_ROUTING_DESIGN.md)
- **Ride-Hailing API Feasibility:** [docs/analysis/RIDE_HAILING_API_FEASIBILITY.md](docs/analysis/RIDE_HAILING_API_FEASIBILITY.md)
- **Project Overview & Scope Boundaries:** [docs/PROJECT_OVERVIEW.md](docs/PROJECT_OVERVIEW.md)
- **Approved Technology Stack:** [docs/TECH_STACK.md](docs/TECH_STACK.md)
- **System Architecture & Prototype Security:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **DSA Complexity Analysis:** [docs/DSA_COMPLEXITY_ANALYSIS.md](docs/DSA_COMPLEXITY_ANALYSIS.md)
- **Data Source Register:** [docs/data/DATA_SOURCE_REGISTER.md](docs/data/DATA_SOURCE_REGISTER.md)
- **Data Acquisition Plan:** [docs/data/DATA_ACQUISITION_PLAN.md](docs/data/DATA_ACQUISITION_PLAN.md)
- **Data Processing Plan:** [docs/data/DATA_PROCESSING_PLAN.md](docs/data/DATA_PROCESSING_PLAN.md)
- **Data Dictionary:** [docs/data/DATA_DICTIONARY.md](docs/data/DATA_DICTIONARY.md)
- **Database Design Plan:** [docs/database/DB_DESIGN_PLAN.md](docs/database/DB_DESIGN_PLAN.md)
- **Analytics Methodology:** [docs/analytics/ANALYTICS_METHODOLOGY.md](docs/analytics/ANALYTICS_METHODOLOGY.md)
- **Testing Strategy:** [docs/testing/TESTING_STRATEGY.md](docs/testing/TESTING_STRATEGY.md)
