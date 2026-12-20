# Data Source Register — Routify

**Location Scope:** Ahmedabad, Gujarat, India (plus verified Phase-2 Gandhinagar/GIFT Metro corridors where operationally active)  
**Last Updated:** `2026-12-18` (Phase 1 Evidence-Backed Update)  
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

| ID | Source Name | Category | Availability Status | Phase 1 Audit Evidence |
|---|---|---|---|---|
| DS-01 | Mobility Database GTFS Feed (`mdb-3131`) | Community/Open GTFS | `VERIFIED_AVAILABLE` | Downloaded & audited `mdb-3131-202610010020.zip` (`6,745,958` bytes, 639 routes, 3,203 stops) |
| DS-02 | `croyla/amd-gtfs` GitHub Repository | Open-Source GTFS | `VERIFIED_AVAILABLE` | Downloaded & audited `gtfs.zip` (`978` routes) and `gtfs_compat.zip` (`639` routes, byte-identical to `DS-01`) |
| DS-03 | Ahmedabad Janmarg Ltd (BRTS) Portal | Official Transit (BRTS) | `PARTIALLY_AVAILABLE` | Pass PDFs downloaded (`₹1,000`/`₹2,500`/`₹75`), HTML shells load `200 OK`, but `:8081` API timed out |
| DS-04 | Gujarat Metro Rail Corp (GMRC) Portal | Official Transit (Metro) | `VERIFIED_AVAILABLE` | Inspected `/ahmedabad/route-and-fares/`, `get_fare` (54 operational stations), `/fare-rules/`, and `w.e.f. 18.05.2026` timetable PDF/images |
| DS-05 | AMTS Official Portals (`amts.co.in` / `amdavadone.in`) | Official Transit (AMTS) | `UNAVAILABLE` | `amts.co.in` timed out (`12s+`); `amdavadone.in` failed TLS (`self-signed certificate`); `ahmedabadcity.gov.in/SP/AMTS` has no route/fare tables |
| DS-06 | Ahmedabad Municipal Corporation (AMC) Portal | Official Municipal | `PARTIALLY_AVAILABLE` | `ahmedabadcity.gov.in` reachable via `curl.exe` (`200 OK`), zero machine-readable AMTS/BRTS datasets |
| DS-07 | OpenStreetMap — Geofabrik India Extract | Open-Source Geospatial | `PARTIALLY_AVAILABLE` | `india-latest.osm.pbf` (`1.6 GB`) exists; avoided because Overpass (`DS-08`) succeeded cleanly at `1.84 MB` |
| DS-08 | OpenStreetMap — Overpass API (`overpass.openstreetmap.fr`) | Open-Source Geospatial API | `VERIFIED_AVAILABLE` | Retrieved & validated `ahmedabad_osm_transit.json` (`445` elements) and `ahmedabad_osm_walking.json` (`2,570` ways) |
| DS-09 | OpenStreetMap — PTNA (`ptna.openstreetmap.de`) | Open-Source Transit QA | `UNAVAILABLE` | Inspected `/results/IN/`: only `index.php` present; zero Ahmedabad analysis results |
| DS-10 | Open Government Data (OGD) Platform India (`data.gov.in`) | Government Open Data | `UNAVAILABLE` | Queried backend API: `AMTS=0`, `Janmarg=0`, `GMRC=0`, `BRTS=5` (Surat/Rajkot only); no usable Ahmedabad transit routing/fare datasets |
| DS-11 | India Urban Data Exchange (`iudx.org.in`) | Smart City Data Exchange | `UNAVAILABLE` | Queried `api.catalogue.iudx.org.in` (`q=ahmedabad`): `24` items returned (parking/toilets/MYBYK/ATCS/heritage/civic); zero AMTS/BRTS/Metro datasets |
| DS-12 | Official Public Developer REST APIs (AMTS / BRTS / GMRC) | Official Live APIs | `UNAVAILABLE` | No open developer telemetry APIs (`ahmedabadbrts.org:8081` timed out & requires internal token) |
| DS-13 | Urban Mobility Literature (CEPT, ITDP India, WRI India) | Academic / Policy Literature | `PARTIALLY_AVAILABLE` | Methodology context only; not structured route/stop datasets |
| DS-14 | Manual Official Portal & Geo-Verified Collection | Manual Collection | `VERIFIED_AVAILABLE` | Produced `metro_manual_baseline.csv` (`57` rows) and `interchange_hubs.csv` (`15` hubs); `amts_fares_manual.csv` omitted due to `DS-05` unavailability |
| DS-15 | Routify Deterministic Synthetic Dataset | Synthetic Demonstration Data | `NOT_YET_VERIFIED` | Deferred strictly to Phase 2 (`data/synthetic/`) |
| DS-16 | OpenStreetMap Nominatim Geocoding (`nominatim.openstreetmap.org`) | Open Geospatial API | `VERIFIED_AVAILABLE` | Explicit user-triggered search proxy (`GET /api/locations/search`), ≥ 1.05 s rate limit, cached, ODbL v1.0 attribution |
| DS-17 | Valhalla FOSSGIS Pedestrian Matrix (`valhalla1.openstreetmap.de`) | Open Pedestrian Routing API | `VERIFIED_AVAILABLE` | Verified real pedestrian costing (`3.967 km` / `2886.5 s` ≈ `4.95 km/h` Paldi→GU); OSRM demo rejected (`49.2 km/h` car speed on foot profile) |
| DS-18 | Ride-Hailing APIs (Uber, Ola, Rapido, Bharat Taxi) | Commercial Mobility APIs | `UNAVAILABLE` | Audited in [RIDE_HAILING_API_FEASIBILITY.md](../analysis/RIDE_HAILING_API_FEASIBILITY.md); excluded (terms restrictions / invite-only / no public API) |

---

## Detailed Source Updates (Phase 1 Evidence)

- **DS-01 / DS-02 (`mdb-3131` & `croyla/amd-gtfs`):** Audited in [PHASE1_GTFS_AUDIT.md](PHASE1_GTFS_AUDIT.md). Contains `AMTS`, `AJL`, and `GTSL` (`GTSL` flagged potentially obsolete; decision: exclude `GTSL` from primary Ahmedabad network). Repository `LICENSE` is MIT (`Copyright (c) 2026 Aayush Rai`) for software; underlying municipal transit data redistribution licensing remains **unresolved**.
- **DS-03 (`ahmedabadbrts.org`):** Audited in [PHASE1_BRTS_AUDIT.md](PHASE1_BRTS_AUDIT.md). Official Monthly (`₹1,000`), Quarterly (`₹2,500`), Student, and Smart Card (`₹75`) pass PDFs retrieved; dynamic `:8081` API timed out.
- **DS-04 (`gujaratmetrorail.com/ahmedabad/`):** Audited in [PHASE1_METRO_AUDIT.md](PHASE1_METRO_AUDIT.md). `54` operational stations (`LINE-1`, `LINE-2`, `LINE-3`, `LINE-4`), `8` `(WORK IN PROGRESS)` stations excluded, `w.e.f. 18.05.2026` timetables, `₹5`–`₹40` token fares, and `10%` CSC/NCMC discount verified.
- **DS-05 (`amts.co.in` / `amdavadone.in`):** Audited in [PHASE1_AMTS_AUDIT.md](PHASE1_AMTS_AUDIT.md). Inaccessible (`timeout` / untrusted self-signed cert); official AMTS fares remain `UNAVAILABLE`.
- **DS-08 (`overpass.openstreetmap.fr`):** Audited in [PHASE1_OSM_AUDIT.md](PHASE1_OSM_AUDIT.md) and [ATTRIBUTION.md](../../data/external/ATTRIBUTION.md). Primary `overpass-api.de` returned `502`, `kumi.systems` `500`, `maps.mail.ru` `504` on query; `overpass.openstreetmap.fr` succeeded (`200 OK`, ODbL v1.0).
- **DS-10 / DS-11 (OGD India & IUDX):** Queried live catalog APIs (`data.gov.in` & `api.catalogue.iudx.org.in`); zero usable Ahmedabad AMTS/BRTS/Metro routing, timetable, or fare datasets found -> updated to **`UNAVAILABLE`**.
