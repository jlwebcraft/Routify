"""Phase 9 pure integration tests for route, fare, provenance, and scenario adapters."""
from __future__ import annotations

import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from dashboard.components.callbacks import (
    run_custom_weights_scenario, run_headway_scenario,
    run_preference_scenario, run_walking_radius_scenario,
)
from dashboard.components.journeys import expenditure_for_plan, plan_routes
from dashboard.components.repository import fetch_analytics, fetch_overview, fetch_origins, fetch_stops
from routify.engine.directory import StopDirectory
from routify.engine.graph import RouteStopRecord
from routify.models.fare import FareRule
from routify.models.transport import Timetable, TransportRoute, TransportStop
from routify.db.connection import DatabaseConfigError, DatabaseConnectionError, load_db_config

TODAY = date(2026, 12, 20)


def fixture(*, fare_status: str = "PARTIALLY_VERIFIED", mode: str = "BRTS"):
    origin = TransportStop("A", "Origin", mode, "synthetic", "SMOKE_ORIGIN", Decimal("23.000000"), Decimal("72.500000"))
    destination = TransportStop("B", "Destination", mode, "synthetic", "SMOKE_DEST", Decimal("23.001000"), Decimal("72.500000"))
    route = TransportRoute("R1", "OP_TEST", mode, "T1", "Smoke route", "A", "B", TODAY,
                           "synthetic", "SMOKE_ROUTE")
    records = (RouteStopRecord("R1", "UP", 1, "A"),
               RouteStopRecord("R1", "UP", 2, "B", cumulative_distance_km=1.0,
                               scheduled_segment_minutes=12.0, is_estimated=False))
    rules = () if fare_status == "UNAVAILABLE" else (FareRule(
        "FR1", mode, "FLAT", Decimal("5.25"), TODAY, "synthetic", "SMOKE_FARE",
        rider_category="STANDARD" if mode == "METRO" else "ADULT",
        smart_card_discount_pct=Decimal("10.00") if fare_status == "VERIFIED" else Decimal("0.00"),
        review_status="VERIFIED" if fare_status == "VERIFIED" else "PARTIALLY_VERIFIED"),)
    return (origin, destination), (route,), records, rules


class DashboardIntegrationTests(unittest.TestCase):
    def test_phase6_planner_route_and_provenance(self):
        stops, routes, records, rules = fixture()
        plans = plan_routes(stops=stops, routes=routes, route_stops=records,
                            origin_id="A", destination_id="B", mode_ids=("BRTS",),
                            fare_rules=rules, query_date=TODAY)
        self.assertEqual(len(plans), 1)
        self.assertEqual(plans[0].route_ids, ("R1",))
        self.assertEqual(plans[0].segments[0].source_record_id, "SMOKE_ROUTE")
        self.assertEqual(plans[0].fare_status, "PROVISIONAL")

    def test_decimal_expenditure_preserves_provisional_status(self):
        stops, routes, records, rules = fixture()
        (plan,) = plan_routes(stops=stops, routes=routes, route_stops=records,
                              origin_id="A", destination_id="B", mode_ids=("BRTS",),
                              fare_rules=rules, query_date=TODAY)
        result = expenditure_for_plan(plan, commuting_days_per_week=5,
                                      commuting_days_per_month=24, query_date=TODAY)
        self.assertEqual(result.status, "PROVISIONAL")
        self.assertEqual(result.one_way_fare_inr, Decimal("5.25"))
        self.assertEqual(result.daily_commuting_expenditure_inr, Decimal("10.50"))
        self.assertEqual(result.weekly_expenditure_inr, Decimal("52.50"))
        self.assertEqual(result.monthly_expenditure_inr, Decimal("252.00"))
        self.assertEqual(result.provenance, ("SMOKE_FARE",))

    def test_unavailable_amts_fare_is_not_zero(self):
        stops, routes, records, _ = fixture(mode="AMTS")
        (plan,) = plan_routes(stops=stops, routes=routes, route_stops=records,
                              origin_id="A", destination_id="B", mode_ids=("AMTS",), query_date=TODAY)
        total = expenditure_for_plan(plan, commuting_days_per_week=5,
                                     commuting_days_per_month=24, query_date=TODAY)
        self.assertEqual(total.status, "UNAVAILABLE")
        self.assertIsNone(total.one_way_fare_inr)
        self.assertIsNone(total.monthly_expenditure_inr)

    def test_missing_rule_is_unavailable(self):
        stops, routes, records, _ = fixture(fare_status="UNAVAILABLE")
        (plan,) = plan_routes(stops=stops, routes=routes, route_stops=records,
                              origin_id="A", destination_id="B", mode_ids=("BRTS",), query_date=TODAY)
        total = expenditure_for_plan(plan, commuting_days_per_week=5,
                                     commuting_days_per_month=24, query_date=TODAY)
        self.assertEqual(total.status, "UNAVAILABLE")
        self.assertIsNone(total.one_way_fare_inr)

    def test_scenarios_execute_and_do_not_mutate_records(self):
        stops, routes, records, rules = fixture(fare_status="VERIFIED")
        plans = plan_routes(stops=stops, routes=routes, route_stops=records,
                            origin_id="A", destination_id="B", mode_ids=("BRTS",),
                            fare_rules=rules, query_date=TODAY)
        table = Timetable("TT1", "R1", "DAILY", "ALL_DAY", TODAY, "SMOKE_TT",
                          headway_minutes=Decimal("20.00"), is_estimated=True)
        headway = run_headway_scenario((table,), 25)
        self.assertEqual(headway.metadata.classification, "SCENARIO")
        self.assertEqual(table.headway_minutes, Decimal("20.00"))
        profile = run_preference_scenario(plans, "FASTEST", (table,))
        self.assertEqual(profile.metadata.classification, "SCENARIO")
        directory = StopDirectory(stops)
        radius = run_walking_radius_scenario(directory, "A", 200)
        self.assertEqual(radius.metadata.classification, "SCENARIO")
        self.assertTrue(all(not candidate.is_verified_pedestrian_connection for candidate in radius.scenario.candidates))

    def test_custom_weight_scenario_uses_phase6_scorer_without_mutating_plans(self):
        stops, routes, records, rules = fixture(fare_status="VERIFIED")
        plans = plan_routes(stops=stops, routes=routes, route_stops=records,
                            origin_id="A", destination_id="B", mode_ids=("BRTS",),
                            fare_rules=rules, query_date=TODAY)
        from dataclasses import replace
        candidates = (replace(plans[0], total_duration_min=10.0),
                      replace(plans[0], total_duration_min=20.0))
        ranked = run_custom_weights_scenario(
            candidates, duration=1, cost=0, walking=0, transfers=0, stability=0)
        self.assertEqual(len(ranked), 2)
        self.assertEqual(ranked[0].normalized_weights["duration"], Decimal("1"))
        self.assertIsNone(plans[0].total_duration_min)

    def test_smart_card_discount_is_explicit_and_only_on_verified_rules(self):
        stops, routes, records, rules = fixture(fare_status="VERIFIED")
        standard, = plan_routes(stops=stops, routes=routes, route_stops=records,
                                origin_id="A", destination_id="B", mode_ids=("BRTS",),
                                fare_rules=rules, query_date=TODAY, smart_card=False)
        card, = plan_routes(stops=stops, routes=routes, route_stops=records,
                            origin_id="A", destination_id="B", mode_ids=("BRTS",),
                            fare_rules=rules, query_date=TODAY, smart_card=True)
        self.assertEqual(standard.fare_amount_inr, Decimal("5.25"))
        self.assertEqual(card.fare_amount_inr, Decimal("4.73"))
        provisional_stops, provisional_routes, provisional_records, provisional_rules = fixture()
        provisional, = plan_routes(stops=provisional_stops, routes=provisional_routes,
                                   route_stops=provisional_records, origin_id="A", destination_id="B",
                                   mode_ids=("BRTS",), fare_rules=provisional_rules,
                                   query_date=TODAY, smart_card=True)
        self.assertEqual(provisional.fare_status, "PROVISIONAL")
        self.assertEqual(provisional.fare_amount_inr, Decimal("5.25"))

    def test_missing_database_configuration_and_sanitized_connection_error(self):
        with self.assertRaises(DatabaseConfigError) as captured:
            load_db_config(profile="analytics", env={"ROUTIFY_ANALYTICS_DB_PASSWORD": "sentinel-secret-value"})
        self.assertIn("ROUTIFY_DB_HOST", str(captured.exception))
        self.assertNotIn("sentinel-secret-value", str(captured.exception))
        with patch("dashboard.components.repository.managed_connection",
                   side_effect=DatabaseConnectionError("Unable to connect (sanitized).")):
            with self.assertRaisesRegex(DatabaseConnectionError, "sanitized"):
                fetch_origins()

    def test_empty_filter_combinations_do_not_read_unfiltered_data(self):
        with patch("dashboard.components.repository.managed_connection", side_effect=AssertionError("DB call")):
            self.assertEqual(fetch_overview(()), {"stops": 0, "routes": 0, "sections": 0, "analytics_rows": 0})
            self.assertEqual(fetch_analytics((), ("BRTS",), "PEAK"), ())
            self.assertEqual(fetch_analytics(("official",), (), "PEAK"), ())
            self.assertEqual(fetch_stops(("BRTS",), ()), ())


if __name__ == "__main__":
    unittest.main()
