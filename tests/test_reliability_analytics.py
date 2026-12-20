"""P07-T04 tests for analytics delegation to Phase 6 stability/scoring."""
from __future__ import annotations

import sys
import unittest
from dataclasses import FrozenInstanceError
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.analytics.reliability import (
    EmpiricalReliabilityResult,
    calculate_journey_stability,
    rank_journey_recommendations,
    validate_measurement_type,
)
from routify.engine.calculators import TransferCountResult
from routify.engine.graph import TransitEdge
from routify.engine.planner import JourneyPlan
from routify.engine.scoring import (
    JourneyScorer,
    PreferenceWeights,
    StabilityIndicator,
    StabilityParameters,
    calculate_stability_indicator,
)
from routify.exceptions import ValidationError
from routify.models.transport import Timetable

QUERY_DATE = date(2026, 6, 1)


def _journey(identity: str, transfers: int = 0, service_count: int | None = None) -> JourneyPlan:
    count = transfers + 1 if service_count is None else service_count
    edges = tuple(
        TransitEdge(
            route_id=f"{identity}_R{index}",
            from_stop_id=f"{identity}_S{index}",
            to_stop_id=f"{identity}_S{index + 1}",
            mode_id="AMTS",
            direction="UP",
            source_direction="UP",
            from_sequence=1,
            to_sequence=2,
            duration_min=Decimal("10"),
            distance_km=None,
            duration_basis="scheduled",
            is_estimated=False,
            is_inferred_direction=False,
            data_origin="synthetic",
            source_record_id=f"fixture:{identity}:{index}",
        )
        for index in range(count)
    )
    return JourneyPlan(
        origin_stop_id=f"{identity}_S0",
        destination_stop_id=f"{identity}_S{count}",
        segments=edges,
        modes=("AMTS",),
        route_ids=tuple(edge.route_id for edge in edges),
        route_identity=tuple(edge.signature() for edge in edges),
        walking_distance_m=0.0,
        walking_duration_min=0.0,
        in_vehicle_duration_min=10.0,
        waiting_duration_min=0.0,
        total_duration_min=10.0,
        transfer_summary=TransferCountResult(
            transfer_count=transfers,
            transit_service_count=count,
            mode_change_count=None,
            mode_change_available=False,
            walk_segment_count=0,
        ),
        fare_results=(),
        fare_amount_inr=None,
        fare_status="UNAVAILABLE",
        fare_currency="INR",
        is_estimated=False,
    )


def _tables(journey: JourneyPlan, headways: tuple[str | None, ...], *, estimated: bool = False):
    return tuple(
        Timetable(
            timetable_id=f"TT_{route_id}",
            route_id=route_id,
            day_type="DAILY",
            period_type="ALL_DAY",
            headway_minutes=None if headway is None else Decimal(headway),
            effective_from=QUERY_DATE,
            is_estimated=estimated,
            source_record_id=f"source:{route_id}",
        )
        for route_id, headway in zip(journey.route_ids, headways)
    )


class TestReliabilityAnalytics(unittest.TestCase):
    def test_stability_delegates_and_returns_phase6_result_unchanged(self):
        journey = _journey("DELEGATE")
        expected = StabilityIndicator(85.0, 1, 1, 15.0, 0.0, "scheduled_headways_available")
        tables = _tables(journey, ("15",))
        parameters = StabilityParameters(reference_headway_min=12)
        with patch("routify.analytics.reliability.calculate_stability_indicator", return_value=expected) as delegate:
            result = calculate_journey_stability(
                journey, tables, query_date=QUERY_DATE, day_type="DAILY", period_type="ALL_DAY",
                parameters=parameters,
            )
        self.assertIs(result, expected)
        delegate.assert_called_once_with(
            journey, tables, query_date=QUERY_DATE, day_type="DAILY", period_type="ALL_DAY", parameters=parameters
        )

    def test_phase6_default_parameters_are_preserved(self):
        parameters = StabilityParameters()
        self.assertEqual(parameters.reference_headway_min, Decimal("10.0"))
        self.assertEqual(parameters.fallback_headway_min, Decimal("20.0"))
        self.assertEqual(parameters.transfer_penalty, Decimal("10.0"))
        self.assertEqual(parameters.headway_penalty_per_min, Decimal("1.0"))
        self.assertEqual(parameters.estimate_penalty, Decimal("5.0"))

    def test_normal_headways_and_multiple_transfers_match_independent_expected_value(self):
        journey = _journey("NORMAL", transfers=2, service_count=3)
        result = calculate_journey_stability(
            journey, _tables(journey, ("10", "20", "30")), query_date=QUERY_DATE
        )
        # H_eff=(10+20+30)/3=20; p_est=0; 100 - 10*2 - (20-10) = 70.
        self.assertEqual(result.score, 70.0)
        self.assertEqual(result.effective_mean_headway_min, 20.0)
        self.assertEqual(result.available_headway_count, 3)
        self.assertEqual(result.classification, "HEURISTIC_ESTIMATED")
        self.assertTrue(result.is_heuristic)
        self.assertEqual(result.label, "Heuristic Journey Stability Indicator (Estimated — Not Live Reliability)")

    def test_partially_missing_and_all_missing_headway_semantics_are_preserved(self):
        partial_journey = _journey("PARTIAL", transfers=1, service_count=2)
        partial = calculate_journey_stability(
            partial_journey, _tables(partial_journey, ("10", None)), query_date=QUERY_DATE
        )
        # H_eff=10; p_est=1/2; 100 - 10 - 0 - 5*0.5 = 87.5.
        self.assertEqual(partial.score, 87.5)
        self.assertEqual(partial.estimated_missing_fraction, 0.5)
        self.assertEqual(partial.stability_basis, "available_headways_with_missing_or_estimated_values")

        all_missing_journey = _journey("MISSING", transfers=1, service_count=2)
        missing = calculate_journey_stability(all_missing_journey, query_date=QUERY_DATE)
        # fallback H_eff=20; p_est=1; 100 - 10 - 10 - 5 = 75.
        self.assertEqual(missing.score, 75.0)
        self.assertEqual(missing.effective_mean_headway_min, 20.0)
        self.assertEqual(missing.available_headway_count, 0)
        self.assertEqual(missing.stability_basis, "fallback_all_headways_missing")

    def test_zero_headway_is_rejected_by_phase6_input_contract(self):
        journey = _journey("ZERO")
        with self.assertRaises(ValidationError):
            Timetable(
                timetable_id="ZERO", route_id=journey.route_ids[0], day_type="DAILY", period_type="ALL_DAY",
                headway_minutes=Decimal("0"), effective_from=QUERY_DATE, source_record_id="source:zero",
            )

    def test_invalid_headway_and_parameters_keep_phase6_validation(self):
        journey = _journey("INVALID")
        with self.assertRaises(ValidationError):
            calculate_journey_stability(journey, [object()])
        with self.assertRaises(ValidationError):
            calculate_journey_stability(journey, parameters=object())

    def test_score_bounds_remain_phase6_clipped(self):
        high = _journey("HIGH")
        high_result = calculate_journey_stability(
            high, _tables(high, ("10",)), query_date=QUERY_DATE,
            parameters=StabilityParameters(reference_headway_min=20),
        )
        low = _journey("LOW", transfers=20, service_count=21)
        low_result = calculate_journey_stability(low)
        self.assertEqual(high_result.score, 100.0)
        self.assertEqual(low_result.score, 0.0)

    def test_estimated_and_scheduled_headway_basis_remains_visible(self):
        journey = _journey("ESTIMATE", service_count=2, transfers=1)
        scheduled = calculate_journey_stability(
            journey, _tables(journey, ("10", "20")), query_date=QUERY_DATE
        )
        estimated = calculate_journey_stability(
            journey, _tables(journey, ("10", "20"), estimated=True), query_date=QUERY_DATE
        )
        self.assertEqual(scheduled.stability_basis, "scheduled_headways_available")
        self.assertEqual(scheduled.estimated_missing_fraction, 0.0)
        self.assertEqual(estimated.stability_basis, "available_headways_with_missing_or_estimated_values")
        self.assertEqual(estimated.estimated_missing_fraction, 1.0)

    def test_measurement_labels_stay_distinct_and_invalid_mixing_label_is_rejected(self):
        for measurement_type in ("measured", "scheduled", "headway_estimated", "synthetic"):
            with self.subTest(measurement_type=measurement_type):
                self.assertEqual(validate_measurement_type(measurement_type), measurement_type)
        for measurement_type in ("scheduled+measured", ("scheduled", "headway_estimated"), "live"):
            with self.subTest(measurement_type=measurement_type), self.assertRaises(ValidationError):
                validate_measurement_type(measurement_type)

    def test_empirical_reliability_is_unavailable_without_synthetic_values(self):
        result = EmpiricalReliabilityResult()
        self.assertEqual(result.status, "UNAVAILABLE")
        self.assertIsNone(result.value)
        self.assertIn("observed-delay or AVL", result.reason)
        with self.assertRaises(FrozenInstanceError):
            result.value = 92.0
        self.assertNotIn("empirical", calculate_journey_stability(_journey("LABEL")).label.lower())

    def test_composite_recommendations_delegate_to_phase6_scorer(self):
        journeys = (_journey("B"), _journey("A"))
        expected = JourneyScorer(PreferenceWeights(1, 0, 0, 0, 0)).rank(journeys)
        with patch("routify.analytics.reliability.JourneyScorer") as scorer_type:
            scorer_type.return_value.rank.return_value = expected
            result = rank_journey_recommendations(
                journeys, weights=PreferenceWeights(1, 0, 0, 0, 0), query_date=QUERY_DATE
            )
        self.assertEqual(result, expected)
        scorer_type.assert_called_once_with(
            PreferenceWeights(1, 0, 0, 0, 0), stability_parameters=None, walking_metric="distance"
        )
        scorer_type.return_value.rank.assert_called_once_with(
            journeys, timetables=(), query_date=QUERY_DATE, day_type="DAILY", period_type="ALL_DAY"
        )

    def test_composite_api_preserves_existing_weights_scores_and_determinism(self):
        journeys = (_journey("B"), _journey("A"))
        weights = PreferenceWeights(1, 0, 0, 0, 0)
        first = rank_journey_recommendations(journeys, weights=weights)
        second = rank_journey_recommendations(journeys, weights=weights)
        phase6 = JourneyScorer(weights).rank(journeys)
        self.assertEqual(first, second)
        self.assertEqual(first, phase6)
        self.assertEqual([item.ranking_position for item in first], [1, 2])
        self.assertEqual(first[0].normalized_weights, phase6[0].normalized_weights)
        self.assertEqual(first[0].metric_scores, phase6[0].metric_scores)

    def test_result_and_parameter_immutability(self):
        result = calculate_journey_stability(_journey("IMMUTABLE"))
        with self.assertRaises(FrozenInstanceError):
            result.score = 5.0
        with self.assertRaises(FrozenInstanceError):
            StabilityParameters().reference_headway_min = Decimal("3")


if __name__ == "__main__":
    unittest.main()
