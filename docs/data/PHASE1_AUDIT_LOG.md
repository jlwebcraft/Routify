# Phase 1 Audit Log — Routify

**Central Phase 1 Evidence & Provenance Record**  
**Repository:** `https://github.com/jlwebcraft/Routify` (`main` branch)

---

## 1. Phase Execution Dates
- **Start:** `2026-12-18` IST (`2026-12-17T19:15Z`)
- **Completion:** `2026-12-18` IST

## 2. Initial Git and Gravitas Verification
- **Git Preflight:** Branch `main`, remote `origin` -> `https://github.com/jlwebcraft/routify.git`, starting commit `cf3650e045323662bcb9443fc69a7dd391d15318`, working tree clean, `75,555,569,664` bytes (~70.37 GiB) free on `C:`.
- **Gravitas Doctor:** `gravitas_core_detected: true`, `canonical_skill_sha256: 88a85aeccbd02ac996c45f0e1918b10e1207142f11e120d88a3ab1d0c2b0ead0`, `antigravity_cli_detected: false`, `gravitas_native_detected: false`.

## 3. Dataset Acquisition Inventory
Acquired `13` immutable raw, supplementary, OSM, and manually verified files into `data/raw/` (`gtfs/`, `osm/`, `supplementary/`, `manual/`), all SHA-256 verified in `data/MANIFEST.json` and `data/source_records.csv`.

## 4. GTFS Findings (`croyla/amd-gtfs` & Mobility Database `mdb-3131`)
Full audit in [PHASE1_GTFS_AUDIT.md](PHASE1_GTFS_AUDIT.md):
- `gtfs_compat.zip` and `mdb-3131-202610010020.zip` are byte-identical (`6,745,958` bytes, SHA-256 `b878a204...`); `gtfs.zip` (`4,635,908` bytes) keeps directional routes separate (`978` vs `639` routes, `3,235` vs `3,203` stops) and omits `shapes.txt`.
- Recommended baseline: **`gtfs_compat.zip` (`mdb-3131`)**, retaining `gtfs.zip` for audit reference.
- Agency isolation decision: Retain `AJL` (`149` routes) and `AMTS` (`474` routes); **exclude `GTSL` (`16` routes, `74` stops)** from the primary Ahmedabad network due to Gandhinagar/Kalol/Mansa scope and upstream obsolescence warning.

## 5. AMTS Findings
Full audit in [PHASE1_AMTS_AUDIT.md](PHASE1_AMTS_AUDIT.md):
- `amts.co.in` timed out (`12s+`); `amdavadone.in` failed TLS (`self-signed certificate`); `ahmedabadcity.gov.in/SP/AMTS` returned `200 OK` via `curl.exe` but hosts no AMTS routes, timetables, or fare charts.
- **Status:** Community GTFS provides `474` merged routes & `3,039` stops (`PARTIALLY_VERIFIED` operationally); official AMTS fare rules remain **`UNAVAILABLE`**. `amts_fares_manual.csv` was **not** fabricated.

## 6. BRTS Findings (`ahmedabadbrts.org`)
Full audit in [PHASE1_BRTS_AUDIT.md](PHASE1_BRTS_AUDIT.md):
- Portal HTML pages (`/`, `/information/fare-chart/`, `/time-table/`) loaded `200 OK`; official pass PDFs (`BRTS-student-pass.pdf`, `BRTS-monthly-quarterly-pass.pdf`) verified Monthly Pass (`₹1,000`), Quarterly Pass (`₹2,500`), and Smart Card fee (`₹75`).
- Dynamic backend API on `https://www.ahmedabadbrts.org:8081/` timed out (`<urlopen error timed out>`), leaving live route/timetable/matrix JSON verification **`PARTIALLY_VERIFIED`**.
- GTFS Fares v2 contains `22` BRTS Adult/Child fare products and `108,870` `fare_leg_rules` across `191` `areas.txt` (`2` of `193` AJL trip stops lack `stop_areas.txt` mapping).

## 7. Ahmedabad Metro Findings (`gujaratmetrorail.com/ahmedabad/`)
Full audit in [PHASE1_METRO_AUDIT.md](PHASE1_METRO_AUDIT.md):
- Verified `54` operational stations across `4` active lines (`LINE-1` Blue `18` stns, `LINE-2` Red `16` stns, `LINE-3` Yellow `20` stns incl. junction, `LINE-4` Purple `3` stns incl. junction) and explicitly excluded `8` `(WORK IN PROGRESS)` stations.
- Verified `w.e.f. 18.05.2026` timetables (`GMRCL-Revised-Time-Table-18.05.2026.jpg`, `GMRCL-Metro-Train-Timetable-w.e.f.-18.05.2026.pdf`), `₹5`–`₹40` token fares via `get_fare`, `10%` CSC/NCMC discount, and Token/CSC Phase-1 restriction.
- Transcribed `data/raw/manual/metro_manual_baseline.csv` (`57` rows).

## 8. OpenStreetMap Findings
Full audit in [PHASE1_OSM_AUDIT.md](PHASE1_OSM_AUDIT.md) and [ATTRIBUTION.md](../../data/external/ATTRIBUTION.md):
- Extracted via `https://overpass.openstreetmap.fr/api/interpreter` (avoiding `1.6 GB` Geofabrik India PBF; `overpass-api.de` returned `502`, `kumi.systems` `500`, `maps.mail.ru` `504`).
- `ahmedabad_osm_transit.json` (`120,883` bytes, `445` elements incl. `53` `station=subway` Metro nodes/ways) + `ahmedabad_osm_walking.json` (`1,719,849` bytes, `2,570` walking ways). ODbL v1.0 attribution recorded.

## 9. OGD India and IUDX Findings
- **`data.gov.in`:** Queried backend API for `AMTS` (`0`), `Janmarg` (`0`), `GMRC` (`0`), `BRTS` (`5` Surat/Rajkot/JNNURM only), `Ahmedabad bus`/`metro` (broad parliamentary/airport/accident tables) -> **`UNAVAILABLE`** for Ahmedabad transit routing/fares.
- **`iudx.org.in`:** Queried `api.catalogue.iudx.org.in/iudx/cat/v1/search?q=ahmedabad` (`24` active items: smart parking, smart toilets, MYBYK bikes, ATCS, Wi-Fi, heritage, civic grievances) -> **zero** AMTS/BRTS/Metro datasets -> **`UNAVAILABLE`**.

## 10. Transfer Hub Verification
Created `data/raw/manual/interchange_hubs.csv` with `15` geographically evidenced hubs (`5` BRTS↔Metro, `5` AMTS↔Metro, `5` AMTS↔BRTS):
- **`9` hubs** use `OSM_NETWORK_DERIVED` distances computed over `ahmedabad_osm_walking.json`.
- **`6` hubs** use `HAVERSINE_FALLBACK_ESTIMATE` (explicitly labeled as straight-line estimates where dedicated OSM `footway` geometry was disconnected within `150 m`).

## 11. Source Licensing Findings
- OSM data: **ODbL v1.0** (`© OpenStreetMap contributors`).
- `croyla/amd-gtfs`: **MIT** software licence (`Copyright (c) 2026 Aayush Rai`); underlying AMTS/AJL/GTSL schedule data redistribution licensing remains **unresolved**.
- GMRC & AJL PDFs/pages: official public informational resources cited for academic use.

## 12. Data-Quality Issues Discovered
1. `gtfs_compat.zip` `stop_times.txt` contains `3,917` entries `>= 24:00:00` reaching `43:51:00`.
2. `gtfs_compat.zip` `calendar.txt` has only `1` daily row (no weekday/weekend split, no `calendar_dates.txt`).
3. `shapes.txt` (`270,043` pts) in `gtfs_compat.zip` is orphaned (`14,323/14,323` trips have blank `shape_id`) and has `27,711` consecutive duplicate points.
4. `87` GTFS stops sit outside `22.85–23.35 N, 72.35–72.80 E` on peri-urban AMTS corridors (`lat 22.822–23.333, lon 72.261–72.865`).
5. `2` `AJL` trip stops (`193` vs `191`) lack `stop_areas.txt` fare-zone mappings.

## 13. Unavailable Sources Log

| URL | Attempted (UTC) | Method | Actual Error / Result | Alternative Attempted | Final Status |
|---|---|---|---|---|---|
| `https://www.amts.co.in/` | `2026-12-17T19:17:20Z` & `19:18:45Z` | `urllib` GET & `curl.exe -I` | Connection timed out (`12s`) | Checked `ahmedabadcity.gov.in/SP/AMTS` (no fare/route tables); inspected `croyla/amd-gtfs` | `UNAVAILABLE` *(official portal)* |
| `https://www.amdavadone.in/` | `2026-12-17T19:17:35Z` & `19:18:45Z` | `urllib` GET & `curl.exe -I` | Self-signed TLS certificate (`SEC_E_UNTRUSTED_ROOT`); not bypassed | None (did not disable TLS) | `UNAVAILABLE` |
| `https://www.ahmedabadbrts.org:8081/` | `2026-12-17T19:22:30Z` | `urllib` GET | Connection timed out | Verified pass PDFs + GTFS `AJL` + Fares v2 (`108,870` leg rules) | `PARTIALLY_VERIFIED` *(portal UI + GTFS)* |
| `https://overpass-api.de/api/status` | `2026-12-17T19:17:37Z` & `19:20:30Z` | `urllib` GET | `HTTP 502 Bad Gateway` | Tested 5 mirrors; `overpass.openstreetmap.fr` succeeded (`200 OK`) | `VERIFIED` *(via FR mirror)* |
| `https://ptna.openstreetmap.de/results/IN/` | `2026-12-17T19:04Z` | `urllib` GET | `200 OK`, only `index.php`, 0 Ahmedabad results | Direct Python GTFS & OSM validation | `UNAVAILABLE` |
| `https://www.data.gov.in/` (Ahmedabad transit) | `2026-12-17T19:18Z` | OGD backend JSON API | `AMTS=0`, `Janmarg=0`, `GMRC=0` | `mdb-3131` + GMRC official portal | `UNAVAILABLE` |
| `https://api.catalogue.iudx.org.in/` (Ahmedabad transit) | `2026-12-17T19:18Z` | IUDX Cat v1 search | 24 non-transit smart-city items only | `mdb-3131` + GMRC official portal | `UNAVAILABLE` |

## 14. Partial Coverage Summary
- **Metro:** `54` operational stations, `w.e.f. 18.05.2026` corridor frequencies/first-last trains, and OD token fares verified (`VERIFIED`); `8` WIP stations excluded; coordinates sourced separately from OSM (`53` `station=subway`); intermediate station departure times on Line-1/Line-2 are frequency-based (`7–20 min`).
- **BRTS:** `149` GTFS routes + `191` fare areas + official pass PDFs (`PARTIALLY_VERIFIED`); live `:8081` portal timetable/fare confirmation blocked by timeout.
- **AMTS:** `474` merged GTFS routes & `3,039` stops (`PARTIALLY_VERIFIED` community snapshot); official portal & AMTS fare chart **`UNAVAILABLE`**.

## 15. Remaining Data Limitations
- Absence of verified AMTS fare rules (`amts_fares_manual.csv` intentionally omitted).
- Absence of weekday vs. weekend splits in `mdb-3131` `calendar.txt`.
- Absence of arterial-road walking ways in `ahmedabad_osm_walking.json` (causing `6/15` hub pairs to rely on labeled Haversine fallbacks).

## 16. Final Dataset Inventory
`13` files verified in [MANIFEST.json](../../data/MANIFEST.json) totaling **`28,161,275` bytes**:
- `data/raw/gtfs/`: `3` files (`18,127,824` bytes)
- `data/raw/osm/`: `2` files (`1,840,732` bytes)
- `data/raw/supplementary/`: `6` files (`8,179,138` bytes)
- `data/raw/manual/`: `2` files (`13,581` bytes)

## 17. Manifest Verification
All `13` entries in `data/MANIFEST.json` and `data/source_records.csv` were generated and SHA-256 verified against disk bytes using Python standard library `hashlib.sha256`.

## 18. Phase 1 Completion Decision
**Decision:** **Phase 1 — Data Research and Acquisition is COMPLETE (`VERIFIED` for Metro operational baseline, OSM extract, and 15 transfer hubs; `PARTIALLY_VERIFIED` for BRTS/GTFS; `UNAVAILABLE` documented honestly for AMTS official fares, PTNA, OGD, and IUDX transit).** Ready for user review before Phase 2 (`Data Cleaning and Preparation`) begins.
