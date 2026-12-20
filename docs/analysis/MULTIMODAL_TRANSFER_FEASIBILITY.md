# Multimodal Transfer Routing Feasibility Audit

**Date:** 2026-12-20  
**Repository:** `jlwebcraft/Routify` (`main` branch)  
**Baseline Commit:** `10b28709cac1230fc9ca87f0d00fa6fb02b9dae1`  
**Scope:** Investigation only — **no production code, SQL migrations, database records, or frozen roadmap phases were modified.**

---

## 1. Current Architecture

- **Authoritative routing engine (`src/routify/engine/`):**
  - `TransitGraph` (`graph.py`): directed stop graph built from `TransportStop`, `TransportRoute`, `RouteStopRecord`, and caller-supplied `TransferEdge` inputs (`HashTable` adjacency index; `infer_metro_reverse=True`; `allow_fallback_transfers=False`).
  - `JourneyPlanner.plan()` (`planner.py`): exhaustive `MinHeap`-ordered simple-path search returning top-`k` `JourneyPlan` objects, counting transfers via `count_transfers()` (`calculators.py`), summing exact `H/2` boarding waits per distinct `route_id` boarding (`calculate_waiting_time_from_timetable()`), and evaluating service fares via `calculate_mode_fare()`.
  - `JourneyScorer.rank()` (`scoring.py`): deterministic five-metric normalization and `Heuristic Journey Stability Indicator (Estimated — Not Live Reliability)`.
- **Persistence (`database/01_schema.sql`):**
  - Contains `16` normalized tables; **no `TransferEdges` table exists**.
  - Active live counts (`routify_db`): `AMTS` = `474` routes (`38,605` `RouteStops`, `38,597` with segment minutes, `474` timetables / `424` with headway, all `is_estimated=TRUE`); `BRTS` = `149` routes (`3,069` `RouteStops`, all with segment minutes, `149` timetables / `135` with headway, all `is_estimated=TRUE`); `METRO` = `4` active routes (`57` `RouteStops`, all with segment minutes, **`0` timetables in DB**, **`0/54` stops with coordinates**).
- **Phase 9 dashboard (`dashboard/components/repository.py`):** `fetch_route_inputs()` deliberately restricts discovery to direct same-route candidates.
- **Phase 12 HTTP API (`src/routify/api/handlers.py`):** `_handle_plan_journeys()` uses `TransportDAO.list_direct_candidate_route_ids()` + `FareDAO.list_relevant_fare_rules()` and invokes `JourneyPlanner.plan()` independently per direct candidate route, then ranks combined results through `JourneyScorer.rank()`.

---

## 2. Existing Phase 6 Capabilities

1. **Same-stop route transfers:** **Fully supported.** In `JourneyPlanner._build_result()` (`planner.py:317–360`) and `_transit_services()` (`planner.py:76–88`), consecutive `TransitEdge` objects with differing `route_id` sharing `edge_a.to_stop_id == edge_b.from_stop_id` automatically:
   - Increment `transfer_count` once via `count_transfers()` (`calculators.py:293–356`).
   - Increment `mode_change_count` when `mode_id` changes (`AMTS ↔ BRTS`, etc.).
   - Add a new boarding wait (`H/2`) from the new route's `Timetable` (or `None` if unavailable, making `total_duration_min = None`).
   - Compute a separate service fare per boarded route; any `UNAVAILABLE` leg forces the journey total to `UNAVAILABLE` (never `₹0`), and any `PROVISIONAL` leg forces `PROVISIONAL`.
   - Emit `walking_distance_m = 0.0` (no fabricated walking edge).
2. **Explicit cross-stop walking transfers:** **Supported in code** via `WalkEdge` / `TransferEdge` when explicitly passed with `routing_eligible=True` and `is_fallback=False`.

---

## 3. Current Phase 12 Limitations

- Before commit `10b2870`, `_handle_plan_journeys()` loaded all `627` routes via `627` SQL round trips + all `108,923` `FareRules` rows into a single full `TransitGraph` with `transfers=()`. That **theoretically** permitted same-stop multi-route transfers, **but** hung past `30s` on live `AMC_186 → AMC_7` due to exponential simple-path DFS across high-degree shared stops.
- Commit `10b2870` achieved `153–232 ms` latency by switching to `list_direct_candidate_route_ids()` + per-route planning, matching Phase 9's dashboard semantics. **Consequence:** same-stop multi-route transfers (`transfer_count >= 1`) are excluded by the HTTP API.
- Cross-stop walking transfers have never been active in the HTTP API (`transfers=()` always passed; no `TransferEdges` DB table).

---

## 4. Same-Stop Transfer Feasibility (Investigation A)

**Verdict: Technically feasible today using existing canonical `TransportStops.stop_id` keys — with strict caveats.**

Live read-only evidence from `routify_db`:
- **Shared active stops (`>= 2` active routes): `2,619`**
  - `AMTS` only: **`2,425`**
  - **`AMTS + BRTS`: `103`** (real cross-mode shared canonical `stop_id`s already in DB)
  - `BRTS` only: **`88`**
  - `METRO` only: **`3`**
- **Route degree per shared stop:** avg **`9.52`**, p95 **`34.0`**, max **`162`** active routes at a single stop.
- **Same-stop vs nearby stops:** Using exact `stop_id` equality cleanly distinguishes canonical shared stops from merely nearby coordinates (zero name matching, zero Haversine inference).
- **Transfer-time limitation:** The repository supports only `H/2` **boarding wait** on the second route (`calculate_waiting_time_from_timetable`). No platform-transfer dwell or crossing time exists in source data — none should be invented; preserve this explicitly as an assumption.
- **Fare & missing-data impact:** Any `AMTS + BRTS` same-stop transfer currently evaluates to `fare_status = UNAVAILABLE` (`total_fare_inr = None`) because AMTS fares are unavailable. That is correct, honest behavior.
- **Cycle/invalid-journey guard:** Prevent revisiting any `stop_id` **or** re-boarding an already-used `route_id` (`A → B → A` transfers), and enforce directionality (`a.stop_sequence < b.stop_sequence`, with Metro reverse `DOWN` allowed only when no explicit `DOWN` exists).

---

## 5. Cross-Stop Transfer Evidence (Investigation B)

Source audited: `data/processed/interchange/validated_interchanges.csv` and `docs/data/PHASE2_INTERCHANGE_REPORT.md` (`scripts/data/validate_interchanges.py` v1.1.0). All `15` rows carry `measurement_type = estimated`, `data_origin = manual_verified`, `source_record_id = SRC_TRANSFER_HUBS_20261218`.

| Origin (`TransportStops`) | Destination | Dest Type | In `TransportStops`? | Method / Ratio | `snap_overhead_m` | Status | Eligible |
|---|---|---|---|---|---:|---|---|
| `AMC_179` Sabarmati Police Stn | `node/12196641364` Sabarmati | OSM | No | Haversine `55.3m` | — | `VALID_FALLBACK_ESTIMATE` | `false` |
| `AMC_19` Memnagar | `way/1198134751` Gujarat Univ | OSM | No | Haversine `133.3m` | — | `VALID_FALLBACK_ESTIMATE` | `false` |
| `AMC_3` Ranip Cross Road | `way/1101058047` Ranip | OSM | No | Haversine `160.4m` | — | `VALID_FALLBACK_ESTIMATE` | `false` |
| `AMC_95` Rabari Colony | `node/5622697516` Rabari Colony | OSM | No | Haversine `181.6m` | — | `VALID_FALLBACK_ESTIMATE` | `false` |
| `AMC_203` Kalupur | `node/7944287415` Kalupur Rly | OSM | No | Haversine `375.5m` | — | `VALID_FALLBACK_ESTIMATE` | `false` |
| `AMC_1210` Shahpur Darwaja | `node/7944287421` Shahpur | OSM | No | OSM `116.2m` (`11.62x`) | `116.2` | `REQUIRES_REVIEW` | `false` |
| `AMC_2931` Shivshakti Nagar | `way/1101028012` APMC | OSM | No (`METRO_19` exists w/o coords) | OSM `200.5m` (`1.43x`) | `200.6` | `VALIDATED_NETWORK_PATH` | **`true`** |
| `AMC_3044` Krushna Cinema | `node/7944287424` Gheekanta | OSM | No (`METRO_9` exists w/o coords) | OSM `199.4m` (`1.13x`) | `199.3` | `VALIDATED_NETWORK_PATH` | **`true`** |
| `AMC_10365` Paldi Metro Stn | `way/1198140896` Paldi | OSM | No (`METRO_23` exists w/o coords) | OSM `249.0m` (`1.15x`) | `36.0` | `VALIDATED_NETWORK_PATH` | **`true`** |
| `AMC_10352` Apparel Park Metro | `node/5622701027` Apparel Park | OSM | No | Haversine `21.3m` | — | `VALID_FALLBACK_ESTIMATE` | `false` |
| `AMC_8275` Jhansi ni Rani | `AMC_29` Jhansi Ki Rani | GTFS | Yes | OSM `199.6m` (`52.53x`) | `199.6` | `REQUIRES_REVIEW` | `false` |
| `AMC_10057` Ghuma BRTS | `AMC_269` Ghuma Gam | GTFS | Yes | OSM `71.9m` (`4.96x`) | `72.0` | `REQUIRES_REVIEW` | `false` |
| `AMC_2156` Astodiya Chakla | `AMC_193` Astodiya Chakala | GTFS | Yes | OSM `127.8m` (`8.19x`) | `127.8` | `REQUIRES_REVIEW` | `false` |
| **`AMC_1222` Gujarat University** | **`AMC_235` LD Engg. College** | **GTFS** | **Yes** | **OSM `49.3m` (`1.06x`)** | **`49.2`** | **`VALIDATED_NETWORK_PATH`** | **`true`** |
| `AMC_1269` Sarkhej Bus Stand | `AMC_384` Sarkhej Circle | GTFS | Yes | OSM `274.7m` (`5.91x`) | `274.7` | `REQUIRES_REVIEW` | `false` |

### Deep Check: `AMC_1222 → AMC_235`
- Both exist in `TransportStops` with `is_interchange = TRUE`: `AMC_1222` (`AMTS`, `27` active routes, `zone_code=NULL`), `AMC_235` (`BRTS`, `26` active routes, `zone_code='BRTS_AREA_117'`).
- **Why not loaded:** No `TransferEdges` table exists in `database/01_schema.sql`.
- **Safety caveat:** `recalculated_osm_network_m = 49.3 m` vs `snap_overhead_m = 49.2 m` — **only `0.1 m` of actual OSM footway graph was traversed.** Both stops essentially snapped to the same footway vertex (~24.6 m away each). It is plausible in total magnitude (`1.06x` Haversine `46.4 m`), **not** a physically surveyed crossing. It should only be loaded if an explicit `TransferEdges` schema preserves `measurement_type = 'estimated'`, `distance_method = 'OSM_NETWORK_DERIVED'`, and `snap_overhead_m = 49.2` (disclosed in UI).
- **The other 3 `routing_eligible=true` pairs (`AMC_2931`, `AMC_3044`, `AMC_10365`):** Their destinations are OSM IDs, while `METRO_19` (`APMC`), `METRO_9` (`Gheekanta`), and `METRO_23` (`Paldi`) have `latitude=NULL, longitude=NULL, is_interchange=FALSE`. Do **not** link them by stop name; a separately audited, manually verified `osm_feature_id ↔ metro_stop_id` crosswalk would be required first.

---

## 6. Potential Database & API Changes (Not Applied Here)

### Database (only if cross-stop edges are approved later)
Add an optional additive migration (e.g., `database/09_transfer_edges.sql`):
- `TransferEdges` referencing `TransportStops(stop_id)` (`from_stop_id`, `to_stop_id`, `CHECK (from_stop_id <> to_stop_id)`), `distance_m >= 0`, `distance_method`, `measurement_type`, `validation_status`, `routing_eligible`, `snap_overhead_m`, `is_bidirectional`, `data_origin`, `source_record_id` FK.
- Note: **Same-stop transfers require zero schema changes.**

### API
- Keep `POST /api/journeys/plan` contract backward-compatible; optionally add `max_transfers` (bounded `0..2`, default `1` once implemented).
- Surface explicit transfer metadata on each alternative (`transfer_kind`: `"SAME_STOP"` vs `"EXPLICIT_WALK_EDGE"`, `snap_overhead_m` where applicable, and `transfer_time_basis`: `"BOARDING_HEADWAY_WAIT_ONLY"`).

---

## 7. Proposed Bounded Routing Architecture & Performance (Estimates Only)

Do **not** restore exhaustive full-graph DFS. Instead, use a **two-phase bounded search** reusing existing Phase 6 scoring:

1. **Direct pass (`transfers = 0`):** Keep existing `list_direct_candidate_route_ids()` SQL (measured **`153–232 ms`**).
2. **Bounded 1-transfer pass (`transfers = 1`, optionally `2`):**
   - Query `origin_routes` (serving `origin_stop_id`) and `dest_routes` (serving `destination_stop_id`) in **2 SQL queries**.
   - Find shared transfer stops via SQL set-intersection (`a.stop_id = b.stop_id` plus any `routing_eligible = TRUE` `TransferEdges` row if loaded) respecting direction/sequence (`orig_seq < xfer_seq` and `xfer_seq < dest_seq`, with Metro reverse `DOWN`).
   - Cap transfer candidates per route pair to shortest in-vehicle subtotal first (no arbitrary route dropping of the optimal leg — pick best `xfer_stop` per `(r1, r2)` pair!).
   - Build tiny 2-route `TransitGraph` instances (or 1 bounded state-space Dijkstra over `(stop_id, route_id, transfers_used)`) and delegate result construction + scoring directly to existing `JourneyPlanner` / `JourneyScorer.rank()`.
3. **Fare batch query:** Resolve only the distinct `(mode_id, from_zone, to_zone)` pairs across the surviving top-`M` candidate journeys (typically **`1–10` rows** instead of `108,923`!).
4. **Deduplication:** Keep existing `route_identity` signature dedup plus `(modes, route_ids, transfer_stops)`.

*Estimated (unmeasured) complexity:*
- SQL round trips: **`4–6` queries** instead of `627` (single batch `ANY(%s)` query for `RouteStops` and `Timetables`).
- Expected latency *(estimate until benchmarked)*: **`~200–600 ms`** for direct + 1-transfer queries (vs `>30,000 ms` timeout in pre-`10b2870` full-graph DFS).

---

## 8. Risks, Edge Cases & Provenance Rules

- **Hub blowup (`162` routes at one stop):** A 2-transfer search without pruning could still enumerate thousands of `(r1, r2, r3)` triples; cap default `max_transfers = 1` (allow `2` only with per-state pruning) and deduplicate by `(r1, r2, best_transfer_stop)`.
- **Loop routes:** Require `origin_seq < xfer_seq` on `r1` and `xfer_seq < dest_seq` on `r2` on the same direction.
- **Unmapped Metro coordinates:** Do not treat `METRO_19`/`METRO_9`/`METRO_23` as linked to OSM features without verified crosswalk evidence.
- **Fare honesty:** Multi-leg journeys involving `AMTS` stay `UNAVAILABLE`; `BRTS` stays `PROVISIONAL`. Never show `₹0` or apply unverified discounts.
- **No fabricated transfer buffer:** Explicitly disclose that transfer time equals expected destination boarding wait (`H/2`) only.

---

## 9. Proposed Implementation Sequence & Required Tests

1. **Step 1 (Zero schema change):** Add batched `RouteStops`/`Timetables` DAO reads + bounded **same-stop 1-transfer** planning (`max_transfers=1` default) inside `_handle_plan_journeys()` reusing Phase 6 `TransitGraph`/`JourneyPlanner`/`JourneyScorer`.
2. **Step 2 (Optional schema migration):** Add `TransferEdges` migration (`09_transfer_edges.sql`) only if cross-stop walking transfers are approved; load `AMC_1222 ↔ AMC_235` only with explicit `snap_dominated`/`estimated` disclosure (never load the 5 `REQUIRES_REVIEW` or 6 `FALLBACK` rows into default routing).
3. **Step 3 (Optional data work):** Publish a manually audited `osm_feature_id ↔ METRO_*` crosswalk before linking `AMC_2931`, `AMC_3044`, or `AMC_10365`.

**Required pre-implementation tests:**
- Direct (`0`-transfer) regression parity (`METRO_1 ↔ METRO_4`, `AMC_186 → AMC_7`).
- Synthetic + live **1-transfer `AMTS + BRTS`** same-stop test verifying `transfer_count=1`, `mode_change_count=1`, `walking_distance_m=0`, and `fare_status='UNAVAILABLE'`.
- Live **1-transfer `BRTS + BRTS`** test verifying `PROVISIONAL` combined fare and exact `H/2` boarding waits for both legs.
- Cycle prevention (`A → B → A` rejected) and loop-route sequence correctness.
- Explicit `AMC_1222 → AMC_235` test (if Step 2 approved) asserting `distance_method='OSM_NETWORK_DERIVED'`, `is_estimated=True`, and `snap_overhead_m` preserved.
- Latency budget benchmark on the highest-degree hub stop (`162` routes).

---

## 10. Recommendation

**Proceed with Step 1 first (bounded same-stop `max_transfers=1` routing with batched SQL reads — zero schema changes, zero fabricated edges).** It immediately unlocks genuine multimodal **`AMTS ↔ BRTS`** routing across the **`103`** canonical shared stops (plus **`2,425`** AMTS and **`88`** BRTS same-mode transfers and **`3`** Metro interchanges) while preserving Phase 6 semantics, provenance, and sub-second responsiveness. Defer Step 2 (`TransferEdges` loading of `AMC_1222 → AMC_235`) and Step 3 (Metro OSM crosswalk) until explicitly approved.
