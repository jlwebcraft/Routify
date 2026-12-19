"""P06-T03 journey-planner tests using small, explicitly synthetic networks.

Mechanism-only fares and distances in these fixtures do not describe actual
Ahmedabad transport tariffs, routes, or walking distances.
"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.engine.graph import RouteStopRecord, TransitGraph, TransferEdge, TransitEdge, WalkEdge
from routify.engine.planner import JourneyPlan, JourneyPlanner
from routify.exceptions import EntityNotFoundError, ValidationError
from routify.models.fare import FareRule
from routify.models.transport import Timetable, TransportRoute, TransportStop

_DATE = date(2026, 6, 1)


def _stop(stop_id: str, mode: str = "AMTS", zone: str | None = None) -> TransportStop:
    return TransportStop(
        stop_id=stop_id,
        stop_name=f"Synthetic {stop_id}",
        mode_id=mode,
        zone_code=zone,
        data_origin="synthetic",
        source_record_id="SRC_SYN_PLANNER",
    )


def _route(route_id: str, mode: str, path: tuple[str, ...]) -> tuple[TransportRoute, list[RouteStopRecord]]:
    route = TransportRoute(
        route_id=route_id,
        operator_id={"AMTS": "OP_AMTS", "BRTS": "OP_AJL", "METRO": "OP_GMRC"}[mode],
        mode_id=mode,
        route_code=route_id,
        route_name=f"Synthetic {route_id}",
        origin_stop_id=path[0],
        destination_stop_id=path[-1],
        effective_from=_DATE,
        data_origin="synthetic",
        source_record_id="SRC_SYN_PLANNER",
    )
    records = [
        RouteStopRecord(
            route_id=route_id,
            direction="UP",
            stop_sequence=index,
            stop_id=stop_id,
            cumulative_distance_km=Decimal(index - 1),
            scheduled_segment_minutes=Decimal("3.00"),
            is_estimated=False,
        )
        for index, stop_id in enumerate(path, start=1)
    ]
    return route, records


def _graph(
    routes: tuple[tuple[str, str, tuple[str, ...], tuple[Decimal | None, ...]], ...],
    *,
    stop_modes: dict[str, str] | None = None,
    zones: dict[str, str] | None = None,
    transfers: tuple[TransferEdge, ...] = (),
) -> TransitGraph:
    ids = {stop_id for _, _, path, _ in routes for stop_id in path}
    ids.update(t.from_stop_id for t in transfers)
    ids.update(t.to_stop_id for t in transfers)
    modes = stop_modes or {}
    zone_map = zones or {}
    stops = [_stop(stop_id, modes.get(stop_id, "AMTS"), zone_map.get(stop_id)) for stop_id in sorted(ids)]
    route_entities: list[TransportRoute] = []
    route_records: list[RouteStopRecord] = []
    for route_id, mode, path, durations in routes:
        route, records = _route(route_id, mode, path)
        route_entities.append(route)
        for idx, record in enumerate(records):
            if idx > 0:
                records[idx] = RouteStopRecord(
                    route_id=record.route_id,
                    direction=record.direction,
                    stop_sequence=record.stop_sequence,
                    stop_id=record.stop_id,
                    cumulative_distance_km=record.cumulative_distance_km,
                    scheduled_segment_minutes=durations[idx - 1],
                    is_estimated=False,
                )
        route_records.extend(records)
    return TransitGraph.build(
        stops=stops,
        routes=route_entities,
        route_stops=route_records,
        transfers=transfers,
    )


def _timetable(route_id: str, headway: str = "10.00") -> Timetable:
    return Timetable(
        timetable_id=f"TT_{route_id}",
        route_id=route_id,
        day_type="DAILY",
        period_type="ALL_DAY",
        headway_minutes=Decimal(headway),
        effective_from=_DATE,
        source_record_id="SRC_SYN_TT",
    )


def _zone_rule(mode: str, fare: str, *, status: str = "VERIFIED") -> FareRule:
    category = "STANDARD" if mode == "METRO" else "ADULT"
    return FareRule(
        fare_rule_id=f"SYN_{mode}_ZONE",
        mode_id=mode,
        rider_category=category,
        metric_type="ZONE_PAIR",
        from_zone="Z1",
        to_zone="Z2",
        base_fare_inr=Decimal(fare),
        effective_from=_DATE,
        review_status=status,
        data_origin="synthetic",
        source_record_id="SRC_SYN_FARE",
    )


class TestJourneyPlannerRoutes(unittest.TestCase):
    def test_amts_only_and_brtS_only_filtering(self):
        graph = _graph(
            (
                ("A_AMTS", "AMTS", ("O", "D"), (Decimal("8"),)),
                ("B_BRTS", "BRTS", ("O", "D"), (Decimal("4"),)),
            )
        )
        planner = JourneyPlanner(graph)
        amts = planner.plan("O", "D", mode_id="AMTS", query_date=_DATE, timetables=[_timetable("A_AMTS")])
        brts = planner.plan("O", "D", mode_id="BRTS", query_date=_DATE, timetables=[_timetable("B_BRTS")])
        self.assertEqual(len(amts), 1)
        self.assertEqual(amts[0].modes, ("AMTS",))
        self.assertEqual(amts[0].route_ids, ("A_AMTS",))
        self.assertEqual(amts[0].total_duration_min, 13.0)
        self.assertEqual(brts[0].modes, ("BRTS",))
        self.assertEqual(brts[0].total_duration_min, 9.0)

    def test_metro_route_and_directed_metro_edges(self):
        graph = _graph((("M", "METRO", ("M1", "M2", "M3"), (Decimal("2"), Decimal("3"))),))
        planner = JourneyPlanner(graph)
        forward = planner.plan("M1", "M3", query_date=_DATE, timetables=[_timetable("M")])
        reverse = planner.plan("M3", "M1", query_date=_DATE, timetables=[_timetable("M")])
        self.assertEqual(forward[0].modes, ("METRO",))
        self.assertEqual(forward[0].in_vehicle_duration_min, 5.0)
        self.assertEqual(reverse[0].in_vehicle_duration_min, 5.0)
        self.assertTrue(all(isinstance(edge, TransitEdge) for edge in reverse[0].segments))

    def test_multimodal_route_uses_only_explicit_walk_transfer(self):
        transfer = TransferEdge(
            from_stop_id="A2",
            to_stop_id="B1",
            walk_distance_m=450,
            source_record_id="SRC_SYN_TRANSFER",
            data_origin="synthetic",
            bidirectional=False,
            distance_method="SYNTHETIC_MECHANISM_ONLY",
        )
        graph = _graph(
            (
                ("A", "AMTS", ("O", "A2"), (Decimal("6"),)),
                ("B", "BRTS", ("B1", "D"), (Decimal("8"),)),
            ),
            stop_modes={"O": "AMTS", "A2": "AMTS", "B1": "BRTS", "D": "BRTS"},
            transfers=(transfer,),
        )
        result = JourneyPlanner(graph).plan(
            "O", "D", query_date=_DATE, timetables=[_timetable("A"), _timetable("B")]
        )[0]
        self.assertEqual(result.modes, ("AMTS", "BRTS"))
        self.assertEqual(result.transfer_count, 1)
        self.assertEqual(result.walking_distance_m, 450)
        self.assertAlmostEqual(result.walking_duration_min, 6)
        self.assertAlmostEqual(result.total_duration_min or 0, 30)
        self.assertTrue(any(isinstance(edge, WalkEdge) for edge in result.segments))

    def test_alternatives_are_distinct_deterministic_and_top_k(self):
        graph = _graph(
            (
                ("R1", "AMTS", ("O", "D"), (Decimal("4"),)),
                ("R2", "AMTS", ("O", "X", "D"), (Decimal("2"), Decimal("2"))),
                ("R3", "AMTS", ("O", "Y", "D"), (Decimal("2"), Decimal("5"))),
            )
        )
        planner = JourneyPlanner(graph)
        first = planner.plan("O", "D", k=2)
        second = planner.plan("O", "D", k=2)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 2)
        self.assertEqual(len({journey.route_identity for journey in first}), 2)
        self.assertEqual([journey.route_ids[0] for journey in first], ["R1", "R2"])
        self.assertEqual(len(planner.plan("O", "D", k=10)), 3)

    def test_cycles_are_excluded_and_disconnected_returns_empty(self):
        graph = _graph(
            (
                ("CYCLE", "AMTS", ("O", "X", "O", "D"), (Decimal("1"), Decimal("1"), Decimal("1"))),
                ("VALID", "AMTS", ("O", "D"), (Decimal("4"),)),
                ("ISOLATED", "BRTS", ("Z", "Q"), (Decimal("2"),)),
            )
        )
        results = JourneyPlanner(graph).plan("O", "D")
        self.assertEqual(len(results), 2)
        for result in results:
            visited = [result.origin_stop_id]
            visited.extend(edge.to_stop_id for edge in result.segments)
            self.assertEqual(len(visited), len(set(visited)))
        with self.assertRaisesRegex(ValidationError, "No journey is available between the supplied stops"):
            JourneyPlanner(graph).plan("O", "Q")

    def test_connected_destination_returns_valid_alternatives(self):
        graph = _graph(
            (
                ("DIRECT", "AMTS", ("O", "D"), (Decimal("4"),)),
                ("VIA", "BRTS", ("O", "X", "D"), (Decimal("2"), Decimal("3"))),
            )
        )
        results = JourneyPlanner(graph).plan("O", "D", k=2)
        self.assertEqual(len(results), 2)
        self.assertEqual({result.origin_stop_id for result in results}, {"O"})
        self.assertEqual({result.destination_stop_id for result in results}, {"D"})
        self.assertEqual(len({result.route_identity for result in results}), 2)
        self.assertTrue(all(result.segments for result in results))

    def test_identical_unknown_and_invalid_mode_inputs(self):
        graph = _graph((("R", "AMTS", ("O", "D"), (Decimal("3"),)),))
        planner = JourneyPlanner(graph)
        with self.assertRaises(ValidationError):
            planner.plan("O", "O")
        with self.assertRaises(EntityNotFoundError):
            planner.plan("MISSING", "D")
        with self.assertRaises(EntityNotFoundError):
            planner.plan("O", "MISSING")
        with self.assertRaises(ValidationError):
            planner.plan("O", "D", mode_id="BUS")
        with self.assertRaises(ValidationError):
            planner.plan("O", "D", k=0)

    def test_single_valid_route_and_fewer_than_k(self):
        graph = _graph((("ONLY", "AMTS", ("O", "D"), (Decimal("3"),)),))
        routes = JourneyPlanner(graph).plan("O", "D", k=5)
        self.assertEqual(len(routes), 1)
        self.assertEqual(routes[0].route_ids, ("ONLY",))

    def test_unidirectional_walk_does_not_create_reverse_route(self):
        transfer = TransferEdge(
            "A", "B", 10, "SRC_SYN_ONEWAY", "synthetic", bidirectional=False,
            distance_method="SYNTHETIC_MECHANISM_ONLY",
        )
        graph = _graph(
            (
                ("RA", "AMTS", ("O", "A"), (Decimal("2"),)),
                ("RB", "BRTS", ("B", "D"), (Decimal("2"),)),
            ),
            transfers=(transfer,),
        )
        planner = JourneyPlanner(graph)
        self.assertEqual(len(planner.plan("O", "D")), 1)
        with self.assertRaisesRegex(ValidationError, "No journey is available between the supplied stops"):
            planner.plan("D", "O")


class TestJourneyPlannerCalculations(unittest.TestCase):
    def test_waiting_transfer_and_total_duration(self):
        graph = _graph(
            (
                ("R1", "AMTS", ("O", "X"), (Decimal("7"),)),
                ("R2", "BRTS", ("X", "D"), (Decimal("9"),)),
            )
        )
        result = JourneyPlanner(graph).plan(
            "O", "D", query_date=_DATE, timetables=[_timetable("R1", "8"), _timetable("R2", "12")]
        )[0]
        self.assertEqual(result.transfer_count, 1)
        self.assertEqual(result.waiting_duration_min, 10.0)
        self.assertEqual(result.in_vehicle_duration_min, 16.0)
        self.assertEqual(result.total_duration_min, 26.0)

    def test_missing_wait_or_vehicle_duration_keeps_total_missing(self):
        graph = _graph(
            (
                ("MISSING", "AMTS", ("O", "X"), (None,)),
                ("NEXT", "BRTS", ("X", "D"), (Decimal("9"),)),
            )
        )
        result = JourneyPlanner(graph).plan("O", "D", query_date=_DATE, timetables=[_timetable("NEXT")])[0]
        self.assertIsNone(result.in_vehicle_duration_min)
        self.assertIsNone(result.total_duration_min)
        self.assertIsNone(result.waiting_duration_min)

    def test_missing_fare_and_provisional_fare_are_explicit(self):
        graph = _graph(
            (("B", "BRTS", ("O", "D"), (Decimal("4"),)),),
            zones={"O": "Z1", "D": "Z2"},
        )
        planner = JourneyPlanner(graph)
        missing = planner.plan("O", "D", query_date=_DATE)[0]
        self.assertEqual(missing.fare_status, "UNAVAILABLE")
        self.assertIsNone(missing.fare_amount_inr)
        provisional = planner.plan("O", "D", query_date=_DATE, fare_rules=[_zone_rule("BRTS", "15.00", status="PARTIALLY_VERIFIED")])[0]
        self.assertEqual(provisional.fare_status, "PROVISIONAL")
        self.assertEqual(provisional.fare_amount_inr, Decimal("15.00"))
        self.assertFalse(provisional.fare_comparison_available)
        self.assertEqual(provisional.fare_results[0].source_record_id, "SRC_SYN_FARE")

    def test_verified_fare_is_available_but_does_not_change_duration_ranking(self):
        graph = _graph(
            (
                ("FAST_AMTS", "AMTS", ("O", "D"), (Decimal("3"),)),
                ("SLOW_BRTS", "BRTS", ("O", "D"), (Decimal("9"),)),
            ),
            zones={"O": "Z1", "D": "Z2"},
        )
        results = JourneyPlanner(graph).plan(
            "O", "D", query_date=_DATE, fare_rules=[_zone_rule("BRTS", "12.00")]
        )
        self.assertEqual(results[0].route_ids, ("FAST_AMTS",))
        brts = next(result for result in results if result.route_ids == ("SLOW_BRTS",))
        self.assertEqual(brts.fare_status, "VERIFIED")
        self.assertEqual(brts.fare_amount_inr, Decimal("12.00"))
        self.assertTrue(brts.fare_comparison_available)

    def test_amts_fare_stays_unavailable(self):
        graph = _graph((("A", "AMTS", ("O", "D"), (Decimal("3"),)),), zones={"O": "Z1", "D": "Z2"})
        rule = _zone_rule("BRTS", "12.00")
        result = JourneyPlanner(graph).plan("O", "D", query_date=_DATE, fare_rules=[rule])[0]
        self.assertEqual(result.fare_status, "UNAVAILABLE")
        self.assertIsNone(result.fare_amount_inr)
        self.assertEqual(result.fare_results[0].reason, "source_data_missing")


if __name__ == "__main__":
    unittest.main()
