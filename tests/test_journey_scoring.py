"""Mechanism-only, hand-calculated tests for journey scoring (P06-T04).

Synthetic journeys, fares, and headways here are scoring fixtures, not
representations of Ahmedabad routes, tariffs, or operating performance.
"""
from __future__ import annotations

import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.dsa import MaxHeap
from routify.engine.calculators import TransferCountResult
from routify.engine.graph import TransitEdge
from routify.engine.planner import JourneyPlan
from routify.engine.scoring import (
    JourneyScorer,
    PreferenceWeights,
    StabilityParameters,
    calculate_stability_indicator,
)
from routify.exceptions import ValidationError
from routify.models.transport import Timetable
from routify.models.user import UserPreferences

_DATE = date(2026, 6, 1)


def _journey(
    identity: str,
    *,
    duration: float | None = 20.0,
    fare: str | None = "10.00",
    fare_status: str = "VERIFIED",
    walking_m: float = 100.0,
    walking_min: float = 2.0,
    transfers: int = 0,
    service_count: int | None = None,
) -> JourneyPlan:
    """Build a small synthetic immutable JourneyPlan with the requested metrics."""
    count = service_count if service_count is not None else transfers + 1
    edges: list[TransitEdge] = []
    for index in range(count):
        route_id = f"{identity}_SERVICE_{index}"
        edges.append(
            TransitEdge(
                route_id=route_id,
                from_stop_id=f"{identity}_S{index}",
                to_stop_id=f"{identity}_S{index + 1}",
                mode_id="AMTS",
                direction="UP",
                source_direction="UP",
                from_sequence=1,
                to_sequence=2,
                duration_min=duration,
                distance_km=None,
                duration_basis="scheduled" if duration is not None else "unavailable",
                is_estimated=False,
                is_inferred_direction=False,
                data_origin="synthetic",
                source_record_id=f"SRC_{identity}",
            )
        )
    route_identity = tuple(edge.signature() for edge in edges)
    amount = None if fare is None else Decimal(fare)
    fare_availability = "VERIFIED" if fare_status == "VERIFIED" else fare_status
    return JourneyPlan(
        origin_stop_id=f"{identity}_S0",
        destination_stop_id=f"{identity}_S{count}",
        segments=tuple(edges),
        modes=("AMTS",) if count else (),
        route_ids=tuple(edge.route_id for edge in edges),
        route_identity=route_identity,
        walking_distance_m=walking_m,
        walking_duration_min=walking_min,
        in_vehicle_duration_min=duration,
        waiting_duration_min=0.0 if duration is not None else None,
        total_duration_min=duration,
        transfer_summary=TransferCountResult(
            transfer_count=transfers,
            transit_service_count=count,
            mode_change_count=None,
            mode_change_available=False,
            walk_segment_count=0,
        ),
        fare_results=(),
        fare_amount_inr=amount,
        fare_status=fare_availability,
        fare_currency="INR",
        is_estimated=False,
    )


def _timetable(route_id: str, headway: str | None, *, estimated: bool = False) -> Timetable:
    return Timetable(
        timetable_id=f"TT_{route_id}",
        route_id=route_id,
        day_type="DAILY",
        period_type="ALL_DAY",
        headway_minutes=None if headway is None else Decimal(headway),
        effective_from=_DATE,
        is_estimated=estimated,
        source_record_id=f"SRC_TT_{route_id}",
    )


def _tables(journey: JourneyPlan, headways: tuple[str | None, ...], *, estimated: bool = False) -> tuple[Timetable, ...]:
    return tuple(
        _timetable(route_id, headways[index], estimated=estimated)
        for index, route_id in enumerate(journey.route_ids)
    )


class TestPreferenceWeights(unittest.TestCase):
    def test_equal_defaults_and_deterministic_normalization(self):
        weights = PreferenceWeights()
        self.assertEqual(weights.input_weights["duration"], Decimal("0.2"))
        self.assertEqual(dict(weights.normalized), {name: Decimal("0.2") for name in (
            "duration", "cost", "walking", "transfers", "stability"
        )})
        self.assertEqual(weights.normalized, PreferenceWeights().normalized)

    def test_custom_weights_preserve_inputs_and_normalize(self):
        weights = PreferenceWeights(2, 3, Decimal("0"), 0, 0)
        self.assertEqual(weights.input_weights["duration"], Decimal("2"))
        self.assertEqual(weights.input_weights["cost"], Decimal("3"))
        self.assertEqual(weights.normalized["duration"], Decimal("0.4"))
        self.assertEqual(weights.normalized["cost"], Decimal("0.6"))
        self.assertEqual(sum(weights.normalized.values()), Decimal("1.0"))

    def test_existing_user_preferences_adapt_without_modification(self):
        existing = UserPreferences(user_id=1)
        adapted = PreferenceWeights.from_user_preferences(existing)
        self.assertEqual(adapted.duration, Decimal("0.300"))
        self.assertEqual(adapted.normalized["duration"], Decimal("0.300"))
        self.assertEqual(sum(adapted.normalized.values()), Decimal("1.000"))

    def test_negative_zero_total_boolean_nan_and_infinity_rejected(self):
        with self.assertRaises(ValidationError):
            PreferenceWeights(duration=-1)
        with self.assertRaises(ValidationError):
            PreferenceWeights(0, 0, 0, 0, 0)
        for value in (True, False, float("nan"), float("inf"), float("-inf")):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                PreferenceWeights(duration=value)
        with self.assertRaises(ValidationError):
            PreferenceWeights(stability=Decimal("NaN"))


class TestMetricNormalization(unittest.TestCase):
    def test_lower_duration_and_walking_burden_score_better(self):
        fast = _journey("FAST", duration=10, walking_m=200)
        slow = _journey("SLOW", duration=30, walking_m=50)
        duration_rank = JourneyScorer(PreferenceWeights(1, 0, 0, 0, 0)).rank([fast, slow])
        self.assertEqual(duration_rank[0].journey, fast)
        self.assertEqual(duration_rank[0].metric("duration").normalized_score, 100.0)
        self.assertEqual(duration_rank[1].metric("duration").normalized_score, 0.0)

        walk_rank = JourneyScorer(PreferenceWeights(0, 0, 1, 0, 0)).rank([fast, slow])
        self.assertEqual(walk_rank[0].journey, slow)
        self.assertEqual(walk_rank[0].metric("walking").normalized_score, 100.0)

    def test_walking_duration_can_be_selected(self):
        short = _journey("SHORT", walking_m=400, walking_min=4)
        long = _journey("LONG", walking_m=100, walking_min=10)
        scorer = JourneyScorer(PreferenceWeights(0, 0, 1, 0, 0), walking_metric="duration")
        ranked = scorer.rank([short, long])
        self.assertEqual(ranked[0].journey, short)
        self.assertEqual(ranked[0].metric("walking").units, "minutes")

    def test_fewer_transfers_scores_better(self):
        direct = _journey("DIRECT", transfers=0, service_count=1)
        changed = _journey("CHANGED", transfers=2, service_count=3)
        ranked = JourneyScorer(PreferenceWeights(0, 0, 0, 1, 0)).rank([changed, direct])
        self.assertEqual(ranked[0].journey, direct)
        self.assertEqual(ranked[0].metric("transfers").normalized_score, 100.0)

    def test_higher_stability_scores_better(self):
        stable = _journey("STABLE", transfers=0, service_count=1)
        unstable = _journey("UNSTABLE", transfers=1, service_count=2)
        ranked = JourneyScorer(PreferenceWeights(0, 0, 0, 0, 1)).rank(
            [unstable, stable],
            timetables=_tables(stable, ("10",)) + _tables(unstable, ("10", "10")),
            query_date=_DATE,
        )
        self.assertEqual(ranked[0].journey, stable)
        self.assertGreater(ranked[0].metric("stability").normalized_score or 0, ranked[1].metric("stability").normalized_score or 0)

    def test_identical_metrics_and_single_candidate_score_one_hundred(self):
        first, second = _journey("SAME_A"), _journey("SAME_B")
        ranked = JourneyScorer().rank([first, second])
        self.assertEqual(ranked[0].metric("duration").normalized_score, 100.0)
        self.assertEqual(ranked[1].metric("duration").normalized_score, 100.0)
        single = JourneyScorer().rank([first])[0]
        self.assertEqual(single.metric("duration").normalized_score, 100.0)
        self.assertEqual(single.composite_score, 100.0)

    def test_missing_duration_is_not_zero_and_receives_explicit_penalty(self):
        missing = _journey("MISSING_DURATION", duration=None)
        known = _journey("KNOWN_DURATION", duration=20)
        ranked = JourneyScorer(PreferenceWeights(1, 0, 0, 0, 0)).rank([missing, known])
        by_id = {item.journey.origin_stop_id: item for item in ranked}
        metric = by_id["MISSING_DURATION_S0"].metric("duration")
        self.assertIsNone(metric.raw_value)
        self.assertEqual(metric.availability, "UNAVAILABLE_MISSING_DURATION")
        self.assertEqual(metric.normalized_score, 0.0)

    def test_unavailable_and_provisional_fares_never_compare_as_verified(self):
        verified = _journey("VERIFIED", fare="12.00")
        unavailable = _journey("NO_FARE", fare=None, fare_status="UNAVAILABLE")
        provisional = _journey("PROVISIONAL", fare="1.00", fare_status="PROVISIONAL")
        weights = PreferenceWeights(0, 1, 0, 0, 0)
        ranked = JourneyScorer(weights).rank([verified, unavailable, provisional])
        by_id = {item.journey.origin_stop_id: item for item in ranked}
        no_fare_metric = by_id["NO_FARE_S0"].metric("cost")
        provisional_metric = by_id["PROVISIONAL_S0"].metric("cost")
        self.assertIsNone(no_fare_metric.raw_value)
        self.assertEqual(no_fare_metric.availability, "UNAVAILABLE")
        self.assertEqual(no_fare_metric.normalized_score, 0.0)
        self.assertEqual(provisional_metric.raw_value, Decimal("1.00"))
        self.assertEqual(provisional_metric.availability, "AVAILABLE_PROVISIONAL_NOT_COMPARABLE")
        self.assertEqual(provisional_metric.normalized_score, 0.0)
        self.assertIn("verified", provisional_metric.explanation.lower())

    def test_zero_metrics_normalize_without_division_errors(self):
        zero = _journey("ZERO", duration=0, fare="0", walking_m=0, transfers=0)
        positive = _journey("POSITIVE", duration=10, fare="5", walking_m=100, transfers=1)
        ranked = JourneyScorer(PreferenceWeights(1, 0, 0, 0, 0)).rank([positive, zero])
        self.assertEqual(ranked[0].journey, zero)
        self.assertEqual(ranked[0].metric("duration").normalized_score, 100.0)

    def test_all_candidates_missing_metric_is_unavailable_and_omitted(self):
        one = _journey("MISSING_ONE", duration=None)
        two = _journey("MISSING_TWO", duration=None)
        ranked = JourneyScorer(PreferenceWeights(1, 0, 0, 0, 0)).rank([one, two])
        for item in ranked:
            duration = item.metric("duration")
            self.assertIsNone(duration.normalized_score)
            self.assertIn("No comparable", duration.explanation)
            self.assertEqual(item.composite_score, 0.0)
            self.assertIn("No positively weighted metric", item.explanation[0])

    def test_all_missing_fares_do_not_affect_composite(self):
        one = _journey("FARE_NONE_A", fare=None, fare_status="UNAVAILABLE")
        two = _journey("FARE_NONE_B", fare="2.00", fare_status="PROVISIONAL")
        ranked = JourneyScorer(PreferenceWeights(0, 1, 0, 0, 0)).rank([one, two])
        self.assertTrue(all(item.metric("cost").normalized_score is None for item in ranked))
        self.assertTrue(all(item.composite_score == 0.0 for item in ranked))


class TestStabilityIndicator(unittest.TestCase):
    def test_all_available_headways_hand_calculation_and_classification(self):
        journey = _journey("AVAILABLE", transfers=1, service_count=2)
        result = calculate_stability_indicator(
            journey, _tables(journey, ("10", "20")), query_date=_DATE
        )
        # Mean H=(10+20)/2=15; 100 - 10*1 - (15-10) - 5*0 = 85.
        self.assertEqual(result.score, 85.0)
        self.assertEqual(result.transit_service_count, 2)
        self.assertEqual(result.available_headway_count, 2)
        self.assertEqual(result.effective_mean_headway_min, 15.0)
        self.assertEqual(result.estimated_missing_fraction, 0.0)
        self.assertEqual(result.stability_basis, "scheduled_headways_available")
        self.assertTrue(result.is_heuristic)
        self.assertEqual(result.classification, "HEURISTIC_ESTIMATED")
        self.assertIn("Not Live Reliability", result.label)

    def test_partially_missing_headways_exclude_missing_from_mean(self):
        journey = _journey("PARTIAL", transfers=1, service_count=2)
        result = calculate_stability_indicator(
            journey, _tables(journey, ("10", None)), query_date=_DATE
        )
        # H_eff=10; p_est=1/2; score=100-10-0-5(0.5)=87.5.
        self.assertEqual(result.score, 87.5)
        self.assertEqual(result.available_headway_count, 1)
        self.assertEqual(result.effective_mean_headway_min, 10.0)
        self.assertEqual(result.estimated_missing_fraction, 0.5)
        self.assertEqual(result.stability_basis, "available_headways_with_missing_or_estimated_values")

    def test_all_missing_uses_fallback_and_basis(self):
        journey = _journey("ALL_MISSING", transfers=1, service_count=2)
        result = calculate_stability_indicator(journey, query_date=_DATE)
        # H_eff=20 fallback; p_est=1; score=100-10-(20-10)-5=75.
        self.assertEqual(result.score, 75.0)
        self.assertEqual(result.available_headway_count, 0)
        self.assertEqual(result.effective_mean_headway_min, 20.0)
        self.assertEqual(result.estimated_missing_fraction, 1.0)
        self.assertEqual(result.stability_basis, "fallback_all_headways_missing")

    def test_no_transit_services_has_explicit_basis(self):
        journey = _journey("WALK_ONLY", service_count=0, transfers=0)
        result = calculate_stability_indicator(journey)
        self.assertEqual(result.score, 100.0)
        self.assertEqual(result.transit_service_count, 0)
        self.assertEqual(result.available_headway_count, 0)
        self.assertIsNone(result.effective_mean_headway_min)
        self.assertEqual(result.estimated_missing_fraction, 0.0)
        self.assertEqual(result.stability_basis, "no_transit_services")

    def test_multiple_headways_mean_and_transfer_difference(self):
        three = _journey("THREE", transfers=2, service_count=3)
        tables = _tables(three, ("10", "20", "30"))
        result = calculate_stability_indicator(three, tables, query_date=_DATE)
        # H_eff=20; two transfers; score=100-20-10=70.
        self.assertEqual(result.effective_mean_headway_min, 20.0)
        self.assertEqual(result.score, 70.0)
        no_transfer = _journey("NO_TRANSFER", transfers=0, service_count=1)
        with_transfer = _journey("WITH_TRANSFER", transfers=2, service_count=3)
        self.assertGreater(
            calculate_stability_indicator(no_transfer).score,
            calculate_stability_indicator(with_transfer).score,
        )

    def test_estimated_available_headway_contributes_mean_and_fraction(self):
        journey = _journey("ESTIMATED_HW", service_count=2, transfers=1)
        result = calculate_stability_indicator(
            journey,
            _tables(journey, ("10", "20"), estimated=True),
            query_date=_DATE,
        )
        self.assertEqual(result.effective_mean_headway_min, 15.0)
        self.assertEqual(result.estimated_missing_fraction, 1.0)
        self.assertEqual(result.stability_basis, "available_headways_with_missing_or_estimated_values")
        # 100 - 10 transfer - 5 headway - 5 estimated fraction = 80.
        self.assertEqual(result.score, 80.0)

    def test_clipping_at_zero_and_one_hundred(self):
        high = _journey("CLIP_HIGH", transfers=0, service_count=1)
        high_result = calculate_stability_indicator(
            high,
            _tables(high, ("10",)),
            query_date=_DATE,
            parameters=StabilityParameters(reference_headway_min=20),
        )
        self.assertEqual(high_result.score, 100.0)
        low = _journey("CLIP_LOW", transfers=20, service_count=21)
        low_result = calculate_stability_indicator(low)
        self.assertEqual(low_result.score, 0.0)

    def test_effective_date_and_period_selection_is_respected(self):
        journey = _journey("TIMETABLE_SELECTION")
        route_id = journey.route_ids[0]
        inactive = Timetable(
            timetable_id="OLD", route_id=route_id, day_type="DAILY", period_type="ALL_DAY",
            headway_minutes=Decimal("100"), effective_from=date(2020, 1, 1),
            effective_to=date(2020, 12, 31), source_record_id="SRC_OLD",
        )
        active = _timetable(route_id, "10")
        result = calculate_stability_indicator(journey, [inactive, active], query_date=_DATE)
        self.assertEqual(result.effective_mean_headway_min, 10.0)


class TestJourneyRanking(unittest.TestCase):
    def setUp(self):
        self.fast_costly = _journey("FAST_COSTLY", duration=10, fare="20", walking_m=100, transfers=1, service_count=2)
        self.slow_cheap = _journey("SLOW_CHEAP", duration=20, fare="10", walking_m=100, transfers=0, service_count=1)
        self.timetables = (
            *_tables(self.fast_costly, ("10", "10")),
            *_tables(self.slow_cheap, ("10",)),
        )

    def test_duration_focused_preference(self):
        ranked = JourneyScorer(PreferenceWeights(1, 0, 0, 0, 0)).rank([self.slow_cheap, self.fast_costly])
        self.assertEqual(ranked[0].journey, self.fast_costly)

    def test_cost_focused_preference(self):
        ranked = JourneyScorer(PreferenceWeights(0, 1, 0, 0, 0)).rank([self.fast_costly, self.slow_cheap])
        self.assertEqual(ranked[0].journey, self.slow_cheap)

    def test_transfer_focused_preference(self):
        ranked = JourneyScorer(PreferenceWeights(0, 0, 0, 1, 0)).rank([self.fast_costly, self.slow_cheap])
        self.assertEqual(ranked[0].journey, self.slow_cheap)

    def test_stability_focused_preference(self):
        ranked = JourneyScorer(PreferenceWeights(0, 0, 0, 0, 1)).rank(
            [self.fast_costly, self.slow_cheap], timetables=self.timetables, query_date=_DATE
        )
        self.assertEqual(ranked[0].journey, self.slow_cheap)

    def test_custom_weight_sensitivity_flips_recommendation(self):
        duration_first = JourneyScorer(PreferenceWeights(9, 1, 0, 0, 0)).rank([self.fast_costly, self.slow_cheap])
        cost_first = JourneyScorer(PreferenceWeights(1, 9, 0, 0, 0)).rank([self.fast_costly, self.slow_cheap])
        self.assertEqual(duration_first[0].journey, self.fast_costly)
        self.assertEqual(cost_first[0].journey, self.slow_cheap)

    def test_deterministic_tie_break_by_identity_and_repeatability(self):
        later = _journey("Z_ROUTE")
        earlier = _journey("A_ROUTE")
        first = JourneyScorer().rank([later, earlier])
        second = JourneyScorer().rank([later, earlier])
        self.assertEqual(first, second)
        self.assertEqual(first[0].journey, earlier)
        self.assertEqual([item.ranking_position for item in first], [1, 2])

    def test_maxheap_is_used_for_ranking(self):
        insertions: list[object] = []
        extractions: list[object] = []

        class RecordingMaxHeap(MaxHeap):
            def insert(self, item):
                insertions.append(item)
                super().insert(item)

            def extract_max(self):
                item = super().extract_max()
                extractions.append(item)
                return item

        with patch("routify.engine.scoring.MaxHeap", RecordingMaxHeap):
            ranked = JourneyScorer().rank([self.fast_costly, self.slow_cheap])
        self.assertEqual(len(ranked), 2)
        self.assertEqual(len(insertions), 2)
        self.assertEqual(len(extractions), 2)

    def test_source_journeys_are_not_mutated(self):
        journeys = (self.fast_costly, self.slow_cheap)
        before = tuple((item.route_identity, item.total_duration_min, item.fare_amount_inr) for item in journeys)
        JourneyScorer().rank(journeys, timetables=self.timetables, query_date=_DATE)
        after = tuple((item.route_identity, item.total_duration_min, item.fare_amount_inr) for item in journeys)
        self.assertEqual(after, before)

    def test_explanation_and_metric_availability_are_returned(self):
        recommendation = JourneyScorer().rank(
            [self.fast_costly], timetables=self.timetables, query_date=_DATE
        )[0]
        self.assertEqual(recommendation.metric_availability["cost"], "AVAILABLE_VERIFIED")
        self.assertEqual(recommendation.metric_availability["stability"], "AVAILABLE_HEURISTIC_ESTIMATED")
        self.assertTrue(recommendation.explanation)
        self.assertEqual(recommendation.metric("cost").raw_value, Decimal("20"))

    def test_invalid_inputs_rejected_and_empty_input_returns_empty(self):
        with self.assertRaises(ValidationError):
            JourneyScorer(walking_metric="mode")
        with self.assertRaises(ValidationError):
            JourneyScorer().rank([object()])
        with self.assertRaises(ValidationError):
            JourneyScorer().rank([self.fast_costly], timetables=[object()])
        self.assertEqual(JourneyScorer().rank([]), ())


if __name__ == "__main__":
    unittest.main()
