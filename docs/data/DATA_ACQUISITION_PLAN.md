# Data Acquisition Plan — Routify

**Scope:** Ahmedabad Multimodal Public Transport (AMTS, BRTS/Janmarg, Ahmedabad Metro) & Geographical Network  
**Phase Execution:** Phase 1 (after Phase 0 Final Audit approval)

---

## 1. Strict Data Provenance & Ethics Rules

1. **Priority Order:**
   1. Official downloadable datasets (AMC / AJL / GMRC / OGD)
   2. Official APIs (only if verified open and documented)
   3. OpenStreetMap (Geofabrik `.osm.pbf` or Overpass API under ODbL v1.0)
   4. Audited open/community GTFS feeds (`mdb-3131` / `croyla/amd-gtfs`)
   5. Manual official-portal transcription & field verification
   6. Deterministic synthetic data (Phase 2 only, strictly isolated and tagged)
2. **Zero Unauthorized Scraping:** Do not write automated scrapers that bypass CAPTCHAs, rate limits, TLS safeguards, authentication walls, or `robots.txt` restrictions.
3. **Provenance & Historical Source Records:** Every ingested record must link to a `source_record_id` tracking exact source URL, retrieval date, effective date, and license, plus a `data_origin` tag (`official`, `openstreetmap`, `manual_verified`, or `synthetic`).
4. **No Hardcoded Unverified Transit Details:** Never hardcode Metro corridors, operational sections, station counts, fare slabs, operating hours, or headways before verifying them against official GMRC resources in Phase 1.
5. **OSM Scope Boundary:** OpenStreetMap walking-network data may be used **only** to calculate journey walking distances. It must **never** be used for footpath condition monitoring, pedestrian infrastructure scoring, or accessibility intelligence.

---

## 2. Target Data Domains & Fields to Acquire

### A. Transportation Network Data
- **Transport Operators:** AMTS, Ahmedabad Janmarg Ltd (BRTS), Gujarat Metro Rail Corporation (GMRC).
- **Routes, Corridors & Operational Sections:** Official route codes, corridor names, operational sections (supporting multi-section networks such as Metro phased corridors), origin/destination terminals, active status, effective dates.
- **Stops & Stations:** Stop IDs, standardized stop names, mode (`AMTS`, `BRTS`, `METRO`), interchange eligibility flags.
- **Route-Stop Sequences:** Ordered `stop_sequence`, cumulative distance along route, direction (`UP`/`DOWN`).
- **Timetables & Variations:** First/last departure times, peak/off-peak or day-type timetable variations, headway minutes, effective date ranges.
- **Fare Rules & Revisions:** Mode-specific fare rules (`fare_products.txt` / `fare_leg_rules.txt` for BRTS GTFS Fares v2; distance/station-slab/flat rules with `effective_from`/`effective_to` for fare revisions).

### B. Geographical & Walking Connection Data
- **Coordinates:** WGS84 `latitude` and `longitude` for every stop/station.
- **Road & Pedestrian Way Geometry:** OSM highway/footway segments strictly for computing realistic walking-segment distances between stops and multimodal transfer hubs.
- **Interchange Pairs:** Multimodal transfer connections across AMTS ↔ BRTS ↔ Metro within configurable walk thresholds.

### C. Journey & Analytics Data
- **Journey Structure:** Origin stop, destination stop, ordered segments (`WALK`, `AMTS`, `BRTS`, `METRO`), segment distance, duration, waiting estimate, transfer count, fare expense.
- **Synthetic Demonstration Logs:** Generated only in Phase 2 under `data/synthetic/`.

---

## 3. Step-by-Step Phase 1 Execution Workflow

### Step 1: Audit Inspected GTFS Feeds (`mdb-3131` & `croyla/amd-gtfs`)
- Phase 0 confirmed `mdb-3131-202610010020.zip` and `gtfs_compat.zip` contain 3 agencies (`AMTS`: 474 routes, `AJL`: 149 routes, `GTSL`: 16 routes), 3,203 stops, 14,323 trips, 646,471 stop_times, and GTFS Fares v2 for BRTS (`fare_products.txt`, `fare_leg_rules.txt`), but lack `calendar_dates.txt`, weekday/weekend calendar splits, AMTS fare tables, and Metro data.
- In Phase 1, compare `gtfs.zip` vs. `gtfs_compat.zip` in `croyla/amd-gtfs`, explicitly decide how to isolate/exclude obsolete `GTSL` routes if outside Ahmedabad scope, and cross-check trunk BRTS routes/fares against `ahmedabadbrts.org` (`/information/fare-chart/`, `/time-table/`, pass PDFs).

### Step 2: Acquire Official Ahmedabad Metro Baseline (`gujaratmetrorail.com`)
- Inspect `https://www.gujaratmetrorail.com/ahmedabad/` and official GMRC timetables, route maps, and fare notices.
- Transcribe **verified current operational** Metro corridors, operational sections, ordered station lists, timetable variations, and current fare slabs (with revision effective dates) into structured CSVs under `data/raw/manual/`, citing each official source URL and date in `source_records.csv`.

### Step 3: Verify AMTS Official Portal & Fare Rules
- Inspect `amts.co.in` and `amdavadone.in` manually from a standard browser (resolving/observing whether campus/local network access works cleanly without bypassing TLS).
- Transcribe verified AMTS distance/stage fare slabs and pass details with effective dates and source citations; document any continued portal unavailability.

### Step 4: Extract OpenStreetMap Geographical Layer
- Check if Overpass API (`overpass-api.de`) has recovered from the `502 Bad Gateway` observed in Phase 0; otherwise download `india-latest.osm.pbf` (`1.6 GB`) from Geofabrik into `data/external/` (Git-ignored) and clip locally with `osmium` to the Ahmedabad bounding box.
- Extract transit stops, stations, and walking-network ways strictly for coordinate alignment and walking-distance calculation. Record ODbL v1.0 attribution in `data/external/ATTRIBUTION.md`.

### Step 5: Targeted Multimodal Interchange Verification
- Verify 10–15 key multimodal transfer hubs (connecting AMTS, BRTS, and Metro) using OSM geometry and manual checks, recording walking distances into `data/raw/manual/interchange_hubs.csv`.
- Note: Do **not** rely on PTNA (`ptna.openstreetmap.de/results/IN/`), which was verified `UNAVAILABLE` for Ahmedabad.
