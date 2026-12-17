import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "data"))

from validate_interchanges import evaluate_interchange_hub, haversine_m


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


class TestInterchanges(unittest.TestCase):
    def test_haversine_sanity(self):
        self.assertAlmostEqual(haversine_m(23.0, 72.5, 23.0, 72.5), 0.0, places=5)
        d = haversine_m(23.02307, 72.53632, 23.02305, 72.53635)
        self.assertAlmostEqual(d, 3.8, delta=0.5)

    def test_validated_interchanges_and_routing_eligibility_rules(self):
        ic_csv = ROOT / "data" / "processed" / "interchange" / "validated_interchanges.csv"
        rows = _read_csv(ic_csv)
        self.assertEqual(len(rows), 15)

        jhansi = [r for r in rows if r["origin_stop_id"] == "AMC_8275"]
        self.assertEqual(len(jhansi), 1)
        self.assertEqual(jhansi[0]["validation_status"], "REQUIRES_REVIEW")
        self.assertEqual(jhansi[0]["routing_eligible"], "false")
        self.assertEqual(jhansi[0]["routing_eligibility_policy"], "INELIGIBLE_REQUIRES_REVIEW")
        self.assertGreater(float(jhansi[0]["network_to_haversine_ratio"]), 10.0)

        for r in rows:
            self.assertEqual(r["origin_gtfs_exists"], "true")
            self.assertEqual(r["destination_exists"], "true")
            self.assertEqual(r["measurement_type"], "estimated")
            if r["validation_status"] == "VALIDATED_NETWORK_PATH":
                self.assertEqual(r["routing_eligible"], "true")
                self.assertEqual(r["routing_eligibility_policy"], "ELIGIBLE_VERIFIED_NETWORK_EDGE")
                self.assertEqual(r["path_connects_endpoints"], "true")
                self.assertEqual(r["path_in_study_area"], "true")
            elif r["validation_status"] == "REQUIRES_REVIEW":
                self.assertEqual(r["routing_eligible"], "false")
                self.assertEqual(r["routing_eligibility_policy"], "INELIGIBLE_REQUIRES_REVIEW")
            elif r["distance_measurement_method"] == "HAVERSINE_FALLBACK_ESTIMATE":
                self.assertEqual(r["validation_status"], "VALID_FALLBACK_ESTIMATE")
                self.assertEqual(r["routing_eligible"], "false")
                self.assertEqual(r["routing_eligibility_policy"], "FALLBACK_POLICY_ONLY_NOT_NETWORK_EDGE")
                self.assertEqual(r["recalculated_osm_network_m"], "")

        rep = json.loads((ROOT / "data" / "processed" / "reports" / "interchange_validation_report.json").read_text(encoding="utf-8"))
        self.assertEqual(rep["total_hubs"], 15)
        self.assertEqual(rep["routing_eligible_count"], rep["validated_network_paths"])
        self.assertEqual(
            rep["routing_ineligible_count"],
            rep["requires_review_count"] + rep["haversine_fallback_count"] + rep["invalid_missing_endpoints_count"],
        )

    def test_requires_review_and_missing_endpoints_cannot_become_routing_eligible(self):
        gtfs_stops = {
            "S_ORIG": {"stop_id": "S_ORIG", "stop_lat": "23.02000", "stop_lon": "72.56000"},
            "S_DEST_CLOSE": {"stop_id": "S_DEST_CLOSE", "stop_lat": "23.02005", "stop_lon": "72.56005"},
        }
        # Disconnected components / missing arterial crossing: snap only to one node 100m away
        walk_nodes = {1: (23.02090, 72.56000)}
        adj = {1: []}

        # 1. Missing arterial road forces 200m snap vs ~7.5m Haversine -> REQUIRES_REVIEW & routing_eligible=false
        row_review = evaluate_interchange_hub(
            {
                "origin_stop_id": "S_ORIG",
                "origin_stop_name": "Origin A",
                "origin_mode": "AMTS",
                "destination_stop_id": "S_DEST_CLOSE",
                "destination_stop_name": "Dest B",
                "destination_mode": "BRTS",
                "distance_measurement_method": "OSM_NETWORK_DERIVED",
                "walking_distance_m": "200.0",
            },
            gtfs_stops,
            {},
            walk_nodes,
            adj,
        )
        self.assertEqual(row_review["validation_status"], "REQUIRES_REVIEW")
        self.assertEqual(row_review["routing_eligible"], "false")
        self.assertEqual(row_review["routing_eligibility_policy"], "INELIGIBLE_REQUIRES_REVIEW")

        # 2. Missing destination endpoint -> INVALID_MISSING_ENDPOINTS & routing_eligible=false
        row_missing = evaluate_interchange_hub(
            {
                "origin_stop_id": "S_ORIG",
                "origin_stop_name": "Origin A",
                "origin_mode": "AMTS",
                "destination_stop_id": "node/999999",
                "destination_stop_name": "Nonexistent",
                "destination_mode": "METRO",
                "distance_measurement_method": "OSM_NETWORK_DERIVED",
                "walking_distance_m": "50.0",
            },
            gtfs_stops,
            {},
            walk_nodes,
            adj,
        )
        self.assertEqual(row_missing["validation_status"], "INVALID_MISSING_ENDPOINTS")
        self.assertEqual(row_missing["routing_eligible"], "false")
        self.assertEqual(row_missing["routing_eligibility_policy"], "INELIGIBLE_INVALID_ENDPOINTS")

        # 3. Valid connected network path inside study area -> VALIDATED_NETWORK_PATH & routing_eligible=true
        walk_nodes_ok = {
            10: (23.02001, 72.56001),
            11: (23.02004, 72.56004),
        }
        d_edge = haversine_m(23.02001, 72.56001, 23.02004, 72.56004)
        adj_ok = {10: [(11, d_edge)], 11: [(10, d_edge)]}
        row_ok = evaluate_interchange_hub(
            {
                "origin_stop_id": "S_ORIG",
                "origin_stop_name": "Origin A",
                "origin_mode": "AMTS",
                "destination_stop_id": "S_DEST_CLOSE",
                "destination_stop_name": "Dest B",
                "destination_mode": "BRTS",
                "distance_measurement_method": "OSM_NETWORK_DERIVED",
                "walking_distance_m": f"{d_edge:.1f}",
            },
            gtfs_stops,
            {},
            walk_nodes_ok,
            adj_ok,
        )
        self.assertEqual(row_ok["validation_status"], "VALIDATED_NETWORK_PATH")
        self.assertEqual(row_ok["routing_eligible"], "true")
        self.assertEqual(row_ok["routing_eligibility_policy"], "ELIGIBLE_VERIFIED_NETWORK_EDGE")


if __name__ == "__main__":
    unittest.main()
