#!/usr/bin/env python3
"""Phase 2 Step 2: Deterministic GTFS cleaning, validation, and agency isolation."""
from __future__ import annotations

import csv
import io
import json
import math
import re
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

TRANSFORMATION_VERSION = "1.1.0"
MAX_PLAUSIBLE_TRIP_DURATION_SEC = 14400  # 4 hours upper bound for a single urban bus trip

# Study-area screening bounds (Ahmedabad–Gandhinagar widened per Phase 1 audit)
STUDY_LAT_MIN, STUDY_LAT_MAX = 22.80, 23.36
STUDY_LON_MIN, STUDY_LON_MAX = 72.24, 72.88
CORE_LAT_MIN, CORE_LAT_MAX = 22.92, 23.16
CORE_LON_MIN, CORE_LON_MAX = 72.44, 72.70

GTFS_TIME_RE = re.compile(r"^(\d+):([0-5]\d):([0-5]\d)$")
PRIMARY_AGENCIES = {"AMTS", "AJL"}
EXCLUDED_AGENCIES = {"GTSL"}

PROVENANCE_GTFS = {
    "data_origin": "gtfs_community",
    "verification_status": "PARTIALLY_VERIFIED",
    "source_record_id": "SRC_GTFS_COMPAT_20260930",
}


def parse_gtfs_time_seconds(time_str: str) -> tuple[int | None, str]:
    """Parse GTFS H:MM:SS / HH:MM:SS into total seconds since service-day origin without wrapping >=24h.

    Follows GTFS specification syntax (non-negative integer hours, 00..59 min, 00..59 sec)
    without imposing arbitrary 30h or 48h hour cutoffs:
      - VALID_STANDARD: syntactically valid and 0 <= sec < 86400 (00:00:00..23:59:59)
      - VALID_EXTENDED_SERVICE_DAY: syntactically valid and sec >= 86400 (>= 24:00:00)
      - INVALID_SYNTAX: empty, malformed, negative, or out-of-range minutes/seconds
    """
    raw = (time_str or "").strip()
    if not raw:
        return None, "INVALID_SYNTAX"
    m = GTFS_TIME_RE.match(raw)
    if not m:
        return None, "INVALID_SYNTAX"
    hh, mm, ss = int(m.group(1)), int(m.group(2)), int(m.group(3))
    total = hh * 3600 + mm * 60 + ss
    if total < 86400:
        return total, "VALID_STANDARD"
    return total, "VALID_EXTENDED_SERVICE_DAY"


def _worst_time_class(c1: str, c2: str) -> str:
    rank = {
        "VALID_STANDARD": 0,
        "VALID_EXTENDED_SERVICE_DAY": 1,
        "INVALID_SYNTAX": 2,
    }
    return c1 if rank[c1] >= rank[c2] else c2


def assess_trip_timing_context(
    rows: list[dict],
    max_plausible_duration_sec: int = MAX_PLAUSIBLE_TRIP_DURATION_SEC,
) -> list[dict]:
    """Assess stop-time rows in full trip context (sequence, chronology, and elapsed duration).

    Syntactically valid extended times (>=24:00:00) are preserved with exact integer seconds;
    contextual anomalies are flagged without discarding timing values.
    """
    rows.sort(key=lambda x: x["stop_sequence"])
    trip_anomalies: list[dict] = []
    if not rows:
        return trip_anomalies

    tid = rows[0]["trip_id"]
    seqs = [r["stop_sequence"] for r in rows]
    has_seq_error = len(seqs) != len(set(seqs)) or any(seqs[i] >= seqs[i + 1] for i in range(len(seqs) - 1))
    if has_seq_error:
        trip_anomalies.append({"trip_id": tid, "anomaly_type": "SEQUENCE_ERROR", "detail": f"seqs={seqs[:5]}"})

    prev_dep = -1
    has_chronology_issue = False
    for r in rows:
        a_sec = r["arrival_sec"]
        d_sec = r["departure_sec"]
        row_syntax = r["time_syntax_class"]
        if row_syntax == "INVALID_SYNTAX" or not isinstance(a_sec, int) or not isinstance(d_sec, int):
            r["contextual_timing_status"] = "CONTEXT_SYNTAX_INVALID"
            trip_anomalies.append({
                "trip_id": tid,
                "anomaly_type": "INVALID_SYNTAX",
                "detail": f"seq={r['stop_sequence']} arr={r['arrival_time']} dep={r['departure_time']}",
            })
            continue

        row_chron_bad = False
        if d_sec < a_sec:
            row_chron_bad = True
            has_chronology_issue = True
            trip_anomalies.append({
                "trip_id": tid,
                "anomaly_type": "CHRONOLOGY_DWELL_REGRESSION",
                "detail": f"seq={r['stop_sequence']} arr={r['arrival_time']} dep={r['departure_time']}",
            })
        if a_sec < prev_dep:
            row_chron_bad = True
            has_chronology_issue = True
            trip_anomalies.append({
                "trip_id": tid,
                "anomaly_type": "CHRONOLOGY_STOP_REGRESSION",
                "detail": f"seq={r['stop_sequence']} arr={r['arrival_time']} prev_dep_sec={prev_dep}",
            })
        prev_dep = d_sec
        r["contextual_timing_status"] = "CONTEXT_CHRONOLOGY_INCONSISTENT" if row_chron_bad else "CONTEXT_NORMAL"

    first_sec = rows[0]["departure_sec"]
    last_sec = rows[-1]["arrival_sec"]
    if isinstance(first_sec, int) and isinstance(last_sec, int):
        dur_sec = last_sec - first_sec
        if dur_sec < 0 and not has_chronology_issue:
            trip_anomalies.append({
                "trip_id": tid,
                "anomaly_type": "CHRONOLOGY_NEGATIVE_DURATION",
                "detail": f"duration_sec={dur_sec}",
            })
            for r in rows:
                if r["contextual_timing_status"] == "CONTEXT_NORMAL":
                    r["contextual_timing_status"] = "CONTEXT_CHRONOLOGY_INCONSISTENT"
        elif dur_sec > max_plausible_duration_sec:
            trip_anomalies.append({
                "trip_id": tid,
                "anomaly_type": "SUSPICIOUS_TRIP_DURATION",
                "detail": f"duration_sec={dur_sec} start={rows[0]['departure_time']} end={rows[-1]['arrival_time']}",
            })
            for r in rows:
                if r["contextual_timing_status"] == "CONTEXT_NORMAL":
                    r["contextual_timing_status"] = "CONTEXT_SUSPICIOUS_DURATION"

    return trip_anomalies


def classify_stop_geography(lat_str: str, lon_str: str) -> tuple[float | None, float | None, str]:
    """Classify stop coordinates into Core, Peri-urban, Outside, or Geographic Anomaly."""
    try:
        lat = float((lat_str or "").strip())
        lon = float((lon_str or "").strip())
    except ValueError:
        return None, None, "GEOGRAPHIC_ANOMALY"
    if not (math.isfinite(lat) and math.isfinite(lon)) or not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0) or (lat == 0.0 and lon == 0.0):
        return None, None, "GEOGRAPHIC_ANOMALY"
    if CORE_LAT_MIN <= lat <= CORE_LAT_MAX and CORE_LON_MIN <= lon <= CORE_LON_MAX:
        return lat, lon, "CORE_AHMEDABAD"
    if STUDY_LAT_MIN <= lat <= STUDY_LAT_MAX and STUDY_LON_MIN <= lon <= STUDY_LON_MAX:
        return lat, lon, "AHMEDABAD_PERI_URBAN"
    return lat, lon, "OUTSIDE_STUDY_AREA"


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Straight-line distance in meters between two WGS84 points."""
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def _read_zip_csv(zf: zipfile.ZipFile, filename: str) -> tuple[list[str], list[dict[str, str]]]:
    if filename not in zf.namelist():
        return [], []
    with zf.open(filename) as f:
        reader = csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", errors="replace"))
        cols = list(reader.fieldnames or [])
        rows = list(reader)
    return cols, rows


def _write_csv(path: Path, fieldnames: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


# End of helper section; time classification helper moved above near parse_gtfs_time_seconds.


def clean_gtfs(root: Path) -> dict:
    """Clean and validate Ahmedabad GTFS archives deterministically."""
    raw_gtfs_dir = root / "data" / "raw" / "gtfs"
    compat_zip = raw_gtfs_dir / "gtfs_compat.zip"
    orig_zip = raw_gtfs_dir / "gtfs.zip"
    out_dir = root / "data" / "processed" / "gtfs"
    rep_dir = root / "data" / "processed" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(compat_zip, "r") as zf, zipfile.ZipFile(orig_zip, "r") as zf_orig:
        # 1. Agencies & Isolation
        _, agencies_raw = _read_zip_csv(zf, "agency.txt")
        retained_agencies = []
        excluded_agencies = []
        for a in agencies_raw:
            row = {
                "agency_id": a["agency_id"].strip(),
                "agency_name": a["agency_name"].strip(),
                "agency_url": a["agency_url"].strip(),
                "agency_timezone": a["agency_timezone"].strip(),
                "agency_phone": a.get("agency_phone", "").strip(),
                "agency_email": a.get("agency_email", "").strip(),
                **PROVENANCE_GTFS,
            }
            if row["agency_id"] in PRIMARY_AGENCIES:
                retained_agencies.append(row)
            else:
                excluded_agencies.append(row)

        _write_csv(
            out_dir / "agencies.csv",
            ["agency_id", "agency_name", "agency_url", "agency_timezone", "agency_phone", "agency_email", "data_origin", "verification_status", "source_record_id"],
            retained_agencies,
        )

        # 2. Routes & Collisions
        _, routes_raw = _read_zip_csv(zf, "routes.txt")
        _, orig_routes_raw = _read_zip_csv(zf_orig, "routes.txt")
        retained_routes = []
        excluded_routes = []
        seen_route_ids = set()
        dup_route_ids = []
        short_name_groups = defaultdict(list)

        for r in routes_raw:
            rid = r["route_id"].strip()
            aid = r["agency_id"].strip()
            if rid in seen_route_ids:
                dup_route_ids.append(rid)
                continue
            seen_route_ids.add(rid)
            row = {
                "route_id": rid,
                "agency_id": aid,
                "route_short_name": r.get("route_short_name", "").strip(),
                "route_long_name": r.get("route_long_name", "").strip(),
                "route_type": r.get("route_type", "").strip(),
                **PROVENANCE_GTFS,
            }
            if aid in PRIMARY_AGENCIES:
                retained_routes.append(row)
                short_name_groups[(aid, row["route_short_name"])].append(row)
            else:
                excluded_routes.append(row)

        _write_csv(
            out_dir / "routes.csv",
            ["route_id", "agency_id", "route_short_name", "route_long_name", "route_type", "data_origin", "verification_status", "source_record_id"],
            retained_routes,
        )
        _write_csv(
            rep_dir / "excluded_gtsl_routes.csv",
            ["route_id", "agency_id", "route_short_name", "route_long_name", "route_type", "data_origin", "verification_status", "source_record_id"],
            excluded_routes,
        )

        collision_rows = []
        for (aid, short_name), grp in sorted(short_name_groups.items()):
            if len(grp) > 1:
                for g in grp:
                    collision_rows.append({
                        "agency_id": aid,
                        "route_short_name": short_name,
                        "collision_group_size": len(grp),
                        "route_id": g["route_id"],
                        "route_long_name": g["route_long_name"],
                    })
        _write_csv(
            rep_dir / "gtfs_route_collisions.csv",
            ["agency_id", "route_short_name", "collision_group_size", "route_id", "route_long_name"],
            collision_rows,
        )

        retained_route_ids = {r["route_id"] for r in retained_routes}
        excluded_route_ids = {r["route_id"] for r in excluded_routes}

        # 3. Trips & Agency Separation
        _, trips_raw = _read_zip_csv(zf, "trips.txt")
        _, calendar_raw = _read_zip_csv(zf, "calendar.txt")
        valid_service_ids = {c["service_id"].strip() for c in calendar_raw}

        retained_trips = []
        excluded_trips_count = 0
        broken_trip_refs = 0
        seen_trip_ids = set()
        dup_trip_ids = 0
        trip_route_map = {}

        for t in trips_raw:
            tid = t["trip_id"].strip()
            rid = t["route_id"].strip()
            sid = t["service_id"].strip()
            if tid in seen_trip_ids:
                dup_trip_ids += 1
                continue
            seen_trip_ids.add(tid)
            if rid in excluded_route_ids:
                excluded_trips_count += 1
                continue
            if rid not in retained_route_ids or sid not in valid_service_ids:
                broken_trip_refs += 1
                continue
            trip_route_map[tid] = rid
            retained_trips.append({
                "trip_id": tid,
                "route_id": rid,
                "service_id": sid,
                "trip_headsign": t.get("trip_headsign", "").strip(),
                "direction_id": t.get("direction_id", "").strip(),
                "shape_id": t.get("shape_id", "").strip(),
                **PROVENANCE_GTFS,
            })

        _write_csv(
            out_dir / "trips.csv",
            ["trip_id", "route_id", "service_id", "trip_headsign", "direction_id", "shape_id", "data_origin", "verification_status", "source_record_id"],
            retained_trips,
        )

        # 4. Stops Cleaning & Geographic Classification
        _, stops_raw = _read_zip_csv(zf, "stops.txt")
        _, orig_stops_raw = _read_zip_csv(zf_orig, "stops.txt")
        _, stop_times_raw = _read_zip_csv(zf, "stop_times.txt")

        # Determine which stops are used by retained vs excluded trips
        retained_stop_refs = set()
        excluded_stop_refs = set()
        for st in stop_times_raw:
            tid = st["trip_id"].strip()
            sid = st["stop_id"].strip()
            if tid in trip_route_map:
                retained_stop_refs.add(sid)
            else:
                excluded_stop_refs.add(sid)

        retained_stops = []
        excluded_stops = []
        geo_counts = Counter()
        dup_name_groups = defaultdict(list)
        seen_stop_ids = set()
        dup_stop_ids = 0

        for s in stops_raw:
            sid = s["stop_id"].strip()
            if sid in seen_stop_ids:
                dup_stop_ids += 1
                continue
            seen_stop_ids.add(sid)
            sname = re.sub(r"\s+", " ", s.get("stop_name", "").strip())
            lat, lon, geo_class = classify_stop_geography(s.get("stop_lat", ""), s.get("stop_lon", ""))
            is_gtsl = sid.startswith("GTSL_") or (sid in excluded_stop_refs and sid not in retained_stop_refs)
            row = {
                "stop_id": sid,
                "stop_name": sname,
                "stop_lat": f"{lat:.6f}" if lat is not None else "",
                "stop_lon": f"{lon:.6f}" if lon is not None else "",
                "parent_station": s.get("parent_station", "").strip(),
                "location_type": s.get("location_type", "").strip(),
                "geo_classification": geo_class,
                **PROVENANCE_GTFS,
            }
            if is_gtsl:
                excluded_stops.append(row)
            else:
                geo_counts[geo_class] += 1
                retained_stops.append(row)
                if lat is not None and lon is not None:
                    dup_name_groups[sname.lower()].append(row)

        _write_csv(
            out_dir / "stops.csv",
            ["stop_id", "stop_name", "stop_lat", "stop_lon", "parent_station", "location_type", "geo_classification", "data_origin", "verification_status", "source_record_id"],
            retained_stops,
        )
        _write_csv(
            rep_dir / "excluded_gtsl_stops.csv",
            ["stop_id", "stop_name", "stop_lat", "stop_lon", "parent_station", "location_type", "geo_classification", "data_origin", "verification_status", "source_record_id"],
            excluded_stops,
        )

        # Duplicate stop name & near-duplicate coordinate review report
        stop_review_rows = []
        for sname_low, grp in sorted(dup_name_groups.items()):
            if len(grp) > 1:
                for g in grp:
                    stop_review_rows.append({
                        "review_reason": "DUPLICATE_STOP_NAME",
                        "stop_id": g["stop_id"],
                        "stop_name": g["stop_name"],
                        "stop_lat": g["stop_lat"],
                        "stop_lon": g["stop_lon"],
                        "related_stop_id": "",
                        "distance_m": "",
                    })
        # Exact & near-duplicate coordinates (< 5m) via grid bucketing
        coord_buckets = defaultdict(list)
        for s in retained_stops:
            if s["stop_lat"] and s["stop_lon"]:
                lat, lon = float(s["stop_lat"]), float(s["stop_lon"])
                coord_buckets[(round(lat, 4), round(lon, 4))].append((s, lat, lon))
        near_dup_pairs = 0
        for bucket_key, items in sorted(coord_buckets.items()):
            if len(items) < 2:
                continue
            for i in range(len(items)):
                for j in range(i + 1, len(items)):
                    s1, la1, lo1 = items[i]
                    s2, la2, lo2 = items[j]
                    d = haversine_m(la1, lo1, la2, lo2)
                    if d < 5.0:
                        near_dup_pairs += 1
                        stop_review_rows.append({
                            "review_reason": "NEAR_IDENTICAL_COORDS_LT_5M",
                            "stop_id": s1["stop_id"],
                            "stop_name": s1["stop_name"],
                            "stop_lat": s1["stop_lat"],
                            "stop_lon": s1["stop_lon"],
                            "related_stop_id": s2["stop_id"],
                            "distance_m": f"{d:.2f}",
                        })
        _write_csv(
            rep_dir / "gtfs_stops_review_report.csv",
            ["review_reason", "stop_id", "stop_name", "stop_lat", "stop_lon", "related_stop_id", "distance_m"],
            stop_review_rows,
        )

        # Record the 32 stops omitted between gtfs.zip and gtfs_compat.zip
        compat_stop_ids = {s["stop_id"].strip() for s in stops_raw}
        omitted_orig_stops = [
            {
                "stop_id": s["stop_id"].strip(),
                "stop_name": s.get("stop_name", "").strip(),
                "stop_lat": s.get("stop_lat", "").strip(),
                "stop_lon": s.get("stop_lon", "").strip(),
                "status_in_compat": "OMITTED_IN_COMPAT_MERGE",
            }
            for s in orig_stops_raw
            if s["stop_id"].strip() not in compat_stop_ids
        ]
        _write_csv(
            rep_dir / "gtfs_variant_omitted_stops.csv",
            ["stop_id", "stop_name", "stop_lat", "stop_lon", "status_in_compat"],
            omitted_orig_stops,
        )

        # 5. Stop Times Cleaning & Extended-Time Classification
        retained_stop_ids = {s["stop_id"] for s in retained_stops}
        retained_stop_times = []
        excluded_stop_times_count = 0
        broken_st_refs = 0
        syntax_class_counts = Counter()
        contextual_status_counts = Counter()
        trip_groups = defaultdict(list)

        for st in stop_times_raw:
            tid = st["trip_id"].strip()
            sid = st["stop_id"].strip()
            if tid not in trip_route_map:
                excluded_stop_times_count += 1
                continue
            if sid not in retained_stop_ids:
                broken_st_refs += 1
                continue
            arr_raw = st.get("arrival_time", "").strip()
            dep_raw = st.get("departure_time", "").strip()
            arr_sec, arr_cls = parse_gtfs_time_seconds(arr_raw)
            dep_sec, dep_cls = parse_gtfs_time_seconds(dep_raw)
            syntax_cls = _worst_time_class(arr_cls, dep_cls)
            syntax_class_counts[syntax_cls] += 1
            seq = int(st["stop_sequence"].strip())
            row = {
                "trip_id": tid,
                "stop_id": sid,
                "stop_sequence": seq,
                "arrival_time": arr_raw,
                "departure_time": dep_raw,
                "arrival_sec": "" if arr_sec is None else arr_sec,
                "departure_sec": "" if dep_sec is None else dep_sec,
                "time_syntax_class": syntax_cls,
                "contextual_timing_status": "CONTEXT_NORMAL",
                "timepoint": st.get("timepoint", "").strip(),
                **PROVENANCE_GTFS,
            }
            retained_stop_times.append(row)
            trip_groups[tid].append(row)

        # Trip-level contextual sequence, chronology, duration, and repeated-stop checks
        anomaly_rows = []
        anomaly_type_counts = Counter()
        repeated_stop_trips = 0

        for tid, rows in trip_groups.items():
            t_anom = assess_trip_timing_context(rows)
            for a in t_anom:
                anomaly_rows.append(a)
                anomaly_type_counts[a["anomaly_type"]] += 1
            stop_list = [r["stop_id"] for r in rows]
            if len(stop_list) != len(set(stop_list)):
                repeated_stop_trips += 1
            for r in rows:
                contextual_status_counts[r["contextual_timing_status"]] += 1

        seq_violations = anomaly_type_counts.get("SEQUENCE_ERROR", 0)
        time_order_violations = (
            anomaly_type_counts.get("CHRONOLOGY_DWELL_REGRESSION", 0)
            + anomaly_type_counts.get("CHRONOLOGY_STOP_REGRESSION", 0)
            + anomaly_type_counts.get("CHRONOLOGY_NEGATIVE_DURATION", 0)
        )
        suspicious_duration_trips = anomaly_type_counts.get("SUSPICIOUS_TRIP_DURATION", 0)

        _write_csv(
            out_dir / "stop_times.csv",
            ["trip_id", "stop_id", "stop_sequence", "arrival_time", "departure_time", "arrival_sec", "departure_sec", "time_syntax_class", "contextual_timing_status", "timepoint", "data_origin", "verification_status", "source_record_id"],
            retained_stop_times,
        )
        _write_csv(
            rep_dir / "gtfs_stop_times_anomalies.csv",
            ["trip_id", "anomaly_type", "detail"],
            anomaly_rows,
        )

        # 6. Calendar & Explicit Limitation Metadata
        cal_out = [
            {
                **{k: v.strip() for k, v in c.items()},
                "weekday_weekend_verified": "false",
                "calendar_dates_present": "false",
                **PROVENANCE_GTFS,
            }
            for c in calendar_raw
        ]
        _write_csv(
            out_dir / "calendar.csv",
            ["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "start_date", "end_date", "weekday_weekend_verified", "calendar_dates_present", "data_origin", "verification_status", "source_record_id"],
            cal_out,
        )
        cal_meta = {
            "service_rows": len(cal_out),
            "calendar_dates_present": False,
            "weekday_weekend_split_verified": False,
            "holiday_exceptions_present": False,
            "limitation": "Source GTFS provides a single 7-day uniform calendar row (20260930-20270329). Weekday, weekend, and holiday schedules are NOT independently verified.",
        }
        (rep_dir / "gtfs_calendar_limitation.json").write_text(json.dumps(cal_meta, indent=2), encoding="utf-8")

        # 7. Shapes Quarantine (orphaned in gtfs_compat.zip)
        _, shapes_raw = _read_zip_csv(zf, "shapes.txt")
        shapes_by_id = defaultdict(list)
        for sh in shapes_raw:
            shapes_by_id[sh["shape_id"].strip()].append((
                int(sh["shape_pt_sequence"].strip()),
                sh["shape_pt_lat"].strip(),
                sh["shape_pt_lon"].strip(),
            ))
        cleaned_shapes = []
        consec_dups_removed = 0
        for sh_id in sorted(shapes_by_id):
            pts = sorted(shapes_by_id[sh_id], key=lambda x: x[0])
            prev_coord = None
            new_seq = 0
            for _, lat_s, lon_s in pts:
                coord = (lat_s, lon_s)
                if coord == prev_coord:
                    consec_dups_removed += 1
                    continue
                prev_coord = coord
                new_seq += 1
                cleaned_shapes.append({
                    "shape_id": sh_id,
                    "shape_pt_sequence": new_seq,
                    "shape_pt_lat": lat_s,
                    "shape_pt_lon": lon_s,
                    "quarantine_reason": "ORPHANED_NO_TRIP_LINK",
                })
        _write_csv(
            out_dir / "quarantined_shapes.csv",
            ["shape_id", "shape_pt_sequence", "shape_pt_lat", "shape_pt_lon", "quarantine_reason"],
            cleaned_shapes,
        )

        # 8. GTFS Fares v2 (BRTS / AJL only)
        _, fp_raw = _read_zip_csv(zf, "fare_products.txt")
        _, flr_raw = _read_zip_csv(zf, "fare_leg_rules.txt")
        _, areas_raw = _read_zip_csv(zf, "areas.txt")
        _, sa_raw = _read_zip_csv(zf, "stop_areas.txt")
        _, rc_raw = _read_zip_csv(zf, "rider_categories.txt")

        _write_csv(out_dir / "brts_fare_products.csv", list(fp_raw[0].keys()) + ["data_origin", "verification_status", "source_record_id"], [{**r, **PROVENANCE_GTFS} for r in fp_raw])
        _write_csv(out_dir / "brts_rider_categories.csv", list(rc_raw[0].keys()) + ["data_origin", "verification_status", "source_record_id"], [{**r, **PROVENANCE_GTFS} for r in rc_raw])
        _write_csv(out_dir / "brts_areas.csv", list(areas_raw[0].keys()) + ["data_origin", "verification_status", "source_record_id"], [{**r, **PROVENANCE_GTFS} for r in areas_raw])
        _write_csv(out_dir / "brts_stop_areas.csv", list(sa_raw[0].keys()) + ["data_origin", "verification_status", "source_record_id"], [{**r, **PROVENANCE_GTFS} for r in sa_raw])

        seen_leg_keys = set()
        dup_leg_rules = 0
        dedup_legs = []
        area_ids = {a["area_id"].strip() for a in areas_raw}
        fp_ids = {p["fare_product_id"].strip() for p in fp_raw}
        broken_leg_refs = 0
        for lr in flr_raw:
            k = (lr["from_area_id"].strip(), lr["to_area_id"].strip(), lr["fare_product_id"].strip())
            if k[0] not in area_ids or k[1] not in area_ids or k[2] not in fp_ids:
                broken_leg_refs += 1
                continue
            if k in seen_leg_keys:
                dup_leg_rules += 1
                continue
            seen_leg_keys.add(k)
            dedup_legs.append({**lr, **PROVENANCE_GTFS})
        _write_csv(out_dir / "brts_fare_leg_rules.csv", list(flr_raw[0].keys()) + ["data_origin", "verification_status", "source_record_id"], dedup_legs)

        # Find AJL stops missing stop_areas mapping
        ajl_route_ids = {r["route_id"] for r in retained_routes if r["agency_id"] == "AJL"}
        ajl_trip_ids = {t["trip_id"] for t in retained_trips if t["route_id"] in ajl_route_ids}
        ajl_stop_ids = {st["stop_id"] for st in retained_stop_times if st["trip_id"] in ajl_trip_ids}
        sa_stop_ids = {sa["stop_id"].strip() for sa in sa_raw}
        unmapped_ajl_stops = sorted(ajl_stop_ids - sa_stop_ids)
        stop_lookup = {s["stop_id"]: s for s in retained_stops}

        fare_audit = {
            "applicable_agency": "AJL (BRTS) ONLY — NOT applicable to AMTS or Metro",
            "amts_fares_status": "UNAVAILABLE",
            "fare_products_count": len(fp_raw),
            "rider_categories_count": len(rc_raw),
            "areas_count": len(areas_raw),
            "stop_areas_count": len(sa_raw),
            "fare_leg_rules_raw": len(flr_raw),
            "fare_leg_rules_dedup": len(dedup_legs),
            "duplicate_leg_rules": dup_leg_rules,
            "broken_leg_refs": broken_leg_refs,
            "ajl_trip_stops_total": len(ajl_stop_ids),
            "ajl_stops_missing_area_mapping_count": len(unmapped_ajl_stops),
            "ajl_stops_missing_area_mapping": [
                {"stop_id": sid, "stop_name": stop_lookup.get(sid, {}).get("stop_name", "")}
                for sid in unmapped_ajl_stops
            ],
            "licensing_note": "croyla/amd-gtfs MIT license covers software only; underlying municipal data redistribution license remains UNRESOLVED.",
        }
        (rep_dir / "gtfs_fares_audit.json").write_text(json.dumps(fare_audit, indent=2), encoding="utf-8")

    summary = {
        "transformation_script": "scripts/data/clean_gtfs.py",
        "transformation_version": TRANSFORMATION_VERSION,
        "raw_compat_counts": {
            "agencies": len(agencies_raw),
            "routes": len(routes_raw),
            "stops": len(stops_raw),
            "trips": len(trips_raw),
            "stop_times": len(stop_times_raw),
            "shapes": len(shapes_raw),
            "fare_leg_rules": len(flr_raw),
        },
        "orig_gtfs_counts": {
            "routes": len(orig_routes_raw),
            "stops": len(orig_stops_raw),
            "omitted_in_compat": len(omitted_orig_stops),
        },
        "processed_primary_counts": {
            "agencies": len(retained_agencies),
            "routes": len(retained_routes),
            "routes_by_agency": dict(Counter(r["agency_id"] for r in retained_routes)),
            "stops": len(retained_stops),
            "trips": len(retained_trips),
            "stop_times": len(retained_stop_times),
            "quarantined_shapes": len(cleaned_shapes),
            "shapes_duplicates_removed": consec_dups_removed,
        },
        "excluded_gtsl": {
            "agencies": len(excluded_agencies),
            "routes": len(excluded_routes),
            "stops": len(excluded_stops),
            "trips": excluded_trips_count,
            "stop_times": excluded_stop_times_count,
        },
        "data_quality": {
            "duplicate_route_ids": len(dup_route_ids),
            "route_short_name_collision_rows": len(collision_rows),
            "duplicate_stop_ids": dup_stop_ids,
            "stop_geo_classification": dict(geo_counts),
            "stop_review_rows": len(stop_review_rows),
            "near_duplicate_coord_pairs_lt_5m": near_dup_pairs,
            "duplicate_trip_ids": dup_trip_ids,
            "broken_trip_refs": broken_trip_refs,
            "broken_stop_time_refs": broken_st_refs,
            "time_syntax_classifications": dict(syntax_class_counts),
            "contextual_timing_statuses": dict(contextual_status_counts),
            "sequence_violations": seq_violations,
            "time_order_violations": time_order_violations,
            "suspicious_duration_trips": suspicious_duration_trips,
            "repeated_stop_trips_info": repeated_stop_trips,
            "ajl_stops_missing_area_mapping": fare_audit["ajl_stops_missing_area_mapping"],
        },
    }
    (rep_dir / "gtfs_cleaning_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    s = clean_gtfs(root)
    print("GTFS CLEANING PASS:", json.dumps(s["processed_primary_counts"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
