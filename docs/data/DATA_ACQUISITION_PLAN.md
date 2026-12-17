# Data Acquisition Plan — Routify

**Scope:** Ahmedabad Multimodal Public Transport (AMTS, BRTS/Janmarg, Ahmedabad Metro) & Geographical Network  
**Phase Execution:** Phase 1 (after Phase 0 foundation approval)

---

## 1. Strict Data Provenance & Ethics Rules

1. **Priority Order:**
   1. Official downloadable datasets (AMC / AJL / GMRC / OGD)
   2. Official APIs (only if verified open and documented)
   3. OpenStreetMap (Overpass API / Geofabrik `.osm.pbf` under ODbL v1.0)
   4. Verified public datasets (`mdb-3131` / `croyla/amd-gtfs`, audited against official sources)
   5. Manual field & official portal collection (structured CSV templates)
   6. Deterministic synthetic data (only for unavailable operational/commuter logs, explicitly flagged)
2. **Zero Unauthorized Scraping:** Do not write automated scrapers that bypass CAPTCHAs, rate limits, TLS safeguards, authentication walls, or `robots.txt` restrictions.
3. **Provenance Tagging:** Every record entering Routify must carry a `data_origin` tag (`official`, `openstreetmap`, `manual_verified`, or `synthetic`) and `source_id` referencing [DATA_SOURCE_REGISTER.md](DATA_SOURCE_REGISTER.md).
4. **No Misrepresentation:** Never label synthetic or headway-estimated data as real-time GPS observations or empirical commuter surveys.

---

## 2. Target Data Domains & Fields to Acquire

### A. Transportation Network Data
- **Transport Operators:** AMTS, Ahmedabad Janmarg Ltd (BRTS), Gujarat Metro Rail Corporation (GMRC).
- **Routes & Identifiers:** Official route codes (e.g., BRTS Route `1D`, `3U`, Metro `BLUE`/`RED`/`GIFT`, AMTS route numbers), origin/destination terminals, route type, service hours.
- **Stops & Stations:** Stop IDs, standardized stop names, mode (`AMTS`, `BRTS`, `METRO`), interchange eligibility flags.
- **Route-Stop Sequences:** Ordered `stop_sequence`, cumulative distance along route, direction (`UP`/`DOWN` or `0`/`1`).
- **Timetables & Headways:** First/last departure times, peak-hour headway (minutes), off-peak headway (minutes), scheduled inter-stop travel time.
- **Fare Information:** Mode-specific fare slabs/zone matrices, smart-card/NCMC discounts, student/monthly pass rules where officially published.

### B. Geographical & Walking Connection Data
- **Coordinates:** WGS84 `latitude` and `longitude` for every stop/station (validated within Ahmedabad–Gandhinagar bounding box).
- **Road & Pedestrian Network:** OSM road/footpath connectivity around stops for realistic walking-segment estimation (and Haversine + Ahmedabad circuity factor fallback where full pedestrian graph is unavailable).
- **Interchange Pairs:** Precomputed nearby transfer connections across AMTS ↔ BRTS ↔ Metro within configurable walk thresholds (e.g., `<= 500 m` / `<= 800 m`).

### C. Journey & Analytics Data
- **Journey Structure:** Origin stop, destination stop, ordered segments (`WALK`, `AMTS`, `BRTS`, `METRO`), per-segment distance, in-vehicle duration, waiting duration, transfer count, fare expense.
- **Commuter & Scenario Logs:** Deterministic synthetic commuter trip histories and scenario parameters stored separately in `data/synthetic/`.

---

## 3. Step-by-Step Phase 1 Execution Workflow

### Step 1: Audit Verified Public Feeds (`mdb-3131` & `croyla/amd-gtfs`)
- Inspect license, publication date, route count, stop coordinates, and AMTS vs. BRTS coverage in `mdb-3131`.
- Compare stop names and route numbers against `ahmedabadbrts.org` (BRTS) and accessible AMTS route lists.
- Record discrepancies in a Phase 1 audit log (`docs/data/PHASE1_AUDIT_LOG.md`).

### Step 2: Acquire Ahmedabad Metro Official Baseline (`gujaratmetrorail.com`)
- Manually transcribe official Blue Line, Red Line, and Gandhinagar/GIFT City station lists, station order, operational timings, peak/off-peak frequencies, and official slab fare table (`₹5`–`₹40`, NCMC 10% discount).
- Save transcribed baseline under `data/raw/manual/metro_manual_baseline.csv` with collection timestamp and URL citation.

### Step 3: Extract OpenStreetMap Geographical Layer
- Verify Overpass API `GET` status or download Geofabrik India/Western Zone `.osm.pbf` into `data/external/` (ignored by Git).
- Filter using Ahmedabad–Gandhinagar bounding box (`lat: 22.88 to 23.30`, `lon: 72.40 to 72.75`) for:
  - `railway=station` / `station=subway` (Metro stations)
  - `highway=bus_stop` / `public_transport=platform` (AMTS/BRTS stops)
  - Relevant road/pedestrian ways for transfer distance estimation.
- Record ODbL v1.0 attribution notice in `data/external/ATTRIBUTION.md`.

### Step 4: Targeted Manual Field & Portal Verification
- Verify 10–15 key multimodal interchange hubs in Ahmedabad (e.g., Kalupur Railway Station, Ranip, Vadaj, Paldi/APMC, Thaltej, Vastral, Motera, Iskcon, Nehrunagar, Maninagar, Naroda) for walking transfer distances and AMTS–BRTS–Metro proximity.
- Verify AMTS portal (`amts.co.in` / `amdavadone.in`) from a standard local browser; if still unreachable, document outage and rely on audited `mdb-3131` + manual route verification for core corridors.

### Step 5: Define Synthetic Generation Boundaries
- Specify exact rules for generating synthetic commuter travel logs, peak-hour delay variance parameters, and scenario test cases in Phase 2—without touching real stop/route definitions.
