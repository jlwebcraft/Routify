"""Comprehensive tests for location-based routing, pedestrian walking, and recommendations."""
from __future__ import annotations

import math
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
from routify.engine.location import (
    GeoLocation,
    GeocodingUnavailableError,
    NominatimGeocoder,
    find_nearby_stop_candidates,
    parse_geo_location,
)
from routify.engine.pedestrian import (
    LocalOsmWalkingGraph,
    PROVENANCE_LOCAL_OSM,
    PROVENANCE_UNAVAILABLE,
    PROVENANCE_VALHALLA,
    PedestrianRouter,
    load_validated_interchanges,
    unavailable_walk,
)
from routify.engine.recommendations import select_recommendations
from routify.exceptions import ValidationError
from routify.models.fare import FareRule
from routify.models.transport import Timetable, TransportRoute, TransportStop


def _stop(sid: str, name: str, mode: str, lat: str, lon: str, zone: str = "Z1") -> TransportStop:
    return TransportStop(
        stop_id=sid,
        stop_name=name,
        mode_id=mode,
        latitude=Decimal(lat),
        longitude=Decimal(lon),
        zone_code=zone,
        is_interchange=False,
        data_origin="synthetic",
        source_record_id="SR-SYN",
    )


class _FakeConn:
    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass


class _LocationFixtureTransportDAO:
    def __init__(self) -> None:
        self.stops = {
            "B1": _stop("B1", "Origin BRTS", "BRTS", "23.0125", "72.5635", "Z1"),
            "A1": _stop("A1", "Origin AMTS", "AMTS", "23.0128", "72.5638", "Z1"),
            "X1": _stop("X1", "Shared Hub", "BRTS", "23.0200", "72.5550", "Z2"),
            "D1": _stop("D1", "Dest BRTS", "BRTS", "23.0380", "72.5465", "Z3"),
        }
        self.routes = {
            "R_DIRECT": TransportRoute(
                route_id="R_DIRECT", operator_id="OP_AJL", mode_id="BRTS", route_code="1D",
                route_name="Direct BRTS", origin_stop_id="B1", destination_stop_id="D1",
                is_active=True, effective_from=date(2026, 1, 1), effective_to=None,
                data_origin="synthetic", source_record_id="SR-SYN",
            ),
            "R_LEG1": TransportRoute(
                route_id="R_LEG1", operator_id="OP_AMTS", mode_id="AMTS", route_code="1A",
                route_name="AMTS Leg 1", origin_stop_id="A1", destination_stop_id="X1",
                is_active=True, effective_from=date(2026, 1, 1), effective_to=None,
                data_origin="synthetic", source_record_id="SR-SYN",
            ),
            "R_LEG2": TransportRoute(
                route_id="R_LEG2", operator_id="OP_AJL", mode_id="BRTS", route_code="2B",
                route_name="BRTS Leg 2", origin_stop_id="X1", destination_stop_id="D1",
                is_active=True, effective_from=date(2026, 1, 1), effective_to=None,
                data_origin="synthetic", source_record_id="SR-SYN",
            ),
        }
        self.rs = {
            "R_DIRECT": [
                {"route_id": "R_DIRECT", "direction": "UP", "stop_sequence": 1, "stop_id": "B1", "cumulative_distance_km": Decimal("0"), "scheduled_segment_minutes": Decimal("0"), "is_estimated": False},
                {"route_id": "R_DIRECT", "direction": "UP", "stop_sequence": 2, "stop_id": "D1", "cumulative_distance_km": Decimal("4"), "scheduled_segment_minutes": Decimal("18"), "is_estimated": False},
            ],
            "R_LEG1": [
                {"route_id": "R_LEG1", "direction": "UP", "stop_sequence": 1, "stop_id": "A1", "cumulative_distance_km": Decimal("0"), "scheduled_segment_minutes": Decimal("0"), "is_estimated": False},
                {"route_id": "R_LEG1", "direction": "UP", "stop_sequence": 2, "stop_id": "X1", "cumulative_distance_km": Decimal("1.5"), "scheduled_segment_minutes": Decimal("6"), "is_estimated": False},
            ],
            "R_LEG2": [
                {"route_id": "R_LEG2", "direction": "UP", "stop_sequence": 1, "stop_id": "X1", "cumulative_distance_km": Decimal("0"), "scheduled_segment_minutes": Decimal("0"), "is_estimated": False},
                {"route_id": "R_LEG2", "direction": "UP", "stop_sequence": 2, "stop_id": "D1", "cumulative_distance_km": Decimal("2.5"), "scheduled_segment_minutes": Decimal("8"), "is_estimated": False},
            ],
        }
        self.tts = {
            "R_DIRECT": [Timetable(timetable_id="TT_D", route_id="R_DIRECT", day_type="DAILY", period_type="ALL_DAY", first_departure="06:00:00", last_departure="22:00:00", headway_minutes=Decimal("10"), effective_from=date(2026, 1, 1), effective_to=None, is_estimated=False, source_record_id="SR-SYN")],
            "R_LEG1": [Timetable(timetable_id="TT_1", route_id="R_LEG1", day_type="DAILY", period_type="ALL_DAY", first_departure="06:00:00", last_departure="22:00:00", headway_minutes=Decimal("4"), effective_from=date(2026, 1, 1), effective_to=None, is_estimated=False, source_record_id="SR-SYN")],
            "R_LEG2": [Timetable(timetable_id="TT_2", route_id="R_LEG2", day_type="DAILY", period_type="ALL_DAY", first_departure="06:00:00", last_departure="22:00:00", headway_minutes=Decimal("6"), effective_from=date(2026, 1, 1), effective_to=None, is_estimated=False, source_record_id="SR-SYN")],
        }

    def list_stops(self, _conn, **_kw):
        return list(self.stops.values())

    def get_stop_by_id(self, _conn, sid):
        return self.stops.get(sid)

    def list_direct_candidate_route_ids(self, _conn, o, d, **_kw):
        return ["R_DIRECT"] if (o, d) == ("B1", "D1") else []

    def list_one_transfer_candidates(self, _conn, o, d, **_kw):
        if (o, d) == ("A1", "D1"):
            return [{"r1_id": "R_LEG1", "xfer_stop_id": "X1", "r2_id": "R_LEG2", "total_hops": 2}]
        return []

    def list_routes_by_ids(self, _conn, ids):
        return {rid: self.routes[rid] for rid in ids if rid in self.routes}

    def list_route_stops_batch(self, _conn, ids):
        return {rid: self.rs.get(rid, []) for rid in ids}

    def list_timetables_batch(self, _conn, ids):
        return {rid: self.tts.get(rid, []) for rid in ids}

    def list_stops_by_ids(self, _conn, ids):
        return {sid: self.stops[sid] for sid in ids if sid in self.stops}


class _LocationFixtureFareDAO:
    def list_fare_rules_for_zone_pairs(self, _conn, **_kw):
        return [
            FareRule(
                fare_rule_id="F_BRTS_V", mode_id="BRTS", rider_category="ADULT",
                metric_type="ZONE_PAIR", from_zone="Z1", to_zone="Z3", min_value=None, max_value=None,
                base_fare_inr=Decimal("10.00"), smart_card_discount_pct=Decimal("0.00"),
                effective_from=date(2026, 1, 1), effective_to=None,
                review_status="VERIFIED", data_origin="synthetic", source_record_id="SR-SYN",
            )
        ]


class TestLocationValidationAndGeocoding(unittest.TestCase):
    def test_valid_and_invalid_coordinates(self) -> None:
        loc = parse_geo_location({"latitude": 23.0124, "longitude": 72.5637, "label": "Paldi"}, "origin_location")
        self.assertTrue(loc.in_study_area)
        self.assertEqual(loc.label, "Paldi")

        for bad in (
            {"latitude": None, "longitude": 72.56},
            {"latitude": True, "longitude": 72.56},
            {"latitude": "23.01", "longitude": 72.56},
            {"latitude": float("nan"), "longitude": 72.56},
            {"latitude": float("inf"), "longitude": 72.56},
            {"latitude": 19.07, "longitude": 72.87},  # Mumbai (outside study area)
            "not-a-dict",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                parse_geo_location(bad, "origin_location")

    def test_nearby_candidates_mode_diversity_and_empty(self) -> None:
        loc = GeoLocation(latitude=23.0120, longitude=72.5630)
        stops = [
            _stop("A1", "AMTS 1", "AMTS", "23.0121", "72.5631"),
            _stop("A2", "AMTS 2", "AMTS", "23.0122", "72.5632"),
            _stop("A3", "AMTS 3", "AMTS", "23.0123", "72.5633"),
            _stop("B1", "BRTS 1", "BRTS", "23.0140", "72.5640"),
            _stop("M1", "Metro 1", "METRO", "23.0150", "72.5645"),
        ]
        cands = find_nearby_stop_candidates(loc, stops, max_straight_line_m=1000, max_candidates=3)
        modes = {c.stop.mode_id for c in cands}
        self.assertEqual(modes, {"AMTS", "BRTS", "METRO"})
        self.assertEqual(find_nearby_stop_candidates(loc, stops, max_straight_line_m=5, max_candidates=5), [])

    def test_nominatim_geocoder_cache_rate_limit_and_error(self) -> None:
        calls = 0
        sleeps: list[float] = []
        clock = [100.0]

        def fake_fetch(_url, headers, _timeout):
            nonlocal calls
            calls += 1
            self.assertIn("Routify", headers["User-Agent"])
            return [{"display_name": "Vastral, Ahmedabad", "lat": "23.0055", "lon": "72.6601", "type": "suburb"}]

        geocoder = NominatimGeocoder(
            min_interval_s=1.05,
            fetch_fn=fake_fetch,
            clock_fn=lambda: clock[0],
            sleep_fn=lambda s: sleeps.append(s),
        )
        res1, cached1 = geocoder.search("Vastral", limit=3)
        self.assertFalse(cached1)
        self.assertEqual(len(res1), 1)
        self.assertEqual(calls, 1)

        # Repeated query hits cache without second network call
        res2, cached2 = geocoder.search("vastral", limit=3)
        self.assertTrue(cached2)
        self.assertEqual(calls, 1)
        self.assertEqual(res2[0].display_name, "Vastral, Ahmedabad")

        # Distinct query enforces minimum interval
        clock[0] = 100.2
        geocoder.search("Paldi", limit=3)
        self.assertEqual(calls, 2)
        self.assertEqual(len(sleeps), 1)
        self.assertGreater(sleeps[0], 0.8)

        with self.assertRaises(ValidationError):
            geocoder.search("a")

        def failing_fetch(_u, _h, _t):
            raise GeocodingUnavailableError("offline")

        with self.assertRaises(GeocodingUnavailableError):
            NominatimGeocoder(fetch_fn=failing_fetch).search("Maninagar")


class TestPedestrianRoutingAndInterchanges(unittest.TestCase):
    def test_valhalla_matrix_uses_authoritative_4_5_kmph_duration(self) -> None:
        def fake_post(_url, body, headers, _timeout):
            self.assertEqual(body["costing"], "pedestrian")
            self.assertIn("X-Client-Id", headers)
            return {
                "sources_to_targets": [[
                    {"distance": 0.45, "time": 300},
                    {"distance": None, "time": None},
                ]]
            }

        router = PedestrianRouter(post_fn=fake_post, min_interval_s=0.0, local_graph=LocalOsmWalkingGraph(nodes_csv=Path("missing.csv"), edges_csv=Path("missing.csv")))
        walks = router.one_to_many((23.0124, 72.5637), [(23.0130, 72.5645), (23.0999, 72.6999)])
        self.assertTrue(walks[0].is_available)
        self.assertEqual(walks[0].provenance, PROVENANCE_VALHALLA)
        self.assertAlmostEqual(walks[0].distance_m or 0.0, 450.0, places=1)
        # 450 m at 4.5 km/h = 6.0 min exactly
        self.assertAlmostEqual(walks[0].duration_min or 0.0, 6.0, places=2)
        # Unroutable cell stays UNAVAILABLE (never 0 m!)
        self.assertFalse(walks[1].is_available)
        self.assertIsNone(walks[1].distance_m)
        self.assertEqual(walks[1].provenance, PROVENANCE_UNAVAILABLE)

    def test_missing_local_osm_returns_unavailable_never_zero(self) -> None:
        graph = LocalOsmWalkingGraph(nodes_csv=Path("nonexistent_nodes.csv"), edges_csv=Path("nonexistent_edges.csv"))
        res = graph.shortest_walk((23.01, 72.56), (23.02, 72.57))
        self.assertFalse(res.is_available)
        self.assertIsNone(res.distance_m)
        self.assertIsNone(res.duration_min)

    def test_valhalla_outage_falls_back_only_to_local_osm_not_haversine(self) -> None:
        def fail_post(_u, _b, _h, _t):
            raise RuntimeError("Valhalla unreachable")

        # Missing local CSV → strictly UNAVAILABLE, never Haversine!
        router = PedestrianRouter(
            post_fn=fail_post,
            min_interval_s=0.0,
            local_graph=LocalOsmWalkingGraph(nodes_csv=Path("missing_a.csv"), edges_csv=Path("missing_b.csv")),
        )
        res = router.one_to_many((23.0124, 72.5637), [(23.0130, 72.5645)])[0]
        self.assertFalse(res.is_available)
        self.assertIsNone(res.distance_m)
        self.assertEqual(res.provenance, PROVENANCE_UNAVAILABLE)

    def test_validated_interchanges_strictly_enforce_4_eligible_and_11_rejected(self) -> None:
        eligible, rejected = load_validated_interchanges()
        self.assertEqual(len(eligible), 4)
        self.assertEqual(len(rejected), 11)
        for path in eligible:
            self.assertTrue(path.routing_eligible)
            self.assertEqual(path.validation_status, "VALIDATED_NETWORK_PATH")
            self.assertTrue(math.isfinite(path.distance_m))
        pairs = {(p.origin_stop_id, p.destination_stop_id) for p in eligible}
        self.assertIn(("AMC_1222", "AMC_235"), pairs)
        for row in rejected:
            self.assertNotEqual(row.get("routing_eligible", "").lower(), "true")


class TestRecommendationsSelection(unittest.TestCase):
    def test_selects_distinct_categories_and_deduplicates(self) -> None:
        alts = [
            {
                "boarding_stop_id": "B1", "alighting_stop_id": "D1", "route_ids": ["R1"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 28.0,
                "total_fare_inr": "10.00", "fare_status": "VERIFIED", "composite_score": 88.0,
            },
            # Duplicate identity with lower score must be collapsed
            {
                "boarding_stop_id": "B1", "alighting_stop_id": "D1", "route_ids": ["R1"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 28.0,
                "total_fare_inr": "10.00", "fare_status": "VERIFIED", "composite_score": 70.0,
            },
            # Superficial adjacent-stop boarding variation of the same route R1 must also be collapsed
            {
                "boarding_stop_id": "B1_PREV", "alighting_stop_id": "D1", "route_ids": ["R1"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 29.0,
                "total_fare_inr": "10.00", "fare_status": "VERIFIED", "composite_score": 85.0,
            },
            {
                "boarding_stop_id": "A1", "alighting_stop_id": "D1", "route_ids": ["R2", "R3"], "modes": ["AMTS", "BRTS"],
                "transfer_stops": ["X1"], "transfer_count": 1, "total_duration_min": 22.0,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 82.0,
            },
            {
                "boarding_stop_id": "B2", "alighting_stop_id": "D1", "route_ids": ["R4"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 35.0,
                "total_fare_inr": "5.00", "fare_status": "VERIFIED", "composite_score": 80.0,
            },
        ]
        sel = select_recommendations(alts)
        self.assertLessEqual(len(sel.recommendations), 4)
        by_cat = {r["recommendation_category"]: r for r in sel.recommendations}
        self.assertEqual(by_cat["BEST_OVERALL"]["route_ids"], ["R1"])
        self.assertEqual(by_cat["FASTEST"]["route_ids"], ["R2", "R3"])
        self.assertEqual(by_cat["CHEAPEST"]["route_ids"], ["R4"])
        # R4 ties R1 for 0 transfers; distinct tie-breaker or consolidated badge ensures no duplicate R1!
        route_keys = [tuple(r["route_ids"]) for r in sel.recommendations]
        self.assertEqual(len(route_keys), len(set(route_keys)))

    def test_provisional_and_unavailable_fares_omit_cheapest_and_missing_time_omits_fastest(self) -> None:
        alts = [
            {
                "boarding_stop_id": "B1", "alighting_stop_id": "D1", "route_ids": ["R1"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": None,
                "total_fare_inr": "5.00", "fare_status": "PROVISIONAL", "composite_score": 75.0,
            },
            {
                "boarding_stop_id": "A1", "alighting_stop_id": "D1", "route_ids": ["R2"], "modes": ["AMTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": None,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 72.0,
            },
        ]
        sel = select_recommendations(alts)
        omitted_cats = {o["category"] for o in sel.omitted_categories}
        self.assertIn("FASTEST", omitted_cats)
        self.assertIn("CHEAPEST", omitted_cats)
        self.assertEqual(len(sel.recommendations), 2)

    def test_empty_candidates_omit_all_categories(self) -> None:
        sel = select_recommendations([])
        self.assertEqual(sel.recommendations, ())
        self.assertEqual(len(sel.omitted_categories), 4)


class TestLocationPlannerAPIIntegration(unittest.TestCase):
    def _make_handlers(self, *, post_fn=None, fetch_fn=None):
        cfg = load_app_config(env={}, load_dotenv=False)

        @contextmanager
        def fake_conn(profile: str):
            yield _FakeConn()

        geo = NominatimGeocoder(
            min_interval_s=0.0,
            fetch_fn=fetch_fn or (lambda _u, _h, _t: [{"display_name": "Paldi, Ahmedabad", "lat": "23.0124", "lon": "72.5637", "type": "suburb"}]),
        )
        ped = PedestrianRouter(
            min_interval_s=0.0,
            post_fn=post_fn or (lambda _u, body, _h, _t: {
                "sources_to_targets": [[{"distance": 0.25, "time": 200} for _ in body["targets"]] for _ in body["sources"]]
            }),
            local_graph=LocalOsmWalkingGraph(nodes_csv=Path("missing_n.csv"), edges_csv=Path("missing_e.csv")),
        )
        return RoutifyAPIHandlers(
            cfg,
            SessionStore(),
            connection_factory=fake_conn,
            transport_dao=_LocationFixtureTransportDAO(),
            fare_dao=_LocationFixtureFareDAO(),
            geocoder=geo,
            pedestrian_router=ped,
        )

    def test_location_search_endpoint_200_422_503(self) -> None:
        h = self._make_handlers()
        resp = h.dispatch(APIRequest("GET", "/api/locations/search", {"q": ["Paldi"]}, None, None, None, None, None))
        self.assertEqual(resp.status, 200)
        self.assertEqual(len(resp.payload["locations"]), 1)
        self.assertIn("OpenStreetMap", resp.payload["attribution"])

        resp_bad = h.dispatch(APIRequest("GET", "/api/locations/search", {"q": ["x"]}, None, None, None, None, None))
        self.assertEqual(resp_bad.status, 422)

        h_down = self._make_handlers(fetch_fn=lambda _u, _h, _t: (_ for _ in ()).throw(GeocodingUnavailableError("down")))
        resp_down = h_down.dispatch(APIRequest("GET", "/api/locations/search", {"q": ["Paldi"]}, None, None, None, None, None))
        self.assertEqual(resp_down.status, 503)

    def test_location_plan_includes_walking_access_egress_and_caps_recommendations(self) -> None:
        h = self._make_handlers()
        body = {
            "origin_location": {"latitude": 23.0124, "longitude": 72.5637, "label": "Paldi"},
            "destination_location": {"latitude": 23.0381, "longitude": 72.5467, "label": "Gujarat University"},
            "max_walk_m": 1000,
            "period_type": "ALL_DAY",
            "query_date": "2026-06-01",
        }
        resp = h.dispatch(APIRequest("POST", "/api/journeys/plan", {}, body, None, None, None, None))
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.payload["input_mode"], "LOCATION")
        recs = resp.payload["recommendations"]
        self.assertGreaterEqual(len(recs), 1)
        self.assertLessEqual(len(recs), 4)

        direct = next(r for r in recs if r["route_ids"] == ["R_DIRECT"])
        # 250 m access + 250 m egress = 500 m total walk (6.67 min at 4.5 km/h)
        self.assertAlmostEqual(direct["total_walk_m"], 500.0, places=1)
        self.assertEqual(direct["access_walk"]["provenance"], PROVENANCE_VALHALLA)
        self.assertEqual(direct["egress_walk"]["provenance"], PROVENANCE_VALHALLA)
        self.assertEqual(direct["segments"][0]["walk_kind"], "ACCESS")
        self.assertEqual(direct["segments"][-1]["walk_kind"], "EGRESS")
        # Direct transit (18 min) + wait (5 min) + walk (6.67 min) = 29.67 min
        self.assertAlmostEqual(direct["total_duration_min"], 29.67, delta=0.1)

    def test_location_plan_identical_points_rejected(self) -> None:
        h = self._make_handlers()
        body = {
            "origin_location": {"latitude": 23.0124, "longitude": 72.5637},
            "destination_location": {"latitude": 23.0124, "longitude": 72.5637},
        }
        resp = h.dispatch(APIRequest("POST", "/api/journeys/plan", {}, body, None, None, None, None))
        self.assertEqual(resp.status, 422)

    def test_location_plan_unavailable_walk_returns_empty_not_zero(self) -> None:
        h = self._make_handlers(post_fn=lambda _u, _b, _h, _t: (_ for _ in ()).throw(RuntimeError("offline")))
        body = {
            "origin_location": {"latitude": 23.0124, "longitude": 72.5637},
            "destination_location": {"latitude": 23.0381, "longitude": 72.5467},
            "max_walk_m": 1000,
        }
        resp = h.dispatch(APIRequest("POST", "/api/journeys/plan", {}, body, None, None, None, None))
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.payload["recommendations"], [])
        self.assertGreater(resp.payload["walk_routing_summary"]["origin_unavailable_paths"], 0)

    def test_walking_duration_uses_4_5_kmph_not_valhalla_time_and_no_double_counting(self) -> None:
        # 3.967 km at Valhalla speed (~4.95 km/h) = 2886.5 s (48.11 min),
        # but at Routify's approved 4.5 km/h = (3.967 / 4.5) * 60 = 52.8933... min.
        def fake_valhalla(_u, body, _h, _t):
            return {
                "sources_to_targets": [
                    [{"distance": 3.967, "time": 2886.5} for _ in body["targets"]]
                    for _ in body["sources"]
                ]
            }

        router = PedestrianRouter(
            min_interval_s=0.0,
            post_fn=fake_valhalla,
            local_graph=LocalOsmWalkingGraph(nodes_csv=Path("missing_n.csv"), edges_csv=Path("missing_e.csv")),
        )
        walk = router.one_to_many((23.0124, 72.5637), [(23.0381, 72.5467)])[0]
        self.assertAlmostEqual(walk.duration_min or 0.0, 52.8933, places=3)
        d = walk.to_dict()
        self.assertEqual(d["duration_method"], "routify_distance_over_speed_4_5_kmph")
        self.assertAlmostEqual(d["duration_min"], 52.89, places=2)
        self.assertAlmostEqual(d["provider_time_min_info_only"], 48.11, places=2)

        # In full location planning, verify exact single-counted sum + separate walk fields:
        h = self._make_handlers(
            post_fn=lambda _u, body, _h, _t: {
                "sources_to_targets": [[{"distance": 0.30, "time": 150.0} for _ in body["targets"]] for _ in body["sources"]]
            }
        )
        body = {
            "origin_location": {"latitude": 23.0124, "longitude": 72.5637, "label": "Paldi"},
            "destination_location": {"latitude": 23.0381, "longitude": 72.5467, "label": "GU"},
            "max_walk_m": 1000,
            "period_type": "ALL_DAY",
            "query_date": "2026-06-01",
        }
        resp = h.dispatch(APIRequest("POST", "/api/journeys/plan", {}, body, None, None, None, None))
        direct = next(r for r in resp.payload["recommendations"] if r["route_ids"] == ["R_DIRECT"])
        # 300 m = 4.00 min at 4.5 km/h (NOT Valhalla's 2.50 min!)
        self.assertAlmostEqual(direct["access_walk"]["duration_min"], 4.0, places=2)
        self.assertAlmostEqual(direct["egress_walk"]["duration_min"], 4.0, places=2)
        self.assertEqual(direct["transfer_walk_m"], 0.0)
        self.assertEqual(direct["transfer_walk_min"], 0.0)
        # Access (4.0) + Egress (4.0) + Transit (18.0) + Wait (5.0) = 31.0 min exactly (zero double-counting!)
        self.assertAlmostEqual(direct["total_duration_min"], 31.0, places=2)
        self.assertAlmostEqual(direct["total_walk_min"], 8.0, places=2)
        self.assertEqual(direct["walking_duration_formula"], "(distance_km / 4.5) * 60")

    def test_location_plan_no_nearby_stops_returns_empty_honestly(self) -> None:
        h = self._make_handlers()
        # Far corner of Ahmedabad–Gandhinagar study area with zero fixture stops nearby
        body = {
            "origin_location": {"latitude": 23.30, "longitude": 72.80, "label": "Remote"},
            "destination_location": {"latitude": 23.0381, "longitude": 72.5467, "label": "GU"},
            "max_walk_m": 500,
        }
        resp = h.dispatch(APIRequest("POST", "/api/journeys/plan", {}, body, None, None, None, None))
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.payload["recommendations"], [])
        self.assertEqual(resp.payload["walk_routing_summary"]["origin_candidates_checked"], 0)
        self.assertEqual(resp.payload["total_candidates_evaluated"], 0)
        self.assertEqual(len(resp.payload["omitted_categories"]), 4)

    def test_barrier_detour_stops_do_not_hide_walkable_candidate_beyond_top_5(self) -> None:
        # Mimic Ahmedabad Junction (Kalupur): 6 closer Haversine stops across tracks have
        # >2000m Valhalla detour, while the 7th stop (B1) is genuinely walkable at 460m.
        tdao = _LocationFixtureTransportDAO()
        for i in range(6):
            sid = f"BAR_{i}"
            tdao.stops[sid] = _stop(sid, f"Blocked {i}", "AMTS", f"23.012{i % 4}", "72.5637", "Z1")

        def barrier_valhalla(_u, body, _h, _t):
            out = []
            for src in body["sources"]:
                row = []
                for tgt in body["targets"]:
                    # Make origin -> BAR_* stops detour 2.1 km; real stops (B1, A1, D1) walk 0.46 km
                    is_dest_call = abs(tgt["lat"] - 23.0381) < 0.001
                    dist_km = 0.46 if is_dest_call or abs(tgt["lon"] - 72.5635) < 0.0001 else 2.1
                    row.append({"distance": dist_km, "time": dist_km * 720})
                out.append(row)
            return {"sources_to_targets": out}

        cfg = load_app_config(env={}, load_dotenv=False)

        @contextmanager
        def fake_conn(profile: str):
            yield _FakeConn()

        h = RoutifyAPIHandlers(
            cfg,
            SessionStore(),
            connection_factory=fake_conn,
            transport_dao=tdao,
            fare_dao=_LocationFixtureFareDAO(),
            pedestrian_router=PedestrianRouter(
                min_interval_s=0.0,
                post_fn=barrier_valhalla,
                local_graph=LocalOsmWalkingGraph(nodes_csv=Path("missing_n.csv"), edges_csv=Path("missing_e.csv")),
            ),
        )
        resp = h.dispatch(APIRequest("POST", "/api/journeys/plan", {}, {
            "origin_location": {"latitude": 23.0124, "longitude": 72.5637, "label": "Station"},
            "destination_location": {"latitude": 23.0381, "longitude": 72.5467, "label": "College"},
            "max_walk_m": 1200,
            "period_type": "ALL_DAY",
            "query_date": "2026-06-01",
        }, None, None, None, None))
        self.assertEqual(resp.status, 200)
        self.assertGreaterEqual(resp.payload["walk_routing_summary"]["origin_candidates_checked"], 7)
        self.assertGreaterEqual(len(resp.payload["recommendations"]), 1)
        self.assertTrue(any(r["boarding_stop_id"] == "B1" for r in resp.payload["recommendations"]))

    def test_external_failures_malformed_valhalla_and_empty_geocoding(self) -> None:
        # Malformed Valhalla cells (bool, string, NaN, negative) must become UNAVAILABLE, never 0 m
        for bad_cell in (
            {"distance": True, "time": 10},
            {"distance": "0.5", "time": 10},
            {"distance": float("nan"), "time": 10},
            {"distance": -0.2, "time": 10},
        ):
            router = PedestrianRouter(
                min_interval_s=0.0,
                post_fn=lambda _u, _b, _h, _t, c=bad_cell: {"sources_to_targets": [[c]]},
                local_graph=LocalOsmWalkingGraph(nodes_csv=Path("missing_n.csv"), edges_csv=Path("missing_e.csv")),
            )
            w = router.one_to_many((23.0124, 72.5637), [(23.0130, 72.5645)])[0]
            self.assertFalse(w.is_available, f"expected unavailable for {bad_cell}")
            self.assertIsNone(w.distance_m)

        # Empty geocoding results return 200 NO_RESULTS
        h_empty = self._make_handlers(fetch_fn=lambda _u, _h, _t: [])
        resp_empty = h_empty.dispatch(APIRequest("GET", "/api/locations/search", {"q": ["NoSuchPlaceXYZ"]}, None, None, None, None, None))
        self.assertEqual(resp_empty.status, 200)
        self.assertEqual(resp_empty.payload["status"], "NO_RESULTS")
        self.assertEqual(resp_empty.payload["locations"], [])

        # Timeout/HTTP error on Nominatim returns sanitized 503 with zero stack trace
        h_timeout = self._make_handlers(fetch_fn=lambda _u, _h, _t: (_ for _ in ()).throw(GeocodingUnavailableError("timeout")))
        resp_to = h_timeout.dispatch(APIRequest("GET", "/api/locations/search", {"q": ["Paldi"]}, None, None, None, None, None))
        self.assertEqual(resp_to.status, 503)
        self.assertEqual(resp_to.payload["code"], "GEOCODING_UNAVAILABLE")
        self.assertNotIn("Traceback", str(resp_to.payload))

    def test_fastest_strictly_rejects_slightly_slower_candidate(self) -> None:
        alts = [
            {
                "boarding_stop_id": "B1", "alighting_stop_id": "D1", "route_ids": ["R1"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 20.00,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 90.0,
            },
            {
                "boarding_stop_id": "B2", "alighting_stop_id": "D1", "route_ids": ["R2"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 20.04,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 80.0,
            },
        ]
        sel = select_recommendations(alts)
        best = next(r for r in sel.recommendations if r["recommendation_category"] == "BEST_OVERALL")
        self.assertEqual(best["route_ids"], ["R1"])
        self.assertIn("FASTEST", best["also_qualifies_for"])
        # R2 (20.04 min) must NOT be labelled FASTEST!
        self.assertFalse(any(r["route_ids"] == ["R2"] and r["recommendation_category"] == "FASTEST" for r in sel.recommendations))

    def test_fastest_precision_20_001_vs_20_004_and_exact_ties(self) -> None:
        # 20.001 vs 20.004 both display as "20.0 min" and round to 20.00,
        # but ONLY 20.001 may qualify as FASTEST at underlying calculation precision.
        sel = select_recommendations([
            {
                "boarding_stop_id": "B1", "alighting_stop_id": "D1", "route_ids": ["R_SLOW"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 20.004,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 95.0,
            },
            {
                "boarding_stop_id": "B2", "alighting_stop_id": "D1", "route_ids": ["R_FAST"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 20.001,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 80.0,
            },
        ])
        by_cat = {r["recommendation_category"]: r for r in sel.recommendations}
        self.assertEqual(by_cat["BEST_OVERALL"]["route_ids"], ["R_SLOW"])
        self.assertEqual(by_cat["FASTEST"]["route_ids"], ["R_FAST"])

        # Exact tie: 20.00 vs 20.00 — prefers distinct unselected journey without duplicating
        sel_tie = select_recommendations([
            {
                "boarding_stop_id": "B1", "alighting_stop_id": "D1", "route_ids": ["R1"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 20.00,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 90.0,
            },
            {
                "boarding_stop_id": "B2", "alighting_stop_id": "D1", "route_ids": ["R2"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 20.00,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 85.0,
            },
        ])
        by_cat_tie = {r["recommendation_category"]: r for r in sel_tie.recommendations}
        self.assertEqual(by_cat_tie["BEST_OVERALL"]["route_ids"], ["R1"])
        self.assertEqual(by_cat_tie["FASTEST"]["route_ids"], ["R2"])
        self.assertEqual(len({tuple(r["route_ids"]) for r in sel_tie.recommendations}), len(sel_tie.recommendations))

    def test_fastest_three_durations_missing_nan_inf_and_multiple_equal_fastest(self) -> None:
        # Three distinct durations (plus missing, NaN, Inf) — strictly picks 18.5
        sel_3 = select_recommendations([
            {
                "boarding_stop_id": "B1", "alighting_stop_id": "D1", "route_ids": ["R_NONE"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": None,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 99.0,
            },
            {
                "boarding_stop_id": "B2", "alighting_stop_id": "D1", "route_ids": ["R_NAN"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": float("nan"),
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 98.0,
            },
            {
                "boarding_stop_id": "B3", "alighting_stop_id": "D1", "route_ids": ["R_INF"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": float("inf"),
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 97.0,
            },
            {
                "boarding_stop_id": "B4", "alighting_stop_id": "D1", "route_ids": ["R_25"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 25.0,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 80.0,
            },
            {
                "boarding_stop_id": "B5", "alighting_stop_id": "D1", "route_ids": ["R_18"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 18.5,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 75.0,
            },
            {
                "boarding_stop_id": "B6", "alighting_stop_id": "D1", "route_ids": ["R_30"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 30.0,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 70.0,
            },
        ])
        by_cat = {r["recommendation_category"]: r for r in sel_3.recommendations}
        self.assertEqual(by_cat["FASTEST"]["route_ids"], ["R_18"])

        # All invalid (None, NaN, Inf) -> FASTEST strictly omitted
        sel_bad = select_recommendations([
            {
                "boarding_stop_id": "B1", "alighting_stop_id": "D1", "route_ids": ["R_NONE"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": None,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 60.0,
            },
            {
                "boarding_stop_id": "B2", "alighting_stop_id": "D1", "route_ids": ["R_NAN"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": float("nan"),
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 55.0,
            },
            {
                "boarding_stop_id": "B3", "alighting_stop_id": "D1", "route_ids": ["R_INF"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": float("inf"),
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 50.0,
            },
        ])
        self.assertIn("FASTEST", {o["category"] for o in sel_bad.omitted_categories})

        # Multiple genuinely equal fastest journeys (3 equal at 22.0 min) — zero duplicates
        sel_multi = select_recommendations([
            {
                "boarding_stop_id": "B1", "alighting_stop_id": "D1", "route_ids": ["RA"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 22.0,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 90.0,
            },
            {
                "boarding_stop_id": "B2", "alighting_stop_id": "D1", "route_ids": ["RB"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 22.0,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 88.0,
            },
            {
                "boarding_stop_id": "B3", "alighting_stop_id": "D1", "route_ids": ["RC"], "modes": ["BRTS"],
                "transfer_stops": [], "transfer_count": 0, "total_duration_min": 22.0,
                "total_fare_inr": None, "fare_status": "UNAVAILABLE", "composite_score": 86.0,
            },
        ])
        ids = [tuple(r["route_ids"]) for r in sel_multi.recommendations]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(
            {r["recommendation_category"]: r["route_ids"] for r in sel_multi.recommendations},
            {"BEST_OVERALL": ["RA"], "FASTEST": ["RB"], "FEWEST_TRANSFERS": ["RC"]},
        )

    def test_valhalla_unavailable_uses_real_local_osm_footway_fallback_when_connected(self) -> None:
        # Use a genuine connected pair from bundled data/processed/osm/osm_walking_nodes/edges.csv
        # (edge from way 37574657: 440360609 -> 440360791, length 24.312 m)
        local = LocalOsmWalkingGraph()
        self.assertTrue(local.ensure_loaded())
        origin = local._nodes[440360609]
        dest = local._nodes[440360791]
        router = PedestrianRouter(
            min_interval_s=0.0,
            post_fn=lambda _u, _b, _h, _t: (_ for _ in ()).throw(RuntimeError("valhalla down")),
            local_graph=local,
        )
        walk = router.one_to_many(origin, [dest])[0]
        self.assertTrue(walk.is_available)
        self.assertEqual(walk.provenance, PROVENANCE_LOCAL_OSM)
        self.assertAlmostEqual(walk.distance_m or 0.0, 24.312, delta=0.5)
        self.assertEqual(walk.to_dict()["duration_method"], "routify_distance_over_speed_4_5_kmph")


if __name__ == "__main__":
    unittest.main()
