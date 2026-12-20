# Routify — Setup & Operations Runbook

Reproducible installation and run guide for **Routify** (localhost-only academic prototype).

## 1. Prerequisites

- **Python:** `3.13.5` (tested locally on Windows).
- **PostgreSQL:** `18.4` running on `127.0.0.1:5432` with `scram-sha-256` auth.
- **Git:** to clone `https://github.com/jlwebcraft/Routify`.
- **Optional (dev-time JS tests only):** local Node.js runtime (`tests/test_frontend_js.py` runs `node --check` and ESM assertions when present; zero Node project dependencies exist).

## 2. Clone and Python Virtual Environment

```powershell
git clone https://github.com/jlwebcraft/Routify.git
cd Routify
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Installed runtime dependencies (`requirements.txt`): `numpy==2.1.3`, `matplotlib==3.10.0`, `psycopg[binary]==3.3.10`, `streamlit==1.45.1`.

## 3. Environment Configuration (`.env`)

Copy `.env.example` to `.env` (Git-ignored; never commit real secrets) and fill in strong local passwords and a 256-bit HMAC key:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Required variable groups:
- `ROUTIFY_DB_HOST`, `ROUTIFY_DB_PORT`, `ROUTIFY_DB_NAME`, `ROUTIFY_DB_CONNECT_TIMEOUT`
- Least-privilege logins: `ROUTIFY_COMMUTER_DB_*`, `ROUTIFY_ADMIN_DB_*`, `ROUTIFY_ANALYTICS_DB_*`, `ROUTIFY_NONCE_CONSUMER_DB_*`
- Local-only setup/migration login: `ROUTIFY_DBA_DB_*`
- Identity-assertion signing key: `ROUTIFY_IDENTITY_KEY_ID`, `ROUTIFY_IDENTITY_HMAC_KEY`

## 4. Database Initialization (PostgreSQL 18.4)

Create the dedicated database `routify_db` (never modify unrelated databases), then apply the SQL scripts in order as DBA:

```powershell
psql -h 127.0.0.1 -p 5432 -U postgres -d postgres -c "CREATE DATABASE routify_db;"
psql -h 127.0.0.1 -p 5432 -U postgres -d routify_db -f database/01_schema.sql
psql -h 127.0.0.1 -p 5432 -U postgres -d routify_db -f database/02_views_and_indexes.sql
psql -h 127.0.0.1 -p 5432 -U postgres -d routify_db -f database/03_procedures_functions_triggers.sql
psql -h 127.0.0.1 -p 5432 -U postgres -d routify_db -f database/04_rbac_and_transactions.sql
psql -h 127.0.0.1 -p 5432 -U postgres -d routify_db -f database/05_security_rls_and_logins.sql
psql -h 127.0.0.1 -p 5432 -U postgres -d routify_db -f database/06_signed_identity_auth.sql
psql -h 127.0.0.1 -p 5432 -U postgres -d routify_db -f database/07_assertion_replay_protection.sql
psql -h 127.0.0.1 -p 5432 -U postgres -d routify_db -f database/08_trusted_nonce_consumer.sql
```

Provision least-privilege PostgreSQL logins, the HMAC signing key, the trusted nonce consumer, and the initial administrator account (controlled local seeding; there is no public admin-signup endpoint):

```powershell
python database/provision_logins.py
python database/provision_nonce_consumer.py
python database/provision_signing_key.py
python database/seed_admin.py
```

Load audited processed transit datasets into `routify_db` via `src/routify/db/loader.py` (see `docs/data/DATA_PROCESSING_PLAN.md` and `docs/database/PHASE3_VERIFICATION_REPORT.md` for dataset details).

## 5. Launching the Interfaces

### A. Supported Full-Application Runtime (`http://127.0.0.1:8000/`)

The Phase 12 Python server (`python -m routify.api.server`) is the **single supported integrated runtime** — it serves both `frontend/` and `/api/*` on the same origin (`http://127.0.0.1:8000/`), which preserves `HttpOnly; SameSite=Lax` cookies, `X-CSRF-Token` validation, and strict same-origin `fetch` calls with no CORS needed.

> **Why VS Code Live Server (`http://127.0.0.1:5500/`) is NOT supported:** Live Server serves static HTML/CSS/JS files only. Relative `/api/*` requests from port `5500` return `404`/`405` instead of reaching the Python API on port `8000`, breaking registration, login, stop loading, and journey planning. Always open **`http://127.0.0.1:8000/`**.

Use the standardized PowerShell lifecycle scripts (from `C:\Programming\SEM3\Routify`):

```powershell
# Start independently in background (checks PostgreSQL, reuses healthy instance, returns immediately)
.\scripts\start_routify.ps1

# Check PostgreSQL, API process, frontend, stop API, and same-origin contract
.\scripts\check_routify.ps1

# Stop only the verified Routify API process on port 8000
.\scripts\stop_routify.ps1
```

Inspect server logs (Git-ignored under `logs/`):

```powershell
Get-Content .\logs\routify_server.log -Tail 50
Get-Content .\logs\routify_server.err.log -Tail 50
```

Manual foreground launch (alternative):

```powershell
$env:PYTHONPATH = "src"
python -m routify.api.server
```

Open `http://127.0.0.1:8000/`. *(Academic localhost prototype only — do not expose publicly.)*

> **Restarting after backend code updates:** Static HTML/CSS/JS edits are served immediately on reload. If Python files under `src/routify/` change, run `.\scripts\stop_routify.ps1; .\scripts\start_routify.ps1` so the API loads the updated modules. Location search (`GET /api/locations/search`), Leaflet map tiles, and Valhalla pedestrian routing require outbound HTTPS access; when offline, local OSM footway fallback and stop-to-stop planning remain available with honest `UNAVAILABLE` walk status.

### B. Static UI Preview Only (no API)

```powershell
python -m http.server 8766 --bind 127.0.0.1 --directory frontend
```

*(Static layout preview only — authentication, stop loading, and journey planning do not work on port `8766` or `5500`.)*

### C. Streamlit Analytics Dashboard

```powershell
streamlit run dashboard/app.py
```

Connects read-only through the `analytics` PostgreSQL profile (`ROUTIFY_ANALYTICS_DB_*`).

## 6. Running Verification Tests

```powershell
python -m unittest discover -s tests -p "test_*.py"
```

Or via the Gravitas verifier:

```powershell
python .agents/skills/gravitas/scripts/verify.py --lang python --cmd "python -m unittest discover -s tests -p test_*.py" --json
```

See [docs/testing/VERIFICATION_REPORT.md](testing/VERIFICATION_REPORT.md) for the recorded Phase 13 results (`431` passing tests).

## 7. Quick Runtime Checks & Troubleshooting

### Verify API and Stops are Connected

```powershell
# With python -m routify.api.server running on 127.0.0.1:8000
Invoke-RestMethod http://127.0.0.1:8000/api/stops | ForEach-Object { $_.stops.Count }
```

### Common Problems

- **"Backend API not connected" on Registration or empty dropdowns on Planner:**
  - Opening `http://127.0.0.1:8766/` (`python -m http.server`) serves **static files only** — it returns `404`/`501` for `/api/*`.
  - Always launch the integrated bridge with `$env:PYTHONPATH = "src"; python -m routify.api.server` and open **`http://127.0.0.1:8000/`**.
- **`ModuleNotFoundError: No module named 'routify'`:**
  - Set `$env:PYTHONPATH = "src"` in the same PowerShell session before running `python -m routify.api.server`.
- **`503 DATABASE_UNAVAILABLE`:**
  - Confirm PostgreSQL `18.4` is listening on `127.0.0.1:5432` and `.env` defines all `ROUTIFY_*` credentials.
- **No routes returned for two valid stops:**
  - Routify never infers walking links from geographic proximity; cross-route trips require explicit recorded transfer edges. Select two stops served by a common active route (e.g., `AMC_186` → `AMC_7` on BRTS `12U-RO`, or `METRO_1` → `METRO_4` on `METRO_LINE_1`).
