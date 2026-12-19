"""P06-T06 integrated journey-engine checks.

The multimodal topology, headways, coordinates, and walk links are explicitly
synthetic mechanism tests, not claims about actual Ahmedabad services. A separate
LINE-1 Metro test uses the audited processed GMRC Vastral Gam–Nirant Cross Road
sequence, scheduled duration, and token fare with source provenance preserved.
Interchange eligibility assertions use the processed audit output and do not
promote fallback or review records to routable links.
"""
from __future__ import annotations

import csv
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.engine import RouteStopRecord, TransitGraph, TransferEdge
from routify.engine.directory import StopDirectory
from routify.engine.planner import JourneyPlanner
from routify.engine.scoring import JourneyScorer, PreferenceWeights
from routify.exceptions import ValidationError
from routify.models.fare import FareRule
from routify.models.transport import Timetable, TransportRoute, TransportStop

_DATE = date(2026, 6, 1)


def _stop(stop_id: str, mode: str, lat: str | None = None, lon: str | None = None) -> TransportStop:
    return TransportStop(
        stop_id=stop_id, stop_name=f"Synthetic {stop_id}", mode_id=mode,
        latitude=None if lat is None else Decimal(lat), longitude=None if lon is None else Decimal(lon),
        zone_code="Z1" if stop_id in {"O", "A", "M1"} else "Z2",
        data_origin="synthetic", source_record_id="SRC_SYN_P06_T06",
    )


def _route(route_id: str, mode: str, stops: tuple[str, ...], minutes: tuple[str, ...]) -> tuple[TransportRoute, list[RouteStopRecord]]:
    route = TransportRoute(
        route_id=route_id, operator_id={"AMTS": "OP_AMTS", "BRTS": "OP_AJL", "METRO": "OP_GMRC"}[mode],
        mode_id=mode, route_code=route_id, route_name=f"Synthetic {mode} service",
        origin_stop_id=stops[0], destination_stop_id=stops[-1], effective_from=_DATE,
        data_origin="synthetic", source_record_id="SRC_SYN_P06_T06",
    )
    records = [RouteStopRecord(route_id, "UP", i, stop, scheduled_segment_minutes=None if i == 1 else float(minutes[i - 2]))
               for i, stop in enumerate(stops, 1)]
    return route, records


def _fixture() -> tuple[TransitGraph, tuple[TransportStop, ...], tuple[TransportRoute, ...], tuple[RouteStopRecord, ...]]:
    """Synthetic connected AMTS + BRTS + Metro graph for integrated mechanism checks."""
    stops = (
        _stop("O", "AMTS", "23.000000", "72.500000"),
        _stop("A", "AMTS", "23.001000", "72.500000"),
        _stop("B", "BRTS", "23.001100", "72.500000"),
        _stop("D", "BRTS", "23.002000", "72.500000"),
        _stop("M1", "METRO"), _stop("M2", "METRO"),
    )
    definitions = (
        ("R_AMTS", "AMTS", ("O", "A"), ("12.00",)),
        ("R_BRTS", "BRTS", ("B", "D"), ("8.00",)),
        ("R_METRO", "METRO", ("M1", "M2"), ("4.00",)),
    )
    built = [_route(*item) for item in definitions]
    routes = tuple(item[0] for item in built)
    records = tuple(record for item in built for record in item[1])
    transfer = TransferEdge(
        "A", "B", 100.0, "SRC_SYN_P06_T06", "synthetic", bidirectional=True,
        distance_method="SYNTHETIC_FIXTURE", walk_duration_min=1.3333333333,
    )
    graph = TransitGraph.build(stops=stops, routes=routes, route_stops=records, transfers=(transfer,))
    return graph, stops, routes, records


class TestIntegratedJourneyEngine(unittest.TestCase):
    def test_multimodal_plan_directory_calculations_and_provenance(self):
        graph, stops, routes, records = _fixture()
        timetable = Timetable(
            timetable_id="TT_SYN_BRTS", route_id="R_BRTS", day_type="DAILY", period_type="ALL_DAY",
            headway_minutes=Decimal("10.00"), effective_from=_DATE, source_record_id="SRC_SYN_P06_T06",
        )
        amts_timetable = Timetable(
            timetable_id="TT_SYN_AMTS", route_id="R_AMTS", day_type="DAILY", period_type="ALL_DAY",
            headway_minutes=Decimal("10.00"), effective_from=_DATE, source_record_id="SRC_SYN_P06_T06",
        )
        plan, = JourneyPlanner(graph).plan("O", "D", k=1, query_date=_DATE, timetables=(amts_timetable, timetable))
        self.assertEqual(plan.modes, ("AMTS", "BRTS"))
        self.assertEqual(plan.route_ids, ("R_AMTS", "R_BRTS"))
        self.assertAlmostEqual(plan.walking_distance_m, 100.0, delta=1e-4)
        self.assertAlmostEqual(plan.walking_duration_min, 1.3333333333, delta=1e-4)
        self.assertAlmostEqual(plan.in_vehicle_duration_min, 20.0, delta=1e-4)
        self.assertAlmostEqual(plan.waiting_duration_min, 10.0, delta=1e-4)
        self.assertAlmostEqual(plan.total_duration_min, 31.3333333333, delta=1e-4)
        self.assertEqual(plan.transfer_count, 1)
        self.assertEqual(plan.fare_amount_inr, None)  # AMTS fares remain unavailable.
        self.assertEqual(plan.fare_status, "UNAVAILABLE")
        self.assertEqual(plan.segments[0].source_record_id, "SRC_SYN_P06_T06")

        directory = StopDirectory(stops, routes=routes, route_stops=records)
        self.assertEqual(directory.get_stop("O").data_origin, "synthetic")
        self.assertEqual(directory.get_route_info("R_METRO").status, "COMPLETE_AVAILABLE")
        nearby = directory.find_nearby_connections("A", radius_m=105, mode_id="BRTS")
        self.assertEqual(tuple(c.nearby_stop.stop_id for c in nearby.candidates), ("B",))
        self.assertFalse(nearby.candidates[0].is_verified_pedestrian_connection)

    def test_verified_metro_corridor_duration_fare_and_provenance(self):
        """Build the first audited LINE-1 segment from processed GMRC rows."""
        path = ROOT / "data" / "processed" / "metro" / "metro_line_stations.csv"
        with path.open(encoding="utf-8-sig", newline="") as stream:
            line_rows = [row for row in csv.DictReader(stream) if row["line_code"] == "LINE-1"]
        first, second = line_rows[:2]
        self.assertEqual((first["station_name"], second["station_name"]), ("Vastral Gam", "Nirant Cross Road"))
        self.assertEqual((first["cumulative_km_from_line_start"], second["cumulative_km_from_line_start"]), ("0.00", "0.92"))
        self.assertEqual((first["cumulative_min_from_line_start"], second["cumulative_min_from_line_start"]), ("0", "2"))
        self.assertEqual((first["token_fare_from_line_start_inr"], second["token_fare_from_line_start_inr"]), ("0", "5"))
        self.assertTrue(all(row["verification_status"] == "VERIFIED" for row in (first, second)))

        route = TransportRoute(
            route_id="METRO_LINE_1_PHASE_1", operator_id="OP_GMRC", mode_id="METRO",
            route_code="LINE-1", route_name=first["corridor_name"], corridor_name=first["corridor_name"],
            operational_section=first["operational_section"], origin_stop_id="METRO_1", destination_stop_id="METRO_2",
            effective_from=date.fromisoformat(first["timetable_effective_from"]), data_origin="manual_verified",
            source_record_id=first["source_record_id"],
        )
        stops = (
            TransportStop("METRO_1", first["station_name"], "METRO", "manual_verified", first["source_record_id"]),
            TransportStop("METRO_2", second["station_name"], "METRO", "manual_verified", second["source_record_id"]),
        )
        records = (
            RouteStopRecord(route.route_id, "UP", 1, "METRO_1", cumulative_distance_km=0.0),
            RouteStopRecord(route.route_id, "UP", 2, "METRO_2", cumulative_distance_km=0.92, scheduled_segment_minutes=2.0),
        )
        graph = TransitGraph.build(stops=stops, routes=(route,), route_stops=records)
        # Official GMRC audit verifies INR 5 for journeys spanning 2–3 stations.
        fare_rule = FareRule(
            fare_rule_id="METRO_VERIFIED_TWO_TO_THREE_STATIONS", mode_id="METRO", rider_category="STANDARD",
            metric_type="STATION_COUNT", min_value=Decimal("2"), max_value=Decimal("3"),
            base_fare_inr=Decimal("5.00"), effective_from=date.fromisoformat(first["timetable_effective_from"]),
            data_origin="manual_verified", source_record_id=first["source_record_id"], review_status="VERIFIED",
        )
        plan, = JourneyPlanner(graph).plan("METRO_1", "METRO_2", k=1, query_date=_DATE, fare_rules=(fare_rule,))
        self.assertAlmostEqual(plan.in_vehicle_duration_min, 2.0, delta=1e-4)
        self.assertIsNone(plan.waiting_duration_min)  # No departure-specific wait is inferred for intermediate stations.
        self.assertIsNone(plan.total_duration_min)
        self.assertEqual(plan.fare_status, "VERIFIED")
        self.assertEqual(plan.fare_amount_inr, Decimal("5.00"))
        fare_result, = plan.fare_results
        self.assertEqual(fare_result.source_record_id, first["source_record_id"])
        self.assertEqual(fare_result.review_status, "VERIFIED")
        self.assertEqual(plan.segments[0].source_record_id, first["source_record_id"])

    def test_single_mode_scenarios_and_preference_sensitive_ranking(self):
        graph, _, _, _ = _fixture()
        planner = JourneyPlanner(graph)
        amts_tt = Timetable(timetable_id="TT_SCORE_AMTS", route_id="R_AMTS", day_type="DAILY", period_type="ALL_DAY", headway_minutes=Decimal("10"), effective_from=_DATE, source_record_id="SRC_SYN_P06_T06")
        brts_tt = Timetable(timetable_id="TT_SCORE_BRTS", route_id="R_BRTS", day_type="DAILY", period_type="ALL_DAY", headway_minutes=Decimal("10"), effective_from=_DATE, source_record_id="SRC_SYN_P06_T06")
        multimodal, = planner.plan("O", "D", k=1, query_date=_DATE, timetables=(amts_tt, brts_tt))
        amts, = planner.plan("O", "A", k=1, mode_id="AMTS", query_date=_DATE, timetables=(amts_tt,))
        brts, = planner.plan("B", "D", k=1, mode_id="BRTS", query_date=_DATE)
        metro, = planner.plan("M1", "M2", k=1, mode_id="METRO", query_date=_DATE)
        self.assertEqual((amts.in_vehicle_duration_min, brts.in_vehicle_duration_min, metro.in_vehicle_duration_min), (12.0, 8.0, 4.0))
        self.assertEqual((amts.waiting_duration_min, brts.waiting_duration_min, metro.waiting_duration_min), (5.0, None, None))

        # Synthetic alternatives with distinct complete duration metrics from one OD pair.
        direct_graph = TransitGraph.build(
            stops=(_stop("X", "AMTS"), _stop("Y", "AMTS")),
            routes=(TransportRoute(
                route_id="R_DIRECT", operator_id="OP_AMTS", mode_id="AMTS", route_code="DIRECT",
                route_name="Synthetic direct", origin_stop_id="X", destination_stop_id="Y", effective_from=_DATE,
                data_origin="synthetic", source_record_id="SRC_SYN_P06_T06",
            ),),
            route_stops=(RouteStopRecord("R_DIRECT", "UP", 1, "X"), RouteStopRecord("R_DIRECT", "UP", 2, "Y", scheduled_segment_minutes=Decimal("20"))),
        )
        direct_tt = Timetable(timetable_id="TT_DIRECT", route_id="R_DIRECT", day_type="DAILY", period_type="ALL_DAY", headway_minutes=Decimal("10"), effective_from=_DATE, source_record_id="SRC_SYN_P06_T06")
        direct, = JourneyPlanner(direct_graph).plan("X", "Y", k=1, query_date=_DATE, timetables=(direct_tt,))
        fast = JourneyScorer().rank((amts, direct), weights=PreferenceWeights(duration=10, cost=0, walking=0, transfers=0, stability=0))
        self.assertEqual(fast[0].journey, amts)
        self.assertAlmostEqual(fast[0].composite_score, 100.0, delta=1e-4)

        # Same synthetic O-to-D alternatives: time preference favors the transfer,
        # while a walking-only preference favors the direct zero-walk service.
        od_direct_route = TransportRoute(
            route_id="R_OD_DIRECT", operator_id="OP_AMTS", mode_id="AMTS", route_code="OD-DIRECT",
            route_name="Synthetic direct alternative", origin_stop_id="O", destination_stop_id="D",
            effective_from=_DATE, data_origin="synthetic", source_record_id="SRC_SYN_P06_T06",
        )
        od_graph = TransitGraph.build(
            stops=tuple(_stop(stop_id, mode) for stop_id, mode in (("O", "AMTS"), ("D", "AMTS"))),
            routes=(od_direct_route,),
            route_stops=(RouteStopRecord("R_OD_DIRECT", "UP", 1, "O"), RouteStopRecord("R_OD_DIRECT", "UP", 2, "D", scheduled_segment_minutes=40.0)),
        )
        od_tt = Timetable(timetable_id="TT_OD_DIRECT", route_id="R_OD_DIRECT", day_type="DAILY", period_type="ALL_DAY", headway_minutes=Decimal("10"), effective_from=_DATE, source_record_id="SRC_SYN_P06_T06")
        od_direct, = JourneyPlanner(od_graph).plan("O", "D", k=1, query_date=_DATE, timetables=(od_tt,))
        alternatives = (multimodal, od_direct)
        time_ranked = JourneyScorer().rank(alternatives, weights=PreferenceWeights(duration=10, cost=0, walking=0, transfers=0, stability=0))
        walk_ranked = JourneyScorer().rank(alternatives, weights=PreferenceWeights(duration=0, cost=0, walking=10, transfers=0, stability=0))
        self.assertEqual(time_ranked[0].journey, multimodal)
        self.assertEqual(walk_ranked[0].journey, od_direct)

    def test_amts_fare_unavailable_and_missing_headway_stays_unknown(self):
        graph, _, _, _ = _fixture()
        plan, = JourneyPlanner(graph).plan("O", "A", k=1, query_date=_DATE)
        self.assertIsNone(plan.waiting_duration_min)
        self.assertIsNone(plan.total_duration_min)
        self.assertEqual(plan.fare_status, "UNAVAILABLE")
        recommendations = JourneyScorer().rank((plan,))
        self.assertEqual(recommendations[0].stability.stability_basis, "fallback_all_headways_missing")
        self.assertEqual(recommendations[0].stability.score, 85.0)

    def test_only_verified_interchange_records_are_eligible(self):
        path = ROOT / "data" / "processed" / "interchange" / "validated_interchanges.csv"
        with path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        eligible = [row for row in rows if row["routing_eligible"] == "true"]
        self.assertEqual(len(rows), 15)
        self.assertEqual(len(eligible), 4)
        self.assertTrue(all(row["validation_status"] == "VALIDATED_NETWORK_PATH" for row in eligible))
        self.assertTrue(all(row["distance_measurement_method"] == "OSM_NETWORK_DERIVED" for row in eligible))
        self.assertTrue(all(row["routing_eligible"] == "false" for row in rows if row["distance_measurement_method"] == "HAVERSINE_FALLBACK_ESTIMATE"))

    def test_domain_errors_for_equal_and_disconnected_stops(self):
        graph, _, _, _ = _fixture()
        planner = JourneyPlanner(graph)
        with self.assertRaisesRegex(ValidationError, "different"):
            planner.plan("O", "O")
        with self.assertRaisesRegex(ValidationError, "No journey is available"):
            planner.plan("O", "M2")


if __name__ == "__main__":
    unittest.main()
