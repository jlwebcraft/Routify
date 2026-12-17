# Testing & Verification Strategy — Routify

**Verification Standard:** Governed by the installed Gravitas framework ([SKILL.md](../../.agents/skills/gravitas/SKILL.md) and [verification.md](../../.agents/skills/gravitas/references/verification.md)).  
**Core Rule:** No criterion is marked complete without observed passing output from an executable test or deterministic validator run after the final edit.

---

## 1. Testing Layers

### Layer 1: Data Validation Tests (Phase 2)
- Verify coordinate bounding-box checks reject out-of-city points.
- Verify route-stop sequences are strictly contiguous (`1..N`) with non-decreasing cumulative distances.
- Verify zero mixing between `data/processed/` and `data/synthetic/` (`data_origin` invariants).

### Layer 2: Database & SQL Integration Tests (Phase 3)
- Verify DDL creation cleanly builds all normalized tables, constraints, views, functions, procedures, and triggers.
- Test negative constraints: invalid mode IDs, negative fares, duplicate emails, out-of-range coordinates must fail with DB constraint errors.
- Test `COMMIT`, `ROLLBACK`, and `SAVEPOINT` transaction behavior (verify partial multi-segment insert rolls back cleanly on failure).
- Verify `TransportAuditLog` triggers record `INSERT`/`UPDATE`/`DELETE` events on `TransportRoutes` and `FareRules`.

### Layer 3: Python OOP & Data Structures Unit Tests (Phases 4–5)
- **OOP Tests:** Inheritance, encapsulation, validation errors on invalid `Stop`/`Route`/`Journey` instantiation, polymorphic fare calculation.
- **12 Manual Data Structures Tests (`tests/test_dsa.py`):**
  Every structure (`Stack`, `Queue`, `CircularQueue`, `PriorityQueue`, `SinglyLinkedList`, `DoublyLinkedList`, `CircularLinkedList`, `BinarySearchTree`, `AVLTree`, `MinHeap`, `MaxHeap`, `HashTable`) tested for:
  - Empty-structure edge cases (underflow exceptions / `None` returns)
  - Insertion, deletion, search, traversal order invariants
  - AVL self-balancing rotations (`LL`, `RR`, `LR`, `RL`) and height balance factor `|bf| <= 1`
  - Heap ordering property after repeated push/pop
  - HashTable collision handling & resizing
  - Integration test proving its concrete Routify application.

### Layer 4: Journey Engine & NumPy Analytics Tests (Phases 6–8)
- Deterministic calculation tests with hand-verified golden fixtures:
  - Walk time, wait time (`H / 2`), transfer count, fare slabs, smart-card 10% discount, monthly expenditure.
  - Zero-transfer single-mode vs. multimodal transfer journey comparison.
  - Preference weight sensitivity (budget priority vs. speed priority).
- NumPy statistical tests: mean, median, std-dev, peak/off-peak delta, handling `n = 1` edge cases and missing-value flags without `NaN` propagation.
- Matplotlib smoke tests: verify chart generation saves non-empty PNG/figure objects without runtime exceptions.

### Layer 5: API Bridge, Frontend & Streamlit Integration Tests (Phases 9–12)
- HTTP endpoint tests against Python `http.server` bridge (`200`, `400`, `401`, `403`, `404` responses, role-based access enforcement for admin endpoints, SQL injection resilience).
- Frontend ES6 / UI verification checklists (form validation, origin != destination guard, comparison table rendering, auth state, admin CRUD).
- Streamlit headless import/execution check and scenario simulator boundary tests.

---

## 2. Verification Rules & Anti-Theater Guardrails

- **No Test Theater:** Every test must assert meaningful behavior and be capable of failing when logic is broken.
- **Environment & Security Checks:**
  - Verify `.env` and credentials are never tracked by Git (`git status`, `git diff`).
  - Verify no unapproved dependencies (`react`, `flask`, `fastapi`, `express`, `mongodb`, etc.) exist in `requirements.txt` or source imports.
- **Regression Discipline:** Record baseline pass counts before edits; after edits, full relevant suite must pass with `0` skipped/relaxed assertions before claiming `VERDICT: PASS`.
