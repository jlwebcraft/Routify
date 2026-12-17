# Routify — Ahmedabad Multimodal Public Transport Journey Intelligence Platform

**Academic Project:** End-Semester Project, Lok Jagruti University (LJU)  
**Repository:** https://github.com/jlwebcraft/routify  
**Current Status:** Phase 0 — Project Foundation & Planning Complete *(Application implementation starts in Phase 1)*

---

## 1. What Routify Is

**Routify** is a deterministic public transportation journey comparison and numerical analytics platform built for commuters in **Ahmedabad, Gujarat, India**. It evaluates single-mode and multimodal journeys across Ahmedabad's three primary public transit systems:

- **AMTS** (Ahmedabad Municipal Transport Service)
- **BRTS / Janmarg** (Ahmedabad Janmarg Limited)
- **Ahmedabad Metro** (Gujarat Metro Rail Corporation — Blue Line, Red Line, and Gandhinagar/GIFT City corridors)

---

## 2. Problem Addressed

Ahmedabad commuters currently rely on fragmented operator websites or single-mode lookups without a unified analytical tool to compare multimodal journeys across AMTS, BRTS, and Metro side-by-side. Routify resolves this gap by computing and comparing:

- Total journey duration (in-vehicle + walking + waiting)
- First/last-mile and interchange walking distance
- Deterministic headway-based waiting time
- Number of transfers
- Single-trip ticket expenses & monthly commuting expenditure
- Composite route performance score & deterministic reliability index
- Peak vs. off-peak commuting patterns

> **Analytical Honesty:** Routify uses deterministic schedule, headway, and geospatial calculations. Estimated durations and reliability metrics are not presented as live GPS telemetry or machine-learning predictions.

---

## 3. Target Audience

- **College Students** seeking low-cost daily/monthly commute combinations and student-budget route comparisons.
- **Young Professionals** balancing total commute duration, transfer count, and peak-hour reliability.
- **Daily Commuters** exploring nearby stops, multimodal interchanges, and favourite routes.
- **Transport Administrators** managing normalized stop, route, timetable, and fare-rule records with SQL audit trails.

---

## 4. Planned Core Features

- User registration, authentication, profile management, and Commuter/Admin roles
- Multimodal journey planner & side-by-side route comparison across AMTS, BRTS, and Metro
- Duration, walking distance, waiting time, transfer count, fare, and monthly expenditure calculators
- Configurable user preference weights, route recommendations, journey history, and favourite routes
- Transport-stop directory and nearby multimodal connection discovery
- Python OOP domain layer + 12 manually implemented Python data structures
- Normalized relational database (PostgreSQL or MySQL) with views, stored procedures, functions, triggers, and ACID transactions
- NumPy statistical analytics engine + Matplotlib visualizations + interactive Streamlit dashboard with scenario simulation

---

## 5. Approved Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | HTML5, CSS3, Bootstrap 5, Vanilla JavaScript ES6 |
| **Backend & Analytics** | Python 3, Python Standard Library (`http.server` JSON bridge), NumPy, Matplotlib, Streamlit |
| **Database** | PostgreSQL or MySQL (final selection verified in Phase 3) |
| **Testing & QA** | Python `unittest` / approved test runner, SQL verification tests, Gravitas reliability workflow |

Explicitly excluded technologies: React, Next.js, Node.js, Express, Flask, FastAPI, MongoDB.

---

## 6. Project Setup & Documentation Index

This repository currently contains **Phase 0 planning, architecture, data-source research, and verification documentation**:

- **Master Development Roadmap:** [roadmap.md](roadmap.md)
- **Project Overview & Scope Boundaries:** [docs/PROJECT_OVERVIEW.md](docs/PROJECT_OVERVIEW.md)
- **Approved Technology Stack:** [docs/TECH_STACK.md](docs/TECH_STACK.md)
- **System Architecture:** [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- **Data Source Register:** [docs/data/DATA_SOURCE_REGISTER.md](docs/data/DATA_SOURCE_REGISTER.md)
- **Data Acquisition Plan:** [docs/data/DATA_ACQUISITION_PLAN.md](docs/data/DATA_ACQUISITION_PLAN.md)
- **Data Processing Plan:** [docs/data/DATA_PROCESSING_PLAN.md](docs/data/DATA_PROCESSING_PLAN.md)
- **Data Dictionary:** [docs/data/DATA_DICTIONARY.md](docs/data/DATA_DICTIONARY.md)
- **Database Design Plan:** [docs/database/DB_DESIGN_PLAN.md](docs/database/DB_DESIGN_PLAN.md)
- **Analytics Methodology:** [docs/analytics/ANALYTICS_METHODOLOGY.md](docs/analytics/ANALYTICS_METHODOLOGY.md)
- **Testing Strategy:** [docs/testing/TESTING_STRATEGY.md](docs/testing/TESTING_STRATEGY.md)

Environment setup (`requirements.txt`, `.venv/`, database initialization, and application modules) begins in **Phases 1–4** as specified in [roadmap.md](roadmap.md).
