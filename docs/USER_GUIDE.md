# Routify — User & Administrator Guide

## 1. Commuter Walkthrough

Open `http://127.0.0.1:8000/` (when `python -m routify.api.server` is running).

1. **Create an Account (`register.html`):**
   - Enter full name (2–120 chars), email, password (≥ 8 chars), and confirmation.
   - Public registration strictly creates a `commuter` account (`role='commuter'`). No demographic category (`commuter_type`) is collected.
2. **Sign In (`login.html`):**
   - Authenticates against PostgreSQL using PBKDF2-HMAC-SHA256 verification.
   - Issues an `HttpOnly; SameSite=Lax` session cookie and an in-memory `X-CSRF-Token`.
3. **Profile & Preferences (`profile.html`):**
   - Update your display name (`PUT /api/profile`).
   - Customize the five journey preference weights (`weight_duration`, `weight_cost`, `weight_walking`, `weight_transfers`, `weight_stability`). The live indicator verifies they sum within `0.990–1.010`.
   - Set `max_walk_distance_m` (`1–5000 m`) and smart-card preference (`uses_smart_card`).
4. **Multimodal Journey Planner (`planner.html`):**
   - Use the stop filter inputs to narrow origin/destination stops loaded from `/api/stops`.
   - Choose distinct stops (`origin != destination`), period (`PEAK` / `OFF_PEAK`), and smart-card option.
   - Review ranked alternatives with duration, walking distance, waiting time, transfers, fare status (`VERIFIED`, `PROVISIONAL`, or `UNAVAILABLE` — never `₹0` for unavailable), and **Heuristic Journey Stability Indicator (Estimated — Not Live Reliability)**.
   - Click **Segments** to inspect per-leg duration basis (`scheduled`, `headway_estimated`, `walk_estimated`).
   - Use **Save history** (`POST /api/history`) or **Save favourite** (`POST /api/favourites`).
5. **Stop Directory & Routes (`directory.html`, `routes.html`):**
   - Filter AMTS, BRTS, and Ahmedabad Metro stops/routes by mode, search text, operational section, and `data_origin`.
   - **Nearby candidates** computes Haversine straight-line candidates only — proximity never implies a verified pedestrian path.
6. **Journey History & Favourites (`history.html`, `favourites.html`):**
   - View your account-scoped records enforced by PostgreSQL Row-Level Security (RLS).
   - Remove saved favourites with the confirmation dialog (`DELETE /api/favourites/<id>`).

## 2. Administrator Walkthrough

Administrator access (`role='admin'`) is enforced strictly server-side (`401` if unauthenticated, `403` for commuters). Client-side UI labels do not grant privileges.

Open `admin.html` while signed in as an administrator:

1. **Create or Update Stops (`POST /api/admin/stops`, `PUT /api/admin/stops/<id>`):**
   - Provide `stop_id`, `stop_name`, `mode_id`, `data_origin`, and `source_record_id`.
   - Coordinates must be supplied as a valid Ahmedabad pair (`22.80–23.36`, `72.24–72.88`) or left blank together.
   - Changes append an entry to `TransportAuditLog`.
2. **Create or Update Routes (`POST /api/admin/routes`, `PUT /api/admin/routes/<id>`):**
   - Operator IDs follow `OP_[A-Z0-9_]+` (`OP_AMTS`, `OP_AJL`, `OP_GMRC`).
   - `effective_to` cannot precede `effective_from`. Audited automatically by trigger `audit_transport_routes`.
3. **Create or Update Timetables (`POST /api/admin/timetables`, `PUT /api/admin/timetables/<id>`):**
   - Specify `day_type` (`WEEKDAY`, `WEEKEND`, `HOLIDAY`, `DAILY`), `period_type` (`PEAK`, `OFF_PEAK`, `ALL_DAY`), and optional `headway_minutes` (`1–360`).
   - Note: Current PostgreSQL `Timetables` departure columns are `TIME`; values `>= 24:00:00` are rejected with `422` rather than wrapped modulo 24h.
4. **Create or Update Fare Rules (`POST /api/admin/fares`, `PUT /api/admin/fares/<id>`):**
   - `data_origin` cannot be `openstreetmap`.
   - Preserve evidence-based `review_status` (`VERIFIED`, `PARTIALLY_VERIFIED`, `REQUIRES_REVIEW`). Never fabricate missing AMTS fares or mark unreviewed rules verified.
   - Audited automatically by trigger `audit_fare_rules`.
5. **Provisioning Subsequent Administrators:**
   - Only an existing authenticated administrator may call `POST /api/admin/users/provision-admin`, which creates the account and writes a `PROVISION_ADMIN` row in `TransportAuditLog`.

## 3. Streamlit Analytics Dashboard

Launch with `streamlit run dashboard/app.py` to explore read-only Overview KPIs, Routes & charts, Peak & expenditure (`Decimal` arithmetic), Heuristic Stability, and Scenarios & DSA educational demonstrations.
