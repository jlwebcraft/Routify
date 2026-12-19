"""Focused unit tests for P06-T01 multimodal transportation graph construction.

All fixtures below are explicitly documented synthetic fixtures (no database writes,
no automatic CSV loading, and no fabricated real-world claims).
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

from routify.engine import (
    GraphStats,
    RouteStopRecord,
    TransferEdge,
    TransitEdge,
    TransitGraph,
    WalkEdge,
)
from routify.exceptions import DuplicateEntityError, EntityNotFoundError, ValidationError
from routify.models.transport import TransportRoute, TransportStop

_DATE = date(2026, 5, 18)


def _stop(
    stop_id: str,
    stop_name: str,
    mode_id: str,
    *,
    lat: Decimal | None = Decimal("23.022500"),
    lon: Decimal | None = Decimal("72.571400"),
    origin: str = "synthetic",
    source_id: str = "SRC_SYN_TEST",
) -> TransportStop:
    return TransportStop(
        stop_id=stop_id,
        stop_name=stop_name,
        mode_id=mode_id,
        latitude=lat,
        longitude=lon,
        data_origin=origin,
        source_record_id=source_id,
    )


def _route(
    route_id: str,
    operator_id: str,
    mode_id: str,
    origin_stop_id: str,
    dest_stop_id: str,
    *,
    origin: str = "synthetic",
    source_id: str = "SRC_SYN_TEST",
) -> TransportRoute:
    return TransportRoute(
        route_id=route_id,
        operator_id=operator_id,
        mode_id=mode_id,
        route_code=route_id,
        route_name=f"Synthetic {route_id}",
        origin_stop_id=origin_stop_id,
        destination_stop_id=dest_stop_id,
        effective_from=_DATE,
        data_origin=origin,
        source_record_id=source_id,
    )


class TestGraphInitialization(unittest.TestCase):
    def test_empty_single_multiple_and_duplicate_stops(self):
        g = TransitGraph()
        stats = g.stats()
        self.assertIsInstance(stats, GraphStats)
        self.assertEqual(stats.node_count, 0)
        self.assertEqual(stats.edge_count, 0)
        self.assertEqual(stats.route_count, 0)
        self.assertIsNone(g.get_stop("MISSING"))
        self.assertFalse(g.has_stop("MISSING"))
        with self.assertRaises(EntityNotFoundError):
            g.outgoing_edges("MISSING")

        s1 = _stop("S1", "Shared Name", "AMTS")
        s2 = _stop("S2", "Shared Name", "BRTS")  # same name, distinct ID allowed
        g.add_stop(s1)
        g.add_stop(s2)
        # Exact duplicate object is idempotent
        g.add_stop(s1)
        self.assertEqual(g.stats().node_count, 2)
        self.assertIs(g.get_stop("S1"), s1)
        self.assertIs(g.get_stop("S2"), s2)
        self.assertEqual(g.outgoing_edges("S1"), ())

        # Conflicting duplicate stop_id raises DuplicateEntityError
        conflict = _stop("S1", "Different Name", "AMTS")
        with self.assertRaises(DuplicateEntityError):
            g.add_stop(conflict)
        self.assertEqual(g.get_stop("S1").stop_name, "Shared Name")

    def test_metro_null_coordinates_preserved_and_counted(self):
        m1 = _stop("M1", "Metro Stop 1", "METRO", lat=None, lon=None)
        g = TransitGraph()
        g.add_stop(m1)
        self.assertFalse(g.get_stop("M1").has_coordinates())
        self.assertEqual(g.stats().stops_without_coordinates, 1)


class TestTransitEdgeConstruction(unittest.TestCase):
    def test_amts_brts_and_metro_with_inferred_reverse(self):
        stops = [
            _stop("A1", "AMTS 1", "AMTS"),
            _stop("A2", "AMTS 2", "AMTS"),
            _stop("A3", "AMTS 3", "AMTS"),
            _stop("B1", "BRTS 1", "BRTS"),
            _stop("B2", "BRTS 2", "BRTS"),
            _stop("M1", "Metro 1", "METRO", lat=None, lon=None, origin="manual_verified", source_id="SRC_METRO_SYN"),
            _stop("M2", "Metro 2", "METRO", lat=None, lon=None, origin="manual_verified", source_id="SRC_METRO_SYN"),
            _stop("M3", "Metro 3", "METRO", lat=None, lon=None, origin="manual_verified", source_id="SRC_METRO_SYN"),
        ]
        routes = [
            _route("R_AMTS", "OP_AMTS", "AMTS", "A1", "A3", origin="gtfs_community", source_id="SRC_GTFS_SYN"),
            _route("R_BRTS", "OP_AJL", "BRTS", "B1", "B2", origin="gtfs_community", source_id="SRC_GTFS_SYN"),
            _route("R_METRO", "OP_GMRC", "METRO", "M1", "M3", origin="manual_verified", source_id="SRC_METRO_SYN"),
        ]
        # Intentionally supply out-of-order sequences to verify ordering by stop_sequence
        route_stops = [
            RouteStopRecord("R_AMTS", "UP", 3, "A3", None, Decimal("4.50"), False),
            RouteStopRecord("R_AMTS", "UP", 1, "A1", None, Decimal("0.00"), False),
            RouteStopRecord("R_AMTS", "UP", 2, "A2", None, None, True),  # missing duration stays None
            {"route_id": "R_BRTS", "direction": "UP", "stop_sequence": 1, "stop_id": "B1",
             "cumulative_distance_km": None, "scheduled_segment_minutes": Decimal("0.00"), "is_estimated": False},
            {"route_id": "R_BRTS", "direction": "UP", "stop_sequence": 2, "stop_id": "B2",
             "cumulative_distance_km": None, "scheduled_segment_minutes": Decimal("3.25"), "is_estimated": True},
            RouteStopRecord("R_METRO", "UP", 1, "M1", Decimal("0.000"), Decimal("0.00"), False),
            RouteStopRecord("R_METRO", "UP", 2, "M2", Decimal("1.200"), Decimal("2.00"), False),
            RouteStopRecord("R_METRO", "UP", 3, "M3", Decimal("2.700"), Decimal("3.00"), False),
        ]

        g = TransitGraph.build(stops=stops, routes=routes, route_stops=route_stops)
        stats = g.stats()
        self.assertEqual(stats.node_count, 8)
        self.assertEqual(stats.route_count, 3)
        self.assertEqual(stats.transit_edge_count, 7)  # 2 AMTS + 1 BRTS + 2 Metro UP + 2 Metro DOWN
        self.assertEqual(stats.inferred_metro_reverse_edge_count, 2)
        self.assertEqual(stats.walk_edge_count, 0)  # zero auto-generated transfers
        self.assertEqual(stats.stops_without_coordinates, 3)

        # Missing AMTS segment duration remains None (not 0.0) and distance stays None
        a1_out = g.outgoing_edges("A1")
        self.assertEqual(len(a1_out), 1)
        self.assertIsInstance(a1_out[0], TransitEdge)
        self.assertIsNone(a1_out[0].duration_min)
        self.assertIsNone(a1_out[0].distance_km)
        self.assertEqual(a1_out[0].duration_basis, "unavailable")
        self.assertEqual(a1_out[0].data_origin, "gtfs_community")
        self.assertFalse(a1_out[0].is_inferred_direction)

        # BRTS estimated duration preserved
        b1_edge = g.outgoing_edges("B1")[0]
        self.assertEqual(b1_edge.duration_min, 3.25)
        self.assertEqual(b1_edge.duration_basis, "estimated")
        self.assertTrue(b1_edge.is_estimated)

        # Metro UP edge preserves segment duration and cumulative delta distance
        m1_edge = g.outgoing_edges("M1")[0]
        self.assertEqual(m1_edge.to_stop_id, "M2")
        self.assertEqual(m1_edge.direction, "UP")
        self.assertEqual(m1_edge.source_direction, "UP")
        self.assertFalse(m1_edge.is_inferred_direction)
        self.assertEqual(m1_edge.duration_min, 2.0)
        self.assertAlmostEqual(m1_edge.distance_km, 1.2)

        # Metro inferred DOWN edge carries the forward segment's metrics (NOT seq 1's 0.0)
        m2_down = [e for e in g.outgoing_edges("M2") if e.direction == "DOWN"][0]
        self.assertEqual(m2_down.to_stop_id, "M1")
        self.assertEqual(m2_down.source_direction, "UP")
        self.assertTrue(m2_down.is_inferred_direction)
        self.assertEqual(m2_down.duration_min, 2.0)
        self.assertAlmostEqual(m2_down.distance_km, 1.2)
        self.assertEqual(m2_down.source_record_id, "SRC_METRO_SYN")

        # AMTS/BRTS do NOT get auto-generated reverse edges
        self.assertEqual(g.outgoing_edges("A3"), ())
        self.assertEqual(g.outgoing_edges("B2"), ())

    def test_explicit_metro_down_suppresses_inferred_reverse(self):
        stops = [_stop("M1", "M1", "METRO", lat=None, lon=None), _stop("M2", "M2", "METRO", lat=None, lon=None)]
        routes = [_route("R_M", "OP_GMRC", "METRO", "M1", "M2")]
        rs = [
            RouteStopRecord("R_M", "UP", 1, "M1", Decimal("0"), Decimal("0")),
            RouteStopRecord("R_M", "UP", 2, "M2", Decimal("1.0"), Decimal("2.0")),
            RouteStopRecord("R_M", "DOWN", 1, "M2", Decimal("0"), Decimal("0")),
            RouteStopRecord("R_M", "DOWN", 2, "M1", Decimal("1.0"), Decimal("2.5")),
        ]
        g = TransitGraph.build(stops=stops, routes=routes, route_stops=rs)
        self.assertEqual(g.stats().inferred_metro_reverse_edge_count, 0)
        m2_edge = g.outgoing_edges("M2")[0]
        self.assertEqual(m2_edge.duration_min, 2.5)
        self.assertFalse(m2_edge.is_inferred_direction)

    def test_shared_stops_across_routes_and_loop_revisit(self):
        stops = [_stop("S1", "S1", "AMTS"), _stop("S2", "S2", "AMTS"), _stop("S3", "S3", "AMTS")]
        routes = [
            _route("R1", "OP_AMTS", "AMTS", "S1", "S1"),  # loop route S1->S2->S3->S1
            _route("R2", "OP_AMTS", "AMTS", "S1", "S3"),
        ]
        rs = [
            RouteStopRecord("R1", "UP", 1, "S1", None, Decimal("0")),
            RouteStopRecord("R1", "UP", 2, "S2", None, Decimal("2")),
            RouteStopRecord("R1", "UP", 3, "S3", None, Decimal("3")),
            RouteStopRecord("R1", "UP", 4, "S1", None, Decimal("4")),
            RouteStopRecord("R2", "UP", 1, "S1", None, Decimal("0")),
            RouteStopRecord("R2", "UP", 2, "S3", None, Decimal("5")),
        ]
        g = TransitGraph.build(stops=stops, routes=routes, route_stops=rs)
        self.assertEqual(g.stats().transit_edge_count, 4)
        s1_routes = {e.route_id for e in g.outgoing_edges("S1")}
        self.assertEqual(s1_routes, {"R1", "R2"})
        s3_edge = g.outgoing_edges("S3")[0]
        self.assertEqual(s3_edge.to_stop_id, "S1")
        self.assertEqual(s3_edge.route_id, "R1")


class TestWalkingEdgesAndValidation(unittest.TestCase):
    def test_explicit_bidirectional_transfer_and_fallback_policy(self):
        stops = [_stop("A1", "AMTS Stop", "AMTS"), _stop("B1", "BRTS Stop", "BRTS")]
        t_bidir = TransferEdge(
            from_stop_id="A1",
            to_stop_id="B1",
            walk_distance_m=49.3,
            source_record_id="SRC_SYN_HUB",
            data_origin="manual_verified",
            routing_eligible=True,
            bidirectional=True,
            distance_method="OSM_NETWORK_DERIVED",
            validation_status="VALIDATED_NETWORK_PATH",
        )
        g = TransitGraph.build(stops=stops, routes=[], route_stops=[], transfers=[t_bidir])
        self.assertEqual(g.stats().walk_edge_count, 2)
        self.assertEqual(g.stats().inferred_reverse_walk_edge_count, 1)

        fwd = g.outgoing_edges("A1")[0]
        rev = g.outgoing_edges("B1")[0]
        self.assertIsInstance(fwd, WalkEdge)
        self.assertEqual(fwd.walk_distance_m, 49.3)
        self.assertIsNone(fwd.walk_duration_min)  # left for P06-T02
        self.assertFalse(fwd.is_inferred_direction)
        self.assertEqual(rev.walk_distance_m, 49.3)
        self.assertTrue(rev.is_inferred_direction)

        # Ineligible transfer rejected unconditionally
        ineligible = TransferEdge(
            from_stop_id="A1",
            to_stop_id="B1",
            walk_distance_m=100.0,
            source_record_id="SRC_SYN_BAD",
            data_origin="manual_verified",
            routing_eligible=False,
        )
        with self.assertRaises(ValidationError):
            TransitGraph.build(stops=stops, routes=[], route_stops=[], transfers=[ineligible])

        # Fallback transfer rejected unless allow_fallback=True
        fb = TransferEdge(
            from_stop_id="A1",
            to_stop_id="B1",
            walk_distance_m=55.3,
            source_record_id="SRC_SYN_FB",
            data_origin="manual_verified",
            routing_eligible=True,
            is_fallback=True,
            distance_method="HAVERSINE_FALLBACK_ESTIMATE",
        )
        with self.assertRaises(ValidationError):
            TransitGraph.build(stops=stops, routes=[], route_stops=[], transfers=[fb])
        g_fb = TransitGraph.build(
            stops=stops, routes=[], route_stops=[], transfers=[fb], allow_fallback_transfers=True
        )
        self.assertEqual(g_fb.stats().fallback_walk_edge_count, 1)

    def test_invalid_inputs_missing_refs_and_duplicates(self):
        s1 = _stop("S1", "S1", "AMTS")
        s2 = _stop("S2", "S2", "AMTS")
        r1 = _route("R1", "OP_AMTS", "AMTS", "S1", "S2")

        # Unknown stop in route_stops
        with self.assertRaises(EntityNotFoundError):
            TransitGraph.build(
                stops=[s1, s2],
                routes=[r1],
                route_stops=[RouteStopRecord("R1", "UP", 1, "UNKNOWN", None, Decimal("0"))],
            )
        # Unknown route in route_stops
        with self.assertRaises(EntityNotFoundError):
            TransitGraph.build(
                stops=[s1, s2],
                routes=[r1],
                route_stops=[RouteStopRecord("NO_ROUTE", "UP", 1, "S1", None, Decimal("0"))],
            )
        # Unknown endpoint in transfer (e.g. unmapped OSM Metro ID)
        with self.assertRaises(EntityNotFoundError):
            TransitGraph.build(
                stops=[s1],
                routes=[],
                route_stops=[],
                transfers=[
                    TransferEdge("S1", "way/1101028012", 200.5, "SRC_SYN", "manual_verified", True)
                ],
            )
        # Invalid weights: negative, NaN, inf, bool
        for bad in (-1.0, math.nan, math.inf, True):
            with self.assertRaises(ValidationError):
                TransferEdge("S1", "S2", bad, "SRC_SYN", "manual_verified")  # type: ignore[arg-type]
        # Self-loop walk transfer rejected
        with self.assertRaises(ValidationError):
            TransferEdge("S1", "S1", 10.0, "SRC_SYN", "manual_verified")
        # Duplicate route_stop sequence rejected
        with self.assertRaises(DuplicateEntityError):
            TransitGraph.build(
                stops=[s1, s2],
                routes=[r1],
                route_stops=[
                    RouteStopRecord("R1", "UP", 1, "S1", None, Decimal("0")),
                    RouteStopRecord("R1", "UP", 1, "S2", None, Decimal("2")),
                ],
            )
        # Non-monotonic cumulative distance rejected
        with self.assertRaises(ValidationError):
            TransitGraph.build(
                stops=[s1, s2],
                routes=[r1],
                route_stops=[
                    RouteStopRecord("R1", "UP", 1, "S1", Decimal("2.0"), Decimal("0")),
                    RouteStopRecord("R1", "UP", 2, "S2", Decimal("1.0"), Decimal("2")),
                ],
            )
        # Duplicate transit edge rejected
        g = TransitGraph.build(
            stops=[s1, s2],
            routes=[r1],
            route_stops=[
                RouteStopRecord("R1", "UP", 1, "S1", Decimal("0"), Decimal("0")),
                RouteStopRecord("R1", "UP", 2, "S2", Decimal("1.0"), Decimal("2")),
            ],
        )
        dup_edge = g.outgoing_edges("S1")[0]
        assert isinstance(dup_edge, TransitEdge)
        with self.assertRaises(DuplicateEntityError):
            g.add_transit_edge(dup_edge)
        # Mismatched mode_id rejected
        bad_mode_edge = TransitEdge(
            route_id="R1",
            from_stop_id="S1",
            to_stop_id="S2",
            mode_id="BRTS",
            direction="UP",
            source_direction="UP",
            from_sequence=5,
            to_sequence=6,
            duration_min=1.0,
            distance_km=None,
            duration_basis="scheduled",
            is_estimated=False,
            is_inferred_direction=False,
            data_origin="synthetic",
            source_record_id="SRC_SYN_TEST",
        )
        with self.assertRaises(ValidationError):
            g.add_transit_edge(bad_mode_edge)

    def test_from_mapping_strict_is_estimated_boolean_validation(self):
        base = {
            "route_id": "R1",
            "direction": "UP",
            "stop_sequence": 1,
            "stop_id": "S1",
            "cumulative_distance_km": None,
            "scheduled_segment_minutes": None,
        }
        # Valid: True, False, and missing key (defaults to False)
        self.assertIs(RouteStopRecord.from_mapping({**base, "is_estimated": True}).is_estimated, True)
        self.assertIs(RouteStopRecord.from_mapping({**base, "is_estimated": False}).is_estimated, False)
        self.assertIs(RouteStopRecord.from_mapping(dict(base)).is_estimated, False)

        # Invalid explicit values must raise ValidationError (no bool() coercion)
        for bad_flag in ("false", "true", 0, 1, None):
            with self.assertRaises(ValidationError, msg=f"Should reject {bad_flag!r}"):
                RouteStopRecord.from_mapping({**base, "is_estimated": bad_flag})

    def test_graph_stats_mappings_are_genuinely_immutable(self):
        s1 = _stop("S1", "S1", "AMTS")
        s2 = _stop("S2", "S2", "AMTS")
        r1 = _route("R1", "OP_AMTS", "AMTS", "S1", "S2")
        g = TransitGraph.build(
            stops=[s1, s2],
            routes=[r1],
            route_stops=[
                RouteStopRecord("R1", "UP", 1, "S1", None, Decimal("0")),
                RouteStopRecord("R1", "UP", 2, "S2", None, Decimal("2")),
            ],
        )
        stats_a = g.stats()
        stats_b = g.stats()

        # Readable mapping access and accurate counts preserved
        self.assertEqual(stats_a.nodes_by_mode["AMTS"], 2)
        self.assertEqual(stats_a.transit_edges_by_mode["AMTS"], 1)

        # Mutation attempts must raise TypeError
        with self.assertRaises(TypeError):
            stats_a.nodes_by_mode["AMTS"] = 999  # type: ignore[index]
        with self.assertRaises(TypeError):
            stats_a.transit_edges_by_mode["AMTS"] = 999  # type: ignore[index]

        # Caller-supplied dict mutation cannot affect GraphStats either
        raw_nodes = {"AMTS": 1, "BRTS": 0, "METRO": 0}
        raw_edges = {"AMTS": 0, "BRTS": 0, "METRO": 0}
        custom = GraphStats(1, 0, 0, 0, 0, 0, 0, 0, 0, raw_nodes, raw_edges)
        raw_nodes["AMTS"] = 42
        raw_edges["AMTS"] = 99
        self.assertEqual(custom.nodes_by_mode["AMTS"], 1)
        self.assertEqual(custom.transit_edges_by_mode["AMTS"], 0)

        # Separate stats() calls return independent read-only proxies with identical values
        self.assertIsNot(stats_a.nodes_by_mode, stats_b.nodes_by_mode)
        self.assertEqual(dict(stats_a.nodes_by_mode), dict(stats_b.nodes_by_mode))


if __name__ == "__main__":
    unittest.main()
