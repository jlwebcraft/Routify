# Phase 1 Ahmedabad Metro (GMRC) Official Verification — Routify

**Official Authority:** Gujarat Metro Rail Corporation (GMRC) Limited (`https://www.gujaratmetrorail.com/ahmedabad/`)  
**Audit Date:** `2026-12-18` (portal `Last Updated on: 17-Dec-2026 @ 5:23 PM`)  
**Conditional Deliverable Status:** `data/raw/manual/metro_manual_baseline.csv` **CREATED** (`57` ordered line-station rows covering `54` unique operational stations across `4` operational lines, 100% verified directly from official GMRC pages, timetable PDF/images, and `get_fare` endpoint).

---

## 1. Official Sources Inspected

| Resource | URL / File | Status |
|---|---|---|
| **GMRC Ahmedabad Portal & Route/Fare Planner** | `https://www.gujaratmetrorail.com/ahmedabad/route-and-fares/` | `VERIFIED` (`200 OK`; `54` operational stations + `8` WIP stations; `get_fare` AJAX verified) |
| **GMRC Timetable Summary Image (`w.e.f. 18.05.2026`)** | `data/raw/supplementary/GMRCL-Revised-Time-Table-18.05.2026.jpg` (`2,052,294` bytes) | `VERIFIED` |
| **GMRC NS/Gandhinagar Train Timetable PDF (`w.e.f. 18.05.2026`)** | `data/raw/supplementary/GMRCL-Metro-Train-Timetable-w.e.f.-18.05.2026.pdf` (`281,834` bytes) | `VERIFIED` (`42` scheduled trips each way) |
| **GMRC NS/Gandhinagar Timetable Image (`w.e.f. 18.05.2026`)** | `data/raw/supplementary/GMRCL-Train-Time-Table-18.05.2026.jpeg` (`1,929,227` bytes) | `VERIFIED` |
| **GMRC Fare Rules, Smart Cards (CSC) & NCMC Pages** | `/ahmedabad/fare-rules/`, `/smart-cards/`, `/national-common-mobility-card-ncmc/` | `VERIFIED` |

---

## 2. Operational vs. Non-Operational Sections (`2026-12-18`)

### A. Verified Operational Corridors (`54` Unique Stations, `Old High Court`, `Koteshwar Road`, `GNLU` as Junctions)

| Line | Corridor & Section | Operational Stations | First / Last Train (`w.e.f. 18.05.2026`) | Official Headways (`w.e.f. 18.05.2026`) | Length / Time |
|---|---|---|---|---|---|
| **LINE-1 (Blue)** | East–West Corridor (Phase-1): `Vastral Gam` ↔ `Thaltej Gam` | `18` (`IDs 1–18`) | First `06:20` both ends; Last `23:00` both ends | Weekdays Peak (`08:00–11:00`, `17:00–20:00`): **7 min**; Weekdays Non-Peak & Sat Peak: **10 min**; Sat Non-Peak & Sun Full Day: **12 min**; `06:20–07:00` & `22:00–23:00`: **20 min** | `21.1 km` (`20.30 km` in `get_fare`) / `45 min` (`44 min` in `get_fare`) |
| **LINE-2 (Red)** | North–South Corridor (Phase-1): `APMC` ↔ `Koteshwar Road` (via `Old High Court`) | `16` (`IDs 19–24, 11, 25–33`) | First `06:20` APMC, `06:16` Koteshwar Rd; Last `23:10` APMC, `23:00` Koteshwar Rd | Mon–Sun `06:16–22:00`: **12 min**; Mon–Sun `22:00–23:00`: **20 min** | `20.2 km` (`17.59 km` in `get_fare`) / `35 min` (`36 min` in `get_fare`) |
| **LINE-3 (Yellow)** | Gandhinagar Corridor-1 (Phase-2): `Koteshwar Road` ↔ `Mahatama Mandir` | `20` (`IDs 33–52`) | First `06:55` Koteshwar Rd, `06:40` Mahatma Mandir; Last `21:20` Koteshwar Rd, `21:00` Mahatma Mandir | Mon–Sun `06:40–08:00`: avg **40 min**; Mon–Sun `08:00–21:00`: avg **24 min** (`42` scheduled trips/direction in PDF) | `20.87 km` / `43 min` |
| **LINE-4 (Purple)** | GNLU–GIFT City Corridor-2 (Phase-2): `GNLU` ↔ `Gift City` | `3` (`IDs 40, 53, 54`) | First `07:36` GNLU, `07:48` GIFT City; Last `18:57` GNLU, `19:13` GIFT City | `07:36–10:18`: avg **49 min**; **`10:18–16:06`: Only Bus Services (no Metro train)**; `16:06–19:13`: avg **57 min** | `5.8 km` (`4.54 km` in `get_fare`) / `6 min` (`7 min` in `get_fare`) |

### B. Announced / Work-in-Progress Stations (Explicitly Excluded from Operational Routing)
Official `/ahmedabad/route-and-fares/` lists `8` stations (`IDs 55–62`) tagged `(WORK IN PROGRESS)`:
- `Ashram Road`, `Koteshwar Prachin Mandir`, `Sabarmati River`, `Sardarnagar`, `Airport`, `GIFT City House`, `Gujarat Biotechnology University`, `Shahpur` *(Airport/WIP branch)*.
- **Rule:** None of these `8` stations are included in `metro_manual_baseline.csv` or operational routing.

---

## 3. Verified Fare Structure (`/fare-rules/`, `/smart-cards/`, `/ncmc/`, `get_fare`)

- **Token Single-Journey Fare Range Observed:** `₹5` (`2–3` stations) up to `₹40` (`Vastral Gam` to `Mahatama Mandir`, `39` stations, `45.70 km`, `100 min` via `Old High Court` interchange; `APMC` to `Mahatama Mandir`, `35` stations, `39.39 km`, `79 min`).
- **Verified Discounts:**
  - **10% discount** on completion of journey for **GMRC Smart Card (CSC)** and **NCMC (National Common Mobility Card)** (`/smart-cards/`, `/national-common-mobility-card-ncmc/`, `/fare-rules/`).
- **Important Media Restriction (`/fare-rules/`):**
  - Token and GMRC CSC are permitted **only within Phase-1 stations** (`Thaltej Gam`–`Vastral Gam` and `APMC`–`Motera Stadium` / Phase-1 boundary) and are **not** permitted for cross-phase travel between Phase-1 and Phase-2 (`Koteshwar`–`Mahatma Mandir` and `GNLU`–`GIFT City`), where QR-tickets or NCMC must be used.

---

## 4. Remaining Gaps & Provenance Separation

1. **No Official Metro GTFS or Coordinates:** GMRC publishes no GTFS feed and no WGS84 coordinates in `/route-and-fares/`. Spatial coordinates for Metro stations will be cross-referenced from OSM (`data/raw/osm/ahmedabad_osm_transit.json`, `53` `station=subway` features) in Phase 2 while preserving separate provenance (`manual_verified` for sequences/timetables/fares vs. `openstreetmap` for coordinates).
2. **Intermediate Station Departure Timetables:** `GMRCL-Metro-Train-Timetable-w.e.f.-18.05.2026.pdf` lists exact trip timings for `9` major timing stations on NS/Phase-2 (`APMC`, `Old High Court`, `Motera Stadium`, `Koteshwar Road`, `GNLU`, `Info City`, `Sachivalaya`, `Mahatma Mandir`, `GIFT City`), while intermediate stations on Line-1 and Line-2 rely on published corridor frequency bands (`7–20 min`) and `get_fare` cumulative station travel minutes.
3. **Slight Length/Duration Variance:** Minor differences exist between GMRC's summary timetable graphic (`21.1 km` / `45 min` Blue, `20.2 km` / `35 min` Red) and `get_fare` cumulative outputs (`20.30 km` / `44 min` Blue, `17.59 km` / `36 min` Red to Koteshwar Rd); both official figures are documented verbatim without altering either.
