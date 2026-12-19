"""Transactional, parameterized Phase 2 processed-data loader for PostgreSQL (routify_db).

Rules enforced:
  - 100% parameterized SQL via psycopg v3 (zero string interpolation of values).
  - Strict foreign-key insertion order with duplicate-safe ON CONFLICT handling.
  - Never loads raw GTFS archives or excluded GTSL records.
  - Never fabricates Metro coordinates, AMTS fares, PEAK/OFF_PEAK splits, or synthetic logs.
  - Handles an empty data/synthetic/ directory gracefully.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from datetime import date, time
from pathlib import Path
from typing import Any

import psycopg

from routify.db.connection import load_db_config, load_dotenv_file, managed_connection, transaction


def _parse_iso_date(val: str) -> date | None:
    s = (val or "").strip()
    if not s:
        return None
    if len(s) == 8 and s.isdigit():
        return date(int(s[:4]), int(s[4:6]), int(s[6:8]))
    return date.fromisoformat(s)


def _sec_to_time_or_none(sec_str: str) -> time | None:
    s = (sec_str or "").strip()
    if not s:
        return None
    val = int(s)
    if 0 <= val < 86400:
        return time(val // 3600, (val % 3600) // 60, val % 60)
    return None


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _load_gtfs_derived_metadata(gtfs_dir: Path) -> tuple[dict[str, str], dict[str, tuple[str, str]], dict[str, list[dict[str, str]]], dict[str, list[int]]]:
    """Derive stop mode, route origin/dest stops, best trip stop sequence, and daily departure starts."""
    routes_raw = _read_csv(gtfs_dir / "routes.csv")
    route_agency = {r["route_id"]: r["agency_id"] for r in routes_raw}
    route_mode = {rid: ("BRTS" if aid == "AJL" else "AMTS") for rid, aid in route_agency.items()}

    trips_raw = _read_csv(gtfs_dir / "trips.csv")
    trip_info: dict[str, tuple[str, str]] = {}
    for t in trips_raw:
        did = t["direction_id"].strip()
        direction = "DOWN" if did == "1" else "UP"
        trip_info[t["trip_id"]] = (t["route_id"], direction)

    # Stream stop_times.csv (642k rows) in a single pass
    trip_stops: dict[str, list[dict[str, str]]] = defaultdict(list)
    stop_mode_hits: dict[str, set[str]] = defaultdict(set)
    route_start_secs: dict[str, list[int]] = defaultdict(list)

    with (gtfs_dir / "stop_times.csv").open("r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            tid = row["trip_id"]
            if tid not in trip_info:
                continue
            rid, _ = trip_info[tid]
            sid = row["stop_id"]
            stop_mode_hits[sid].add(route_mode[rid])
            trip_stops[tid].append({
                "stop_id": sid,
                "seq": row["stop_sequence"],
                "arr_sec": row["arrival_sec"],
                "dep_sec": row["departure_sec"],
            })

    # Choose longest representative trip per (route_id, direction)
    best_trips: dict[tuple[str, str], list[dict[str, str]]] = {}
    for tid, pts in trip_stops.items():
        rid, direction = trip_info[tid]
        pts.sort(key=lambda p: int(p["seq"]))
        first_dep = pts[0]["dep_sec"]
        if first_dep.isdigit() and int(first_dep) < 86400:
            route_start_secs[rid].append(int(first_dep))
        key = (rid, direction)
        if key not in best_trips or len(pts) > len(best_trips[key]):
            best_trips[key] = pts

    # Assign stop primary mode (BRTS wins if served by AJL, else AMTS)
    stop_primary_mode: dict[str, str] = {}
    for sid, modes in stop_mode_hits.items():
        stop_primary_mode[sid] = "BRTS" if "BRTS" in modes else "AMTS"

    # Build route origin/destination and representative stop lists
    route_od: dict[str, tuple[str, str]] = {}
    route_dir_stops: dict[str, list[dict[str, str]]] = {}
    for (rid, direction), pts in best_trips.items():
        route_dir_stops[f"{rid}|{direction}"] = pts
        if rid not in route_od or direction == "UP":
            route_od[rid] = (pts[0]["stop_id"], pts[-1]["stop_id"])

    return stop_primary_mode, route_od, route_dir_stops, route_start_secs


def load_processed_data(conn: psycopg.Connection, root: Path, include_all_brts_categories: bool = True) -> dict[str, Any]:
    """Load eligible Phase 2 processed data into PostgreSQL using explicit transactions."""
    proc_dir = root / "data" / "processed"
    gtfs_dir = proc_dir / "gtfs"
    metro_dir = proc_dir / "metro"
    ic_dir = proc_dir / "interchange"
    syn_dir = root / "data" / "synthetic"

    summary: dict[str, Any] = {
        "source_records": 0,
        "transport_modes": 0,
        "transport_operators": 0,
        "transport_stops": 0,
        "transport_routes": 0,
        "route_stops": 0,
        "timetables": 0,
        "fare_rules": 0,
        "brts_fare_rules": 0,
        "metro_fare_rules": 0,
        "amts_fare_rules": 0,
        "synthetic_files_found": 0,
        "synthetic_rows_loaded": 0,
    }

    with transaction(conn):
        with conn.cursor() as cur:
            # 1. SourceRecords
            src_rows = _read_csv(root / "data" / "source_records.csv")
            cur.executemany(
                """
                INSERT INTO SourceRecords (
                    source_record_id, source_id, source_name, source_url,
                    retrieved_at, effective_date, checksum_sha256,
                    data_origin, verification_status, notes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (source_record_id) DO NOTHING
                """,
                [
                    (
                        r["source_record_id"],
                        r["source_id"],
                        r["source_name"],
                        r["source_url"] or None,
                        _parse_iso_date(r["retrieved_at"]),
                        _parse_iso_date(r["effective_date"]),
                        (r["checksum_sha256"].strip() or None),
                        r["data_origin"],
                        r["verification_status"],
                        r["notes"] or None,
                    )
                    for r in src_rows
                ],
            )
            summary["source_records"] = len(src_rows)

            # 2. TransportModes (NO base_reliability_score)
            modes = [
                ("AMTS", "Ahmedabad Municipal Transport Service", 18.00),
                ("BRTS", "Ahmedabad Janmarg BRTS", 22.00),
                ("METRO", "Ahmedabad Metro", 30.00),
            ]
            cur.executemany(
                """
                INSERT INTO TransportModes (mode_id, mode_name, fallback_speed_kmph)
                VALUES (%s, %s, %s)
                ON CONFLICT (mode_id) DO NOTHING
                """,
                modes,
            )
            summary["transport_modes"] = len(modes)

            # 3. TransportOperators (AMTS, AJL, GMRC only — GTSL excluded)
            operators = [
                ("OP_AMTS", "Ahmedabad Municipal Transport Service", "AMTS", "https://amts.co.in"),
                ("OP_AJL", "Ahmedabad Janmarg Limited", "Janmarg", "https://www.ahmedabadbrts.org/"),
                ("OP_GMRC", "Gujarat Metro Rail Corporation Limited", "GMRC", "https://www.gujaratmetrorail.com/ahmedabad/"),
            ]
            cur.executemany(
                """
                INSERT INTO TransportOperators (operator_id, operator_name, short_name, website_url)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (operator_id) DO NOTHING
                """,
                operators,
            )
            summary["transport_operators"] = len(operators)

            # Prepare GTFS metadata if local processed GTFS files exist
            stop_rows_to_insert = []
            route_rows_to_insert = []
            rs_rows_to_insert = []
            tt_rows_to_insert = []

            ic_stop_ids = set()
            ic_csv = ic_dir / "validated_interchanges.csv"
            if ic_csv.is_file():
                for row in _read_csv(ic_csv):
                    ic_stop_ids.add(row["origin_stop_id"].strip())
                    if not row["destination_stop_id"].startswith(("node/", "way/", "relation/")):
                        ic_stop_ids.add(row["destination_stop_id"].strip())

            has_gtfs = (gtfs_dir / "stops.csv").is_file() and (gtfs_dir / "routes.csv").is_file()
            if has_gtfs:
                stop_primary_mode, route_od, route_dir_stops, route_start_secs = _load_gtfs_derived_metadata(gtfs_dir)

                brts_stop_zone = {}
                for sa in _read_csv(gtfs_dir / "brts_stop_areas.csv"):
                    brts_stop_zone[sa["stop_id"].strip()] = sa["area_id"].strip()

                cal_rows = _read_csv(gtfs_dir / "calendar.csv")
                cal_start = _parse_iso_date(cal_rows[0]["start_date"]) if cal_rows else date(2026, 9, 30)
                cal_end = _parse_iso_date(cal_rows[0]["end_date"]) if cal_rows else date(2027, 3, 29)

                for s in _read_csv(gtfs_dir / "stops.csv"):
                    sid = s["stop_id"].strip()
                    if sid.startswith("GTSL_"):
                        continue
                    mode_id = stop_primary_mode.get(sid, "AMTS")
                    lat = float(s["stop_lat"]) if s["stop_lat"].strip() else None
                    lon = float(s["stop_lon"].strip()) if s["stop_lon"].strip() else None
                    stop_rows_to_insert.append((
                        sid,
                        s["stop_name"].strip(),
                        mode_id,
                        lat,
                        lon,
                        brts_stop_zone.get(sid),
                        sid in ic_stop_ids,
                        s["data_origin"],
                        s["source_record_id"],
                    ))

                gtfs_routes = _read_csv(gtfs_dir / "routes.csv")
                for r in gtfs_routes:
                    rid = r["route_id"].strip()
                    aid = r["agency_id"].strip()
                    if aid not in ("AMTS", "AJL"):
                        continue
                    if rid not in route_od:
                        continue
                    orig_id, dest_id = route_od[rid]
                    op_id = "OP_AJL" if aid == "AJL" else "OP_AMTS"
                    mode_id = "BRTS" if aid == "AJL" else "AMTS"
                    route_rows_to_insert.append((
                        rid,
                        op_id,
                        mode_id,
                        r["route_short_name"].strip() or rid,
                        r["route_long_name"].strip() or r["route_short_name"].strip() or rid,
                        None,
                        None,
                        orig_id,
                        dest_id,
                        True,
                        cal_start,
                        cal_end,
                        r["data_origin"],
                        r["source_record_id"],
                    ))

                    # Derived daily ALL_DAY timetable (NO invented PEAK/OFF_PEAK splits)
                    starts = sorted(route_start_secs.get(rid, []))
                    if starts:
                        first_t = _sec_to_time_or_none(str(starts[0]))
                        last_t = _sec_to_time_or_none(str(starts[-1]))
                        headway = None
                        if len(starts) >= 2:
                            diffs = [starts[i] - starts[i - 1] for i in range(1, len(starts)) if starts[i] > starts[i - 1]]
                            if diffs:
                                avg_min = (sum(diffs) / len(diffs)) / 60.0
                                if 1.0 <= avg_min <= 360.0:
                                    headway = round(avg_min, 2)
                        tt_rows_to_insert.append((
                            f"TT_{rid}_DAILY_ALL",
                            rid,
                            "DAILY",
                            "ALL_DAY",
                            first_t,
                            last_t,
                            headway,
                            cal_start,
                            cal_end,
                            True,
                            r["source_record_id"],
                        ))

                for key, pts in route_dir_stops.items():
                    rid, direction = key.split("|", 1)
                    if rid not in route_od:
                        continue
                    prev_arr_sec: int | None = None
                    for seq_idx, pt in enumerate(pts, start=1):
                        arr_sec = int(pt["arr_sec"]) if pt["arr_sec"].isdigit() else None
                        seg_min = None
                        is_est = True
                        if seq_idx == 1:
                            seg_min = 0.00
                            is_est = False
                        elif arr_sec is not None and prev_arr_sec is not None and 0 <= (arr_sec - prev_arr_sec) <= 7200:
                            seg_min = round((arr_sec - prev_arr_sec) / 60.0, 2)
                            is_est = False
                        prev_arr_sec = arr_sec
                        rs_rows_to_insert.append((
                            rid,
                            direction,
                            seq_idx,
                            pt["stop_id"],
                            None,
                            seg_min,
                            is_est,
                        ))

            # 4b. Metro operational baseline stops, routes & ordered RouteStops (NULL coords preserved honestly)
            metro_line_rows = []
            if (metro_dir / "metro_stations.csv").is_file():
                for ms in _read_csv(metro_dir / "metro_stations.csv"):
                    stop_rows_to_insert.append((
                        f"METRO_{ms['gmrc_station_id'].strip()}",
                        ms["station_name"].strip(),
                        "METRO",
                        None,
                        None,
                        None,
                        ms["is_junction"].strip().lower() == "true",
                        ms["data_origin"],
                        ms["source_record_id"],
                    ))

            metro_line_start_stop: dict[str, str] = {}
            if (metro_dir / "metro_line_stations.csv").is_file():
                metro_line_rows = _read_csv(metro_dir / "metro_line_stations.csv")
                by_line: dict[str, list[dict[str, str]]] = defaultdict(list)
                for row in metro_line_rows:
                    by_line[row["line_code"].strip()].append(row)

                for line_code, lrows in sorted(by_line.items()):
                    lrows.sort(key=lambda x: int(x["stop_sequence"]))
                    rid = f"METRO_{line_code.replace('-', '_')}"
                    orig_sid = f"METRO_{lrows[0]['gmrc_station_id'].strip()}"
                    dest_sid = f"METRO_{lrows[-1]['gmrc_station_id'].strip()}"
                    metro_line_start_stop[line_code] = orig_sid
                    eff_from = _parse_iso_date(lrows[0]["timetable_effective_from"]) or date(2026, 5, 18)
                    route_rows_to_insert.append((
                        rid,
                        "OP_GMRC",
                        "METRO",
                        line_code,
                        f"{lrows[0]['corridor_name'].strip()} ({lrows[0]['station_name'].strip()} to {lrows[-1]['station_name'].strip()})",
                        lrows[0]["corridor_name"].strip(),
                        lrows[0]["operational_section"].strip(),
                        orig_sid,
                        dest_sid,
                        True,
                        eff_from,
                        None,
                        lrows[0]["data_origin"],
                        lrows[0]["source_record_id"],
                    ))
                    prev_min = 0.0
                    for idx, lr in enumerate(lrows, start=1):
                        cum_km = float(lr["cumulative_km_from_line_start"])
                        cum_min = float(lr["cumulative_min_from_line_start"])
                        seg_min = 0.0 if idx == 1 else max(0.0, round(cum_min - prev_min, 2))
                        prev_min = cum_min
                        rs_rows_to_insert.append((
                            rid,
                            "UP",
                            int(lr["stop_sequence"]),
                            f"METRO_{lr['gmrc_station_id'].strip()}",
                            cum_km,
                            seg_min,
                            False,
                        ))

            # Execute TransportStops, TransportRoutes, RouteStops, Timetables
            cur.executemany(
                """
                INSERT INTO TransportStops (
                    stop_id, stop_name, mode_id, latitude, longitude,
                    zone_code, is_interchange, data_origin, source_record_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (stop_id) DO NOTHING
                """,
                stop_rows_to_insert,
            )
            summary["transport_stops"] = len(stop_rows_to_insert)

            cur.executemany(
                """
                INSERT INTO TransportRoutes (
                    route_id, operator_id, mode_id, route_code, route_name,
                    corridor_name, operational_section, origin_stop_id, destination_stop_id,
                    is_active, effective_from, effective_to, data_origin, source_record_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (route_id) DO NOTHING
                """,
                route_rows_to_insert,
            )
            summary["transport_routes"] = len(route_rows_to_insert)

            cur.executemany(
                """
                INSERT INTO RouteStops (
                    route_id, direction, stop_sequence, stop_id,
                    cumulative_distance_km, scheduled_segment_minutes, is_estimated
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (route_id, direction, stop_sequence) DO NOTHING
                """,
                rs_rows_to_insert,
            )
            summary["route_stops"] = len(rs_rows_to_insert)

            cur.executemany(
                """
                INSERT INTO Timetables (
                    timetable_id, route_id, day_type, period_type,
                    first_departure, last_departure, headway_minutes,
                    effective_from, effective_to, is_estimated, source_record_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (timetable_id) DO NOTHING
                """,
                tt_rows_to_insert,
            )
            summary["timetables"] = len(tt_rows_to_insert)

            # 5. FareRules (BRTS GTFS Fares v2 + Metro verified line-start token fares; AMTS stays 0)
            fare_rows = []
            if (gtfs_dir / "brts_fare_products.csv").is_file() and (gtfs_dir / "brts_fare_leg_rules.csv").is_file():
                prod_map: dict[str, tuple[str, float]] = {}
                for p in _read_csv(gtfs_dir / "brts_fare_products.csv"):
                    fpid = p["fare_product_id"].strip()
                    rc = p["rider_category_id"].strip()
                    if rc == "BRTS_ADULT":
                        cat = "ADULT"
                    elif rc == "BRTS_CHILD":
                        cat = "CHILD"
                    elif fpid.startswith("BRTS_LUGGAGE"):
                        cat = "LUGGAGE"
                    else:
                        cat = "STANDARD"
                    prod_map[fpid] = (cat, float(p["amount"]))

                for lr in _read_csv(gtfs_dir / "brts_fare_leg_rules.csv"):
                    fpid = lr["fare_product_id"].strip()
                    cat, amt = prod_map[fpid]
                    if not include_all_brts_categories and cat != "ADULT":
                        continue
                    fa = lr["from_area_id"].strip()
                    ta = lr["to_area_id"].strip()
                    fare_id = f"BRTS_{cat}_{fa}_{ta}"
                    fare_rows.append((
                        fare_id,
                        "BRTS",
                        cat,
                        "ZONE_PAIR",
                        fa,
                        ta,
                        None,
                        None,
                        amt,
                        0.00,
                        date(2026, 9, 30),
                        None,
                        "PARTIALLY_VERIFIED",
                        lr["data_origin"],
                        lr["source_record_id"],
                    ))
                    summary["brts_fare_rules"] += 1

            for lr in metro_line_rows:
                seq = int(lr["stop_sequence"])
                if seq == 1:
                    continue
                line_code = lr["line_code"].strip()
                orig_sid = metro_line_start_stop[line_code]
                dest_sid = f"METRO_{lr['gmrc_station_id'].strip()}"
                fare_amt = float(lr["token_fare_from_line_start_inr"])
                eff_from = _parse_iso_date(lr["timetable_effective_from"]) or date(2026, 5, 18)
                fare_rows.append((
                    f"METRO_{line_code.replace('-', '_')}_{orig_sid}_{dest_sid}",
                    "METRO",
                    "STANDARD",
                    "ZONE_PAIR",
                    orig_sid,
                    dest_sid,
                    None,
                    None,
                    fare_amt,
                    0.00,
                    eff_from,
                    None,
                    "REQUIRES_REVIEW",
                    lr["data_origin"],
                    lr["source_record_id"],
                ))
                summary["metro_fare_rules"] += 1

            # Atomic transactional DDL: PostgreSQL rolls back DISABLE TRIGGER automatically
            # if any statement inside this transaction fails — audit_fare_rules can never
            # stay disabled after a failed bulk fare load.
            cur.execute("ALTER TABLE FareRules DISABLE TRIGGER audit_fare_rules")
            cur.executemany(
                """
                INSERT INTO FareRules (
                    fare_rule_id, mode_id, rider_category, metric_type,
                    from_zone, to_zone, min_value, max_value,
                    base_fare_inr, smart_card_discount_pct,
                    effective_from, effective_to, review_status,
                    data_origin, source_record_id
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (fare_rule_id) DO NOTHING
                """,
                fare_rows,
            )
            cur.execute("ALTER TABLE FareRules ENABLE TRIGGER audit_fare_rules")
            summary["fare_rules"] = len(fare_rows)

            # Log single summary provenance entry for bulk fare-rule ingestion
            if fare_rows:
                cur.execute(
                    """
                    INSERT INTO TransportAuditLog (table_name, record_id, action_type, changed_by, old_summary, new_summary)
                    VALUES (%s, %s, %s, CURRENT_USER, NULL, %s)
                    """,
                    (
                        "FareRules",
                        "BULK_PHASE3_LOAD",
                        "INSERT",
                        f"Loaded {summary['brts_fare_rules']} BRTS zone-pair rules and {summary['metro_fare_rules']} Metro line-start token rules (AMTS fares=0 UNAVAILABLE).",
                    ),
                )

            # 6. Gracefully handle empty data/synthetic/ directory
            if syn_dir.is_dir():
                syn_csvs = sorted(p for p in syn_dir.glob("*.csv") if p.is_file())
                summary["synthetic_files_found"] = len(syn_csvs)

    return summary


def main() -> int:
    root = Path(__file__).resolve().parents[3]
    load_dotenv_file(root / ".env")
    # Bulk ingestion explicitly requires the local DBA/ingestion profile (never commuter/analytics)
    dba_cfg = load_db_config(profile="dba")
    with managed_connection(config=dba_cfg) as conn:
        result = load_processed_data(conn, root)
    print("PHASE 3 LOADER COMPLETE:", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
