import csv
import json
import unittest
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestMetroCleaning(unittest.TestCase):
    def test_metro_stations_junctions_and_sequences(self):
        metro_dir = ROOT / "data" / "processed" / "metro"
        rep_dir = ROOT / "data" / "processed" / "reports"

        stations = list(csv.DictReader((metro_dir / "metro_stations.csv").open(encoding="utf-8")))
        line_rows = list(csv.DictReader((metro_dir / "metro_line_stations.csv").open(encoding="utf-8")))
        self.assertEqual(len(stations), 54)
        self.assertEqual(len(line_rows), 57)

        junctions = {s["station_name"] for s in stations if s["is_junction"] == "true"}
        self.assertEqual(junctions, {"Old High Court", "Koteshwar Road", "GNLU"})

        by_line = defaultdict(list)
        for r in line_rows:
            self.assertEqual(r["operational_status"], "OPERATIONAL")
            self.assertEqual(r["timetable_effective_from"], "2026-05-18")
            self.assertEqual(r["data_origin"], "manual_verified")
            self.assertEqual(r["verification_status"], "VERIFIED")
            self.assertEqual(r["measurement_type"], "scheduled")
            by_line[r["line_code"]].append(r)

        self.assertEqual(set(by_line.keys()), {"LINE-1", "LINE-2", "LINE-3", "LINE-4"})
        for lcode, items in by_line.items():
            seqs = [int(x["stop_sequence"]) for x in items]
            kms = [float(x["cumulative_km_from_line_start"]) for x in items]
            mins = [int(x["cumulative_min_from_line_start"]) for x in items]
            fares = [int(x["token_fare_from_line_start_inr"]) for x in items]
            self.assertEqual(seqs, list(range(1, len(items) + 1)), f"{lcode} sequence invalid")
            self.assertEqual(kms, sorted(kms), f"{lcode} km not monotonic")
            self.assertEqual(mins, sorted(mins), f"{lcode} min not monotonic")
            self.assertEqual(fares, sorted(fares), f"{lcode} fare not monotonic")

        rep = json.loads((rep_dir / "metro_cleaning_report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["excluded_wip_stations_count"], 8)
        self.assertEqual(len(rep["discrepancies_requires_review"]), 4)


if __name__ == "__main__":
    unittest.main()
