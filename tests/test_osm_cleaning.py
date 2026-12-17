import csv
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "data"))

from clean_osm import haversine_m, match_gtfs_bus_candidates, match_metro_candidates


def _read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


class TestOsmCleaning(unittest.TestCase):
    def test_unique_osm_elements_and_verification_metadata_separation(self):
        osm_dir = ROOT / "data" / "processed" / "osm"
        rep_dir = ROOT / "data" / "processed" / "reports"

        feats = _read_csv(osm_dir / "osm_transit_features.csv")
        uids = [f["osm_uid"] for f in feats]
        self.assertEqual(len(uids), len(set(uids)))
        self.assertEqual(len(feats), 445)

        # Must distinguish extraction, geographic validity, and unverified community identity
        for feat in feats:
            self.assertEqual(feat["source_extraction_status"], "EXTRACTED_VALID")
            self.assertIn(feat["geographic_validity"], {"IN_STUDY_AREA", "OUTSIDE_STUDY_AREA"})
            self.assertEqual(feat["identity_verification_status"], "OSM_COMMUNITY_UNVERIFIED")
            self.assertNotIn("verification_status", feat)

        rep = json.loads((rep_dir / "osm_cleaning_report.json").read_text(encoding="utf-8"))
        self.assertGreater(sum(rep["transit"]["overlapping_tag_counts_non_additive"].values()), rep["transit"]["unique_elements"])

        matches = _read_csv(osm_dir / "osm_gtfs_metro_matches.csv")
        valid_confs = {
            "STRONG_NAME_AND_GEO_MATCH",
            "NAME_MATCH_GEO_UNVERIFIED",
            "POSSIBLE_MATCH_REQUIRES_REVIEW",
            "UNMATCHED",
        }
        self.assertTrue(all(m["match_confidence"] in valid_confs for m in matches))

        # GMRC metro_stations.csv has no independent coordinates: Metro rows MUST NOT become geographically verified
        metro_matches = [m for m in matches if m["target_dataset"] == "metro_stations"]
        self.assertEqual(len(metro_matches), 53)
        self.assertFalse(any(m["match_confidence"] == "STRONG_NAME_AND_GEO_MATCH" for m in metro_matches))
        self.assertTrue(all(m["distance_m"] == "" and m["geo_verified"] == "false" for m in metro_matches))
        self.assertEqual(sum(1 for m in metro_matches if m["match_confidence"] == "NAME_MATCH_GEO_UNVERIFIED"), 53)

        # GTFS bus/platform geo_verified must reflect actual distance <= 100.0 m strictly
        bus_matches = [m for m in matches if m["target_dataset"] == "gtfs_stops"]
        bus_strong = [m for m in bus_matches if m["match_confidence"] == "STRONG_NAME_AND_GEO_MATCH"]
        self.assertGreater(len(bus_strong), 0)
        for m in bus_matches:
            if m["match_confidence"] == "STRONG_NAME_AND_GEO_MATCH":
                self.assertEqual(m["geo_verified"], "true")
                self.assertLessEqual(float(m["distance_m"]), 100.0)
            elif m["match_confidence"] == "POSSIBLE_MATCH_REQUIRES_REVIEW":
                if float(m["distance_m"]) <= 100.0:
                    self.assertEqual(m["geo_verified"], "true")
                else:
                    self.assertEqual(m["geo_verified"], "false")
            elif m["match_confidence"] == "UNMATCHED":
                self.assertEqual(m["geo_verified"], "false")
                self.assertEqual(m["matched_id"], "")
                self.assertEqual(m["matched_name"], "")

        # Cross-check report geographic count equals actual geo_verified == "true" rows
        actual_geo_count = sum(1 for m in matches if m["geo_verified"] == "true")
        self.assertEqual(rep["transit"]["geo_verified_matches_count"], actual_geo_count)

        walk_nodes = _read_csv(osm_dir / "osm_walking_nodes.csv")
        walk_edges = _read_csv(osm_dir / "osm_walking_edges.csv")
        self.assertEqual(len(walk_nodes), rep["walking_network"]["unique_nodes"])
        self.assertEqual(len(walk_edges), rep["walking_network"]["directed_undirected_edges"])
        self.assertTrue(all(float(e["length_m"]) > 0.0 for e in walk_edges))

    def test_gtfs_bus_geographic_verification_semantics(self):
        # Reference point: (23.02000, 72.56000)
        # +0.00045 deg lat ~ 50.0 m north; +0.00162 deg lat ~ 180.1 m north
        osm_base = {"osm_uid": "node/500", "primary_role": "BUS_STOP", "name": "Paldi", "latitude": "23.02000", "longitude": "72.56000"}

        # 1. Exact name match at ~50 metres -> STRONG_NAME_AND_GEO_MATCH + geo_verified=true
        d50 = haversine_m(23.02000, 72.56000, 23.02045, 72.56000)
        self.assertAlmostEqual(d50, 50.0, delta=2.0)
        res_50_exact = match_gtfs_bus_candidates(
            [osm_base],
            [{"stop_id": "AMC_50", "stop_name": "Paldi", "stop_lat": "23.02045", "stop_lon": "72.56000"}],
        )
        self.assertEqual(res_50_exact[0]["match_confidence"], "STRONG_NAME_AND_GEO_MATCH")
        self.assertEqual(res_50_exact[0]["geo_verified"], "true")
        self.assertLessEqual(float(res_50_exact[0]["distance_m"]), 100.0)

        # 2. Exact name match at ~180 metres (>100m threshold) -> POSSIBLE_MATCH_REQUIRES_REVIEW + geo_verified=false
        d180 = haversine_m(23.02000, 72.56000, 23.02162, 72.56000)
        self.assertAlmostEqual(d180, 180.0, delta=2.0)
        res_180_exact = match_gtfs_bus_candidates(
            [osm_base],
            [{"stop_id": "AMC_180", "stop_name": "Paldi", "stop_lat": "23.02162", "stop_lon": "72.56000"}],
        )
        self.assertEqual(res_180_exact[0]["match_confidence"], "POSSIBLE_MATCH_REQUIRES_REVIEW")
        self.assertEqual(res_180_exact[0]["geo_verified"], "false")
        self.assertEqual(res_180_exact[0]["match_rule"], "GTFS_NAME_MATCH_DIST_EXCEEDS_THRESHOLD")
        self.assertGreater(float(res_180_exact[0]["distance_m"]), 100.0)

        # 3. Different name at ~50 metres -> POSSIBLE_MATCH_REQUIRES_REVIEW + geo_verified=true
        res_50_diff = match_gtfs_bus_candidates(
            [osm_base],
            [{"stop_id": "AMC_DIFF", "stop_name": "Vasna Crossroads", "stop_lat": "23.02045", "stop_lon": "72.56000"}],
        )
        self.assertEqual(res_50_diff[0]["match_confidence"], "POSSIBLE_MATCH_REQUIRES_REVIEW")
        self.assertEqual(res_50_diff[0]["geo_verified"], "true")
        self.assertEqual(res_50_diff[0]["match_rule"], "GTFS_GEO_ONLY_REVIEW")

        # 4. Multiple plausible candidates at ~50 m & ~55 m -> POSSIBLE_MATCH_REQUIRES_REVIEW + no strong identity claim + geo_verified=true
        res_multi = match_gtfs_bus_candidates(
            [osm_base],
            [
                {"stop_id": "AMC_M1", "stop_name": "Paldi", "stop_lat": "23.02045", "stop_lon": "72.56000"},
                {"stop_id": "AMC_M2", "stop_name": "Paldi", "stop_lat": "23.02050", "stop_lon": "72.56000"},
            ],
        )
        self.assertEqual(res_multi[0]["match_confidence"], "POSSIBLE_MATCH_REQUIRES_REVIEW")
        self.assertNotEqual(res_multi[0]["match_confidence"], "STRONG_NAME_AND_GEO_MATCH")
        self.assertEqual(res_multi[0]["geo_verified"], "true")
        self.assertEqual(res_multi[0]["candidate_count"], "2")

        # 5. Unmatched feature -> UNMATCHED + geo_verified=false + blank matched_id/matched_name
        res_unmatched = match_gtfs_bus_candidates(
            [{"osm_uid": "node/77", "primary_role": "BUS_STOP", "name": "Nowhere", "latitude": "23.000", "longitude": "72.500"}],
            [{"stop_id": "AMC_1", "stop_name": "Far Away", "stop_lat": "23.250", "stop_lon": "72.700"}],
        )
        self.assertEqual(res_unmatched[0]["match_confidence"], "UNMATCHED")
        self.assertEqual(res_unmatched[0]["geo_verified"], "false")
        self.assertEqual(res_unmatched[0]["matched_id"], "")
        self.assertEqual(res_unmatched[0]["matched_name"], "")

    def test_metro_matching_geo_and_ambiguity_rules(self):
        # 1. Exact name + close coordinates (<=250m) -> STRONG_NAME_AND_GEO_MATCH
        feats_close = [{"osm_uid": "node/1", "primary_role": "METRO_STATION", "name": "Paldi", "latitude": "23.01200", "longitude": "72.56200"}]
        targets_close = [{"gmrc_station_id": "23", "station_name": "Paldi", "latitude": "23.01240", "longitude": "72.56220"}]
        res_close = match_metro_candidates(feats_close, targets_close, geo_threshold_m=250.0)
        self.assertEqual(res_close[0]["match_confidence"], "STRONG_NAME_AND_GEO_MATCH")
        self.assertEqual(res_close[0]["geo_verified"], "true")
        self.assertLessEqual(float(res_close[0]["distance_m"]), 250.0)

        # 2. Exact name + distant coordinates (>250m) -> POSSIBLE_MATCH_REQUIRES_REVIEW + geo_verified=false
        targets_far = [{"gmrc_station_id": "23", "station_name": "Paldi", "latitude": "23.05000", "longitude": "72.60000"}]
        res_far = match_metro_candidates(feats_close, targets_far, geo_threshold_m=250.0)
        self.assertEqual(res_far[0]["match_confidence"], "POSSIBLE_MATCH_REQUIRES_REVIEW")
        self.assertEqual(res_far[0]["geo_verified"], "false")
        self.assertGreater(float(res_far[0]["distance_m"]), 250.0)

        # 3. Missing independent coordinates -> NAME_MATCH_GEO_UNVERIFIED + geo_verified=false
        targets_nocoord = [{"gmrc_station_id": "23", "station_name": "Paldi"}]
        res_nocoord = match_metro_candidates(feats_close, targets_nocoord)
        self.assertEqual(res_nocoord[0]["match_confidence"], "NAME_MATCH_GEO_UNVERIFIED")
        self.assertEqual(res_nocoord[0]["geo_verified"], "false")
        self.assertEqual(res_nocoord[0]["distance_m"], "")

        # 4. Alias match without coordinates -> NAME_MATCH_GEO_UNVERIFIED + geo_verified=false
        feats_alias = [{"osm_uid": "node/2", "primary_role": "METRO_STATION", "name": "PDPU", "latitude": "23.15600", "longitude": "72.66500"}]
        res_alias_nocoord = match_metro_candidates(feats_alias, [{"gmrc_station_id": "53", "station_name": "PDEU"}])
        self.assertEqual(res_alias_nocoord[0]["match_confidence"], "NAME_MATCH_GEO_UNVERIFIED")
        self.assertEqual(res_alias_nocoord[0]["geo_verified"], "false")
        self.assertEqual(res_alias_nocoord[0]["matched_id"], "53")

        # 5. Ambiguous target station names -> POSSIBLE_MATCH_REQUIRES_REVIEW
        targets_ambig = [
            {"gmrc_station_id": "101", "station_name": "Sector 1", "latitude": "23.20", "longitude": "72.63"},
            {"gmrc_station_id": "102", "station_name": "Sector-1", "latitude": "23.21", "longitude": "72.64"},
        ]
        res_ambig = match_metro_candidates(
            [{"osm_uid": "node/3", "primary_role": "METRO_STATION", "name": "Sector 1", "latitude": "23.20", "longitude": "72.63"}],
            targets_ambig,
        )
        self.assertEqual(res_ambig[0]["match_confidence"], "POSSIBLE_MATCH_REQUIRES_REVIEW")
        self.assertEqual(res_ambig[0]["geo_verified"], "false")
        self.assertEqual(res_ambig[0]["candidate_count"], "2")

        # 6. Multiple OSM candidates for one station -> POSSIBLE_MATCH_REQUIRES_REVIEW
        feats_multi_osm = [
            {"osm_uid": "node/10", "primary_role": "METRO_STATION", "name": "Paldi", "latitude": "23.01200", "longitude": "72.56200"},
            {"osm_uid": "way/11", "primary_role": "METRO_STATION", "name": "Paldi", "latitude": "23.01210", "longitude": "72.56210"},
        ]
        res_multi_osm = match_metro_candidates(feats_multi_osm, targets_close)
        self.assertTrue(all(r["match_confidence"] == "POSSIBLE_MATCH_REQUIRES_REVIEW" for r in res_multi_osm))
        self.assertTrue(all(r["candidate_count"] == "2" for r in res_multi_osm))

        # 7. Unmatched feature -> UNMATCHED with blank matched_id and no fabricated values
        res_unmatched = match_metro_candidates(
            [{"osm_uid": "node/99", "primary_role": "METRO_STATION", "name": "Unknown Station", "latitude": "23.0", "longitude": "72.5"}],
            targets_close,
        )
        self.assertEqual(res_unmatched[0]["match_confidence"], "UNMATCHED")
        self.assertEqual(res_unmatched[0]["geo_verified"], "false")
        self.assertEqual(res_unmatched[0]["matched_id"], "")
        self.assertEqual(res_unmatched[0]["distance_m"], "")


if __name__ == "__main__":
    unittest.main()
