# Phase 1 AMTS Official Verification & Conditional Fare Audit — Routify

**Audit Date:** `2026-12-18` (UTC `2026-12-17T19:17Z`–`19:19Z`)  
**Conditional Deliverable Status:** `data/raw/manual/amts_fares_manual.csv` **NOT CREATED** (official AMTS fare chart unavailable)

---

## 1. Official Source-Access Evidence

| Target URL | Access Method | Timestamp (UTC) | Observed Result | Status |
|---|---|---|---|---|
| `https://www.amts.co.in/` | Python `urllib` (`GET`) & Windows `curl.exe -I` | `2026-12-17T19:17:20Z` / `19:18:45Z` | Connection timed out (`<urlopen error timed out>` / `curl (28) Connection timed out after 12014 ms`) | `UNAVAILABLE` *(from current environment)* |
| `https://www.amdavadone.in/` | Python `urllib` (`GET`) & Windows `curl.exe -I` | `2026-12-17T19:17:35Z` / `19:18:45Z` | TLS failure (`CERTIFICATE_VERIFY_FAILED: self-signed certificate` / `SEC_E_UNTRUSTED_ROOT`); certificate validation **not** bypassed | `UNAVAILABLE` *(TLS untrusted)* |
| `https://ahmedabadcity.gov.in/` | Python `urllib` & Windows `curl.exe -s -L` | `2026-12-17T19:18:57Z` | `200 OK` via `curl.exe` (`urllib` failed legacy SSL renegotiation); hosts `/SP/AMTS` navigation page (`113,557` bytes) containing general city portal menus and a link to `ahmedabadbrts.org`—**no AMTS route directory, timetable, or fare chart published on AMC portal** | `PARTIALLY_VERIFIED` *(portal loads; zero AMTS operational/fare data)* |

---

## 2. GTFS-Available AMTS Information (`croyla/amd-gtfs` / `mdb-3131`)

While official AMTS portals could not be verified directly, structural AMTS records were inspected inside `gtfs.zip` and `gtfs_compat.zip` (note: community-compiled snapshot published `2026-09-30`, **not** an official AMTS release):

- **Route Count:** `474` merged bidirectional routes in `gtfs_compat.zip` (`813` directional routes in `gtfs.zip`).
- **Stop Count:** `3,039` distinct stops served by `AMTS` trips in `gtfs_compat.zip`.
- **Route Codes & Names:** Numeric and suffix codes (e.g., `101sh`, `103-1`, `105`) with `direction_id` `0` and `1` and full `stop_times.txt` sequences.
- **Geographic Coverage:** Covers core Ahmedabad plus peri-urban AMC corridors extending to Dahegam, Nenpur, Haldharvas, and Gandhinagar (`87` stops outside `22.85–23.35 N, 72.35–72.80 E`).
- **Quality Limitations:** `122` within-agency `route_short_name` branch collisions (`103-1`, `103-2`, `103-3`), single uniform `calendar.txt` row without weekday/weekend splits, orphaned `shapes.txt`, and `stop_times` anomalies exceeding `24:00:00` up to `43:51:00`.

### Documented Subset Selection Criteria for Phase 2/6 Demonstration
Rather than claiming verified accuracy across all `474` community-GTFS AMTS routes, Phase 2 will prioritize a **high-value demonstration subset** selected via explicit, reproducible criteria:
1. Trunk routes serving **verified multimodal transfer hubs** (`Kalupur`, `Paldi`, `Ranip`, `Vadaj`, `APMC`, `Thaltej`, `Sarkhej`, `Gujarat University`, `Gheekanta`, `Astodiya`).
2. Routes with zero `> 26:00:00` clock-wrap anomalies and clean monotonic `stop_times`.
3. Routes serving major educational/employment corridors across East–West and North–South Ahmedabad.

---

## 3. Classification Summary & Fare Limitation

| Category | Status | Details |
|---|---|---|
| **GTFS-available AMTS routes/stops** | `PARTIALLY_VERIFIED` *(Community GTFS only)* | `474` merged routes & `3,039` stops in `gtfs_compat.zip`; lacks official portal cross-check. |
| **Officially verified AMTS routes/timetables** | `UNAVAILABLE` | `amts.co.in` timed out; `amdavadone.in` TLS untrusted; `ahmedabadcity.gov.in/SP/AMTS` has no route/timetable data. |
| **Official AMTS fare slabs** | `UNAVAILABLE` | GTFS `fare_products.txt` / `fare_leg_rules.txt` cover **BRTS only** (`0` AMTS fare rules), and official AMTS portal was unreachable. |

> **Conditional Deliverable Enforcement:** `data/raw/manual/amts_fares_manual.csv` was **not created** in Phase 1. Phase 2/6 must either acquire verified official AMTS fare slabs from a local user-verified browser session before loading `FareRules`, or flag AMTS fare calculations explicitly as unavailable/unverified rather than inventing synthetic fare slabs disguised as official data.
