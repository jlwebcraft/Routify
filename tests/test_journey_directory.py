"""P06-T05 directory tests using explicitly synthetic mechanism-only fixtures.

No fixture below represents verified Ahmedabad routes, coordinates, or walking paths.
"""
from __future__ import annotations

import math
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.dsa import AVLTree
from routify.engine.directory import StopDirectory
from routify.engine.graph import RouteStopRecord
from routify.exceptions import DuplicateEntityError, EntityNotFoundError, ValidationError
from routify.models.transport import TransportRoute, TransportStop

_DATE = date(2026, 6, 1)


def _stop(
    stop_id: str,
    name: str,
    mode: str = "AMTS",
    lat: str | None = "23.022500",
    lon: str | None = "72.571400",
) -> TransportStop:
    return TransportStop(
        stop_id=stop_id,
        stop_name=name,
        mode_id=mode,
        latitude=None if lat is None else Decimal(lat),
        longitude=None if lon is None else Decimal(lon),
        data_origin="synthetic",
        source_record_id="SRC_SYN_DIRECTORY_TEST",
    )


def _route(route_id: str = "SYN_R1", mode: str = "AMTS", **overrides) -> TransportRoute:
    values = dict(
        route_id=route_id,
        operator_id={"AMTS": "OP_AMTS", "BRTS": "OP_AJL", "METRO": "OP_GMRC"}[mode],
        mode_id=mode,
        route_code=f"CODE_{route_id}",
        route_name=f"Synthetic route {route_id}",
        origin_stop_id="S1",
        destination_stop_id="S2",
        effective_from=_DATE,
        data_origin="synthetic",
        source_record_id="SRC_SYN_DIRECTORY_TEST",
        corridor_name=None,
        operational_section=None,
    )
    values.update(overrides)
    return TransportRoute(**values)


def _record(route_id: str, direction: str, seq: int, stop_id: str) -> RouteStopRecord:
    return RouteStopRecord(route_id, direction, seq, stop_id)


class TestStopIndexing(unittest.TestCase):
    def test_empty_directory(self):
        directory = StopDirectory()
        self.assertEqual(len(directory), 0)
        self.assertEqual(directory.stop_ids(), ())
        self.assertEqual(directory.search_stops("station"), ())

    def test_single_stop(self):
        stop = _stop("S1", "Alpha")
        directory = StopDirectory([stop])
        self.assertEqual(len(directory), 1)
        self.assertEqual(directory.get_stop("S1"), stop)

    def test_multiple_stops_sorted_identifier_order(self):
        directory = StopDirectory([_stop("Z", "Zeta"), _stop("A", "Alpha"), _stop("M", "Middle")])
        self.assertEqual(directory.stop_ids(), ("A", "M", "Z"))

    def test_exact_identifier_lookup_preserves_original_name_and_id(self):
        stop = _stop(" mixed-ID ", "  Original Capital Name  ")
        # Domain model strips fields; directory preserves the normalized model values.
        directory = StopDirectory([stop])
        self.assertEqual(directory.get_stop("mixed-ID").stop_name, "Original Capital Name")
        self.assertEqual(directory.get_stop("mixed-ID").stop_id, "mixed-ID")

    def test_unknown_identifier_raises_domain_not_found(self):
        with self.assertRaises(EntityNotFoundError):
            StopDirectory().get_stop("MISSING")

    def test_empty_identifier_is_rejected(self):
        with self.assertRaises(ValidationError):
            StopDirectory().get_stop("  ")

    def test_case_insensitive_exact_name_search(self):
        stop = _stop("S1", "Central Terminal")
        self.assertEqual(StopDirectory([stop]).search_stops("cEnTrAl tErMiNaL", exact_name=True), (stop,))

    def test_partial_name_substring_search(self):
        stops = (_stop("S1", "Riverfront Station"), _stop("S2", "Central Depot"))
        self.assertEqual(StopDirectory(stops).search_stops("FRONT"), (stops[0],))

    def test_duplicate_names_keep_distinct_identifiers(self):
        first, second = _stop("A", "Shared Hub"), _stop("B", "Shared Hub", "BRTS")
        self.assertEqual(StopDirectory([first, second]).search_stops("shared hub", exact_name=True), (first, second))

    def test_name_search_has_deterministic_order(self):
        stops = (_stop("Z", "Shared"), _stop("A", "Shared"), _stop("M", "shared"))
        directory = StopDirectory(stops)
        expected = (stops[1], stops[2], stops[0])
        self.assertEqual(directory.search_stops("shared"), expected)
        self.assertEqual(directory.search_stops("shared"), expected)

    def test_missing_coordinates_are_preserved(self):
        stop = _stop("N", "No coordinates", lat=None, lon=None)
        self.assertIsNone(StopDirectory([stop]).get_stop("N").latitude)
        self.assertIsNone(StopDirectory([stop]).get_stop("N").longitude)

    def test_blank_search_query_is_rejected(self):
        with self.assertRaises(ValidationError):
            StopDirectory([_stop("S1", "Alpha")]).search_stops(" ")

    def test_non_string_search_query_is_rejected(self):
        with self.assertRaises(ValidationError):
            StopDirectory().search_stops(None)  # type: ignore[arg-type]

    def test_invalid_exact_name_flag_is_rejected(self):
        with self.assertRaises(ValidationError):
            StopDirectory().search_stops("A", exact_name=1)  # type: ignore[arg-type]

    def test_duplicate_stop_identifier_is_rejected(self):
        with self.assertRaises(DuplicateEntityError):
            StopDirectory([_stop("S1", "One"), _stop("S1", "Two")])

    def test_avl_trees_back_both_stop_indexes(self):
        directory = StopDirectory([_stop("S1", "Alpha")])
        self.assertIsInstance(directory._stops_by_id, AVLTree)
        self.assertIsInstance(directory._stops_by_name, AVLTree)
        self.assertEqual(directory._stops_by_id.search("S1"), directory.get_stop("S1"))
        self.assertEqual(directory._stops_by_name.size(), 1)

    def test_search_results_are_immutable_tuples(self):
        results = StopDirectory([_stop("S1", "Alpha")]).search_stops("alpha")
        self.assertIsInstance(results, tuple)
        with self.assertRaises(AttributeError):
            results.append(_stop("S2", "Other"))  # type: ignore[attr-defined]


class TestRouteInformation(unittest.TestCase):
    def setUp(self):
        self.stops = (_stop("S1", "First"), _stop("S2", "Second"), _stop("S3", "Third"))
        self.records = (_record("SYN_R1", "UP", 2, "S2"), _record("SYN_R1", "UP", 1, "S1"))

    def test_amts_route_lookup(self):
        info = StopDirectory(self.stops, routes=[_route() ], route_stops=self.records).get_route_info("SYN_R1", mode_id="AMTS")
        self.assertEqual(info.status, "COMPLETE_AVAILABLE")
        self.assertEqual(info.route.mode_id, "AMTS")

    def test_brts_route_lookup(self):
        route = _route("SYN_B", "BRTS")
        records = (_record("SYN_B", "UP", 1, "S1"), _record("SYN_B", "UP", 2, "S2"))
        self.assertEqual(StopDirectory(self.stops, routes=[route], route_stops=records).get_route_info("SYN_B").route, route)

    def test_metro_route_lookup(self):
        route = _route("SYN_M", "METRO")
        records = (_record("SYN_M", "DOWN", 1, "S2"), _record("SYN_M", "DOWN", 2, "S1"))
        info = StopDirectory(self.stops, routes=[route], route_stops=records).get_route_info("SYN_M", mode_id="METRO")
        self.assertEqual(info.status, "COMPLETE_AVAILABLE")
        self.assertIn("DOWN", info.stops_by_direction)

    def test_unknown_route_has_not_found_status(self):
        info = StopDirectory().get_route_info("UNKNOWN")
        self.assertEqual(info.status, "NOT_FOUND")
        self.assertIsNone(info.route)

    def test_unknown_mode_is_rejected(self):
        with self.assertRaises(ValidationError):
            StopDirectory().get_route_info("R", mode_id="BUS")

    def test_mode_filter_excludes_other_modes(self):
        routes = [_route("R", "AMTS"), _route("R", "BRTS")]
        info = StopDirectory(self.stops, routes=routes).get_route_info("R", mode_id="BRTS")
        self.assertEqual(info.status, "INCOMPLETE")
        self.assertEqual(info.route.mode_id, "BRTS")

    def test_route_stop_records_are_not_attributed_across_duplicate_mode_ids(self):
        routes = [_route("COLLIDE", "AMTS"), _route("COLLIDE", "BRTS")]
        records = (_record("COLLIDE", "UP", 1, "S1"), _record("COLLIDE", "UP", 2, "S2"))
        directory = StopDirectory(self.stops, routes=routes, route_stops=records)

        for mode in ("AMTS", "BRTS"):
            with self.subTest(mode=mode):
                info = directory.get_route_info("COLLIDE", mode_id=mode)
                self.assertEqual(info.status, "INCOMPLETE")
                self.assertEqual(info.route.mode_id, mode)
                self.assertEqual(info.stops, ())
                self.assertIn("cannot be attributed", info.detail)

    def test_duplicate_route_identifier_is_reported_ambiguous(self):
        routes = [_route("DUP", "AMTS"), _route("DUP", "BRTS")]
        info = StopDirectory(routes=routes).get_route_info("DUP")
        self.assertEqual(info.status, "AMBIGUOUS")
        self.assertIsNone(info.route)

    def test_duplicate_identifier_can_be_disambiguated_by_mode(self):
        routes = [_route("DUP", "AMTS"), _route("DUP", "BRTS")]
        info = StopDirectory(routes=routes).get_route_info("DUP", mode_id="AMTS")
        self.assertEqual(info.status, "INCOMPLETE")
        self.assertEqual(info.route.mode_id, "AMTS")

    def test_route_with_missing_stop_information_is_incomplete(self):
        info = StopDirectory(self.stops, routes=[_route()]).get_route_info("SYN_R1")
        self.assertEqual(info.status, "INCOMPLETE")
        self.assertEqual(info.stops, ())

    def test_correct_stop_sequence_is_preserved(self):
        records = (_record("SYN_R1", "UP", 3, "S3"), _record("SYN_R1", "UP", 1, "S1"), _record("SYN_R1", "UP", 2, "S2"))
        info = StopDirectory(self.stops, routes=[_route(destination_stop_id="S3")], route_stops=records).get_route_info("SYN_R1")
        self.assertEqual([entry.record.stop_sequence for entry in info.stops_by_direction["UP"]], [1, 2, 3])
        self.assertEqual([entry.stop.stop_id for entry in info.stops_by_direction["UP"]], ["S1", "S2", "S3"])

    def test_route_information_preserves_route_code_and_name(self):
        route = _route(route_code="18X", route_name="Original synthetic route")
        info = StopDirectory(self.stops, routes=[route], route_stops=self.records).get_route_info(route.route_id)
        self.assertEqual((info.route.route_code, info.route.route_name), ("18X", "Original synthetic route"))

    def test_missing_optional_route_metadata_remains_none(self):
        route = _route(corridor_name=None, operational_section=None)
        info = StopDirectory(self.stops, routes=[route], route_stops=self.records).get_route_info(route.route_id)
        self.assertIsNone(info.route.corridor_name)
        self.assertIsNone(info.route.operational_section)

    def test_unresolved_route_stop_is_explicit_and_incomplete(self):
        records = (_record("SYN_R1", "UP", 1, "S1"), _record("SYN_R1", "UP", 2, "MISSING"))
        route = _route(destination_stop_id="MISSING")
        info = StopDirectory(self.stops, routes=[route], route_stops=records).get_route_info(route.route_id)
        self.assertEqual(info.status, "INCOMPLETE")
        self.assertIsNone(info.stops_by_direction["UP"][1].stop)

    def test_missing_route_endpoint_record_is_incomplete(self):
        info = StopDirectory(self.stops, routes=[_route()], route_stops=[_record("SYN_R1", "UP", 1, "S1")]).get_route_info("SYN_R1")
        self.assertEqual(info.status, "INCOMPLETE")

    def test_duplicate_sequence_key_is_rejected(self):
        with self.assertRaises(DuplicateEntityError):
            StopDirectory(routes=[_route()], route_stops=[_record("SYN_R1", "UP", 1, "S1"), _record("SYN_R1", "UP", 1, "S2")])

    def test_wrong_route_record_is_not_silently_used(self):
        info = StopDirectory(self.stops, routes=[_route()], route_stops=[_record("OTHER", "UP", 1, "S1")]).get_route_info("SYN_R1")
        self.assertEqual(info.status, "INCOMPLETE")
        self.assertEqual(info.stops, ())

    def test_entries_keep_source_records_and_nullable_values(self):
        record = RouteStopRecord("SYN_R1", "UP", 1, "S1", None, None, False)
        info = StopDirectory(self.stops, routes=[_route()], route_stops=[record]).get_route_info("SYN_R1")
        self.assertIsNone(info.stops[0].record.cumulative_distance_km)
        self.assertIsNone(info.stops[0].record.scheduled_segment_minutes)


class TestNearbyConnections(unittest.TestCase):
    def setUp(self):
        self.origin = _stop("A", "Synthetic AMTS stop", "AMTS", "23.022500", "72.571400")
        self.near = _stop("B", "Synthetic BRTS stop", "BRTS", "23.023000", "72.571400")
        self.far = _stop("C", "Synthetic Metro stop", "METRO", "23.100000", "72.571400")
        self.directory = StopDirectory([self.origin, self.near, self.far])

    def test_nearby_cross_mode_candidate_with_measured_distance(self):
        result = self.directory.find_nearby_connections("A", radius_m=100)
        self.assertEqual(result.status, "AVAILABLE")
        self.assertEqual([candidate.nearby_stop for candidate in result.candidates], [self.near])
        self.assertGreater(result.candidates[0].distance_m, 0)
        self.assertEqual(result.candidates[0].distance_units, "m")

    def test_stop_outside_radius_is_excluded(self):
        result = self.directory.find_nearby_connections("A", radius_m=100)
        self.assertNotIn(self.far, [candidate.nearby_stop for candidate in result.candidates])

    def test_exact_radius_boundary_is_included(self):
        full = self.directory.find_nearby_connections("A", radius_m=100)
        boundary = full.candidates[0].distance_m
        result = self.directory.find_nearby_connections("A", radius_m=boundary)
        self.assertEqual(len(result.candidates), 1)

    def test_zero_radius_includes_same_location_other_mode(self):
        same = _stop("B0", "Same coordinate", "BRTS", "23.022500", "72.571400")
        result = StopDirectory([self.origin, same]).find_nearby_connections("A", radius_m=0)
        self.assertEqual(len(result.candidates), 1)
        self.assertEqual(result.candidates[0].distance_m, 0.0)

    def test_missing_origin_coordinates_are_reported_unavailable(self):
        missing = _stop("N", "No coordinates", "AMTS", None, None)
        result = StopDirectory([missing, self.near]).find_nearby_connections("N")
        self.assertEqual(result.status, "UNAVAILABLE_MISSING_ORIGIN_COORDINATES")
        self.assertEqual(result.candidates, ())

    def test_missing_candidate_coordinates_are_skipped(self):
        missing = _stop("N", "No coordinates", "METRO", None, None)
        result = StopDirectory([self.origin, missing]).find_nearby_connections("A")
        self.assertEqual(result.candidates, ())

    def test_invalid_model_coordinates_are_rejected_at_model_boundary(self):
        with self.assertRaises(ValidationError):
            _stop("BAD", "Invalid latitude", "AMTS", "100.000000", "72.571400")

    def test_negative_radius_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.directory.find_nearby_connections("A", radius_m=-1)

    def test_boolean_radius_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.directory.find_nearby_connections("A", radius_m=True)  # type: ignore[arg-type]

    def test_nan_radius_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.directory.find_nearby_connections("A", radius_m=math.nan)

    def test_positive_infinite_radius_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.directory.find_nearby_connections("A", radius_m=math.inf)

    def test_negative_infinite_radius_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.directory.find_nearby_connections("A", radius_m=-math.inf)

    def test_non_numeric_radius_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.directory.find_nearby_connections("A", radius_m="10")  # type: ignore[arg-type]

    def test_mode_filter_limits_candidate_modes(self):
        result = self.directory.find_nearby_connections("A", radius_m=100, mode_id="BRTS")
        self.assertEqual([candidate.nearby_stop.mode_id for candidate in result.candidates], ["BRTS"])

    def test_same_mode_stops_are_not_multimodal_connections(self):
        same_mode = _stop("A2", "Same mode", "AMTS", "23.022501", "72.571400")
        result = StopDirectory([self.origin, same_mode, self.near]).find_nearby_connections("A", radius_m=100)
        self.assertNotIn(same_mode, [candidate.nearby_stop for candidate in result.candidates])

    def test_duplicate_geographic_locations_are_deterministic(self):
        first = _stop("B", "First", "BRTS", "23.022500", "72.571400")
        second = _stop("C", "Second", "METRO", "23.022500", "72.571400")
        result = StopDirectory([self.origin, second, first]).find_nearby_connections("A", radius_m=0)
        self.assertEqual([item.nearby_stop.stop_id for item in result.candidates], ["B", "C"])

    def test_results_sort_by_distance_then_mode_then_identifier(self):
        equidistant = _stop("A0", "Equidistant", "METRO", "23.022500", "72.571900")
        other = _stop("Z", "Equidistant", "BRTS", "23.022500", "72.571900")
        result = StopDirectory([self.origin, other, equidistant]).find_nearby_connections("A", radius_m=100)
        self.assertEqual([item.nearby_stop.stop_id for item in result.candidates], ["Z", "A0"])

    def test_nearby_result_never_claims_verified_pedestrian_connectivity(self):
        candidate = self.directory.find_nearby_connections("A", radius_m=100).candidates[0]
        self.assertEqual(candidate.relationship, "GEOGRAPHIC_PROXIMITY_ONLY")
        self.assertFalse(candidate.is_verified_pedestrian_connection)

    def test_nearby_search_does_not_mutate_or_create_graph_edges(self):
        before = self.directory.stop_ids()
        self.directory.find_nearby_connections("A", radius_m=100)
        self.assertEqual(self.directory.stop_ids(), before)

    def test_unknown_origin_stop_raises_domain_not_found(self):
        with self.assertRaises(EntityNotFoundError):
            self.directory.find_nearby_connections("MISSING")

    def test_distance_method_is_explicit(self):
        result = self.directory.find_nearby_connections("A", radius_m=100)
        self.assertEqual(result.distance_method, "HAVERSINE_GREAT_CIRCLE_MEAN_EARTH_RADIUS_6371008_8_M")


if __name__ == "__main__":
    unittest.main()
