# Project Overview — Routify

**Full Title:** Ahmedabad Multimodal Public Transport Journey Intelligence Platform  
**Academic Context:** End-Semester Project, Lok Jagruti University (LJU)  
**Repository:** https://github.com/jlwebcraft/routify  
**Status:** Phase 0 — Project Foundation & Planning (Application implementation has not started)

---

## 1. Problem Statement

Daily commuters in **Ahmedabad, Gujarat, India**—including college students, young professionals, and regular office-goers—navigate three distinct public transport networks:

1. **AMTS** (Ahmedabad Municipal Transport Service — city buses)
2. **BRTS / Janmarg** (Ahmedabad Janmarg Limited — Bus Rapid Transit System)
3. **Ahmedabad Metro** (Gujarat Metro Rail Corporation — East-West Blue Line, North-South Red Line, and Gandhinagar/GIFT City corridors)

Currently, commuters lack a unified analytical platform designed to compare **multimodal journey combinations** across all three systems side-by-side using consistent metrics: total travel time, first/last-mile walking distance, expected waiting duration, transfer count, ticket expenditure, peak vs. off-peak variability, and monthly commuting cost.

---

## 2. Project Objective

Routify is a **deterministic transportation analytics and multimodal journey comparison platform** built to help Ahmedabad commuters evaluate, rank, and track public transport journeys across AMTS, BRTS, and Ahmedabad Metro, backed by:

- A **relational database** (PostgreSQL or MySQL, verified in Phase 3) storing normalized transit, fare, and user journey records.
- A **custom Python domain and data-structures layer** demonstrating OOP and 12 manually implemented data structures applied to real transit operations.
- A **NumPy + Matplotlib numerical analytics engine** exposed through an interactive **Streamlit analytics dashboard**.
- A **Bootstrap 5 + Vanilla JavaScript ES6 commuter & admin web interface** connected to the shared database via a documented Python standard-library HTTP/JSON boundary.

---

## 3. Target Audience

| Persona | Primary Needs |
|---|---|
| **College Students** | Minimizing daily/monthly fare expenditure, finding affordable AMTS/BRTS/Metro routes to campuses, saving favourite daily routes. |
| **Young Professionals** | Balancing journey duration vs. reliability during peak hours (08:30–11:00 and 17:30–20:30), reducing transfers. |
| **Daily Commuters** | Exploring nearby transport connections, checking stop directories, comparing single-mode vs. multimodal routes, tracking journey history. |
| **Platform Administrators** | Managing operator, stop, route, timetable, and fare-rule records with audit trails and validation safeguards. |

---

## 4. Key Analytical Dimensions

Routify evaluates and compares routes across nine core dimensions:

1. **Journey Duration** (in-vehicle travel time + walking + waiting)
2. **Walking Distance** (access, transfer, and egress walking segments)
3. **Waiting Time** (headway-derived deterministic waiting estimates, peak vs. off-peak)
4. **Number of Transfers** (mode-to-mode and route-to-route interchanges)
5. **Transportation Expenses** (mode-specific distance/zone/slab fare rules)
6. **Route Performance** (composite configurable weighted score)
7. **Journey Reliability** (headway stability and transfer-risk penalty index)
8. **Peak-Hour Commuting Patterns** (peak vs. non-peak comparison)
9. **Monthly Commuting Expenditure** (projected recurring cost for 22–26 working/college days)

> **Transparency Note:** Estimated journey times and reliability scores are deterministic calculations derived from published schedules, headway assumptions, and documented synthetic/cleaned datasets—never misrepresented as live GPS telemetry or machine-learning predictions.

---

## 5. Approved Functional Scope

All 27 approved capabilities are planned across Phases 1–14 of [roadmap.md](../roadmap.md):

1. User registration and authentication.
2. User profiles.
3. Commuter and administrator roles.
4. Journey planning.
5. AMTS transportation information.
6. BRTS transportation information.
7. Ahmedabad Metro information.
8. Multimodal journey planning.
9. Multiple route comparisons.
10. Journey duration calculations.
11. Walking distance calculations.
12. Waiting time calculations.
13. Transfer counting.
14. Transportation expense calculations.
15. Route recommendations.
16. Custom journey preferences.
17. Journey history.
18. Favourite routes.
19. Transport stop directory.
20. Nearby transport connections.
21. Route reliability analysis.
2. Python numerical analytics.
23. NumPy calculations.
24. Matplotlib visualizations.
25. Streamlit analytics dashboard.
26. Scenario simulation.
27. Administrator transport-data management.

---

## 6. Explicitly Excluded Features (Out of Scope)

To maintain strict project focus and scope boundaries, the following features are **explicitly excluded** and must **not** be introduced into the architecture, database schema, UI, or roadmap:

- Civic issue reporting.
- Community reporting.
- Footpath condition monitoring.
- Pedestrian accessibility scoring.
- Accessibility intelligence.
- Community feedback.
- User ratings and reviews.
- Footpath improvement simulations.
- Accessibility improvement simulations.

---

## 7. Related Documentation

- Master Plan: [roadmap.md](../roadmap.md)
- Technology Stack: [TECH_STACK.md](TECH_STACK.md)
- System Architecture: [ARCHITECTURE.md](ARCHITECTURE.md)
- Data Source Register: [DATA_SOURCE_REGISTER.md](data/DATA_SOURCE_REGISTER.md)
- Analytics Methodology: [ANALYTICS_METHODOLOGY.md](analytics/ANALYTICS_METHODOLOGY.md)
- Database Plan: [DB_DESIGN_PLAN.md](database/DB_DESIGN_PLAN.md)
- Testing Strategy: [TESTING_STRATEGY.md](testing/TESTING_STRATEGY.md)
