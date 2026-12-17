import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "data"))

from clean_gtfs import classify_stop_geography, parse_gtfs_time_seconds


class TestGtfsCleaning(unittest.TestCase):
    def test_gtfs_time_parser_preserves_service_day_offset(self):
        sec, cls = parse_gtfs_time_seconds("25:30:00")
        self.assertEqual(sec, 25 * 3600 + 30 * 60)
        self.assertEqual(cls, "VALID_EXTENDED_SERVICE_DAY")

        sec_std, cls_std = parse_gtfs_time_seconds("08:15:00")
        self.assertEqual(sec_std, 8 * 3600 + 15 * 60)
        self.assertEqual(cls_std, "VALID_STANDARD")

        sec_sus, cls_sus = parse_gtfs_time_seconds("43:51:00")
        self.assertEqual(sec_sus, 43 * 3600 + 51 * 60)
        self.assertEqual(cls_sus, "SUSPICIOUS_INTERPRETABLE")

        for bad in ("", "invalid", "12:65:00", "48:00:00", "-01:00:00"):
            s, c = parse_gtfs_time_seconds(bad)
            self.assertIsNone(s)
            self.assertEqual(c, "INVALID_UNPARSEABLE")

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
        agencies = list(csv.DictReader((gtfs_dir / "agencies.csv").open(encoding="utf-8")))
        self.assertEqual({a["agency_id"] for a in agencies}, {"AMTS", "AJL"})

        routes = list(csv.DictReader((gtfs_dir / "routes.csv").open(encoding="utf-8")))
        route_ids = {r["route_id"] for r in routes}
        self.assertEqual(len(routes), len(route_ids))
        self.assertEqual(len(routes), 623)
        self.assertTrue(all(r["agency_id"] in {"AMTS", "AJL"} for r in routes))

        excl_routes = list(csv.DictReader((ROOT / "data" / "processed" / "reports" / "excluded_gtsl_routes.csv").open(encoding="utf-8")))
        self.assertEqual(len(excl_routes), 16)
        self.assertTrue(all(r["agency_id"] == "GTSL" for r in excl_routes))

    def test_referential_integrity_calendar_shapes_and_fares(self):
        gtfs_dir = ROOT / "data" / "processed" / "gtfs"
        rep_dir = ROOT / "data" / "processed" / "reports"

        trips = list(csv.DictReader((gtfs_dir / "trips.csv").open(encoding="utf-8")))
        routes = {r["route_id"] for r in csv.DictReader((gtfs_dir / "routes.csv").open(encoding="utf-8"))}
        stops = {s["stop_id"] for s in csv.DictReader((gtfs_dir / "stops.csv").open(encoding="utf-8"))}
        self.assertEqual(len(stops), 3129)
        self.assertTrue(all(t["route_id"] in routes for t in trips))

        cal = list(csv.DictReader((gtfs_dir / "calendar.csv").open(encoding="utf-8")))
        self.assertEqual(len(cal), 1)
        self.assertEqual(cal[0]["weekday_weekend_verified"], "false")
        self.assertEqual(cal[0]["calendar_dates_present"], "false")

        fares_audit = json.loads((rep_dir / "gtfs_fares_audit.json").open(encoding="utf-8").read())
        self.assertEqual(fares_audit["amts_fares_status"], "UNAVAILABLE")
        self.assertEqual(fares_audit["broken_leg_refs"], 0)
        self.assertEqual(fares_audit["ajl_stops_missing_area_mapping_count"], 2)

        summary = json.loads((rep_dir / "gtfs_cleaning_summary.json").open(encoding="utf-8").read())
        self.assertEqual(summary["data_quality"]["sequence_violations"], 0)
        self.assertEqual(summary["data_quality"]["broken_trip_refs"], 0)
        self.assertEqual(summary["data_quality"]["broken_stop_time_refs"], 0)
        self.assertGreater(summary["processed_primary_counts"]["shapes_duplicates_removed"], 0)


if __name__ == "__main__":
    unittest.main()
