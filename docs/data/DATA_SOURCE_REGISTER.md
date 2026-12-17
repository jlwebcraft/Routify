# Data Source Register — Routify

**Location Scope:** Ahmedabad, Gujarat, India (plus interconnected Metro Phase-2 sections where verified in Phase 1)  
**Audit Date:** 2026-12-18 (Phase 0 Final Audit)  
**Strict Verification Rule:** An HTTP `200` response alone **never** qualifies a dataset as `VERIFIED_AVAILABLE`. A source is marked `VERIFIED_AVAILABLE` only when the actual relevant dataset has been accessed, downloaded/retrieved, inspected, and confirmed to contain usable records.

---

## Availability Status Definitions

| Label | Definition |
|---|---|
| `VERIFIED_AVAILABLE` | The actual relevant dataset has been accessed, downloaded or retrieved, inspected, and confirmed to contain usable records. |
| `PARTIALLY_AVAILABLE` | Relevant information exists, but coverage or machine-readable availability is incomplete. |
| `MANUAL_COLLECTION_REQUIRED` | Information must be collected manually from authoritative sources. |
| `NOT_YET_VERIFIED` | The source has not been sufficiently inspected. |
| `UNAVAILABLE` | A required dataset or public access mechanism has been confirmed unavailable. |

---

## Summary Register Table

| ID | Source Name | Category | Availability Status | Audit Basis |
|---|---|---|---|---|
| DS-01 | Mobility Database GTFS Feed (`mdb-3131`) | Community/Open GTFS | `VERIFIED_AVAILABLE` | Downloaded & inspected `mdb-3131-202610010020.zip` (`6,745,958` bytes) |
| DS-02 | `croyla/amd-gtfs` GitHub Repository | Open-Source GTFS | `VERIFIED_AVAILABLE` | Inspected repo API, `README.md`, `LICENSE` (MIT), and `gtfs_compat.zip` |
| DS-03 | Ahmedabad Janmarg Ltd (BRTS) Portal | Official Transit (BRTS) | `PARTIALLY_AVAILABLE` | Inspected HTML pages (`/`, `/information/fare-chart/`, `/time-table/`); no bulk CSV/GTFS download |
| DS-04 | Gujarat Metro Rail Corp (GMRC) Portal | Official Transit (Metro) | `PARTIALLY_AVAILABLE` | Inspected homepage (`200 OK`); no GTFS/CSV/public API found; manual extraction required |
| DS-05 | AMTS Official Portals (`amts.co.in` / `amdavadone.in`) | Official Transit (AMTS) | `NOT_YET_VERIFIED` | `amts.co.in` timed out; `amdavadone.in` failed TLS verification (`self-signed certificate`) |
| DS-06 | Ahmedabad Municipal Corporation (AMC) Portal | Official Municipal | `PARTIALLY_AVAILABLE` | Municipal portal reachable (`200 OK`), no structured transit dataset repository |
| DS-07 | OpenStreetMap — Geofabrik India Extract | Open-Source Geospatial | `PARTIALLY_AVAILABLE` | Inspected `india.html`: `india-latest.osm.pbf` (`1.6 GB`) exists; no Gujarat sub-extract; PBF not yet downloaded/clipped |
| DS-08 | OpenStreetMap — Overpass API | Open-Source Geospatial API | `NOT_YET_VERIFIED` | `GET /api/status` returned `HTTP 502 Bad Gateway` during Phase 0 audit |
| DS-09 | OpenStreetMap — PTNA (`ptna.openstreetmap.de`) | Open-Source Transit QA | `UNAVAILABLE` | Inspected `/results/IN/`: only `index.php` present; zero Ahmedabad analysis results |
| DS-10 | Open Government Data (OGD) Platform India (`data.gov.in`) | Government Open Data | `PARTIALLY_AVAILABLE` | Portal reachable (`200 OK`); hosts historical aggregate bus stats, not stop-level schedules |
| DS-11 | India Urban Data Exchange (`iudx.org.in`) | Smart City Data Exchange | `NOT_YET_VERIFIED` | Catalogue not yet queried for active Ahmedabad public transit resource groups |
| DS-12 | Official Public Developer REST APIs (AMTS / BRTS / GMRC) | Official Live APIs | `UNAVAILABLE` | No public developer REST/telemetry APIs published by AMTS, AJL, or GMRC |
| DS-13 | Urban Mobility Literature (CEPT, ITDP India, WRI India) | Academic / Policy Literature | `PARTIALLY_AVAILABLE` | Published methodology context only; not structured route/stop datasets |
| DS-14 | Manual Official Portal & Field Collection | Manual Collection | `MANUAL_COLLECTION_REQUIRED` | Required in Phase 1 for GMRC Metro baseline, AMTS fare verification, and transfer distances |
| DS-15 | Routify Deterministic Synthetic Dataset | Synthetic Demonstration Data | `NOT_YET_VERIFIED` | Planned internal Phase 2 artifact; not yet generated or validated |

---

## Detailed Source Profiles (12 Mandatory Fields per Source)

### DS-01: Mobility Database GTFS Feed (`mdb-3131`)
1. **Source name:** Mobility Database Catalog — Feed `mdb-3131`
2. **Official URL:** `https://mobilitydatabase.org/feeds/gtfs/mdb-3131` (direct archive inspected: `https://files.mobilitydatabase.org/mdb-3131/mdb-3131-202610010020/mdb-3131-202610010020.zip`)
3. **Data category:** Open-Source / Community-Compiled GTFS Transit Data
4. **Available fields (verified in archive):**
   - `agency.txt` (3 rows: `AMTS`, `AJL`, `GTSL`)
   - `routes.txt` (639 rows: `AMTS`: 474, `AJL`: 149, `GTSL`: 16; all `route_type=3`)
   - `stops.txt` (3,203 rows: `stop_id`, `stop_name`, `stop_lat`, `stop_lon`)
   - `trips.txt` (14,323 rows)
   - `stop_times.txt` (646,471 rows)
   - `shapes.txt` (270,043 rows)
   - `calendar.txt` (1 row: `service_id='1,2,3,4,5,6,7'`, `20260930`–`20270329`, all days `1`)
   - `feed_info.txt` (publisher `BLRTransit`, `20260930`–`20270329`)
   - GTFS Fares v2: `fare_products.txt` (22 BRTS/AJL Adult & Child rows), `fare_leg_rules.txt` (108,870 rows), `areas.txt` (191 BRTS areas), `stop_areas.txt`, `rider_categories.txt` (2 rows)
   - **Missing GTFS files:** `calendar_dates.txt`, `fare_attributes.txt`, `fare_rules.txt`
5. **Download/access method:** Direct HTTP `.zip` download (`6,745,958` bytes; byte-identical to `croyla/amd-gtfs` `gtfs_compat.zip`).
6. **Format:** GTFS `.zip` (UTF-8 CSV `.txt` files).
7. **Update frequency:** Snapshot archived `2026-10-01` (`mdb-3131-202610010020`, `feed_start_date=20260930`).
8. **Licensing:** Upstream repository `croyla/amd-gtfs` is MIT-licensed; verify feed metadata terms before redistribution.
9. **Reliability:** High structural GTFS completeness for routes/stops/shapes; medium operational currency because `calendar.txt` lacks weekday/weekend split and upstream repo warns `GTSL` trip times may be obsolete.
10. **Availability status:** `VERIFIED_AVAILABLE`
11. **Limitations:** Does **not** include Ahmedabad Metro (`GMRC`); does **not** include `AMTS` fare rules; merges routes in `gtfs_compat.zip` across directions/stop sequences; includes `GTSL` (Gandhinagar) which must be separated from Ahmedabad core unless explicitly scoped.
12. **Recommended use in Routify:** Primary baseline for AMTS and BRTS stops, routes, shapes, and BRTS zone-to-zone fares after Phase 1 filtering (`GTSL` isolation and official cross-check).

---

### DS-02: `croyla/amd-gtfs` GitHub Repository
1. **Source name:** `croyla/amd-gtfs` Open-Source Ahmedabad GTFS Project
2. **Official URL:** `https://github.com/croyla/amd-gtfs`
3. **Data category:** Open-Source Community GTFS Compilation
4. **Available fields:** `gtfs.zip` (`4,635,908` bytes, unmerged original structure) and `gtfs_compat.zip` (`6,745,958` bytes, merged compatible format matching `mdb-3131`), plus `README.md` (`960` bytes) and `LICENSE` (`1,067` bytes).
5. **Download/access method:** GitHub repository download / raw archive fetch.
6. **Format:** GTFS `.zip` archives + Markdown documentation.
7. **Update frequency:** Repository pushed `2026-09-30T13:03:34Z`, updated `2026-10-14T10:32:01Z`.
8. **Licensing:** `MIT` License (verified via GitHub API and `LICENSE` file presence).
9. **Reliability:** Medium-High structurally; compiled from AMTS, AJL, and GTSL websites, with explicit caveat that `GTSL` trip times are potentially obsolete.
10. **Availability status:** `VERIFIED_AVAILABLE`
11. **Limitations:** `gtfs.zip` vs. `gtfs_compat.zip` differences must be evaluated in Phase 1 (unmerged `gtfs.zip` preserves duplicate route names with distinct stop sequences); no Metro data; no AMTS fare tables.
12. **Recommended use in Routify:** Compare `gtfs.zip` vs. `gtfs_compat.zip` in Phase 1 to decide which preserves cleaner stop-sequence integrity for Routify's journey graph.

---

### DS-03: Ahmedabad Janmarg Limited (BRTS) Official Portal
1. **Source name:** Ahmedabad Janmarg Limited (BRTS) Official Portal
2. **Official URL:** `https://www.ahmedabadbrts.org/`
3. **Data category:** Official Data — BRTS Transit Network
4. **Available fields:** Verified reachable pages `/information/fare-chart/`, `/time-table/`, and pass concession PDFs (`media/1580/senior-citizen.pdf`, `media/1581/sportsperson.pdf`, `media/1582/monthly-quarterly.pdf`, `media/1583/student.pdf`).
5. **Download/access method:** Web portal inspection and manual transcription / PDF review (no unauthorized scraping).
6. **Format:** Interactive HTML pages + PDF pass documents.
7. **Update frequency:** Updated by AJL upon tariff or operational changes.
8. **Licensing:** Official municipal SPV informational portal; no open bulk API license published.
9. **Reliability:** High (authoritative BRTS operator).
10. **Availability status:** `PARTIALLY_AVAILABLE`
11. **Limitations:** No machine-readable bulk CSV/GTFS download exposed directly on `/information/fare-chart/` or `/time-table/`.
12. **Recommended use in Routify:** Authoritative reference in Phase 1 to cross-check `AJL` fares, pass rules, and trunk route timetables from `DS-01`/`DS-02`.

---

### DS-04: Gujarat Metro Rail Corporation (GMRC) — Ahmedabad Metro Portal
1. **Source name:** Gujarat Metro Rail Corporation Limited (GMRC)
2. **Official URL:** `https://www.gujaratmetrorail.com/` (including `/ahmedabad/`)
3. **Data category:** Official Data — Metro Rail Network
4. **Available fields:** Official informational portal and links to Ahmedabad Metro pages and official mobile ticketing apps; exact active corridors, operational sections, station sequences, timetable variations, and fare slabs were **not** extracted from `/ahmedabad/` during Phase 0 and remain to be verified directly in Phase 1.
5. **Download/access method:** Manual review of official GMRC web pages and published notices/PDFs in Phase 1.
6. **Format:** HTML pages and PDF notices/maps.
7. **Update frequency:** Updated by GMRC as sections open or schedules/fares revise.
8. **Licensing:** Official SPV public informational content (academic citation; verify before redistributing PDFs).
9. **Reliability:** High (sole official Ahmedabad Metro operator).
10. **Availability status:** `PARTIALLY_AVAILABLE`
11. **Limitations:** No official GTFS feed, bulk CSV download, or public developer REST API found. All operational details (corridors, active sections, station sequences, operating hours, headways, fare slabs) must be manually verified and recorded with effective dates in Phase 1 rather than assumed.
12. **Recommended use in Routify:** Authoritative source for Phase 1 manual Metro dataset creation (`MANUAL_COLLECTION_REQUIRED`).

---

### DS-05: Ahmedabad Municipal Transport Service (AMTS) Portals
1. **Source name:** Ahmedabad Municipal Transport Service (`amts.co.in`) / `amdavadone.in`
2. **Official URL:** `https://www.amts.co.in/` and `https://www.amdavadone.in/`
3. **Data category:** Official Data — City Bus Network (AMTS)
4. **Available fields:** Unknown via automated verification (`www.amts.co.in` timed out; `www.amdavadone.in` failed TLS verification with a self-signed certificate error). Unverified third-party summaries cannot be treated as confirmed portal contents.
5. **Download/access method:** Manual browser inspection from local network in Phase 1 (without bypassing security controls).
6. **Format:** Unknown until verified in browser.
7. **Update frequency:** Unknown.
8. **Licensing:** Unknown / municipal informational site.
9. **Reliability:** Official operator when reachable, but accessibility/availability could not be verified in Phase 0.
10. **Availability status:** `NOT_YET_VERIFIED`
11. **Limitations:** Automated HTTP inspection failed on both domains during Phase 0; AMTS fare slabs and current active routes remain unverified directly against the official portal.
12. **Recommended use in Routify:** Verify AMTS fare rules and trunk routes manually in Phase 1; use `DS-01`/`DS-02` (`AMTS`: 474 routes) as the inspected structural baseline while marking AMTS fares for manual collection.

---

### DS-06: Ahmedabad Municipal Corporation (AMC) Portal
1. **Source name:** Ahmedabad Municipal Corporation Official Portal
2. **Official URL:** `https://ahmedabadcity.gov.in/`
3. **Data category:** Official Data — Municipal Context
4. **Available fields:** Municipal governance pages and department announcements (`200 OK`).
5. **Download/access method:** Web browsing.
6. **Format:** HTML / PDF.
7. **Update frequency:** Periodic municipal announcements.
8. **Licensing:** AMC public portal.
9. **Reliability:** High for municipal announcements.
10. **Availability status:** `PARTIALLY_AVAILABLE`
11. **Limitations:** Does not provide machine-readable stop/route/fare datasets.
12. **Recommended use in Routify:** Secondary verification of municipal transit announcements only.

---

### DS-07: OpenStreetMap — Geofabrik India Regional Extract
1. **Source name:** Geofabrik OpenStreetMap Downloads — India
2. **Official URL:** `https://download.geofabrik.de/asia/india.html` (direct file: `https://download.geofabrik.de/asia/india/india-latest.osm.pbf`)
3. **Data category:** Open-Source Geographical Data
4. **Available fields:** Full-India OSM nodes, ways, and relations (`1.6 GB` `.osm.pbf`, updated daily). Note: `gujarat.html` returned `404 Not Found`, no sub-regions exist under `india.html`, and `.shp.zip` / `.gpkg.zip` are explicitly not available for `india-latest`.
5. **Download/access method:** Direct HTTP download of `india-latest.osm.pbf` (~1.6 GB) and local clipping via `osmium` to the Ahmedabad bounding box in Phase 1.
6. **Format:** `.osm.pbf` (Protocolbuffer Binary Format).
7. **Update frequency:** Daily.
8. **Licensing:** Open Database License (**ODbL v1.0**) — attribution required; share-alike applies to publicly distributed derived databases.
9. **Reliability:** Not yet inspected locally for Ahmedabad stop/footway completeness.
10. **Availability status:** `PARTIALLY_AVAILABLE`
11. **Limitations:** Large all-India download (`1.6 GB`, must remain in `data/external/` and excluded from Git); Ahmedabad coverage has not yet been extracted or inspected in Phase 0.
12. **Recommended use in Routify:** Phase 1 fallback/offline source for extracting Ahmedabad stops and road/walking distances (strictly for journey walking-distance calculation, never footpath condition or accessibility monitoring).

---

### DS-08: OpenStreetMap — Overpass API
1. **Source name:** OpenStreetMap Overpass API
2. **Official URL:** `https://overpass-api.de/api/status`
3. **Data category:** Open-Source Geographical Data (Query API)
4. **Available fields:** Spatial/tag queries for stops, stations, and walking ways when operational.
5. **Download/access method:** HTTP `GET`/`POST` Overpass QL queries.
6. **Format:** JSON / GeoJSON / OSM XML.
7. **Update frequency:** Near-real-time OSM diffs.
8. **Licensing:** **ODbL v1.0**.
9. **Reliability:** Public instance returned `HTTP 502 Bad Gateway` on `GET /api/status` during Phase 0 audit.
10. **Availability status:** `NOT_YET_VERIFIED`
11. **Limitations:** Public endpoint instability (`502` observed) plus shared rate/memory limits (`429`/`504`). Never call Overpass at application runtime.
12. **Recommended use in Routify:** Attempt bounded Phase 1 extraction if healthy; otherwise clip `DS-07` (`india-latest.osm.pbf`) locally.

---

### DS-09: OpenStreetMap — PTNA (Public Transport Network Analysis)
1. **Source name:** Public Transport Network Analysis (`ptna.openstreetmap.de`)
2. **Official URL:** `https://ptna.openstreetmap.de/results/IN/`
3. **Data category:** Open-Source Geographical QA
4. **Available fields:** Inspected `/results/IN/`: only `index.php` present; zero Ahmedabad transit QA reports or CSV route audits found.
5. **Download/access method:** N/A (Ahmedabad not configured in active IN results).
6. **Format:** N/A
7. **Update frequency:** N/A
8. **Licensing:** N/A
9. **Reliability:** N/A for Ahmedabad.
10. **Availability status:** `UNAVAILABLE`
11. **Limitations:** Automated PTNA transit audit output for Ahmedabad does not exist on the public PTNA results server.
12. **Recommended use in Routify:** Do **not** rely on PTNA for Phase 1 QA; perform OSM stop/route validation directly in Python in Phases 1–2.

---

### DS-10: Open Government Data (OGD) Platform India
1. **Source name:** Open Government Data Platform India (`data.gov.in`)
2. **Official URL:** `https://www.data.gov.in/`
3. **Data category:** Government Open Data
4. **Available fields:** Historical aggregate city-level bus metrics reported in catalog search; not inspected down to individual downloadable files in Phase 0.
5. **Download/access method:** Catalog search and CSV/JSON download.
6. **Format:** CSV / JSON / XLS.
7. **Update frequency:** Historical / irregular.
8. **Licensing:** Government Open Data License – India (GODL-India).
9. **Reliability:** Historical aggregate reference only.
10. **Availability status:** `PARTIALLY_AVAILABLE`
11. **Limitations:** Lacks stop coordinates, route-stop sequences, timetables, and current fare slabs.
12. **Recommended use in Routify:** Optional contextual reference only; not usable for routing.

---

### DS-11: India Urban Data Exchange (IUDX)
1. **Source name:** India Urban Data Exchange (`iudx.org.in`)
2. **Official URL:** `https://iudx.org.in/`
3. **Data category:** Smart City Data Exchange
4. **Available fields:** Unknown for Ahmedabad transit until catalogue search/auth inspection in Phase 1.
5. **Download/access method:** IUDX Catalogue & token-authenticated API.
6. **Format:** JSON / NGSI-LD / GTFS.
7. **Update frequency:** Unknown.
8. **Licensing:** Municipal publisher / IUDX terms.
9. **Reliability:** Unknown for Ahmedabad.
10. **Availability status:** `NOT_YET_VERIFIED`
11. **Limitations:** May require developer registration or lack active Ahmedabad transit feeds.
12. **Recommended use in Routify:** Quick Phase 1 catalogue check without making Phase 2 dependent on it.

---

### DS-12: Official Public Developer REST APIs (AMTS / BRTS / GMRC)
1. **Source name:** Official Public Real-Time REST APIs for AMTS, BRTS, and GMRC
2. **Official URL:** None published
3. **Data category:** Official Live Telemetry APIs
4. **Available fields:** None publicly available.
5. **Download/access method:** None.
6. **Format:** N/A
7. **Update frequency:** N/A
8. **Licensing:** Proprietary internal systems.
9. **Reliability:** N/A
10. **Availability status:** `UNAVAILABLE`
11. **Limitations:** No live GPS vehicle arrival or live delay APIs exist for public academic use.
12. **Recommended use in Routify:** Routify models schedule/headway-based deterministic metrics only and never claims live transit arrival predictions.

---

### DS-13: Academic & Mobility Research (CEPT, ITDP India, WRI India)
1. **Source name:** Published Urban Mobility Reports on Ahmedabad
2. **Official URL:** `https://cept.ac.in/`, `https://www.itdp.in/`, `https://wri-india.org/`
3. **Data category:** Academic / Policy Literature
4. **Available fields:** Qualitative and aggregate urban transport planning parameters.
5. **Download/access method:** Published reports / PDFs.
6. **Format:** PDF / Web articles.
7. **Update frequency:** Publication-specific.
8. **Licensing:** Respective institutional copyright / academic citation.
9. **Reliability:** High for planning methodology references.
10. **Availability status:** `PARTIALLY_AVAILABLE`
11. **Limitations:** Not structured tabular network datasets.
12. **Recommended use in Routify:** Reference walking-speed and urban transfer assumptions cleanly in documentation.

---

### DS-14: Manual Official Portal & Field Collection
1. **Source name:** Routify Team Manual Collection
2. **Official URL:** Derived from official operator portals (`DS-03`, `DS-04`, `DS-05`) and direct Ahmedabad observations
3. **Data category:** Manually Collected Data
4. **Available fields:** GMRC Metro corridors, operational sections, station sequences, timetable variations, fare revisions, AMTS fare slabs, and physical interchange walking distances.
5. **Download/access method:** Manual verification and transcription into structured CSVs with source URL, collection date, and effective date.
6. **Format:** UTF-8 CSV.
7. **Update frequency:** Curated per project milestone.
8. **Licensing:** Project-authored (`jlwebcraft/Routify`).
9. **Reliability:** High when dual-verified against official pages/PDFs and documented with historical source records.
10. **Availability status:** `MANUAL_COLLECTION_REQUIRED`
11. **Limitations:** Scope must remain realistic and strictly documented rather than extrapolating unverified routes.
12. **Recommended use in Routify:** Primary path to build the verified Ahmedabad Metro dataset, AMTS fare rules, and multimodal transfer links in Phase 1.

---

### DS-15: Routify Deterministic Synthetic Dataset
1. **Source name:** Routify Synthetic Demonstration Generator
2. **Official URL:** Internal (`data/synthetic/` — planned for Phase 2)
3. **Data category:** Synthetic Demonstration Data
4. **Available fields:** Simulated journey logs, headway perturbation scenarios, and scenario test fixtures.
5. **Download/access method:** Reproducible Python script with fixed RNG seed (`seed=42`).
6. **Format:** UTF-8 CSV.
7. **Update frequency:** Regenerable deterministically.
8. **Licensing:** Project-authored (`jlwebcraft/Routify`).
9. **Reliability:** Reproducible demonstration data only; **not** empirical commuter behavior.
10. **Availability status:** `NOT_YET_VERIFIED` *(Planned for Phase 2; does not exist yet in Phase 0)*
11. **Limitations:** Must never be presented as real commuter data or mixed into measured/scheduled analytics series without explicit `synthetic` labels.
12. **Recommended use in Routify:** Populate scenario simulation and stress tests in Phases 7–9.
