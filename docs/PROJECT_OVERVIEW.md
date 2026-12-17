# Project Overview — Routify

**Full Title:** Ahmedabad Multimodal Public Transport Journey Intelligence Platform  
**Academic Context:** End-Semester Project, Lok Jagruti University (LJU)  
**Repository:** https://github.com/jlwebcraft/Routify  
**Status:** Phase 0 — Project Foundation & Final Audit Complete *(Application implementation starts in Phase 1)*

---

## 1. Problem Statement

Daily commuters in **Ahmedabad, Gujarat, India** navigate three distinct public transport networks:

1. **AMTS** (Ahmedabad Municipal Transport Service — city buses)
2. **BRTS / Janmarg** (Ahmedabad Janmarg Limited — Bus Rapid Transit System)
3. **Ahmedabad Metro** (Gujarat Metro Rail Corporation — corridors and operational sections verified against official GMRC resources in Phase 1)

Currently, commuters lack a unified analytical platform designed to compare **multimodal journey combinations** across all three systems side-by-side using consistent metrics: total travel time, journey walking distance, expected waiting duration, transfer count, ticket expenditure, peak vs. off-peak variability, and monthly commuting cost.

---

## 2. Project Objective

Routify is a **deterministic transportation analytics and multimodal journey comparison platform** built to help Ahmedabad commuters evaluate, rank, and track public transport journeys across AMTS, BRTS, and Ahmedabad Metro, backed by:

- A **relational database** (PostgreSQL or MySQL, verified in Phase 3) storing normalized transit, fare, source provenance, and user journey records.
- A **custom Python domain and data-structures layer** demonstrating OOP and 12 manually implemented data structures (split cleanly between structures integrated into the journey engine and interactive educational demonstrations).
- A **NumPy + Matplotlib numerical analytics engine** exposed through an interactive **Streamlit analytics dashboard**.
- A **Bootstrap 5 + Vanilla JavaScript ES6 commuter & admin web interface** connected to the shared database via a localhost-only academic Python standard-library HTTP/JSON prototype bridge.

---

## 3. Target Audience & Account Roles

- **Target Audience:** College students, young professionals, and daily commuters in Ahmedabad who want transparent cost, duration, walking, and transfer comparisons.
- **User Account Roles (Strictly Two Roles):**
  1. **`commuter`:** Plans journeys, configures custom preference weights directly (without declaring employment, student, or demographic categories), views stops/routes, saves favourite routes, and manages journey history.
  2. **`admin`:** Manages transport operators, stops, routes, timetables, and fare rules with SQL audit trails.

> **User Profile Boundary:** Routify does **not** collect or require `commuter_type` (`student` / `working professional` / `general commuter`) on registration, user profiles, database tables, or dashboard demographic filters.

---

## 4. Key Analytical Dimensions

Routify evaluates and compares routes across nine core dimensions:

1. **Journey Duration** (scheduled ride time + walking + waiting)
2. **Walking Distance** (journey walking segments and walking transfers between connecting public transport stops)
3. **Waiting Time** (headway-derived deterministic waiting estimates)
4. **Number of Transfers** (mode-to-mode and route-to-route interchanges)
5. **Transportation Expenses** (mode-specific zone/distance/slab fare rules)
6. **Route Performance** (composite configurable preference-weighted score)
7. **Heuristic Journey Stability Indicator** (configurable assumption-based indicator derived from mean scheduled headway, transfer count, and missing-headway penalty; distinct from empirical transport reliability and never claiming to predict live delays)
8. **Peak-Hour Commuting Patterns** (peak vs. off-peak comparison)
9. **Monthly Commuting Expenditure** (projected recurring cost for user-selected commute days)

> **Transparency Note:** Estimated journey times, waiting times, and the Heuristic Journey Stability Indicator are deterministic/heuristic calculations derived from documented timetables, headway formulas, and configurable design assumptions—never misrepresented as live GPS telemetry, machine-learning predictions, or empirical on-time performance.

---

## 5. Approved Functional Scope

- User registration and authentication (`commuter` and `admin` roles)
- User profiles and custom journey preferences
- Journey planning across AMTS, BRTS, and Ahmedabad Metro
- Multimodal journey comparison and route recommendations
- Journey duration, walking distance (as a journey segment), waiting time, transfer count, and expense calculations
- Transport-stop directory and nearby transport connections
- Journey history and favourite routes
- Numerical analytics (NumPy + Matplotlib), Streamlit analytics dashboard, and scenario simulation
- Administrator transport-data management

---

## 6. Permanently Excluded Features (Out of Scope)

To maintain strict project focus and scope boundaries, the following features are **permanently excluded** and must **never** be introduced into the architecture, database schema, UI, or roadmap:

- Civic issue reporting.
- Community reporting.
- Pedestrian infrastructure monitoring.
- Footpath condition monitoring.
- Accessibility scoring.
- Accessibility intelligence.
- Community feedback.
- User ratings and reviews.
- Footpath improvement simulations.
- Accessibility improvement simulations.

> **OSM Walking-Network Boundary:** OpenStreetMap walking-network data may be used **only** to calculate walking distances within a journey and between connecting public transport stops. It must not become an infrastructure-condition or accessibility-monitoring module.

---

## 7. Related Documentation

- Master Plan: [roadmap.md](../roadmap.md)
- Technology Stack: [TECH_STACK.md](TECH_STACK.md)
- System Architecture: [ARCHITECTURE.md](ARCHITECTURE.md)
- Data Source Register: [DATA_SOURCE_REGISTER.md](data/DATA_SOURCE_REGISTER.md)
- Analytics Methodology: [ANALYTICS_METHODOLOGY.md](analytics/ANALYTICS_METHODOLOGY.md)
- Database Plan: [DB_DESIGN_PLAN.md](database/DB_DESIGN_PLAN.md)
- Testing Strategy: [TESTING_STRATEGY.md](testing/TESTING_STRATEGY.md)
