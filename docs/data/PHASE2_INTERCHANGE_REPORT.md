# Phase 2 Multimodal Transfer-Hub Validation Report

- **Phase:** Phase 2 — Data Cleaning and Preparation
- **Script:** `scripts/data/validate_interchanges.py` (v1.1.0)
- **Raw Input:** `data/raw/manual/interchange_hubs.csv` (15 candidate transfer pairs)
- **Reference Inputs:** `data/processed/gtfs/stops.csv`, `data/processed/osm/osm_transit_features.csv`, `data/processed/osm/osm_walking_nodes.csv`, `data/processed/osm/osm_walking_edges.csv`
- **Outputs:**
  - `data/processed/interchange/validated_interchanges.csv`
  - `data/processed/reports/interchange_validation_report.json`

---

## 1. Validation Summary

| Metric / Policy Field | Count | Notes |
|---|---:|---|
| Total candidate transfer hubs | 15 | 100% of origin GTFS stops and destination IDs verified present |
| `OSM_NETWORK_DERIVED` pairs | 9 | Recalculated on processed OSM walking graph |
| `HAVERSINE_FALLBACK_ESTIMATE` pairs | 6 | Preserved strictly as `measurement_type = estimated` |
| `VALIDATED_NETWORK_PATH` (`routing_eligible = true`) | **4** | `ELIGIBLE_VERIFIED_NETWORK_EDGE` (connected path inside study bounds, plausible ratio) |
| `VALID_FALLBACK_ESTIMATE` (`routing_eligible = false`) | **6** | `FALLBACK_POLICY_ONLY_NOT_NETWORK_EDGE` (usable only via explicit fallback policy) |
| `REQUIRES_REVIEW` (`routing_eligible = false`) | **5** | `INELIGIBLE_REQUIRES_REVIEW` (blocked from normal routing due to snap/detour anomalies) |
| `INVALID_MISSING_ENDPOINTS` (`routing_eligible = false`) | **0** | `INELIGIBLE_INVALID_ENDPOINTS` |

### 1.1 Routing Eligibility Correction (`v1.0.0` → `v1.1.0`)
- **Previous Behavior:** `v1.0.0` recorded `validation_status` (`VALIDATED_NETWORK_PATH`, `VALID_FALLBACK_ESTIMATE`, `REQUIRES_REVIEW`) without an explicit boolean routing gate, and did not verify `path_nodes[0]`/`path_nodes[-1]` endpoint identity.
- **Corrected Behavior:** Added explicit `path_connects_endpoints`, `path_in_study_area`, `routing_eligible` (`true`/`false`), and `routing_eligibility_policy` columns, plus endpoint bounds/existence enforcement (`INVALID_MISSING_ENDPOINTS`). **Only the 4 `VALIDATED_NETWORK_PATH` records have `routing_eligible = true`** (`11` records are ineligible for normal verified network-edge routing: `5` `REQUIRES_REVIEW` + `6` `VALID_FALLBACK_ESTIMATE`). Straight-line Haversine distances remain tagged `measurement_type = estimated` and anomalous network records remain flagged `REQUIRES_REVIEW`.

---

## 2. Complete Record-by-Record Audit (All 15 Hubs)

| # | Origin GTFS Stop | Destination Stop / Feature | Modes | Method | Haversine (m) | OSM Network (m) | Snap Overhead (m) | Ratio | Validation Status | Routing Eligible |
|---:|---|---|---|---:|---:|---:|---:|---:|---|---|
| 1 | `AMC_179` Sabarmati Police Station | `node/12196641364` Sabarmati | BRTS ↔ METRO | `HAVERSINE_FALLBACK_ESTIMATE` | 55.3 | — | — | — | `VALID_FALLBACK_ESTIMATE` | `false` (fallback only) |
| 2 | `AMC_19` Memnagar | `way/1198134751` Gujarat University Station | BRTS ↔ METRO | `HAVERSINE_FALLBACK_ESTIMATE` | 133.3 | — | — | — | `VALID_FALLBACK_ESTIMATE` | `false` (fallback only) |
| 3 | `AMC_3` Ranip Cross Road | `way/1101058047` Ranip | BRTS ↔ METRO | `HAVERSINE_FALLBACK_ESTIMATE` | 160.4 | — | — | — | `VALID_FALLBACK_ESTIMATE` | `false` (fallback only) |
| 4 | `AMC_95` Rabari Colony | `node/5622697516` Rabari Colony | BRTS ↔ METRO | `HAVERSINE_FALLBACK_ESTIMATE` | 181.6 | — | — | — | `VALID_FALLBACK_ESTIMATE` | `false` (fallback only) |
| 5 | `AMC_203` Kalupur | `node/7944287415` Kalupur Railway Station | BRTS ↔ METRO | `HAVERSINE_FALLBACK_ESTIMATE` | 375.5 | — | — | — | `VALID_FALLBACK_ESTIMATE` | `false` (fallback only) |
| 6 | `AMC_1210` Shahpur Darwaja | `node/7944287421` Shahpur Station | AMTS ↔ METRO | `OSM_NETWORK_DERIVED` | 10.0 | 116.2 | 116.2 | 11.62x | `REQUIRES_REVIEW` | `false` (ineligible) |
| 7 | `AMC_2931` Shivshakti Nagar (Jivraj) | `way/1101028012` APMC | AMTS ↔ METRO | `OSM_NETWORK_DERIVED` | 139.8 | 200.5 | 200.6 | 1.43x | `VALIDATED_NETWORK_PATH` | `true` |
| 8 | `AMC_3044` Krushna Cinema | `node/7944287424` Gheekanta | AMTS ↔ METRO | `OSM_NETWORK_DERIVED` | 175.8 | 199.4 | 199.3 | 1.13x | `VALIDATED_NETWORK_PATH` | `true` |
| 9 | `AMC_10365` Paldi Metro Station | `way/1198140896` Paldi | AMTS ↔ METRO | `OSM_NETWORK_DERIVED` | 216.3 | 249.0 | 36.0 | 1.15x | `VALIDATED_NETWORK_PATH` | `true` |
| 10 | `AMC_10352` Apparel Park Metro Station (New Cotton Mills) | `node/5622701027` Apparel Park | AMTS ↔ METRO | `HAVERSINE_FALLBACK_ESTIMATE` | 21.3 | — | — | — | `VALID_FALLBACK_ESTIMATE` | `false` (fallback only) |
| 11 | `AMC_8275` Jhansi ni Rani | `AMC_29` Jhansi Ki Rani | AMTS ↔ BRTS | `OSM_NETWORK_DERIVED` | 3.8 | 199.6 | 199.6 | 52.53x | `REQUIRES_REVIEW` | `false` (ineligible) |
| 12 | `AMC_10057` Ghuma BRTS | `AMC_269` Ghuma Gam | AMTS ↔ BRTS | `OSM_NETWORK_DERIVED` | 14.5 | 71.9 | 72.0 | 4.96x | `REQUIRES_REVIEW` | `false` (ineligible) |
| 13 | `AMC_2156` Astodiya Chakla | `AMC_193` Astodiya Chakala | AMTS ↔ BRTS | `OSM_NETWORK_DERIVED` | 15.6 | 127.8 | 127.8 | 8.19x | `REQUIRES_REVIEW` | `false` (ineligible) |
| 14 | `AMC_1222` Gujarat University | `AMC_235` LD Engg. College | AMTS ↔ BRTS | `OSM_NETWORK_DERIVED` | 46.4 | 49.3 | 49.2 | 1.06x | `VALIDATED_NETWORK_PATH` | `true` |
| 15 | `AMC_1269` Sarkhej Bus Stand | `AMC_384` Sarkhej Circle | AMTS ↔ BRTS | `OSM_NETWORK_DERIVED` | 46.5 | 274.7 | 274.7 | 5.91x | `REQUIRES_REVIEW` | `false` (ineligible) |

---

## 3. Root-Cause Investigation of Suspicious Network Ratios (`Jhansi ni Rani` and 4 Sibling Anomalies)

### 3.1 Investigation of `AMC_8275` (`Jhansi ni Rani`) ↔ `AMC_29` (`Jhansi Ki Rani`)
- **Observed Numbers:** Straight-line Haversine distance is **3.8 m**, whereas the Phase 1 `OSM_NETWORK_DERIVED` distance is **199.6 m** (ratio **52.53x**).
- **Root Cause Verified:** Both `AMC_8275` (AMTS) and `AMC_29` (BRTS) are located on an arterial corridor whose street geometry is omitted from `ahmedabad_osm_walking.json`. When Phase 1 snapped each stop to the nearest dedicated OSM footway vertex within 150 m, **both stops snapped to the exact same isolated footway vertex ~99.8 m away**. Because the graph distance between identical vertex IDs is **0.0 m**, the total computed distance equaled `snap_origin (99.8 m) + graph_path (0.0 m) + snap_dest (99.8 m) = 199.6 m` (`snap_overhead_m = 199.6 m`).
- **Resolution:** The `199.6 m` figure is a geometric snapping artifact caused by missing arterial road edges, not a real 200 m pedestrian detour between co-located stops 3.8 m apart. Per Phase 2 integrity rules, the value is preserved untouched and tagged `validation_status = REQUIRES_REVIEW`.

### 3.2 Same Mechanism Confirmed Across All 5 Flagged Hubs
All five `REQUIRES_REVIEW` hubs share the same snap-dominated single-vertex / missing-arterial signature (`network_to_haversine_ratio > 3.0` and `snap_overhead_m ≈ recalculated_osm_network_m`):
1. `AMC_8275` → `AMC_29` (`Jhansi ni Rani` ↔ `Jhansi Ki Rani`): `3.8 m` vs `199.6 m` (**52.53x**, `snap_overhead_m = 199.6 m`)
2. `AMC_1210` → `node/7944287421` (`Shahpur Darwaja` ↔ `Shahpur Station`): `10.0 m` vs `116.2 m` (**11.62x**, `snap_overhead_m = 116.2 m`)
3. `AMC_2156` → `AMC_193` (`Astodiya Chakla` ↔ `Astodiya Chakala`): `15.6 m` vs `127.8 m` (**8.19x**, `snap_overhead_m = 127.8 m`)
4. `AMC_1269` → `AMC_384` (`Sarkhej Bus Stand` ↔ `Sarkhej Circle`): `46.5 m` vs `274.7 m` (**5.91x**, `snap_overhead_m = 274.7 m`)
5. `AMC_10057` → `AMC_269` (`Ghuma BRTS` ↔ `Ghuma Gam`): `14.5 m` vs `71.9 m` (**4.96x**, `snap_overhead_m = 72.0 m`)

Even among the 4 `VALIDATED_NETWORK_PATH` records (ratios `1.06x`–`1.43x`), only `AMC_10365` → `way/1198140896` (`Paldi Metro Station` ↔ `Paldi`) traverses substantial multi-edge OSM footway length (`213.0 m` graph path + `36.0 m` snap overhead = `249.0 m`). The other three (`AMC_2931`, `AMC_3044`, `AMC_1222`) remain plausible in total magnitude (`1.06x`–`1.43x`), while still reflecting snap distance to nearby footway nodes (`snap_overhead_m` logged transparently in CSV).

---

## 4. Recommendations for Later Phases (Phase 6 Routing)
1. For any transfer hub marked `REQUIRES_REVIEW`, Phase 6 routing should **not** blindly apply the `snap_overhead_m` detour when co-located stops (`< 50 m` Haversine) map to the same footway vertex; instead, apply a clearly documented `HAVERSINE_FALLBACK_ESTIMATE` (e.g., with circuity factor) or acquire full arterial street-network edges in a later optional OSM enrichment pass.
2. Keep `measurement_type = estimated` across all Phase 2 transfer distances.
