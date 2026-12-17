import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "data"))

from validate_interchanges import haversine_m


class TestInterchanges(unittest.TestCase):
    def test_haversine_sanity(self):
        self.assertAlmostEqual(haversine_m(23.0, 72.5, 23.0, 72.5), 0.0, places=5)
        d = haversine_m(23.02307, 72.53632, 23.02305, 72.53635)
        self.assertAlmostEqual(d, 3.8, delta=0.5)

    def test_validated_interchanges_and_jhansi_review_flag(self):
        ic_csv = ROOT / "data" / "processed" / "interchange" / "validated_interchanges.csv"
        rows = list(csv.DictReader(ic_csv.open(encoding="utf-8")))
        self.assertEqual(len(rows), 15)

        jhansi = [r for r in rows if r["origin_stop_id"] == "AMC_8275"]
        self.assertEqual(len(jhansi), 1)
        self.assertEqual(jhansi[0]["validation_status"], "REQUIRES_REVIEW")
        self.assertGreater(float(jhansi[0]["network_to_haversine_ratio"]), 10.0)

        for r in rows:
            self.assertEqual(r["origin_gtfs_exists"], "true")
            self.assertEqual(r["destination_exists"], "true")
            # No estimated value labeled as measured
            self.assertEqual(r["measurement_type"], "estimated")
            if r["distance_measurement_method"] == "HAVERSINE_FALLBACK_ESTIMATE":
                self.assertEqual(r["validation_status"], "VALID_FALLBACK_ESTIMATE")
                self.assertEqual(r["recalculated_osm_network_m"], "")

        rep = json.loads((ROOT / "data" / "processed" / "reports" / "interchange_validation_report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["total_hubs"], 15)
        self.assertGreater(rep["requires_review_count"], 0)


if __name__ == "__main__":
    unittest.main()
