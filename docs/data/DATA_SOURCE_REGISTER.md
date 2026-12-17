# Data Source Register — Routify

**Location Scope:** Ahmedabad, Gujarat, India (including Gandhinagar Metro Phase-2 corridor)  
**Verification Date:** 2026-12-18 (Phase 0 Research & Reachability Audit)  
**Strict Rule:** Only facts observed from search results and HTTP checks are marked verified; no APIs, schemas, or download URLs are assumed or fabricated.

---

## Availability Status Legend

| Label | Meaning |
|---|---|
| `VERIFIED_AVAILABLE` | Source URL verified reachable (`HTTP 200`) and relevant structured/web data confirmed present for Phase 1 evaluation. |
| `PARTIALLY_AVAILABLE` | Source exists and provides partial information (e.g., HTML tables, PDFs, or community-compiled feeds), but lacks complete machine-readable coverage or requires cross-verification. |
| `MANUAL_COLLECTION_REQUIRED` | No reliable downloadable structured feed verified; data must be manually transcribed/recorded from official portals or field observation. |
| `UNAVAILABLE` | Public open API or bulk dataset confirmed absent or restricted (no public developer access). |
| `NOT_YET_VERIFIED` | Source identified in literature/search but not yet inspected in detail (e.g., gated portal, timed-out host, or TLS issue). |

---

## Summary Register Table

| ID | Source Name | Category | Availability Status | Recommended Use in Routify |
|---|---|---|---|---|
| DS-01 | Ahmedabad Janmarg Ltd (BRTS) Portal | Official Transit (BRTS) | `PARTIALLY_AVAILABLE` | Primary official reference for BRTS stations, routes, timetables & fares |
| DS-02 | Gujarat Metro Rail Corp (GMRC) Portal | Official Transit (Metro) | `PARTIALLY_AVAILABLE` | Primary official reference for Blue/Red/GIFT corridors, stations, timings & fare slabs |
| DS-03 | AMTS Official Portal (`amts.co.in` / `amdavadone.in`) | Official Transit (AMTS) | `NOT_YET_VERIFIED` | Official fare chart & pass reference once host reachability/TLS is verified in Phase 1 |
| DS-04 | Ahmedabad Municipal Corporation (AMC) Portal | Official Municipal | `PARTIALLY_AVAILABLE` | Municipal context, governance links, and city transit announcements |
| DS-05 | Mobility Database GTFS Feed (`mdb-3131`) | Verified Community/Open GTFS | `VERIFIED_AVAILABLE` | Baseline static GTFS structure (routes, stops, shapes, zone fares) for BRTS/AMTS pending Phase 1 validation |
| DS-06 | `croyla/amd-gtfs` GitHub Repository | Open-Source Community GTFS | `VERIFIED_AVAILABLE` | Inspect compilation scripts/GTFS zip for AMTS & BRTS stops/routes/schedules |
| DS-07 | OpenStreetMap — Geofabrik India Regional Extract | Open-Source Geospatial | `VERIFIED_AVAILABLE` | Local `.osm.pbf` extraction of Ahmedabad road network, bus stops, metro stations & footpaths |
| DS-08 | OpenStreetMap — Overpass API | Open-Source Geospatial API | `NOT_YET_VERIFIED` | Bounded spatial queries (`bus_stop`, `station`, `footway`) once live GET query verified in Phase 1 |
| DS-09 | OpenStreetMap — PTNA (Public Transport Network Analysis) | Open-Source Transit QA | `VERIFIED_AVAILABLE` | Audit route relation completeness and stop-mapping consistency in Ahmedabad OSM |
| DS-10 | Open Government Data (OGD) Platform India (`data.gov.in`) | Government Open Data | `PARTIALLY_AVAILABLE` | Secondary historical fleet/bus statistics for contextual benchmarking |
| DS-11 | India Urban Data Exchange (`iudx.org.in`) | Smart City Data Exchange | `NOT_YET_VERIFIED` | Investigate whether Ahmedabad ICCC publishes open static/RT transit resource groups |
| DS-12 | Official AMTS / BRTS / GMRC Public Developer REST APIs | Official Real-Time APIs | `UNAVAILABLE` | Do **not** depend on live telemetry APIs; use deterministic timetable/headway modeling |
| DS-13 | Academic & Mobility Research (CEPT, ITDP India, WRI India) | Academic / Policy Literature | `PARTIALLY_AVAILABLE` | Reference realistic Ahmedabad walking speeds, transfer thresholds & peak-hour parameters |
| DS-14 | Manual Field & Official Portal Transcription | Manual Collection | `MANUAL_COLLECTION_REQUIRED` | Fill missing Metro GTFS schedules, AMTS headway gaps, and interchange walking distances |
| DS-15 | Routify Deterministic Synthetic Dataset | Synthetic Demonstration Data | `VERIFIED_AVAILABLE` *(Generated Internally)* | Controlled commuter trip logs & scenario inputs strictly isolated in `data/synthetic/` |

---

## Detailed Source Profiles (12 Mandatory Fields per Source)

### DS-01: Ahmedabad Janmarg Limited (BRTS) Official Portal
1. **Source name:** Ahmedabad Janmarg Limited (BRTS) Official Portal
2. **Official URL:** `https://www.ahmedabadbrts.org/` (HTTP `200` verified during Phase 0)
3. **Data category:** Official Data — BRTS Transit Network
4. **Available fields:** Corridor/route names, BRTS station lists, operational timetables (first/last bus), distance/zone fare calculator information, smart card rules.
5. **Download/access method:** Web portal browsing and manual inspection/transcription of published schedules and fare tables (no scraping).
6. **Format:** HTML web pages / interactive planner views / downloadable notices or PDFs (exact downloadable files to be cataloged in Phase 1).
7. **Update frequency:** Updated by AJL upon route/timetable/fare revisions (irregular/operational).
8. **Licensing:** Municipal/government public informational portal (attribution required; no blanket open-data API license stated).
9. **Reliability:** High (authoritative operator for Ahmedabad BRTS).
10. **Availability status:** `PARTIALLY_AVAILABLE` (site reachable `200 OK`, but structured bulk CSV/JSON download not yet confirmed).
11. **Limitations:** No verified open bulk download or public REST API; schedule data must be cross-checked or reconciled with GTFS feed `mdb-3131`.
12. **Recommended use in Routify:** Authoritative ground-truth reference to validate BRTS stations, routes, first/last timings, and fare slabs.

---

### DS-02: Gujarat Metro Rail Corporation (GMRC) — Ahmedabad Metro Portal
1. **Source name:** Gujarat Metro Rail Corporation Limited (GMRC)
2. **Official URL:** `https://www.gujaratmetrorail.com/` (HTTP `200` verified during Phase 0)
3. **Data category:** Official Data — Metro Rail Network
4. **Available fields:** Operational corridors (Blue Line: Thaltej Gam–Vastral Gam; Red Line: APMC–Motera Stadium & Phase-2 Gandhinagar extensions; GNLU–GIFT City branch), station lists, operational hours (~06:20–22:00), peak/non-peak frequency (6–12 min), station-count fare slabs (₹5 to ₹40, 10% NCMC/Smart Card discount).
5. **Download/access method:** Official web pages and published PDF maps/time tables; manual transcription into structured CSV.
6. **Format:** HTML pages, PDF route maps/fare charts.
7. **Update frequency:** Updated upon Phase-2 station openings, timetable revisions, or fare notifications.
8. **Licensing:** Official public authority informational content (non-commercial academic attribution; verify terms before redistributing PDFs).
9. **Reliability:** High (sole official operator of Ahmedabad Metro).
10. **Availability status:** `PARTIALLY_AVAILABLE` (portal reachable `200 OK`; structured GTFS/CSV download not published by GMRC).
11. **Limitations:** Lacks official open GTFS or public API; Phase-2 extension schedules must be carefully verified against official GMRC notices in Phase 1.
12. **Recommended use in Routify:** Authoritative source for Metro stations, corridor sequences, headway bands, and station-based fare calculation rules.

---

### DS-03: Ahmedabad Municipal Transport Service (AMTS) Portal
1. **Source name:** Ahmedabad Municipal Transport Service (AMTS) / AmdavadOne Portal
2. **Official URL:** `https://www.amts.co.in/` and `https://www.amdavadone.in/`
3. **Data category:** Official Data — City Bus Network (AMTS)
4. **Available fields:** Reported in search results to host 385+ route listings, stop lists, timetables, distance-based fare chart (starting ₹5), and pass concessions.
5. **Download/access method:** Web portal inspection (once network/TLS access is verified from local browser/network).
6. **Format:** HTML web pages / interactive route lookup / fare tables.
7. **Update frequency:** Operational updates by AMTS/AMC.
8. **Licensing:** Municipal informational portal; no open bulk API license confirmed.
9. **Reliability:** High for official fare slabs and pass rules; schedule adherence in mixed traffic varies operationally.
10. **Availability status:** `NOT_YET_VERIFIED` (Phase 0 automated probe observed connection timeout on `www.amts.co.in` and TLS certificate trust error on `www.amdavadone.in`).
11. **Limitations:** Direct automated access failed during Phase 0; requires manual browser verification from campus/local network in Phase 1 without bypassing protections.
12. **Recommended use in Routify:** Verify official AMTS fare slabs and top high-frequency commuter routes in Phase 1; cross-check against `mdb-3131` / `croyla/amd-gtfs`.

---

### DS-04: Ahmedabad Municipal Corporation (AMC) Portal
1. **Source name:** Ahmedabad Municipal Corporation Official Portal
2. **Official URL:** `https://ahmedabadcity.gov.in/` (HTTP `200` verified during Phase 0)
3. **Data category:** Official Data — Municipal Transport & Civic Context
4. **Available fields:** Municipal department links, transit notices, budget/civic reports, links to AMTS/AJL initiatives.
5. **Download/access method:** Web portal browsing.
6. **Format:** HTML / PDF reports.
7. **Update frequency:** Periodic municipal announcements.
8. **Licensing:** Government of Gujarat / AMC public portal.
9. **Reliability:** High.
10. **Availability status:** `PARTIALLY_AVAILABLE` (general municipal portal; not a structured transit dataset repository).
11. **Limitations:** Does not directly host machine-readable stop/schedule CSV/GTFS files.
12. **Recommended use in Routify:** Reference for official municipal context and verifying links to AMTS/BRTS governance documents.

---

### DS-05: Mobility Database — Ahmedabad Janmarg Ltd / AMTS GTFS (`mdb-3131`)
1. **Source name:** Mobility Database Catalog — Feed `mdb-3131`
2. **Official URL:** `https://database.mobilitydata.org/feeds/mdb-3131` (resolves to `https://mobilitydatabase.org/feeds/gtfs/mdb-3131`, HTTP `200` verified)
3. **Data category:** Open-Source / Community-Compiled GTFS Transit Data
4. **Available fields:** Standard GTFS files (`agency.txt`, `stops.txt`, `routes.txt`, `trips.txt`, `stop_times.txt`, `calendar.txt`, `shapes.txt`, zone fare tables where present). Reported ~639 routes across AJL/AMTS.
5. **Download/access method:** Direct download link / Mobility Database feed page (inspect license & validation report in Phase 1 before downloading).
6. **Format:** GTFS `.zip` containing CSV-formatted `.txt` files.
7. **Update frequency:** Static snapshot (last-updated timestamp and feed freshness must be verified in Phase 1).
8. **Licensing:** Must inspect the exact feed license metadata on Mobility Database and upstream source repository (`croyla/amd-gtfs`) before redistribution.
9. **Reliability:** Medium-High structurally (validated by MobilityData GTFS validator), but **must be cross-checked** for schedule currency against official BRTS/AMTS portals.
10. **Availability status:** `VERIFIED_AVAILABLE` (page reachable `200 OK`; exact zip freshness & coverage to be audited in Phase 1).
11. **Limitations:** Community-aggregated snapshot rather than a live official feed; may lag recent AMTS/BRTS route adjustments; does **not** include Ahmedabad Metro.
12. **Recommended use in Routify:** Primary candidate baseline for BRTS and AMTS stop coordinates, route-stop sequences, and scheduled headways after Phase 1 freshness audit.

---

### DS-06: `croyla/amd-gtfs` GitHub Repository
1. **Source name:** `croyla/amd-gtfs` Open-Source Ahmedabad GTFS Project
2. **Official URL:** `https://github.com/croyla/amd-gtfs` (HTTP `200` verified during Phase 0)
3. **Data category:** Open-Source Community GTFS Compilation
4. **Available fields:** GTFS schedule files and transformation artifacts derived from AMTS/BRTS portals.
5. **Download/access method:** GitHub repository inspection / release download (in Phase 1).
6. **Format:** GTFS `.txt` / `.zip` and repository scripts/documentation.
7. **Update frequency:** Repository commit-dependent (check last commit date in Phase 1).
8. **Licensing:** Verify repository `LICENSE` file in Phase 1 before incorporating data.
9. **Reliability:** Medium (community-maintained; requires validation against official portals).
10. **Availability status:** `VERIFIED_AVAILABLE`
11. **Limitations:** Community snapshot; may have stale schedules or missing newly added corridors.
12. **Recommended use in Routify:** Cross-reference data lineage for `mdb-3131` and document provenance/limitations accurately.

---

### DS-07: OpenStreetMap — Geofabrik India Regional Extract
1. **Source name:** Geofabrik OpenStreetMap Downloads (India)
2. **Official URL:** `https://download.geofabrik.de/asia/india/index.html` (HTTP `200` verified; note `gujarat.html` returned `404 Not Found`, so Gujarat must be extracted from the India or Western Zone sub-extract)
3. **Data category:** Open-Source Geographical Data
4. **Available fields:** Nodes, ways, and relations for Gujarat/Ahmedabad: `highway=bus_stop`, `public_transport=platform`/`station`/`stop_position`, `railway=station` (`station=subway`), `route=bus`/`subway`, road network (`highway=*`), pedestrian paths (`highway=footway`/`pedestrian`), coordinates (`lat`, `lon`).
5. **Download/access method:** Direct HTTP download of `.osm.pbf` extract (e.g., `western-zone-latest.osm.pbf` or `india-latest.osm.pbf`), clipped locally with `osmium` to the Ahmedabad bounding box.
6. **Format:** `.osm.pbf` (Protocolbuffer Binary Format), convertible to GeoJSON/CSV.
7. **Update frequency:** Daily automated extracts.
8. **Licensing:** Open Database License (**ODbL v1.0**) — requires explicit attribution to OpenStreetMap contributors; share-alike applies to publicly distributed derived databases.
9. **Reliability:** High for major roads, Metro stations, and BRTS corridors; variable completeness for minor AMTS street stops.
10. **Availability status:** `VERIFIED_AVAILABLE`
11. **Limitations:** Full India/Western Zone `.osm.pbf` is large (do not commit raw `.pbf` to Git); OSM transit tags sometimes have inconsistent naming or missing frequencies.
12. **Recommended use in Routify:** Primary geographical layer for stop coordinates, road/pedestrian distances, and nearby transport connection radius calculations.

---

### DS-08: OpenStreetMap — Overpass API
1. **Source name:** OpenStreetMap Overpass API
2. **Official URL:** `https://overpass-api.de/`
3. **Data category:** Open-Source Geographical Data (Query API)
4. **Available fields:** Targeted spatial/tag queries within Ahmedabad bounding box for bus stops, BRTS stations, Metro stations, and walking segments.
5. **Download/access method:** HTTP POST/GET Overpass QL queries returning JSON or XML.
6. **Format:** Overpass JSON / GeoJSON / OSM XML.
7. **Update frequency:** Near-real-time (tracks OSM minutely/hourly diffs).
8. **Licensing:** **ODbL v1.0** (attribution required).
9. **Reliability:** High data accuracy where mapped; public endpoint availability varies under heavy load.
10. **Availability status:** `NOT_YET_VERIFIED` (Phase 0 `HEAD` probe to `/api/status` timed out; Overpass requires `GET`/`POST` verification in Phase 1, with rate limits of ~10,000 req/day, <1 GB/day, HTTP `429`/`504` throttling).
11. **Limitations:** Strict shared rate limits and timeouts on public instances; not suitable for bulk city-wide road extraction at runtime—use offline cached extracts for Routify runtime.
12. **Recommended use in Routify:** One-time Phase 1 bounded extraction of Ahmedabad transit stops and stations (saved to `data/external/`), with Geofabrik extract as fallback.

---

### DS-09: OpenStreetMap — PTNA (Public Transport Network Analysis)
1. **Source name:** Public Transport Network Analysis (PTNA) for Ahmedabad
2. **Official URL:** `https://ptna.openstreetmap.de/` (HTTP `200` verified)
3. **Data category:** Open-Source Geographical QA
4. **Available fields:** Validation reports on OSM bus/transit route relations, missing stop roles, broken route chains, and CSV route reference tables.
5. **Download/access method:** Web inspection of PTNA Ahmedabad report pages.
6. **Format:** HTML QA reports / OSM Wiki CSV reference lists.
7. **Update frequency:** Periodic automated OSM audits.
8. **Licensing:** ODbL v1.0 / open-source tooling.
9. **Reliability:** High as a quality-audit tool for OSM completeness.
10. **Availability status:** `VERIFIED_AVAILABLE`
11. **Limitations:** QA/audit aid rather than an official schedule source.
12. **Recommended use in Routify:** Identify OSM transit mapping gaps in Ahmedabad before relying on OSM stop/route relations.

---

### DS-10: Open Government Data (OGD) Platform India
1. **Source name:** Open Government Data (OGD) Platform India (`data.gov.in`)
2. **Official URL:** `https://www.data.gov.in/` (HTTP `200` verified)
3. **Data category:** Government Open Data
4. **Available fields:** Aggregated historical city bus metrics (e.g., 2015–2018 Ahmedabad bus fleet counts, Smart Cities Mission transport indicators).
5. **Download/access method:** Web search and CSV/JSON/API download via `data.gov.in` catalog.
6. **Format:** CSV / JSON / XLS.
7. **Update frequency:** Infrequent / historical annual snapshots.
8. **Licensing:** Government Open Data License – India (GODL-India).
9. **Reliability:** High for published historical totals; low currency for 2026 route-level operations.
10. **Availability status:** `PARTIALLY_AVAILABLE`
11. **Limitations:** Lacks granular stop-by-stop timetables, coordinates, or multimodal segment data.
12. **Recommended use in Routify:** Contextual fleet/city-level reference statistics only; not usable as a routing graph.

---

### DS-11: India Urban Data Exchange (IUDX)
1. **Source name:** India Urban Data Exchange (IUDX)
2. **Official URL:** `https://iudx.org.in/`
3. **Data category:** Government / Smart City Open Data Exchange
4. **Available fields:** Standardized NGSI-LD / GTFS schemas where published by participating smart cities (Ahmedabad is a listed city; actual active public transit resource groups for Ahmedabad must be verified in the IUDX Catalogue).
5. **Download/access method:** IUDX Catalogue search & authenticated API token (for restricted feeds).
6. **Format:** JSON / NGSI-LD / GTFS.
7. **Update frequency:** Depends on municipal data publisher.
8. **Licensing:** IUDX Data Terms / municipal publisher license.
9. **Reliability:** High when actively maintained by city ICCC; unknown active status for Ahmedabad transit.
10. **Availability status:** `NOT_YET_VERIFIED`
11. **Limitations:** Real-time feeds typically require developer registration and authorization tokens.
12. **Recommended use in Routify:** Check catalogue in Phase 1; do not block Phase 2 if Ahmedabad transit resources are gated or inactive.

---

### DS-12: Official Real-Time Public Developer APIs (AMTS / BRTS / GMRC)
1. **Source name:** Official Public REST APIs for AMTS, BRTS, and GMRC
2. **Official URL:** N/A (none publicly published)
3. **Data category:** Official Real-Time Transit APIs
4. **Available fields:** None verified publicly accessible without private institutional partnership (ITMS/Amnex/GMRC internal systems).
5. **Download/access method:** Unavailable to general public/academic third-party apps.
6. **Format:** N/A
7. **Update frequency:** N/A
8. **Licensing:** Proprietary / internal municipal systems.
9. **Reliability:** N/A
10. **Availability status:** `UNAVAILABLE`
11. **Limitations:** Routify cannot assume live GPS bus/train positions or live arrival APIs.
12. **Recommended use in Routify:** Explicitly design Routify around **deterministic schedule/headway-based calculations** and clearly label all outputs as schedule/assumption-based estimates.

---

### DS-13: Academic & Mobility Research (CEPT University, ITDP India, WRI India)
1. **Source name:** Published Urban Mobility Studies on Ahmedabad (CEPT, ITDP India, WRI India)
2. **Official URL:** `https://cept.ac.in/`, `https://www.itdp.in/`, `https://wri-india.org/`
3. **Data category:** Academic / Urban Mobility Research
4. **Available fields:** Reference parameters on Ahmedabad BRTS corridor design, transfer distances, commuter travel behavior, and peak-hour patterns.
5. **Download/access method:** Published reports and PDFs.
6. **Format:** PDF / Web articles.
7. **Update frequency:** Study-specific.
8. **Licensing:** Academic citation / copyright terms of respective institutions.
9. **Reliability:** High for methodological assumptions (e.g., walking speed ~4.5–4.8 km/h, reasonable transfer walk thresholds).
10. **Availability status:** `PARTIALLY_AVAILABLE`
11. **Limitations:** Qualitative/aggregate research rather than stop-level tabular datasets.
12. **Recommended use in Routify:** Grounding deterministic walking-speed, transfer-penalty, and peak-hour assumptions in Phase 1/7.

---

### DS-14: Manual Field & Official Portal Transcription
1. **Source name:** Routify Team Manual Collection & Official Portal Verification
2. **Official URL:** Derived from DS-01, DS-02, DS-03 + physical stop observations in Ahmedabad
3. **Data category:** Manually Collected Data
4. **Available fields:** Verified Metro station sequences and fare slabs, AMTS major trunk-route headways, BRTS–Metro–AMTS physical interchange walking distances (e.g., Ranip, Sabarmati/Motera, Kalupur, Apparel Park, Paldi/APMC corridors).
5. **Download/access method:** Structured manual entry into versioned CSV templates with source citation and collection date.
6. **Format:** UTF-8 CSV.
7. **Update frequency:** Curated per academic milestone.
8. **Licensing:** Project-authored (`jlwebcraft/routify`).
9. **Reliability:** High when cross-checked by two contributors against official maps/timetables and physical landmarks.
10. **Availability status:** `MANUAL_COLLECTION_REQUIRED`
11. **Limitations:** Labor-intensive; scope must focus on a well-documented representative Ahmedabad multimodal corridor/network rather than claiming 100% live coverage of all 385+ AMTS routes if unverified.
12. **Recommended use in Routify:** Bridge verified gaps for Ahmedabad Metro schedules/fares and key multimodal interchange links.

---

### DS-15: Routify Deterministic Synthetic Demonstration Dataset
1. **Source name:** Routify Synthetic Data Generator (Phase 2 Deliverable)
2. **Official URL:** Internal (`data/synthetic/` — generated by reproducible Python script with fixed RNG seed)
3. **Data category:** Synthetic Demonstration Data
4. **Available fields:** Simulated commuter profiles, historical journey logs, peak/off-peak headway perturbation scenarios, and stress-test routes.
5. **Download/access method:** Generated locally via deterministic Python scripts (`numpy.random.default_rng(seed)`).
6. **Format:** UTF-8 CSV / JSON + SQL seed scripts.
7. **Update frequency:** Regenerable deterministically on demand.
8. **Licensing:** Project-authored (`jlwebcraft/routify`).
9. **Reliability:** Reproducible for testing and analytics demonstration; **not** empirical commuter telemetry.
10. **Availability status:** `VERIFIED_AVAILABLE` (by design in Phase 2)
11. **Limitations:** Must never be presented as real commuter ridership data; strictly flagged with `data_origin = 'synthetic'`.
12. **Recommended use in Routify:** Populate analytics, scenario simulation, unit/integration tests, and Streamlit visualizations without fabricating real-world performance claims.
