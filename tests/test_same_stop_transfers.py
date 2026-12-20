"""Focused regression, integration, and data-integrity tests for same-stop 1-transfer routing."""
from __future__ import annotations

import json
import sys
import time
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
from routify.db.connection import load_dotenv_file
from routify.models.fare import FareRule
from routify.models.transport import Timetable, TransportRoute, TransportStop


class _CountingFakeConn:
    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass


class _ControlledTransferTransportDAO:
    """Controlled fixture with two routes sharing a stop, plus an invalid-direction trap."""

    def __init__(self) -> None:
        self.stops = {
            "O": TransportStop(stop_id="O", stop_name="Origin", mode_id="BRTS", latitude=Decimal("23.02"), longitude=Decimal("72.55"), zone_code="Z1", is_interchange=False, data_origin="synthetic", source_record_id="SR-SYN"),
            "X1": TransportStop(stop_id="X1", stop_name="Hub 1", mode_id="BRTS", latitude=Decimal("23.025"), longitude=Decimal("72.56"), zone_code="Z2", is_interchange=True, data_origin="synthetic", source_record_id="SR-SYN"),
            "D": TransportStop(stop_id="D", stop_name="Dest", mode_id="BRTS", latitude=Decimal("23.03"), longitude=Decimal("72.57"), zone_code="Z3", is_interchange=False, data_origin="synthetic", source_record_id="SR-SYN"),
            "Z": TransportStop(stop_id="Z", stop_name="Shared Extra", mode_id="BRTS", latitude=Decimal("23.028"), longitude=Decimal("72.565"), zone_code="Z2", is_interchange=False, data_origin="synthetic", source_record_id="SR-SYN"),
        }
        self.routes = {
            "R1": TransportRoute(route_id="R1", operator_id="OP_AJL", mode_id="BRTS", route_code="1", route_name="R1", origin_stop_id="O", destination_stop_id="X1", is_active=True, effective_from=date(2026, 1, 1), effective_to=None, data_origin="synthetic", source_record_id="SR-SYN"),
            "R2": TransportRoute(route_id="R2", operator_id="OP_AJL", mode_id="BRTS", route_code="2", route_name="R2", origin_stop_id="X1", destination_stop_id="D", is_active=True, effective_from=date(2026, 1, 1), effective_to=None, data_origin="synthetic", source_record_id="SR-SYN"),
        }
        self.route_stops = {
            "R1": [
                {"route_id": "R1", "direction": "UP", "stop_sequence": 1, "stop_id": "O", "cumulative_distance_km": Decimal("0"), "scheduled_segment_minutes": Decimal("0"), "is_estimated": False},
                {"route_id": "R1", "direction": "UP", "stop_sequence": 2, "stop_id": "X1", "cumulative_distance_km": Decimal("1"), "scheduled_segment_minutes": Decimal("5"), "is_estimated": False},
            ],
            "R2": [
                {"route_id": "R2", "direction": "UP", "stop_sequence": 1, "stop_id": "X1", "cumulative_distance_km": Decimal("0"), "scheduled_segment_minutes": Decimal("0"), "is_estimated": False},
                {"route_id": "R2", "direction": "UP", "stop_sequence": 2, "stop_id": "D", "cumulative_distance_km": Decimal("1"), "scheduled_segment_minutes": Decimal("6"), "is_estimated": False},
            ],
        }
        self.timetables = {
            "R1": [Timetable(timetable_id="T1", route_id="R1", day_type="DAILY", period_type="ALL_DAY", first_departure="06:00:00", last_departure="22:00:00", headway_minutes=Decimal("10"), effective_from=date(2026, 1, 1), effective_to=None, is_estimated=True, source_record_id="SR-SYN")],
            "R2": [Timetable(timetable_id="T2", route_id="R2", day_type="DAILY", period_type="ALL_DAY", first_departure="06:00:00", last_departure="22:00:00", headway_minutes=Decimal("14"), effective_from=date(2026, 1, 1), effective_to=None, is_estimated=True, source_record_id="SR-SYN")],
        }
        self.transfer_pairs = [{"r1_id": "R1", "xfer_stop_id": "X1", "r2_id": "R2", "total_hops": 2}]

    def get_stop_by_id(self, _conn, sid):
        return self.stops.get(sid)

    def list_direct_candidate_route_ids(self, _conn, _o, _d, **_kw):
        return []

    def list_one_transfer_candidates(self, _conn, o, d, **_kw):
        if o == "O" and d == "D":
            return list(self.transfer_pairs)
        return []

    def list_routes_by_ids(self, _conn, ids):
        return {rid: self.routes[rid] for rid in ids if rid in self.routes}

    def list_route_stops_batch(self, _conn, ids):
        return {rid: self.route_stops.get(rid, []) for rid in ids}

    def list_timetables_batch(self, _conn, ids):
        return {rid: self.timetables.get(rid, []) for rid in ids}

    def list_stops_by_ids(self, _conn, ids):
        return {sid: self.stops[sid] for sid in ids if sid in self.stops}


class _ControlledFareDAO:
    def list_fare_rules_for_zone_pairs(self, _conn, **_kw):
        return [
            FareRule(fare_rule_id="F1", mode_id="BRTS", rider_category="ADULT", metric_type="ZONE_PAIR", from_zone="Z1", to_zone="Z2", min_value=None, max_value=None, base_fare_inr=Decimal("5.00"), smart_card_discount_pct=Decimal("0.00"), effective_from=date(2026, 1, 1), effective_to=None, review_status="PARTIALLY_VERIFIED", data_origin="synthetic", source_record_id="SR-SYN"),
            FareRule(fare_rule_id="F2", mode_id="BRTS", rider_category="ADULT", metric_type="ZONE_PAIR", from_zone="Z2", to_zone="Z3", min_value=None, max_value=None, base_fare_inr=Decimal("7.00"), smart_card_discount_pct=Decimal("0.00"), effective_from=date(2026, 1, 1), effective_to=None, review_status="PARTIALLY_VERIFIED", data_origin="synthetic", source_record_id="SR-SYN"),
        ]


class TestSameStopTransfersFixture(unittest.TestCase):
    """Isolated unit checks (fixture data, clearly synthetic)."""

    def _make_handlers(self, tdao, fdao):
        cfg = load_app_config(env={}, load_dotenv=False)

        @contextmanager
        def fake_conn(profile: str):
            yield _CountingFakeConn()

        return RoutifyAPIHandlers(cfg, SessionStore(), connection_factory=fake_conn, transport_dao=tdao, fare_dao=fdao)

    def test_one_transfer_uses_exact_phase6_waits_zero_walk_and_provisional_fare_sum(self) -> None:
        handlers = self._make_handlers(_ControlledTransferTransportDAO(), _ControlledFareDAO())
        resp = handlers.dispatch(
            APIRequest(
                method="POST",
                path="/api/journeys/plan",
                query={},
                body={"origin_stop_id": "O", "destination_stop_id": "D", "period_type": "ALL_DAY", "query_date": "2026-06-01"},
                session_token=None,
                csrf_header=None,
                origin=None,
                referer=None,
            )
        )
        self.assertEqual(resp.status, 200)
        alts = resp.payload["alternatives"]
        self.assertEqual(len(alts), 1)
        alt = alts[0]
        self.assertEqual(alt["transfer_count"], 1)
        self.assertEqual(alt["transfer_kind"], "SAME_STOP")
        self.assertEqual(alt["transfer_stops"], ["X1"])
        self.assertEqual(alt["transfer_time_basis"], "BOARDING_HEADWAY_WAIT_ONLY")
        self.assertEqual(alt["total_walk_m"], 0.0)
        # Boarding wait: 10/2 + 14/2 = 12.0; ride: 5 + 6 = 11.0; total: 23.0
        self.assertAlmostEqual(alt["total_wait_min"], 12.0, places=4)
        self.assertAlmostEqual(alt["total_duration_min"], 23.0, places=4)
        self.assertEqual(alt["total_fare_inr"], "12.00")
        self.assertEqual(alt["fare_status"], "PROVISIONAL")
        self.assertIn("Heuristic Journey Stability Indicator", alt["stability_label"])

    def test_invalid_direction_and_cycle_are_excluded(self) -> None:
        tdao = _ControlledTransferTransportDAO()
        # Inject extra shared stop Z creating a cycle between R1 and R2 -> must be rejected
        tdao.route_stops["R1"].insert(1, {"route_id": "R1", "direction": "UP", "stop_sequence": 2, "stop_id": "Z", "cumulative_distance_km": Decimal("0.5"), "scheduled_segment_minutes": Decimal("2"), "is_estimated": False})
        tdao.route_stops["R1"][2]["stop_sequence"] = 3
        tdao.route_stops["R2"].insert(1, {"route_id": "R2", "direction": "UP", "stop_sequence": 2, "stop_id": "Z", "cumulative_distance_km": Decimal("0.5"), "scheduled_segment_minutes": Decimal("2"), "is_estimated": False})
        tdao.route_stops["R2"][2]["stop_sequence"] = 3
        handlers = self._make_handlers(tdao, _ControlledFareDAO())
        resp = handlers.dispatch(
            APIRequest("POST", "/api/journeys/plan", {}, {"origin_stop_id": "O", "destination_stop_id": "D", "query_date": "2026-06-01"}, None, None, None, None)
        )
        self.assertEqual(resp.status, 200)
        self.assertEqual(resp.payload["alternatives"], [])

        # Reverse direction on non-Metro routes returns zero alternatives
        resp_rev = handlers.dispatch(
            APIRequest("POST", "/api/journeys/plan", {}, {"origin_stop_id": "D", "destination_stop_id": "O", "query_date": "2026-06-01"}, None, None, None, None)
        )
        self.assertEqual(resp_rev.status, 200)
        self.assertEqual(resp_rev.payload["alternatives"], [])

    def test_missing_timetable_leaves_wait_and_total_unavailable(self) -> None:
        tdao = _ControlledTransferTransportDAO()
        tdao.timetables["R2"] = []
        handlers = self._make_handlers(tdao, _ControlledFareDAO())
        resp = handlers.dispatch(
            APIRequest("POST", "/api/journeys/plan", {}, {"origin_stop_id": "O", "destination_stop_id": "D", "query_date": "2026-06-01"}, None, None, None, None)
        )
        self.assertEqual(resp.status, 200)
        alt = resp.payload["alternatives"][0]
        self.assertIsNone(alt["total_wait_min"])
        self.assertIsNone(alt["total_duration_min"])
        self.assertEqual(alt["total_walk_m"], 0.0)


class TestSameStopTransfersLivePostgres(unittest.TestCase):
    """Live PostgreSQL 18.4 integration checks against real routify_db records."""

    @classmethod
    def setUpClass(cls) -> None:
        load_dotenv_file(ROOT / ".env")
        cls.config = load_app_config()
        cls.handlers = RoutifyAPIHandlers(cls.config, SessionStore())

    def _plan(self, body: dict):
        t0 = time.perf_counter()
        resp = self.handlers.dispatch(
            APIRequest("POST", "/api/journeys/plan", {}, body, None, None, None, None)
        )
        return resp, (time.perf_counter() - t0) * 1000.0

    def test_live_direct_regressions_and_validation(self) -> None:
        resp_brts, _ = self._plan({"origin_stop_id": "AMC_186", "destination_stop_id": "AMC_7", "period_type": "ALL_DAY"})
        self.assertEqual(resp_brts.status, 200)
        self.assertTrue(any(a["primary_route_id"] == "12U-RO" and a["transfer_count"] == 0 and a["transfer_kind"] == "DIRECT" for a in resp_brts.payload["alternatives"]))

        resp_m1, _ = self._plan({"origin_stop_id": "METRO_1", "destination_stop_id": "METRO_4", "period_type": "ALL_DAY"})
        self.assertEqual(resp_m1.status, 200)
        self.assertEqual(resp_m1.payload["alternatives"][0]["fare_status"], "UNAVAILABLE")
        self.assertIsNone(resp_m1.payload["alternatives"][0]["total_fare_inr"])

        resp_m2, _ = self._plan({"origin_stop_id": "METRO_4", "destination_stop_id": "METRO_1", "period_type": "ALL_DAY"})
        self.assertEqual(resp_m2.status, 200)
        self.assertEqual(resp_m2.payload["alternatives"][0]["primary_route_id"], "METRO_LINE_1")

        # Invalid max_transfers rejected with 422
        for bad in (2, -1, True):
            r_bad, _ = self._plan({"origin_stop_id": "AMC_186", "destination_stop_id": "AMC_7", "max_transfers": bad})
            self.assertEqual(r_bad.status, 422)

    def test_live_amts_to_brts_one_transfer(self) -> None:
        resp, _ = self._plan({"origin_stop_id": "AMC_2714", "destination_stop_id": "AMC_64", "period_type": "ALL_DAY"})
        self.assertEqual(resp.status, 200)
        alts = resp.payload["alternatives"]
        self.assertGreaterEqual(len(alts), 1)
        mm = [a for a in alts if "AMTS" in a["modes"] and "BRTS" in a["modes"] and a["transfer_count"] == 1]
        self.assertGreaterEqual(len(mm), 1, f"Expected AMTS+BRTS 1-transfer option, got: {alts[:2]}")
        chosen = mm[0]
        self.assertEqual(chosen["transfer_kind"], "SAME_STOP")
        self.assertEqual(chosen["transfer_time_basis"], "BOARDING_HEADWAY_WAIT_ONLY")
        self.assertEqual(chosen["total_walk_m"], 0.0)
        self.assertEqual(chosen["fare_status"], "UNAVAILABLE")
        self.assertIsNone(chosen["total_fare_inr"])
        self.assertTrue(all(a["transfer_count"] <= 1 for a in alts))

    def test_live_brts_to_brts_one_transfer_and_max_transfers_zero(self) -> None:
        resp_zero, _ = self._plan({"origin_stop_id": "AMC_269", "destination_stop_id": "AMC_370", "period_type": "ALL_DAY", "max_transfers": 0})
        self.assertEqual(resp_zero.status, 200)
        self.assertEqual(resp_zero.payload["alternatives"], [])

        resp_one, _ = self._plan({"origin_stop_id": "AMC_269", "destination_stop_id": "AMC_370", "period_type": "ALL_DAY", "max_transfers": 1})
        self.assertEqual(resp_one.status, 200)
        alts = resp_one.payload["alternatives"]
        self.assertGreaterEqual(len(alts), 1)
        chosen = alts[0]
        self.assertEqual(chosen["transfer_count"], 1)
        self.assertEqual(chosen["transfer_kind"], "SAME_STOP")
        self.assertEqual(chosen["modes"], ["BRTS"])
        self.assertEqual(chosen["total_walk_m"], 0.0)
        self.assertEqual(chosen["fare_status"], "PROVISIONAL")
        self.assertIsNotNone(chosen["total_fare_inr"])
        self.assertTrue(all(a["transfer_count"] <= 1 for a in alts))

    def test_live_no_valid_shared_transfer_stop_and_hub_latency(self) -> None:
        resp_none, _ = self._plan({"origin_stop_id": "METRO_1", "destination_stop_id": "AMC_186", "period_type": "ALL_DAY"})
        self.assertEqual(resp_none.status, 200)
        self.assertEqual(resp_none.payload["alternatives"], [])

        # High-degree hub (AMC_5978 Lal Darwaja, 162 active routes) -> AMC_64
        resp_hub, dt_ms = self._plan({"origin_stop_id": "AMC_5978", "destination_stop_id": "AMC_64", "period_type": "ALL_DAY"})
        self.assertEqual(resp_hub.status, 200)
        self.assertTrue(all(a["transfer_count"] <= 1 for a in resp_hub.payload["alternatives"]))
        self.assertLess(dt_ms, 5000.0, f"Hub query unexpectedly slow: {dt_ms:.1f}ms")


if __name__ == "__main__":
    unittest.main()
