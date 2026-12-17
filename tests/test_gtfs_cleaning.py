import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "data"))

from clean_gtfs import assess_trip_timing_context, classify_stop_geography, parse_gtfs_time_seconds


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _make_stop_row(tid: str, seq: int, arr: str, dep: str) -> dict:
    a_sec, a_cls = parse_gtfs_time_seconds(arr)
    d_sec, d_cls = parse_gtfs_time_seconds(dep)
    rank = {"VALID_STANDARD": 0, "VALID_EXTENDED_SERVICE_DAY": 1, "INVALID_SYNTAX": 2}
    s_cls = a_cls if rank[a_cls] >= rank[d_cls] else d_cls
    return {
        "trip_id": tid,
        "stop_id": f"STOP_{seq}",
        "stop_sequence": seq,
        "arrival_time": arr,
        "departure_time": dep,
        "arrival_sec": "" if a_sec is None else a_sec,
        "departure_sec": "" if d_sec is None else d_sec,
        "time_syntax_class": s_cls,
        "contextual_timing_status": "CONTEXT_NORMAL",
    }


class TestGtfsCleaning(unittest.TestCase):
    def test_gtfs_time_parser_follows_syntax_without_arbitrary_hour_caps(self):
        # Standard boundary
        sec, cls = parse_gtfs_time_seconds("23:59:59")
        self.assertEqual(sec, 23 * 3600 + 59 * 60 + 59)
        self.assertEqual(cls, "VALID_STANDARD")

        # Extended service-day times (no 30h or 48h cap, never wrapped around midnight)
        extended_cases = [
            ("24:00:00", 24 * 3600),
            ("25:30:00", 25 * 3600 + 30 * 60),
            ("30:00:00", 30 * 3600),
            ("43:51:00", 43 * 3600 + 51 * 60),
            ("48:00:00", 48 * 3600),
        ]
        for raw, expected_sec in extended_cases:
            s, c = parse_gtfs_time_seconds(raw)
            self.assertEqual(s, expected_sec, f"Failed for {raw}")
            self.assertEqual(c, "VALID_EXTENDED_SERVICE_DAY", f"Wrong class for {raw}")

        # Syntactically invalid times: empty, malformed, invalid min/sec, negative
        invalid_cases = [
            "",
            "   ",
            "invalid",
            "12:34",
            "12:34:56:00",
            "12:60:00",
            "12:65:00",
            "12:00:60",
            "-01:00:00",
            "08:-10:00",
        ]
        for bad in invalid_cases:
            s, c = parse_gtfs_time_seconds(bad)
            self.assertIsNone(s, f"Expected None for invalid syntax: {bad!r}")
            self.assertEqual(c, "INVALID_SYNTAX", f"Wrong class for invalid syntax: {bad!r}")

    def test_trip_level_contextual_timing_assessment(self):
        # Coherent overnight trip ending after midnight stays CONTEXT_NORMAL
        overnight_rows = [
            _make_stop_row("T_OK", 1, "23:20:00", "23:20:00"),
            _make_stop_row("T_OK", 2, "24:00:00", "24:00:00"),
            _make_stop_row("T_OK", 3, "25:30:00", "25:30:00"),
        ]
        anom_ok = assess_trip_timing_context(overnight_rows)
        self.assertEqual(anom_ok, [])
        self.assertTrue(all(r["contextual_timing_status"] == "CONTEXT_NORMAL" for r in overnight_rows))

        # Departure earlier than arrival at same stop
        dwell_reg_rows = [
            _make_stop_row("T_DWELL_BAD", 1, "10:15:00", "10:10:00"),
            _make_stop_row("T_DWELL_BAD", 2, "10:30:00", "10:30:00"),
        ]
        anom_dwell = assess_trip_timing_context(dwell_reg_rows)
        self.assertTrue(any(a["anomaly_type"] == "CHRONOLOGY_DWELL_REGRESSION" for a in anom_dwell))
        self.assertEqual(dwell_reg_rows[0]["contextual_timing_status"], "CONTEXT_CHRONOLOGY_INCONSISTENT")

        # Cross-stop chronological regression (stop 2 arrives before stop 1 departs)
        stop_reg_rows = [
            _make_stop_row("T_STOP_BAD", 1, "10:00:00", "10:15:00"),
            _make_stop_row("T_STOP_BAD", 2, "10:10:00", "10:12:00"),
        ]
        anom_stop = assess_trip_timing_context(stop_reg_rows)
        self.assertTrue(any(a["anomaly_type"] == "CHRONOLOGY_STOP_REGRESSION" for a in anom_stop))
        self.assertEqual(stop_reg_rows[1]["contextual_timing_status"], "CONTEXT_CHRONOLOGY_INCONSISTENT")

        # Implausible multi-day bus duration (> 4h), yet extended seconds and strings preserved
        long_rows = [
            _make_stop_row("T_LONG", 1, "18:10:00", "18:10:00"),
            _make_stop_row("T_LONG", 2, "44:20:00", "44:20:00"),
        ]
        anom_long = assess_trip_timing_context(long_rows)
        self.assertTrue(any(a["anomaly_type"] == "SUSPICIOUS_TRIP_DURATION" for a in anom_long))
        self.assertEqual(long_rows[1]["arrival_time"], "44:20:00")
        self.assertEqual(long_rows[1]["arrival_sec"], 44 * 3600 + 20 * 60)
        self.assertEqual(long_rows[1]["contextual_timing_status"], "CONTEXT_SUSPICIOUS_DURATION")

    def test_stop_geography_classification(self):
        _, _, c1 = classify_stop_geography("23.030000", "72.580000")
        self.assertEqual(c1, "CORE_AHMEDABAD")
        _, _, c2 = classify_stop_geography("23.220000", "72.650000")
        self.assertEqual(c2, "AHMEDABAD_PERI_URBAN")
        _, _, c3 = classify_stop_geography("22.849570", "72.731060")
        self.assertEqual(c3, "AHMEDABAD_PERI_URBAN")
        _, _, c4 = classify_stop_geography("0.0", "0.0")
        self.assertEqual(c4, "GEOGRAPHIC_ANOMALY")

    def test_agency_isolation_and_gtsl_exclusion(self):
        gtfs_dir = ROOT / "data" / "processed" / "gtfs"
        agencies = _read_csv(gtfs_dir / "agencies.csv")
        self.assertEqual({a["agency_id"] for a in agencies}, {"AMTS", "AJL"})

        routes = _read_csv(gtfs_dir / "routes.csv")
        route_ids = {r["route_id"] for r in routes}
        self.assertEqual(len(routes), len(route_ids))
        self.assertEqual(len(routes), 623)
        self.assertTrue(all(r["agency_id"] in {"AMTS", "AJL"} for r in routes))

        excl_routes = _read_csv(ROOT / "data" / "processed" / "reports" / "excluded_gtsl_routes.csv")
        self.assertEqual(len(excl_routes), 16)
        self.assertTrue(all(r["agency_id"] == "GTSL" for r in excl_routes))

    def test_referential_integrity_calendar_shapes_and_fares(self):
        gtfs_dir = ROOT / "data" / "processed" / "gtfs"
        rep_dir = ROOT / "data" / "processed" / "reports"

        trips = _read_csv(gtfs_dir / "trips.csv")
        routes = {r["route_id"] for r in _read_csv(gtfs_dir / "routes.csv")}
        stops = {s["stop_id"] for s in _read_csv(gtfs_dir / "stops.csv")}
        self.assertEqual(len(stops), 3129)
        self.assertTrue(all(t["route_id"] in routes for t in trips))

        cal = _read_csv(gtfs_dir / "calendar.csv")
        self.assertEqual(len(cal), 1)
        self.assertEqual(cal[0]["weekday_weekend_verified"], "false")
        self.assertEqual(cal[0]["calendar_dates_present"], "false")

        fares_audit = json.loads((rep_dir / "gtfs_fares_audit.json").read_text(encoding="utf-8"))
        self.assertEqual(fares_audit["amts_fares_status"], "UNAVAILABLE")
        self.assertEqual(fares_audit["broken_leg_refs"], 0)
        self.assertEqual(fares_audit["ajl_stops_missing_area_mapping_count"], 2)

        summary = json.loads((rep_dir / "gtfs_cleaning_summary.json").read_text(encoding="utf-8"))
        self.assertEqual(summary["data_quality"]["sequence_violations"], 0)
        self.assertEqual(summary["data_quality"]["broken_trip_refs"], 0)
        self.assertEqual(summary["data_quality"]["broken_stop_time_refs"], 0)
        self.assertEqual(summary["data_quality"]["time_syntax_classifications"].get("INVALID_SYNTAX", 0), 0)
        self.assertGreater(summary["processed_primary_counts"]["shapes_duplicates_removed"], 0)


if __name__ == "__main__":
    unittest.main()
