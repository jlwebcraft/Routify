# Phase 3 Database Verification Report — Routify

- **Phase:** Phase 3 — Database Design and Implementation
- **Database:** `routify_db` (dedicated; unrelated local DBs `Test`, `stamply`, `supply_chain_db` untouched)
- **Selected DBMS:** PostgreSQL **18.4** (`PostgreSQL 18.4 on x86_64-windows, compiled by msvc-19.44.35227, 64-bit`)
- **Windows Service:** `postgresql-x64-18` (`Running`, `Automatic`), `127.0.0.1:5432`, `scram-sha-256`
- **MySQL / MariaDB Status:** Not installed locally
- **Python & Driver:** Python `3.13.5`, `psycopg[binary]==3.3.10` (DB-API 2.0, zero ORM / zero SQLAlchemy)

---

## 1. Schema Execution Summary

All 4 SQL scripts executed cleanly on a fresh `routify_db` with `ON_ERROR_STOP=1`:
1. `database/01_schema.sql` — exit `0` (`16` tables created)
2. `database/02_views_and_indexes.sql` — exit `0` (`7` indexes, `4` views created)
3. `database/03_procedures_functions_triggers.sql` — exit `0` (`2` stored procedures, `1` function, `2` trigger functions & triggers created)
4. `database/04_rbac_and_transactions.sql` — exit `0` (`3` least-privilege NOLOGIN roles configured)

Enabled triggers verified via `pg_trigger`:
- `audit_fare_rules`: `tgenabled = 'O'` (enabled)
- `audit_transport_routes`: `tgenabled = 'O'` (enabled)

---

## 2. Live Loaded Row Counts & Idempotency (`src/routify/db/loader.py`)

Loaded via parameterized `psycopg` v3 transactions (`ON CONFLICT DO NOTHING`) and verified idempotent on a second consecutive run:

| Table | Row Count | Notes |
|---|---:|---|
| `sourcerecords` | **13** | Exact Phase 1/2 provenance records with SHA-256 hashes |
| `transportmodes` | **3** | `AMTS`, `BRTS`, `METRO` (`base_reliability_score` absent) |
| `transportoperators` | **3** | `OP_AMTS`, `OP_AJL`, `OP_GMRC` (`GTSL` excluded) |
| `transportstops` | **3,183** | `3,129` GTFS (`AMTS`/`BRTS`) + `54` Metro (`NULL` coords preserved honestly) |
| `transportroutes` | **627** | `474` AMTS + `149` BRTS + `4` Metro corridors |
| `routestops` | **41,731** | Representative trip per `(route_id, direction)` + `57` Metro rows |
| `timetables` | **623** | `DAILY` / `ALL_DAY` only (`is_estimated = TRUE`; zero fake `PEAK`/`OFF_PEAK` splits) |
| `farerules` | **108,923** | `BRTS`: `36,290` `ADULT` + `36,290` `CHILD` + `36,290` `LUGGAGE`; `METRO`: `53` `STANDARD` (`REQUIRES_REVIEW`); `AMTS`: **`0`** (`UNAVAILABLE`) |
| `transportauditlog` | **628** | `627` route trigger entries + `1` bulk fare summary entry |
| `users`, `userpreferences`, `journeys`, `journeysegments`, `journeyhistory`, `favouriteroutes`, `journeyanalytics` | **0** | Clean (no fabricated defaults, no synthetic logs) |

Data-quality checks verified:
- `GTSL` stops or operators loaded: **`0`**
- `AMTS` fare rules fabricated: **`0`**
- `METRO` stops with honest `NULL` coordinates: **`54/54`**
- `data/synthetic/` files loaded: **`0`** (empty directory handled gracefully)

---

## 3. Real `EXPLAIN ANALYZE` Query Plan Evidence (PostgreSQL 18.4, post-`ANALYZE`)

1. **`RouteStops(stop_id, route_id)` lookup (`stop_id = 'AMC_10365'`):**
   - `Index Only Scan using idx_routestops_stop_route on routestops` — `Heap Fetches: 0`, `rows=34`, `Execution Time: 0.045 ms`.
2. **`TransportStops(mode_id, is_interchange)` lookup (`mode_id = 'BRTS' AND is_interchange = TRUE`):**
   - `Index Scan using idx_stops_mode_interchange on transportstops` — `rows=10`, `Execution Time: 0.023 ms`.
3. **Partial composite `FareRules` zone-pair lookup (over `108,923` rows):**
   - `Index Scan using idx_farerules_zone_lookup on farerules` — `rows=1`, `Execution Time: 0.062 ms`.
4. **`JourneyHistory(user_id, viewed_or_selected_at DESC)` lookup (empty table):**
   - `Seq Scan on journeyhistory` — `rows=0`, `Execution Time: 0.019 ms` (planner appropriately skips index on 0-row table).

---

## 4. Security, RBAC & Initial Admin Setup Verification

- **Roles verified live via `SET LOCAL ROLE` inside rolled-back transactions (`test_rbac_least_privilege_roles`):**
  - `routify_commuter_role`: read catalog + `fn_calculate_fare`; denied `DELETE` on `TransportRoutes`, `INSERT` on `TransportAuditLog`, and `SELECT password_hash` on `Users`.
  - `routify_analytics_ro`: read analytical views; denied `DELETE` on `JourneyAnalytics` and `SELECT email` on `Users`.
  - `routify_admin_role`: can `INSERT` into `TransportRoutes` (firing audit trigger); denied `DELETE` on `TransportAuditLog`.
- **Initial Admin Seeding (`database/seed_admin.py`):**
  - Interactive `getpass` input, PBKDF2-HMAC-SHA256 (`260,000` iterations, random 16-byte salt verified unique), refuses to overwrite an existing admin, logs `PROVISION_ADMIN` to `TransportAuditLog`. No default admin account created in `routify_db`.

---

## 5. Runbook (Fresh Setup & Verification)

```powershell
# 1. Create database (once) and execute all 4 SQL scripts
$pgBin = "C:\Program Files\PostgreSQL\18\bin"
& "$pgBin\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d postgres -c "CREATE DATABASE routify_db;"
& "$pgBin\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d routify_db -v ON_ERROR_STOP=1 -f database/01_schema.sql
& "$pgBin\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d routify_db -v ON_ERROR_STOP=1 -f database/02_views_and_indexes.sql
& "$pgBin\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d routify_db -v ON_ERROR_STOP=1 -f database/03_procedures_functions_triggers.sql
& "$pgBin\psql.exe" -h 127.0.0.1 -p 5432 -U postgres -d routify_db -v ON_ERROR_STOP=1 -f database/04_rbac_and_transactions.sql

# 2. Load Phase 2 processed data (set ROUTIFY_DB_* env vars first; never commit .env)
$env:PYTHONPATH = "src"
python -m routify.db.loader

# 3. Optional: provision initial admin interactively (never hardcoded)
python database/seed_admin.py

# 4. Run full test suite (includes live PostgreSQL integration tests)
python -m unittest discover -s tests -p "test_*.py" -v
```
