# Technology Stack Specification — Routify

This document defines the **approved** technologies, runtime boundaries, and explicitly **prohibited** frameworks for Routify. Any deviation requires documented justification and explicit project approval before implementation.

---

## 1. Approved Technology Matrix

| Layer | Approved Technologies | Role in Routify | Notes / Version Boundary |
|---|---|---|---|
| **Frontend (Commuter & Admin UI)** | **HTML5**, **CSS3**, **Bootstrap 5**, **Vanilla JavaScript ES6** | Responsive multi-page commuter portal, journey planner, route comparison views, stop directory, user profile, history/favourites, and admin data forms. | Pure ES6 modules (`fetch`, DOM APIs, client-side validation); no React/Node build pipeline. |
| **Core Backend & Domain Logic** | **Python 3** (verified: `3.13.5` locally), **Python Standard Library** (`http.server`, `json`, `csv`, `urllib`, `math`, `datetime`, `hashlib`, `hmac`, `secrets`, `os`, `pathlib`, `logging`, `unittest`, `dataclasses`, `typing`) | Domain OOP models, 12 manual Python data structures, journey routing & scoring engine, data cleaning scripts, and a **localhost-only academic prototype** HTTP/JSON bridge for the HTML/JS frontend. | No third-party web frameworks (no Flask, FastAPI, Django, Express). |
| **Numerical & Visual Analytics** | **NumPy**, **Matplotlib** | Vectorized journey statistics, cost projections, Heuristic Journey Stability Indicators, peak/off-peak analysis, and static/embedded analytical charts. | Deterministic/heuristic calculations; no unnecessary ML libraries. |
| **Analytics Dashboard** | **Streamlit** | Separate interactive Python dashboard for exploratory analytics, Matplotlib chart rendering, route comparison matrices, and scenario simulation. | Runs as a dedicated interface connected to the shared database. |
| **Relational Database** | **PostgreSQL** or **MySQL** (final choice locked in Phase 3 after local environment verification) | Normalized BCNF/3NF storage, constraints, views, stored procedures, functions, triggers, ACID transactions, and audit trails. | Connected via an approved minimal Python DB-API driver (`psycopg`/`psycopg2` for PostgreSQL or `mysql-connector-python`/`pymysql` for MySQL), pinned in `requirements.txt` during Phase 3. |
| **Testing & Quality** | **Python `unittest`** (stdlib) and/or **`pytest`** (if approved in Phase 13), **Gravitas verification scripts** | Unit tests for OOP, 12 data structures, journey calculations, NumPy analytics, DB integration tests, HTTP prototype security tests, and static checks. | Tests must execute real assertions against code/DB—no test theater. |
| **Version Control** | **Git** (`main` branch), **GitHub** (`jlwebcraft/Routify`) | Source tracking, reproducible commits, clean working tree. | Never commit `.env`, credentials, or large raw binary datasets. |

---

## 2. Strictly Prohibited Technologies

The following technologies are **explicitly excluded** and must **not** be introduced:

- **React**
- **Next.js**
- **Node.js**
- **Express**
- **Flask**
- **FastAPI**
- **MongoDB** (or any NoSQL document store replacing the relational DBMS requirement)
- **Undocumented third-party backend frameworks** or unnecessary heavy dependencies (e.g., ORMs that hide SQL learning objectives, or ML frameworks where no labelled ML training task exists).

---

## 3. Interface & Integration Boundary Decision

Routify separates its two user-facing interfaces cleanly as follows:

1. **Commuter & Admin Web Application (`frontend/` + Python stdlib `http.server` academic prototype bridge):**
   - Static HTML5 / CSS3 / Bootstrap 5 / Vanilla JS ES6 pages served alongside JSON API endpoints by Python's standard-library `http.server` (`ThreadingHTTPServer`) bound strictly to `127.0.0.1` (localhost-only).
   - **Account Provisioning Policy:** Public registration (`frontend/register.html` / `/api/auth/register`) strictly creates `commuter` accounts only and ignores/rejects any client-supplied `role`; the initial `admin` is created via a controlled local setup/seeding script (never a public endpoint); subsequent `admin` accounts can only be provisioned by an authenticated existing `admin` with backend authorization and audit logging.
   - **Important Security Boundary:** This `http.server` bridge is an **academic prototype** designed for local demonstration and evaluation. It is **not production-ready for public internet deployment** and must never be exposed on `0.0.0.0` or public networks without placing a hardened production reverse proxy/WSGI stack in front of it (outside project scope). See [ARCHITECTURE.md](ARCHITECTURE.md#4-http-prototype-security--reliability-requirements) for mandatory security controls.
2. **Analytics & Simulation Dashboard (`dashboard/`):**
   - Built with **Streamlit**, reading directly from the **same PostgreSQL/MySQL database** and calling the **same Python NumPy/Matplotlib analytics modules**.

---

## 4. Environment & Dependency Management

- Python dependencies will be pinned in a root `requirements.txt` starting in Phase 3/4 once the database driver and approved scientific packages (`numpy`, `matplotlib`, `streamlit`) are installed inside a local `.venv/` (excluded from Git via `.gitignore`).
- Configuration values (database host, port, name, user, password, session secret) must be loaded from environment variables (`.env` locally, documented in `.env.example` with placeholder values only).
