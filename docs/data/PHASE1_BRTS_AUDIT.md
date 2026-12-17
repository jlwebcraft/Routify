# Phase 1 BRTS Official Verification & Reconciliation — Routify

**Official Portal:** `https://www.ahmedabadbrts.org/` (Ahmedabad Janmarg Limited — AJL)  
**Audit Date:** `2026-12-18` (UTC `2026-12-17T19:17Z`–`19:23Z`)

---

## 1. Official Resources Inspected

| Resource | URL | Result | Evidence Observed |
|---|---|---|---|
| **BRTS Homepage** | `https://www.ahmedabadbrts.org/` | `200 OK` | Confirms AJL as 100% AMC subsidiary operating BRTS; hosts pass PDF links and `media/1138/timetable.jpg` (banner image only). |
| **Fare Chart Page** | `https://www.ahmedabadbrts.org/information/fare-chart/` | `200 OK` | Static AngularJS UI shell (`farechart.js`) rendering Adult/Child fare lookup (`₹`). |
| **Time Table Page** | `https://www.ahmedabadbrts.org/time-table/` | `200 OK` | Static AngularJS UI shell listing `NORMAL` and `LADIES SPECIAL` bus types and route/trip/stop placeholders. |
| **Backend API Server** | `https://www.ahmedabadbrts.org:8081/` (`EnumService.js`: `api/FareMatrix/DistinctStops`, `api/FareMatrix/GetAllFare`, `api/StopsOnRoute`) | **Timed Out** | Direct connection to port `8081` timed out (`<urlopen error timed out>`); dynamic route/timetable/fare JSON could not be retrieved. |
| **Student Pass Form PDF** | `https://www.ahmedabadbrts.org/media/1583/student.pdf` | `200 OK` (`1,804,361` bytes) | Saved to `data/raw/supplementary/BRTS-student-pass.pdf`; confirms Smart Card deposit `₹75/-` and semester/quarterly student pass rules (Gujarati). |
| **Monthly/Quarterly Pass PDF** | `https://www.ahmedabadbrts.org/media/1582/monthly-quarterly.pdf` | `200 OK` (`1,725,553` bytes) | Saved to `data/raw/supplementary/BRTS-monthly-quarterly-pass.pdf`; confirms **Monthly Pass (`15` days? Note: PDF rule 1 states 15 days / 45 days distance-computed stored pass vs rule 2 `₹1,000/-` Monthly Unlimited & `₹2,500/-` Quarterly Unlimited**, plus `₹75/-` Smart Card fee). |

---

## 2. GTFS (`AJL`) vs. Official Portal Reconciliation

| Information | GTFS (`mdb-3131` / `gtfs_compat.zip`) | Official Portal (`ahmedabadbrts.org`) | Result |
|---|---|---|---|
| **Route identifiers** | `149` `AJL` routes (`1D`, `1E-GK`, `1E-MS`, `1S-CG`, etc.; `route_type=3`) | AngularJS UI references `customerRouteCode`; port `8081` API timed out | `PARTIALLY_VERIFIED` — GTFS codes exist structurally, live AJL API verification timed out |
| **Corridors** | Inferred from route names (`Maninagar ⇆ Ghuma Gam`, etc.) | Operational corridor map not exposed as structured download | `PARTIALLY_VERIFIED` |
| **Stops** | `191` BRTS fare-area stops in `stop_areas.txt` (`193` stops served by `AJL` trips in `stop_times.txt`) | `api/FareMatrix/DistinctStops` unreachable (port `8081` timed out) | `PARTIALLY_VERIFIED` — GTFS stops match OSM/Ahmedabad coordinates cleanly, live portal list timed out |
| **Timetables** | `stop_times.txt` across `AJL` trips, but single `calendar.txt` row (`20260930`–`20270329`, no weekday/weekend split) | `/time-table/` UI shell lists `NORMAL` / `LADIES SPECIAL`, live trip API timed out | `PARTIALLY_VERIFIED` — no official weekday/weekend/peak verification achievable via portal API |
| **Fare products** | `22` products in `fare_products.txt`: `BRTS_ADULT_*` (`₹5`, etc.) and `BRTS_CHILD_*`; no pass products | Pass PDFs verify Monthly (`₹1,000/-`), Quarterly (`₹2,500/-`), Smart Card (`₹75/-`); per-stop matrix UI requires port `8081` | `PARTIALLY_VERIFIED` — Adult/Child structure aligns, pass PDFs verified, live single-trip matrix unverified |
| **Fare rules** | `108,870` `fare_leg_rules.txt` mapping `BRTS_AREA_1..191` OD pairs (`0` unmatched stop refs) | `api/FareMatrix/GetAllFare` timed out on port `8081` | `PARTIALLY_VERIFIED` — GTFS Fares v2 matrix is internally consistent & unambiguous for Adult/Child (`BRTS_AREA_*`), pending future portal spot-check |

---

## 3. Discrepancy & Ambiguity Findings

1. **Unreachable Dynamic Backend (`:8081`):** Because `ahmedabadbrts.org:8081` timed out from this environment, live comparison of current 2026 AJL fares and active route lists could not be completed.
2. **Stop Count Nuance (`191` vs `193`):** `areas.txt` / `stop_areas.txt` map `191` stops (`BRTS_AREA_1..191`), whereas `193` distinct `stops.txt` IDs appear on `AJL` trips—`2` stops served by `AJL` trips lack `stop_areas.txt` mapping and must be flagged in Phase 2 fare lookup validation.
3. **Unverified Discounts:** No percentage smart-card single-ride discount was verified on `ahmedabadbrts.org` (`BRTS-monthly-quarterly-pass.pdf` documents fixed-rate unlimited passes `₹1,000`/`₹2,500`, not a per-ride percentage discount). Routify will **not** assume an unverified BRTS per-ride smart-card discount.
