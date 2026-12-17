#!/usr/bin/env python3
"""Phase 2 Step 3: Validate and clean official GMRC Ahmedabad Metro baseline."""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

TRANSFORMATION_VERSION = "1.0.0"

REQUIRED_COLUMNS = [
    "line_code",
    "corridor_name",
    "operational_section",
    "stop_sequence",
    "gmrc_station_id",
    "station_name",
    "cumulative_km_from_line_start",
    "cumulative_min_from_line_start",
    "token_fare_from_line_start_inr",
    "operational_status",
    "timetable_effective_from",
    "source_url",
    "verified_date",
]

# Official GMRC summary timetable graphic values (GMRCL-Revised-Time-Table-18.05.2026.jpg)
SUMMARY_GRAPHIC_FIGURES = {
    "LINE-1": {"summary_km": 21.10, "summary_min": 45, "summary_label": "Vastral Gam - Thaltej Gam (EW Corridor)"},
    "LINE-2": {"summary_km": 20.20, "summary_min": 35, "summary_label": "APMC - Koteshwar Road (NS Corridor)"},
    "LINE-3": {"summary_km": 20.87, "summary_min": 43, "summary_label": "Koteshwar Road - Mahatma Mandir (Corridor-1)"},
    "LINE-4": {"summary_km": 5.80, "summary_min": 6, "summary_label": "GNLU - GIFT City (Corridor-2)"},
}


class MetroValidationError(ValueError):
    """Raised when official Metro baseline fails structural validation."""


def clean_metro(root: Path) -> dict:
    """Validate metro_manual_baseline.csv and emit normalized processed Metro files."""
    in_csv = root / "data" / "raw" / "manual" / "metro_manual_baseline.csv"
    out_dir = root / "data" / "processed" / "metro"
    rep_dir = root / "data" / "processed" / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    rep_dir.mkdir(parents=True, exist_ok=True)

    with in_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        cols = list(reader.fieldnames or [])
        missing_cols = [c for c in REQUIRED_COLUMNS if c not in cols]
        if missing_cols:
            raise MetroValidationError(f"Missing columns: {missing_cols}")
        raw_rows = list(reader)

    if not raw_rows:
        raise MetroValidationError("Metro baseline CSV is empty.")

    by_line = defaultdict(list)
    station_lines = defaultdict(list)
    station_names = {}
    line_station_pairs = set()

    for idx, r in enumerate(raw_rows, 1):
        for col in REQUIRED_COLUMNS:
            if not (r.get(col) or "").strip():
                raise MetroValidationError(f"Row {idx} missing mandatory value for {col}")
        if r["operational_status"].strip() != "OPERATIONAL":
            raise MetroValidationError(f"Row {idx} non-operational station in baseline: {r['station_name']}")
        if r["timetable_effective_from"].strip() != "2026-05-18":
            raise MetroValidationError(f"Row {idx} unexpected effective_from: {r['timetable_effective_from']}")
        if not r["source_url"].strip().startswith("https://"):
            raise MetroValidationError(f"Row {idx} invalid source_url: {r['source_url']}")

        lcode = r["line_code"].strip()
        sid = int(r["gmrc_station_id"].strip())
        seq = int(r["stop_sequence"].strip())
        km = float(r["cumulative_km_from_line_start"].strip())
        mins = int(r["cumulative_min_from_line_start"].strip())
        fare = int(r["token_fare_from_line_start_inr"].strip())

        if (lcode, sid) in line_station_pairs:
            raise MetroValidationError(f"Duplicate station {sid} within line {lcode}")
        line_station_pairs.add((lcode, sid))

        cleaned_row = {
            "line_code": lcode,
            "corridor_name": r["corridor_name"].strip(),
            "operational_section": r["operational_section"].strip(),
            "stop_sequence": seq,
            "gmrc_station_id": sid,
            "station_name": r["station_name"].strip(),
            "cumulative_km_from_line_start": f"{km:.2f}",
            "cumulative_min_from_line_start": mins,
            "token_fare_from_line_start_inr": fare,
            "operational_status": "OPERATIONAL",
            "timetable_effective_from": "2026-05-18",
            "source_url": r["source_url"].strip(),
            "verified_date": r["verified_date"].strip(),
            "data_origin": "manual_verified",
            "verification_status": "VERIFIED",
            "measurement_type": "scheduled",
            "source_record_id": "SRC_METRO_BASELINE_20261218",
        }
        by_line[lcode].append((seq, km, mins, fare, cleaned_row))
        station_lines[sid].append(lcode)
        station_names[sid] = cleaned_row["station_name"]

    # Validate sequence contiguity & distance/time/fare monotonicity per line
    ordered_rows = []
    discrepancies = []
    for lcode in sorted(by_line):
        items = sorted(by_line[lcode], key=lambda x: x[0])
        expected_seqs = list(range(1, len(items) + 1))
        actual_seqs = [x[0] for x in items]
        if actual_seqs != expected_seqs:
            raise MetroValidationError(f"{lcode} non-contiguous sequence: {actual_seqs}")

        prev_km, prev_min, prev_fare = -1.0, -1, -1
        for seq, km, mins, fare, row in items:
            if km < prev_km or mins < prev_min or fare < prev_fare:
                raise MetroValidationError(
                    f"{lcode} monotonicity violation at seq={seq}: km={km} (prev {prev_km}), min={mins} (prev {prev_min}), fare={fare} (prev {prev_fare})"
                )
            prev_km, prev_min, prev_fare = km, mins, fare
            ordered_rows.append(row)

        last_km = items[-1][1]
        last_min = items[-1][2]
        sg = SUMMARY_GRAPHIC_FIGURES[lcode]
        discrepancies.append({
            "line_code": lcode,
            "corridor_summary_label": sg["summary_label"],
            "route_and_fares_km": last_km,
            "timetable_summary_graphic_km": sg["summary_km"],
            "km_diff": round(last_km - sg["summary_km"], 2),
            "route_and_fares_min": last_min,
            "timetable_summary_graphic_min": sg["summary_min"],
            "min_diff": last_min - sg["summary_min"],
            "resolution": "REQUIRES_REVIEW — both official GMRC values preserved verbatim; never averaged",
        })

    # Build unique stations table preserving junction reuse explicitly
    station_rows = []
    junctions = []
    for sid in sorted(station_names):
        lines_list = sorted(set(station_lines[sid]))
        is_junc = len(lines_list) > 1
        if is_junc:
            junctions.append({"gmrc_station_id": sid, "station_name": station_names[sid], "lines_served": lines_list})
        station_rows.append({
            "gmrc_station_id": sid,
            "station_name": station_names[sid],
            "is_junction": "true" if is_junc else "false",
            "lines_served": "|".join(lines_list),
            "operational_status": "OPERATIONAL",
            "data_origin": "manual_verified",
            "verification_status": "VERIFIED",
            "source_record_id": "SRC_METRO_BASELINE_20261218",
        })

    line_fields = list(ordered_rows[0].keys())
    with (out_dir / "metro_line_stations.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=line_fields)
        w.writeheader()
        w.writerows(ordered_rows)

    st_fields = list(station_rows[0].keys())
    with (out_dir / "metro_stations.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=st_fields)
        w.writeheader()
        w.writerows(station_rows)

    report = {
        "transformation_script": "scripts/data/clean_metro.py",
        "transformation_version": TRANSFORMATION_VERSION,
        "source_rows": len(raw_rows),
        "processed_line_station_rows": len(ordered_rows),
        "unique_operational_stations": len(station_rows),
        "junction_stations": junctions,
        "line_counts": {k: len(v) for k, v in sorted(by_line.items())},
        "timetable_effective_from": "2026-05-18",
        "excluded_wip_stations_count": 8,
        "discrepancies_requires_review": discrepancies,
        "limitations": [
            "Route-and-fares cumulative travel minutes and timetable summary graphics are NOT complete intermediate-station departure timetables.",
            "No synthetic intermediate departure timestamps were generated.",
            "GMRC publishes no station WGS84 coordinates; spatial coordinates come separately from OSM (clean_osm.py).",
        ],
    }
    (rep_dir / "metro_cleaning_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> int:
    root = Path(__file__).resolve().parents[2]
    r = clean_metro(root)
    print(f"METRO CLEANING PASS: {r['processed_line_station_rows']} line-station rows, {r['unique_operational_stations']} unique stations, {len(r['junction_stations'])} junctions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
