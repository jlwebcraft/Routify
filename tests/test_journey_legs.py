"""Unit and handler-integration tests for Slice 1 structured journey legs."""
from __future__ import annotations

import sys
import unittest
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routify.api import RoutifyAPIHandlers, SessionStore
from routify.api.handlers import APIRequest
from routify.config import load_app_config
from routify.engine.calculators import FareCalculationResult, TransferCountResult
from routify.engine.graph import TransitEdge, WalkEdge
from routify.engine.journey_legs import (
    build_journey_legs,
    build_journey_summary,
    format_route_display,
)
from routify.engine.pedestrian import (
    PROVENANCE_LOCAL_OSM,
    PROVENANCE_SAME_STOP,
    PROVENANCE_UNAVAILABLE,
    PROVENANCE_VALHALLA,
    PedestrianRouter,
    PedestrianWalkResult,
    LocalOsmWalkingGraph,
    unavailable_walk,
)
from routify.engine.planner import JourneyPlan
from routify.models.fare import FareRule
from routify.models.transport import Timetable, TransportRoute, TransportStop


def _stop(sid: str, name: str, mode: str = "AMTS", lat: str = "23.02", lon: str = "72.55", zone: str = "Z1") -> TransportStop:
    return TransportStop(
        stop_id=sid,
        stop_name=name,
        mode_id=mode,
        latitude=None if mode == "METRO" else Decimal(lat),
        longitude=None if mode == "METRO" else Decimal(lon),
        zone_code=zone,
        is_interchange=False,
        data_origin="synthetic",
        source_record_id="SR-SYN",
    )


def _route(rid: str, code: str, name: str, mode: str, orig: str, dest: str) -> TransportRoute:
    op = {"AMTS": "OP_AMTS", "BRTS": "OP_AJL", "METRO": "OP_GMRC"}[mode]
    return TransportRoute(
        route_id=rid,
        operator_id=op,
        mode_id=mode,
        route_code=code,
        route_name=name,
        origin_stop_id=orig,
        destination_stop_id=dest,
        is_active=True,
        effective_from=date(2026, 1, 1),
        effective_to=None,
        data_origin="synthetic",
        source_record_id="SR-SYN",
    )


def _edge(
    rid: str,
    mode: str,
    u: str,
    v: str,
    fseq: int,
    tseq: int,
    *,
    direction: str = "UP",
    dur: float | None = 2.0,
    dist_km: float | None = 0.6,
    basis: str = "scheduled",
    estimated: bool = False,
) -> TransitEdge:
    return TransitEdge(
        route_id=rid,
        mode_id=mode,
        direction=direction,
        source_direction=direction,
        from_stop_id=u,
        to_stop_id=v,
        from_sequence=fseq,
        to_sequence=tseq,
        duration_min=dur,
        distance_km=dist_km,
        duration_basis=basis,
        is_estimated=estimated,
        is_inferred_direction=False,
        data_origin="synthetic",
        source_record_id="SR-SYN",
    )


def _tt(tid: str, rid: str, headway: str = "12") -> Timetable:
    return Timetable(
        timetable_id=tid,
        route_id=rid,
        day_type="DAILY",
        period_type="ALL_DAY",
        first_departure="06:00:00",
        last_departure="22:00:00",
        headway_minutes=Decimal(headway),
        effective_from=date(2026, 1, 1),
        effective_to=None,
        is_estimated=True,
        source_record_id="SR-SYN",
    )


def _fare(mode: str, status: str, amount: Decimal | None) -> FareCalculationResult:
    return FareCalculationResult(
        status=status,
        mode_id=mode,
        amount_inr=amount,
        base_fare_inr=amount,
        discount_applied_pct=Decimal("0.00"),
        currency="INR",
        rider_category="ADULT",
        fare_rule_id="FR_SYN" if amount is not None else None,
        review_status="VERIFIED" if status == "VERIFIED" else ("PARTIALLY_VERIFIED" if status == "PROVISIONAL" else None),
        data_origin="synthetic",
        source_record_id="SR-SYN",
        reason=None if amount is not None else "source_data_missing",
    )


def _make_plan(
    edges: tuple,
    *,
    fares: tuple[FareCalculationResult, ...],
    total_dur: float | None,
    walk_m: float = 0.0,
    walk_min: float = 0.0,
    in_veh: float | None = None,
    wait_min: float | None = None,
    xfers: int = 0,
    estimated: bool = False,
) -> JourneyPlan:
    t_edges = [e for e in edges if isinstance(e, TransitEdge)]
    modes = tuple(dict.fromkeys(e.mode_id for e in t_edges))
    rids = tuple(dict.fromkeys(e.route_id for e in t_edges))
    fare_statuses = {f.status for f in fares}
    if fare_statuses == {"VERIFIED"}:
        fstatus = "VERIFIED"
        famt = sum((f.amount_inr or Decimal("0")) for f in fares)
    elif "UNAVAILABLE" in fare_statuses or not fares:
        fstatus = "UNAVAILABLE"
        famt = None
    else:
        fstatus = "PROVISIONAL"
        famt = sum((f.amount_inr or Decimal("0")) for f in fares)
    return JourneyPlan(
        origin_stop_id=t_edges[0].from_stop_id,
        destination_stop_id=t_edges[-1].to_stop_id,
        segments=edges,
        modes=modes,
        route_ids=rids,
        route_identity=tuple(e.signature() for e in edges),
        walking_distance_m=walk_m,
        walking_duration_min=walk_min,
        in_vehicle_duration_min=in_veh,
        waiting_duration_min=wait_min,
        total_duration_min=total_dur,
        transfer_summary=TransferCountResult(
            transfer_count=xfers,
            transit_service_count=len(rids),
            mode_change_count=max(0, len(modes) - 1),
            mode_change_available=True,
            walk_segment_count=sum(1 for e in edges if isinstance(e, WalkEdge)),
        ),
        fare_results=fares,
        fare_amount_inr=famt,
        fare_status=fstatus,
        fare_currency="INR",
        is_estimated=estimated,
    )


class TestJourneyLegsBuilder(unittest.TestCase):
    def test_direct_amts_19_hops_grouped_into_one_ride_with_ordered_intermediates(self) -> None:
        stops = {f"S{i}": _stop(f"S{i}", f"Stop {i}") for i in range(1, 21)}
        routes = {"R53": _route("R53", "53", "Commerce to Nehru", "AMTS", "S1", "S20")}
        edges = tuple(_edge("R53", "AMTS", f"S{i}", f"S{i+1}", i, i + 1, dur=1.5, dist_km=0.4) for i in range(1, 20))
        plan = _make_plan(
            edges,
            fares=(_fare("AMTS", "UNAVAILABLE", None),),
            total_dur=34.5,
            in_veh=28.5,
            wait_min=6.0,
            estimated=True,
        )
        acc = PedestrianWalkResult("AVAILABLE", 300.0, 4.0, 4.5, PROVENANCE_VALHALLA)
        egr = PedestrianWalkResult("AVAILABLE", 225.0, 3.0, 4.5, PROVENANCE_VALHALLA)
        legs = build_journey_legs(
            plan,
            stops_by_id=stops,
            routes_by_id=routes,
            timetables=[_tt("T53", "R53", "12")],
            query_date=date(2026, 6, 1),
            access_walk=acc,
            egress_walk=egr,
            origin_label="Home",
            destination_label="Office",
        )
        self.assertEqual([l["leg_type"] for l in legs], ["ACCESS_WALK", "RIDE", "EGRESS_WALK"])
        self.assertEqual([l["leg_order"] for l in legs], [1, 2, 3])
        ride = legs[1]
        self.assertEqual(ride["display_label"], "AMTS 53")
        self.assertEqual(ride["stops_count"], 19)
        self.assertEqual(ride["ride_label"], "Ride 19 stops")
        self.assertEqual(len(ride["intermediate_stops"]), 18)
        self.assertEqual([s["stop_name"] for s in ride["intermediate_stops"]], [f"Stop {i}" for i in range(2, 20)])
        self.assertEqual(ride["boarding_stop_name"], "Stop 1")
        self.assertEqual(ride["alighting_stop_name"], "Stop 20")
        self.assertAlmostEqual(ride["duration_min"], 28.5, places=2)
        self.assertAlmostEqual(ride["wait_min"], 6.0, places=2)
        self.assertIsNone(ride["departure_estimate"])
        self.assertIsNone(ride["arrival_estimate"])
        self.assertEqual(ride["fare_label"], "Fare unavailable")
        # Access & egress distinct and un-duplicated
        self.assertEqual(legs[0]["from_label"], "Home")
        self.assertEqual(legs[0]["distance_m"], 300.0)
        self.assertEqual(legs[2]["to_label"], "Office")
        self.assertEqual(legs[2]["distance_m"], 225.0)

    def test_direct_brts_preserves_provisional_fare_label(self) -> None:
        stops = {"B1": _stop("B1", "Paldi", "BRTS"), "B2": _stop("B2", "Anjali", "BRTS")}
        routes = {"R500": _route("R500", "500", "BRTS Ring", "BRTS", "B1", "B2")}
        plan = _make_plan(
            (_edge("R500", "BRTS", "B1", "B2", 1, 2, dur=5.0, dist_km=2.0),),
            fares=(_fare("BRTS", "PROVISIONAL", Decimal("5.00")),),
            total_dur=10.0,
            in_veh=5.0,
            wait_min=5.0,
        )
        legs = build_journey_legs(plan, stops_by_id=stops, routes_by_id=routes, timetables=[_tt("TB", "R500", "10")], query_date=date(2026, 6, 1))
        self.assertEqual(legs[0]["display_label"], "BRTS 500")
        self.assertEqual(legs[0]["ride_label"], "Ride 1 stop")
        self.assertEqual(legs[0]["intermediate_stops"], [])
        self.assertEqual(legs[0]["fare_status"], "PROVISIONAL")
        self.assertEqual(legs[0]["fare_label"], "₹5.00 (estimated fare)")

        summary = build_journey_summary(
            plan, legs, walk_status=PROVENANCE_SAME_STOP,
            total_duration_min=10.0, total_walk_m=0.0, total_walk_min=0.0,
            fare_status="PROVISIONAL", fare_amount_inr=Decimal("5.00"),
        )
        self.assertEqual(summary["fare_label"], "₹5.00 (estimated fare)")
        self.assertEqual(summary["walk_label"], "No street walk")
        self.assertEqual(summary["transfer_label"], "Direct")

    def test_direct_metro_preserves_unavailable_duration_wait_and_fare(self) -> None:
        stops = {"M1": _stop("M1", "Thaltej", "METRO"), "M2": _stop("M2", "Doordarshan", "METRO")}
        routes = {"ML1": _route("ML1", "BLUE", "Blue Line", "METRO", "M1", "M2")}
        plan = _make_plan(
            (_edge("ML1", "METRO", "M1", "M2", 1, 2, dur=None, dist_km=1.4, basis="unavailable"),),
            fares=(_fare("METRO", "UNAVAILABLE", None),),
            total_dur=None,
            in_veh=None,
            wait_min=None,
        )
        legs = build_journey_legs(plan, stops_by_id=stops, routes_by_id=routes, timetables=[], query_date=date(2026, 6, 1))
        self.assertEqual(legs[0]["mode_label"], "Ahmedabad Metro")
        self.assertEqual(legs[0]["display_label"], "Ahmedabad Metro · Blue Line")
        self.assertIsNone(legs[0]["duration_min"])
        self.assertFalse(legs[0]["duration_complete"])
        self.assertIsNone(legs[0]["wait_min"])
        self.assertIsNone(legs[0]["service_window"])
        self.assertEqual(legs[0]["timing_label"], "Timing unavailable")
        summary = build_journey_summary(
            plan, legs, walk_status=PROVENANCE_SAME_STOP,
            total_duration_min=None, total_walk_m=0.0, total_walk_min=0.0,
            fare_status="UNAVAILABLE", fare_amount_inr=None,
        )
        self.assertFalse(summary["duration_available"])
        self.assertEqual(summary["duration_label"], "Timing unavailable")
        self.assertEqual(summary["timing_status"], "UNAVAILABLE")

    def test_same_stop_transfers_amts_to_amts_and_amts_to_brts_not_walking(self) -> None:
        stops = {
            "A1": _stop("A1", "Start", "AMTS"),
            "X1": _stop("X1", "Hub", "AMTS"),
            "B2": _stop("B2", "End", "BRTS"),
        }
        routes = {
            "R1": _route("R1", "142", "Route 142", "AMTS", "A1", "X1"),
            "R2": _route("R2", "4U", "BRTS 4U", "BRTS", "X1", "B2"),
        }
        plan = _make_plan(
            (
                _edge("R1", "AMTS", "A1", "X1", 1, 2, dur=10.0),
                _edge("R2", "BRTS", "X1", "B2", 1, 2, dur=8.0),
            ),
            fares=(_fare("AMTS", "UNAVAILABLE", None), _fare("BRTS", "PROVISIONAL", Decimal("5.00"))),
            total_dur=29.0,
            in_veh=18.0,
            wait_min=11.0,
            xfers=1,
        )
        legs = build_journey_legs(
            plan, stops_by_id=stops, routes_by_id=routes,
            timetables=[_tt("T1", "R1", "12"), _tt("T2", "R2", "10")],
            query_date=date(2026, 6, 1),
        )
        self.assertEqual([l["leg_type"] for l in legs], ["RIDE", "TRANSFER", "RIDE"])
        xfer = legs[1]
        self.assertEqual(xfer["transfer_kind"], "SAME_STOP")
        self.assertFalse(xfer["is_walking_transfer"])
        self.assertEqual(xfer["transfer_walk_m"], 0.0)
        self.assertEqual(xfer["transfer_stop_name"], "Hub")
        self.assertEqual(xfer["from_route_label"], "AMTS 142")
        self.assertEqual(xfer["to_route_label"], "BRTS 4U")
        self.assertIn("same stop", xfer["instruction"])
        self.assertAlmostEqual(xfer["wait_min"], 5.0, places=2)

    def test_verified_walk_transfer_brts_to_brts_and_missing_walk_and_missing_names(self) -> None:
        stops = {"B1": _stop("B1", "Start BRTS", "BRTS")}  # Intentionally omit X1, X2, B2 to verify no fabrication!
        routes = {
            "R1": _route("R1", "1U", "Line 1", "BRTS", "B1", "X1"),
            "R2": _route("R2", "2U", "Line 2", "BRTS", "X2", "B2"),
        }
        walk_edge = WalkEdge(
            from_stop_id="X1", to_stop_id="X2", walk_distance_m=49.3, walk_duration_min=0.66,
            source_record_id="SRC_TRANSFER_HUBS_20261218", data_origin="manual_verified",
            routing_eligible=True, is_fallback=False, distance_method="OSM_NETWORK_DERIVED",
            validation_status="VALIDATED_NETWORK_PATH", is_inferred_direction=False,
        )
        plan = _make_plan(
            (
                _edge("R1", "BRTS", "B1", "X1", 1, 2, dur=5.0),
                walk_edge,
                _edge("R2", "BRTS", "X2", "B2", 1, 2, dur=7.0),
            ),
            fares=(_fare("BRTS", "VERIFIED", Decimal("5.00")), _fare("BRTS", "VERIFIED", Decimal("5.00"))),
            total_dur=23.66,
            walk_m=49.3,
            walk_min=0.66,
            in_veh=12.0,
            wait_min=11.0,
            xfers=1,
        )
        legs = build_journey_legs(
            plan, stops_by_id=stops, routes_by_id=routes,
            timetables=[_tt("T1", "R1", "12"), _tt("T2", "R2", "10")],
            query_date=date(2026, 6, 1),
            access_walk=unavailable_walk("no_path"),
        )
        self.assertEqual([l["leg_type"] for l in legs], ["ACCESS_WALK", "RIDE", "TRANSFER", "RIDE"])
        # Unavailable walk never becomes 0 m
        self.assertEqual(legs[0]["duration_status"], "UNAVAILABLE")
        self.assertIsNone(legs[0]["distance_m"])
        self.assertIsNone(legs[0]["duration_min"])
        self.assertEqual(legs[0]["walk_source_label"], "Walking route unavailable")
        # Missing stop names stay explicit None + False (never fabricated!)
        self.assertIsNone(legs[1]["alighting_stop_name"])
        self.assertFalse(legs[1]["alighting_stop_name_available"])
        # Verified walk transfer preserved
        xfer = legs[2]
        self.assertEqual(xfer["transfer_kind"], "VERIFIED_WALK")
        self.assertTrue(xfer["is_walking_transfer"])
        self.assertAlmostEqual(xfer["transfer_walk_m"], 49.3, places=1)
        self.assertAlmostEqual(xfer["transfer_walk_min"], 0.66, places=2)

    def test_direction_change_on_same_route_does_not_merge(self) -> None:
        stops = {s: _stop(s, f"Name {s}") for s in ("S1", "S2", "S3")}
        routes = {"R1": _route("R1", "1", "Loop", "AMTS", "S1", "S3")}
        plan = _make_plan(
            (
                _edge("R1", "AMTS", "S1", "S2", 1, 2, direction="UP"),
                _edge("R1", "AMTS", "S2", "S3", 1, 2, direction="DOWN"),
            ),
            fares=(_fare("AMTS", "UNAVAILABLE", None),),
            total_dur=10.0,
        )
        legs = build_journey_legs(plan, stops_by_id=stops, routes_by_id=routes)
        self.assertEqual([l["leg_type"] for l in legs], ["RIDE", "TRANSFER", "RIDE"])

    def test_format_route_display_missing_route_never_invents_name(self) -> None:
        code, name, label = format_route_display("AMTS", None, "RAW_ID_999")
        self.assertIsNone(code)
        self.assertIsNone(name)
        self.assertEqual(label, "AMTS")
        self.assertNotIn("RAW_ID_999", label)


class _FakeConn:
    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass


class _LegsIntegrationTransportDAO:
    def __init__(self) -> None:
        self.stops = {
            "S1": _stop("S1", "Commerce College", "AMTS", "23.0125", "72.5635"),
            "S2": _stop("S2", "Mid Stop", "AMTS", "23.0200", "72.5550"),
            "S3": _stop("S3", "Nehru Bridge", "AMTS", "23.0380", "72.5465"),
        }
        self.routes = {
            "R53": _route("R53", "53", "Commerce to Nehru", "AMTS", "S1", "S3"),
        }
        self.rs = {
            "R53": [
                {"route_id": "R53", "direction": "UP", "stop_sequence": 1, "stop_id": "S1", "cumulative_distance_km": Decimal("0"), "scheduled_segment_minutes": Decimal("0"), "is_estimated": False},
                {"route_id": "R53", "direction": "UP", "stop_sequence": 2, "stop_id": "S2", "cumulative_distance_km": Decimal("1"), "scheduled_segment_minutes": Decimal("5"), "is_estimated": False},
                {"route_id": "R53", "direction": "UP", "stop_sequence": 3, "stop_id": "S3", "cumulative_distance_km": Decimal("2"), "scheduled_segment_minutes": Decimal("6"), "is_estimated": False},
            ]
        }
        self.tts = {"R53": [_tt("T53", "R53", "10")]}

    def list_stops(self, _conn, **_kw):
        return list(self.stops.values())

    def get_stop_by_id(self, _conn, sid):
        return self.stops.get(sid)

    def list_direct_candidate_route_ids(self, _conn, o, d, **_kw):
        return ["R53"] if (o, d) == ("S1", "S3") else []

    def list_one_transfer_candidates(self, _conn, _o, _d, **_kw):
        return []

    def list_routes_by_ids(self, _conn, ids):
        return {rid: self.routes[rid] for rid in ids if rid in self.routes}

    def list_route_stops_batch(self, _conn, ids):
        return {rid: self.rs.get(rid, []) for rid in ids}

    def list_timetables_batch(self, _conn, ids):
        return {rid: self.tts.get(rid, []) for rid in ids}

    def list_stops_by_ids(self, _conn, ids):
        return {sid: self.stops[sid] for sid in ids if sid in self.stops}


class _EmptyFareDAO:
    def list_fare_rules_for_zone_pairs(self, _conn, **_kw):
        return []


class TestJourneyLegsAPIIntegration(unittest.TestCase):
    def _handlers(self) -> RoutifyAPIHandlers:
        cfg = load_app_config(env={}, load_dotenv=False)

        @contextmanager
        def fake_conn(profile: str):
            yield _FakeConn()

        return RoutifyAPIHandlers(
            cfg,
            SessionStore(),
            connection_factory=fake_conn,
            transport_dao=_LegsIntegrationTransportDAO(),
            fare_dao=_EmptyFareDAO(),
            pedestrian_router=PedestrianRouter(
                min_interval_s=0.0,
                post_fn=lambda _u, body, _h, _t: {
                    "sources_to_targets": [[{"distance": 0.3, "time": 240} for _ in body["targets"]] for _ in body["sources"]]
                },
                local_graph=LocalOsmWalkingGraph(nodes_csv=Path("missing_n.csv"), edges_csv=Path("missing_e.csv")),
            ),
        )

    def test_location_and_stop_api_return_structured_legs_and_summary(self) -> None:
        h = self._handlers()
        resp_loc = h.dispatch(APIRequest("POST", "/api/journeys/plan", {}, {
            "origin_location": {"latitude": 23.0124, "longitude": 72.5637, "label": "Start Place"},
            "destination_location": {"latitude": 23.0381, "longitude": 72.5467, "label": "End Place"},
            "max_walk_m": 1000,
            "period_type": "ALL_DAY",
            "query_date": "2026-06-01",
        }, None, None, None, None))
        self.assertEqual(resp_loc.status, 200)
        rec = resp_loc.payload["recommendations"][0]
        self.assertEqual([l["leg_type"] for l in rec["legs"]], ["ACCESS_WALK", "RIDE", "EGRESS_WALK"])
        ride = rec["legs"][1]
        self.assertEqual(ride["display_label"], "AMTS 53")
        self.assertEqual(ride["stops_count"], 2)
        self.assertEqual([s["stop_name"] for s in ride["intermediate_stops"]], ["Mid Stop"])
        self.assertEqual(rec["summary"]["fare_label"], "Fare unavailable")
        self.assertEqual(rec["summary"]["transfer_label"], "Direct")
        self.assertEqual(rec["summary"]["route_badges"][0]["display_label"], "AMTS 53")

        resp_stop = h.dispatch(APIRequest("POST", "/api/journeys/plan", {}, {
            "origin_stop_id": "S1",
            "destination_stop_id": "S3",
            "period_type": "ALL_DAY",
            "query_date": "2026-06-01",
        }, None, None, None, None))
        self.assertEqual(resp_stop.status, 200)
        srec = resp_stop.payload["recommendations"][0]
        self.assertEqual([l["leg_type"] for l in srec["legs"]], ["RIDE"])
        self.assertEqual(srec["legs"][0]["boarding_stop_name"], "Commerce College")
        self.assertEqual(srec["legs"][0]["alighting_stop_name"], "Nehru Bridge")
        self.assertEqual(srec["summary"]["walk_label"], "No street walk")


if __name__ == "__main__":
    unittest.main()
