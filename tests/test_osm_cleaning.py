import csv
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestOsmCleaning(unittest.TestCase):
    def test_unique_osm_elements_and_role_separation(self):
        osm_dir = ROOT / "data" / "processed" / "osm"
        rep_dir = ROOT / "data" / "processed" / "reports"

        feats = list(csv.DictReader((osm_dir / "osm_transit_features.csv").open(encoding="utf-8")))
        uids = [f["osm_uid"] for f in feats]
        self.assertEqual(len(uids), len(set(uids)))
        self.assertEqual(len(feats), 445)

        rep = json.loads((rep_dir / "osm_cleaning_report.json").read_text(encoding="utf-8"))
        # Overlapping tag counts sum > 445 while unique elements == 445
        self.assertGreater(sum(rep["transit"]["overlapping_tag_counts_non_additive"].values()), rep["transit"]["unique_elements"])

        matches = list(csv.DictReader((osm_dir / "osm_gtfs_metro_matches.csv").open(encoding="utf-8")))
        valid_confs = {"EXACT_ID_MATCH", "STRONG_NAME_AND_GEO_MATCH", "POSSIBLE_MATCH_REQUIRES_REVIEW", "UNMATCHED"}
        self.assertTrue(all(m["match_confidence"] in valid_confs for m in matches))
        metro_strong = [m for m in matches if m["target_dataset"] == "metro_stations" and m["match_confidence"] == "STRONG_NAME_AND_GEO_MATCH"]
        self.assertGreaterEqual(len(metro_strong), 45)

        walk_nodes = list(csv.DictReader((osm_dir / "osm_walking_nodes.csv").open(encoding="utf-8")))
        walk_edges = list(csv.DictReader((osm_dir / "osm_walking_edges.csv").open(encoding="utf-8")))
        self.assertEqual(len(walk_nodes), rep["walking_network"]["unique_nodes"])
        self.assertEqual(len(walk_edges), rep["walking_network"]["directed_undirected_edges"])
        self.assertTrue(all(float(e["length_m"]) > 0.0 for e in walk_edges))


if __name__ == "__main__":
    unittest.main()
