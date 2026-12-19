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
| **Relational Database** | **PostgreSQL 18.4** (verified locally: `postgresql-x64-18` service running on `127.0.0.1:5432`, `scram-sha-256`; MySQL not installed) | Normalized BCNF/3NF storage, constraints, views, stored procedures, functions, triggers, ACID transactions, RBAC roles, and audit trails. | Dedicated database `routify_db`. Connected via `psycopg[binary]==3.3.10` (Python DB-API 2.0, zero ORM / zero SQLAlchemy). |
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

- Python dependencies are pinned in the root [requirements.txt](../requirements.txt). Phase 3 pins only the approved minimal PostgreSQL DB-API driver (`psycopg[binary]==3.3.10`). Scientific packages (`numpy`, `matplotlib`, `streamlit`) will be pinned when introduced in Phases 7–9.
- Configuration values (database host, port, name, user, password, session secret) must be loaded from environment variables (`.env` locally, documented in [`.env.example`](../.env.example) with placeholder values only). Never commit `.env` or real credentials.
- **DBMS Selection Record (P03-T01):** PostgreSQL 18.4 was selected because `postgresql-x64-18` (`PostgreSQL 18.4 on x86_64-windows, compiled by msvc-19.44.35227, 64-bit`) is installed, running automatically on `localhost:5432`, accepts `scram-sha-256` authenticated local connections, supports full SQL standard procedures/functions/triggers/savepoints/RBAC/RLS, and MySQL/MariaDB is not installed. Existing unrelated local databases (`Test`, `stamply`, `supply_chain_db`) are never touched; Routify uses its own dedicated `routify_db`.
- **Least-Privilege DB Login Separation, Trusted Nonce Consumption & Replay Protection (Phase 3 Hardening):** Normal application runtimes never connect as the `postgres` superuser. `src/routify/db/connection.py` enforces five explicit profiles (`commuter` → `routify_commuter_app`, `admin` → `routify_admin_app`, `analytics` → `routify_analytics_app`, `nonce_consumer` → `routify_nonce_consumer`, and local-only `dba` for migrations/bulk ingestion). RLS policies on all 6 user-owned tables verify HMAC-SHA256 backend-signed assertions via `pgcrypto 1.4` and pre-committed single-use nonce consumption bound to `(pg_backend_pid(), txid)` inside private schema `routify_internal` (owned by non-superuser `routify_auth_verifier`). `public.fn_consume_identity_assertion()` is executable exclusively by the dedicated `NOINHERIT`, zero-table-grant `routify_nonce_consumer` login (never by commuter/admin/analytics roles), and `public.fn_bind_identity_assertion()` has no transactional `INSERT` fallback, closing the direct-SQL rollback replay path. `bind_signed_identity_assertion()` fails closed if `nonce_consumer` credentials are missing. Local passwords and `ROUTIFY_IDENTITY_HMAC_KEY` reside strictly in Git-ignored `.env`. *(Localhost-only academic prototype; not for public internet deployment.)*
