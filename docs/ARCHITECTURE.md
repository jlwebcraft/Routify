# System Architecture — Routify

**Project:** Routify — Ahmedabad Multimodal Public Transport Journey Intelligence Platform  
**Design Style:** Layered Modular Monolith with Dual Presentation Interfaces & Shared Relational Database

---

## 1. High-Level Architecture Diagram

```
+-------------------------------------+       +-------------------------------------+
|   Commuter & Admin Web Interface    |       |   Streamlit Analytics Dashboard     |
| (HTML5 / CSS3 / Bootstrap 5 / ES6)  |       | (Streamlit + NumPy + Matplotlib)    |
+------------------+------------------+       +------------------+------------------+
                   | HTTP / JSON (fetch)                         | Direct Python Imports
                   v                                             |
+-------------------------------------+                          |
|  Python Stdlib HTTP/JSON Bridge     |                          |
|  (http.server.ThreadingHTTPServer)  |                          |
+------------------+------------------+                          |
                   |                                             |
                   +----------------------+----------------------+
                                          |
                                          v
+-----------------------------------------------------------------------------------+
|                         Shared Python Core Domain & Engines                       |
|                                                                                   |
|  +------------------------+  +------------------------+  +---------------------+  |
|  |   OOP Domain Models    |  | Custom Data Structures |  |  Journey & Routing  |  |
|  | User, Stop, Route,     |  | Stack, Queue, CircQ,   |  |  Engine (AMTS,      |  |
|  | Segment, Journey, Fare |  | PriorityQ, LL, BST,    |  |  BRTS, Metro, Walk, |  |
|  |                        |  | AVL, Min/MaxHeap, Hash |  |  Transfers, Scoring)|  |
|  +------------------------+  +------------------------+  +---------------------+  |
|                                                                                   |
|  +------------------------+  +------------------------+  +---------------------+  |
|  | NumPy Analytics Engine |  | Matplotlib Visualizer  |  |  Data Ingestion &   |  |
|  | Stats, Reliability,    |  | Peak/Off-Peak, Cost,   |  |  Validation Pipeline|  |
|  | Monthly Cost, Scenarios|  | Mode Share, Tradeoffs  |  |  Clean -> Normalize |  |
|  +------------------------+  +------------------------+  +---------------------+  |
+-----------------------------------------+-----------------------------------------+
                                          |
                                          v (Parameterized SQL / DB-API)
+-----------------------------------------------------------------------------------+
|                    Relational Database (PostgreSQL or MySQL)                      |
|                                                                                   |
|  Normalized 3NF/BCNF Tables | Views | Stored Procedures | Functions | Triggers    |
|  ACID Transactions (COMMIT / ROLLBACK / SAVEPOINT) | Audit Trails | RBAC Grants   |
+-----------------------------------------------------------------------------------+
```

---

## 2. Architectural Layers & Responsibilities

### Layer 1: Presentation Layer (Dual Interfaces)
1. **Commuter & Admin Web Portal (`frontend/`):**
   - **Technology:** HTML5, CSS3, Bootstrap 5, Vanilla JS ES6.
   - **Responsibilities:** Registration/login, user profile & preferences, origin/destination stop selection, multimodal journey comparison cards, stop directory & nearby connection explorer, journey history, favourite routes, and administrator CRUD forms for transport data.
   - **Constraint:** No client-side business calculation duplication; all authoritative journey scoring, fare lookups, and database mutations occur on the Python backend.
2. **Streamlit Analytics Dashboard (`dashboard/`):**
   - **Technology:** Streamlit, NumPy, Matplotlib.
   - **Responsibilities:** Interactive KPI summaries, route reliability comparisons, peak vs. off-peak analytics, monthly commuter expenditure estimator, Matplotlib chart gallery, and deterministic "what-if" scenario simulation (e.g., headway changes, walking-radius adjustments, preference weight shifts).

### Layer 2: Transport & Interface Bridge (`backend/` or `src/api/`)
- **Technology:** Python standard library (`http.server`, `json`, `urllib.parse`, `http.cookies`, `mimetypes`).
- **Responsibilities:**
  - Serves static frontend assets cleanly.
  - Exposes documented JSON endpoints (`/api/health`, `/api/auth/*`, `/api/stops`, `/api/routes`, `/api/journeys/plan`, `/api/history`, `/api/favourites`, `/api/admin/*`).
  - Validates request payloads, checks authenticated session tokens and user roles (`commuter` vs. `admin`), and translates exceptions into structured HTTP status codes (`400`, `401`, `403`, `404`, `422`, `500`).

### Layer 3: Core Domain, Data Structures & Analytics (`src/routify/`)
- **`models/`:** OOP entity hierarchy (`User`, `CommuterProfile`, `AdminUser`, `TransportOperator`, `TransportMode`, `TransportStop`, `TransportRoute`, `RouteSegment`, `Journey`, `FareRule`).
- **`dsa/`:** 12 manually implemented Python data structures (`Stack`, `Queue`, `CircularQueue`, `PriorityQueue`, `SinglyLinkedList`, `DoublyLinkedList`, `CircularLinkedList`, `BinarySearchTree`, `AVLTree`, `MinHeap`, `MaxHeap`, `HashTable`) with documented Routify use cases (e.g., `MinHeap`/`PriorityQueue` for lowest-cost/fastest route selection, `HashTable` for $O(1)$ stop/route ID lookup, `AVLTree` for sorted stop/fare indexing, `CircularQueue` for headway/schedule rotation, `Stack` for route undo/backtracking).
- **`engine/`:** Deterministic multimodal journey builder (AMTS, BRTS, Metro, walking transfers), duration/distance/wait/transfer/fare calculators, configurable weighted preference scorer.
- **`analytics/`:** NumPy vectorized computation of mean, median, standard deviation, reliability indices, monthly expense projections, peak vs. off-peak comparisons, and scenario simulation; Matplotlib figure generators.
- **`pipeline/`:** Data ingestion, schema validation, coordinate bounds checking, duplicate detection, and database loading.

### Layer 4: Persistence Layer (`database/`)
- **Technology:** PostgreSQL or MySQL (selected and verified in Phase 3).
- **Responsibilities:** Enforces referential integrity, unique constraints, domain `CHECK` constraints, normalized relations (1NF → 2NF → 3NF → BCNF), analytical `VIEW`s, stored procedures/functions, audit `TRIGGER`s, and explicit transaction boundaries (`COMMIT`, `ROLLBACK`, `SAVEPOINT`).

---

## 3. Proposed Repository Directory Layout (Planned for Future Phases)

> Note: Directories below represent the planned target structure for Phases 1–12 and are **not** created yet during Phase 0 except where required for initial documentation.

```text
Routify/
├── .agents/                    # Installed Gravitas skill (existing)
├── docs/                       # Architecture, data, DB, analytics & testing docs
│   ├── data/
│   ├── database/
│   ├── analytics/
│   └── testing/
├── data/                       # Created in Phase 1/2 (separated by provenance)
│   ├── raw/
│   ├── processed/
│   ├── synthetic/
│   ├── external/
│   └── exports/
├── database/                   # SQL schemas, migrations, seeds, procedures, triggers
├── src/                        # Python domain, DSA, routing, NumPy, Matplotlib, HTTP bridge
├── dashboard/                  # Streamlit analytics dashboard
├── frontend/                   # HTML5, CSS3, Bootstrap 5, Vanilla JS ES6
├── tests/                      # Unit, integration, DSA, SQL & end-to-end verification tests
├── .env.example                # Documented environment variable template (no real secrets)
├── .gitignore
├── README.md
├── requirements.txt
└── roadmap.md
```

---

## 4. Security & Reliability Boundaries

- **Credentials & Secrets:** Loaded exclusively via environment variables (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `ROUTIFY_SECRET_KEY`). Never hardcoded or committed.
- **Password Security:** Salted PBKDF2-HMAC-SHA256 (`hashlib.pbkdf2_hmac`) using Python standard library with constant-time comparison (`hmac.compare_digest`).
- **SQL Safety:** 100% parameterized queries; zero string interpolation of user input into SQL.
- **Role Enforcement:** Admin transport-data management endpoints enforce `role == 'admin'` server-side; commuters can only read/write their own profiles, preferences, history, and favourites.
- **Input Validation:** Strict type, coordinate bounding-box (Ahmedabad geographic bounds), positive-duration, and ID-existence validation at both API and domain boundaries.
