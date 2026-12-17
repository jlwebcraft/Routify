# Phase 2 Metro Cleaning Report — Routify

**Script:** `scripts/data/clean_metro.py` (`v1.0.0`)  
**Input:** `data/raw/manual/metro_manual_baseline.csv`  
**Origin / Status / Measurement:** `data_origin = 'manual_verified'`, `verification_status = 'VERIFIED'`, `measurement_type = 'scheduled'`

---

## 1. Source & Processed Counts

| Metric | Value | Notes |
|---|---|---|
| **Source Rows** | **`57`** | `LINE-1`: `18`, `LINE-2`: `16`, `LINE-3`: `20`, `LINE-4`: `3` |
| **Processed Line-Station Rows** | **`57`** | Saved in `data/processed/metro/metro_line_stations.csv` |
| **Unique Operational Stations** | **`54`** | Saved in `data/processed/metro/metro_stations.csv` |
| **Repeated Junction Stations Preserved** | **`3`** | `Old High Court` (`11`: `LINE-1|LINE-2`), `Koteshwar Road` (`33`: `LINE-2|LINE-3`), `GNLU` (`40`: `LINE-3|LINE-4`) |
| **Excluded Non-Operational (WIP) Stations** | **`8`** | Kept out of operational baseline |
| **Timetable Effective Date** | **`2026-05-18`** | Preserved on all `57` rows (`GMRCL-Revised-Time-Table-18.05.2026.jpg`) |

---

## 2. Structural & Monotonicity Validation

- Contiguous `stop_sequence` (`1..N`) verified across all `4` lines: **PASS (`0` errors)**.
- Monotonic non-decreasing `cumulative_km_from_line_start`, `cumulative_min_from_line_start`, and `token_fare_from_line_start_inr` verified per line: **PASS (`0` violations)**.
- No junction station rows removed; no synthetic intermediate-station departure times invented.

---

## 3. Preserved Official Distance & Time Discrepancies (`REQUIRES_REVIEW`)

Official GMRC `route-and-fares/` (`get_fare` endpoint) cumulative figures differ slightly from the official `w.e.f. 18.05.2026` summary timetable graphic. Both values are preserved verbatim in `metro_cleaning_report.json` (never averaged):

| Line | `route-and-fares` km | Summary Graphic km | Diff (km) | `route-and-fares` min | Summary Graphic min | Diff (min) | Status |
|---|---|---|---|---|---|---|---|
| `LINE-1` | `20.30` | `21.10` | `-0.80` | `44` | `45` | `-1` | `REQUIRES_REVIEW` |
| `LINE-2` | `17.59` | `20.20` | `-2.61` | `36` | `35` | `+1` | `REQUIRES_REVIEW` |
| `LINE-3` | `21.80` | `20.87` | `+0.93` | `43` | `43` | `0` | `REQUIRES_REVIEW` |
| `LINE-4` | `4.54` | `5.80` | `-1.26` | `7` | `6` | `+1` | `REQUIRES_REVIEW` |

---

## 4. Missing Timetable & Coordinate Coverage

- `metro_line_stations.csv` provides cumulative journey minutes and verified corridor frequencies/first-last trains, **not** a full 54-station departure timetable.
- Metro station WGS84 coordinates come separately from OSM (`osm_gtfs_metro_matches.csv`), preserving distinct provenance (`manual_verified` vs `openstreetmap`).
