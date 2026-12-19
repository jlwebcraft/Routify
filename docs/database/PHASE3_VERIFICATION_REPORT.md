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

## 4. Security, Least-Privilege Logins, RLS & Admin Provisioning

- **Login Identities Provisioned (`database/provision_logins.py`, all `LOGIN INHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`):**
  - `routify_commuter_app` → member of `routify_commuter_role`
  - `routify_admin_app` → member of `routify_admin_role`
  - `routify_analytics_app` → member of `routify_analytics_ro`
  - Local DBA (`postgres` in `.env` `ROUTIFY_DBA_*` only) reserved strictly for schema migrations and `src/routify/db/loader.py` bulk ingestion. Application profiles reject `postgres` explicitly.
  - All login passwords generated locally with `secrets.token_urlsafe(24)` into Git-ignored `.env` (never printed or committed).
- **Row-Level Security (`database/05_security_rls_and_logins.sql`, `MIGRATION_05_EXIT=0`):**
  - `ENABLE` + `FORCE ROW LEVEL SECURITY` verified active (`relrowsecurity=t`, `relforcerowsecurity=t`) across all 6 user-owned tables: `users`, `userpreferences`, `journeys`, `journeysegments`, `journeyhistory`, `favouriteroutes` (**22 explicit policies**).
  - `vw_user_monthly_expenditure` hardened with `security_invoker = true` and revoked from `routify_analytics_ro`.
  - Stored procedures (`sp_record_journey_with_segments`, `sp_save_favourite_route`) enforce transaction-local `fn_current_app_user_id()`, raising `28000` (`UNAUTHENTICATED`) when unset and `42501` (`UNAUTHORIZED_USER_IMPERSONATION`) on cross-user calls.
- **Live Login Tests Verified (`tests/test_database.py`):**
  - Real `routify_commuter_app` login verified: catalog reads & `fn_calculate_fare` allowed; `password_hash`, cross-user reads/inserts/deletes, procedure impersonation, route/fare mutations, audit writes, `GRANT`, and `ALTER TABLE ... DISABLE TRIGGER` all denied (`42501` / `0` rows affected / `28000`).
  - Real `routify_admin_app` login verified: transport CRUD + audit triggers work; `DELETE`/`UPDATE`/`TRUNCATE` on `TransportAuditLog` and `CREATE ROLE` denied (`42501`).
  - Real `routify_analytics_app` login verified: `vw_route_summary` (`627/627`), `vw_multimodal_interchanges`, `vw_peak_vs_offpeak_metrics` allowed; `Users`, `password_hash`, `UserPreferences`, `FavouriteRoutes`, `TransportAuditLog`, `vw_user_monthly_expenditure`, and mutations denied (`42501`).
- **Loader Trigger Safety:** `src/routify/db/loader.py` executes `ALTER TABLE FareRules DISABLE TRIGGER audit_fare_rules` transactionally inside `with transaction(conn):` (verified live: deliberate `CHECK` failure rolls back the transaction and leaves `audit_fare_rules` enabled with `tgenabled = 'O'`).
- **Initial Admin Seeding (`database/seed_admin.py`):**
  - Defaults to `profile='admin'` (refuses `'commuter'`), interactive `getpass`, PBKDF2-HMAC-SHA256 (`260,000` iterations, unique 16-byte salt), refuses overwrite, logs `PROVISION_ADMIN` to `TransportAuditLog`. No default admin account created in `routify_db`.
- **Pre-Migration Backup:** Created outside Git at `scratch/routify_db_pre_sec_backup.dump` (`1,137,393` bytes, `PG_DUMP_EXIT=0`).
- **Academic Prototype Caveat:** Routify remains a localhost-only academic prototype, not a production internet-facing deployment.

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
