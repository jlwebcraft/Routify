"""P07-T06 integration coverage for analytics and deterministic scenarios."""
from __future__ import annotations

import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.analytics.expenditure import CommutingConfiguration, FareComponent, calculate_commuting_expenditure
from routify.analytics.numpy_stats import calculate_statistics
from routify.analytics.peak_comparison import Observation, compare_peak_cohorts
from routify.analytics.reliability import EmpiricalReliabilityResult, calculate_journey_stability, rank_journey_recommendations
from routify.analytics.simulator import WhatIfSimulator, compare_metric_values
from routify.engine.calculators import TransferCountResult
from routify.engine.directory import StopDirectory
from routify.engine.graph import TransitEdge
from routify.engine.planner import JourneyPlan
from routify.engine.scoring import PreferenceWeights
from routify.models.transport import Timetable, TransportStop


QUERY_DATE = date(2026, 6, 1)


def journey(identity: str, duration: float, route: str, *, transfers: int = 0) -> JourneyPlan:
    edge = TransitEdge(
        route_id=route, from_stop_id=f"{identity}-A", to_stop_id=f"{identity}-B", mode_id="AMTS",
        direction="UP", source_direction="UP", from_sequence=1, to_sequence=2,
        duration_min=duration, distance_km=None, duration_basis="scheduled",
        is_estimated=False, is_inferred_direction=False, data_origin="synthetic", source_record_id=f"fixture:{identity}",
    )
    return JourneyPlan(
        origin_stop_id=f"{identity}-A", destination_stop_id=f"{identity}-B", segments=(edge,), modes=("AMTS",),
        route_ids=(route,), route_identity=(edge.signature(),), walking_distance_m=0.0, walking_duration_min=0.0,
        in_vehicle_duration_min=duration, waiting_duration_min=0.0, total_duration_min=duration,
        transfer_summary=TransferCountResult(transfers, 1, None, False, 0), fare_results=(), fare_amount_inr=None,
        fare_status="UNAVAILABLE", fare_currency="INR", is_estimated=False,
    )


class TestAnalyticsIntegration(unittest.TestCase):
    def test_numpy_peak_expenditure_and_phase6_recommendation_contracts_work_together(self):
        observations = [
            Observation("08:00:00", 30, "R1", "scheduled", "minutes", "synthetic:fixture"),
            Observation("12:00:00", 20, "R1", "scheduled", "minutes", "synthetic:fixture"),
        ]
        cohorts = compare_peak_cohorts(observations, grain="route", measurement_type="scheduled", unit="minutes")
        self.assertEqual(cohorts.groups[0].cohorts[0].statistics.mean, 30.0)
        stats = calculate_statistics([30, 20], measurement_type="scheduled", unit="minutes", provenance="synthetic:fixture")
        self.assertAlmostEqual(stats.mean, 25.0, places=12)
        self.assertEqual(stats.measurement_type, "scheduled")

        expenditure = calculate_commuting_expenditure(
            [FareComponent("BRTS", Decimal("12.00"), "PROVISIONAL", provenance="synthetic:fare", fare_rule_id="fixture", effective_from=QUERY_DATE)],
            configuration=CommutingConfiguration(5), query_date=QUERY_DATE,
        )
        self.assertEqual(expenditure.status, "PROVISIONAL")
        self.assertEqual(expenditure.monthly_expenditure_inr, Decimal("576.00"))

        fast, slow = journey("fast", 12, "R_FAST"), journey("slow", 30, "R_SLOW")
        recs = rank_journey_recommendations((slow, fast), weights=PreferenceWeights(1, 0, 0, 0, 0))
        self.assertEqual(recs[0].journey, fast)
        stability = calculate_journey_stability(fast)
        self.assertTrue(stability.is_heuristic)
        self.assertEqual(EmpiricalReliabilityResult().status, "UNAVAILABLE")

    def test_scenarios_are_deterministic_provenance_aware_and_non_destructive(self):
        table = Timetable(
            timetable_id="TT1", route_id="R1", day_type="DAILY", period_type="ALL_DAY",
            headway_minutes=Decimal("20.00"), effective_from=QUERY_DATE, is_estimated=True, source_record_id="source:synthetic-headway",
        )
        headway = WhatIfSimulator.reduce_headways((table,), 25)
        self.assertEqual(headway.metadata.classification, "SCENARIO")
        self.assertEqual(headway.scenario_timetables[0].headway_minutes, Decimal("15.0000"))
        self.assertTrue(headway.scenario_timetables[0].is_estimated)
        self.assertEqual(headway.scenario_timetables[0].source_record_id, table.source_record_id)
        self.assertEqual(headway.expected_wait_minutes["TT1"], 7.5)
        self.assertEqual(table.headway_minutes, Decimal("20.00"))
        self.assertEqual(headway.metadata.scenario_id, WhatIfSimulator.reduce_headways((table,), 25).metadata.scenario_id)

        stops = (
            TransportStop("A", "Origin", "AMTS", "synthetic", "source:stops", Decimal("23.000000"), Decimal("72.500000")),
            TransportStop("B", "Nearby metro", "METRO", "synthetic", "source:stops", Decimal("23.001000"), Decimal("72.500000")),
        )
        directory = StopDirectory(stops)
        radius = WhatIfSimulator.walking_radius(directory, "A", baseline_radius_m=50, scenario_radius_m=150)
        self.assertEqual(len(radius.baseline.candidates), 0)
        self.assertEqual(len(radius.scenario.candidates), 1)
        self.assertFalse(radius.scenario.candidates[0].is_verified_pedestrian_connection)
        self.assertEqual(directory.stop_ids(), ("A", "B"))

        options = (journey("fast", 12, "R_FAST"), journey("slow", 30, "R_SLOW"))
        fastest = WhatIfSimulator.preference_profile(options, "FASTEST")
        self.assertEqual(fastest.recommendations[0].journey, options[0])
        self.assertEqual(fastest.metadata.classification, "SCENARIO")
        self.assertEqual(tuple(item.route_ids for item in options), (("R_FAST",), ("R_SLOW",)))

    def test_metric_comparison_keeps_missing_and_zero_baseline_unavailable(self):
        deltas = compare_metric_values(
            {"duration": 0, "fare": None, "walk": 10},
            {"duration": 5, "fare": Decimal("3.00"), "walk": 8},
        )
        by_name = {item.metric: item for item in deltas}
        self.assertEqual(by_name["duration"].absolute_delta, 5)
        self.assertIsNone(by_name["duration"].percentage_delta)
        self.assertEqual(by_name["duration"].status, "AVAILABLE")
        self.assertEqual(by_name["fare"].status, "UNAVAILABLE")
        self.assertEqual(by_name["walk"].percentage_delta, -20)


if __name__ == "__main__":
    unittest.main()
