"""Analytics-facing delegation to Phase 6 journey stability and scoring.

Heuristic stability is not empirical reliability. Phase 6 remains the sole
owner of its heuristic formula and composite recommendation scoring.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal

from routify.analytics.numpy_stats import MEASUREMENT_TYPES
from routify.engine.planner import JourneyPlan
from routify.engine.scoring import (
    JourneyRecommendation,
    JourneyScorer,
    PreferenceWeights,
    StabilityIndicator,
    StabilityParameters,
    calculate_stability_indicator,
)
from routify.exceptions import ValidationError
from routify.models.transport import Timetable
from routify.models.user import UserPreferences


@dataclass(frozen=True)
class EmpiricalReliabilityResult:
    """Explicitly unavailable empirical reliability; no observations are fabricated."""

    status: Literal["UNAVAILABLE"] = "UNAVAILABLE"
    value: None = None
    reason: str = (
        "Verified historical observed-delay or AVL observations are unavailable; "
        "scheduled and heuristic data cannot establish empirical reliability."
    )


def calculate_journey_stability(
    journey: JourneyPlan,
    timetables: Iterable[Timetable] = (),
    *,
    query_date: date | None = None,
    day_type: str = "DAILY",
    period_type: str = "ALL_DAY",
    parameters: StabilityParameters | None = None,
) -> StabilityIndicator:
    """Delegate unchanged to the authoritative Phase 6 heuristic implementation."""
    return calculate_stability_indicator(
        journey,
        timetables,
        query_date=query_date,
        day_type=day_type,
        period_type=period_type,
        parameters=parameters,
    )


def rank_journey_recommendations(
    journeys: Iterable[JourneyPlan],
    *,
    weights: PreferenceWeights | UserPreferences | None = None,
    timetables: Iterable[Timetable] = (),
    query_date: date | None = None,
    day_type: str = "DAILY",
    period_type: str = "ALL_DAY",
    stability_parameters: StabilityParameters | None = None,
    walking_metric: Literal["distance", "duration"] = "distance",
) -> tuple[JourneyRecommendation, ...]:
    """Delegate composite normalization and ranking to the Phase 6 scorer."""
    return JourneyScorer(
        weights,
        stability_parameters=stability_parameters,
        walking_metric=walking_metric,
    ).rank(
        journeys,
        timetables=timetables,
        query_date=query_date,
        day_type=day_type,
        period_type=period_type,
    )


def validate_measurement_type(measurement_type: str) -> str:
    """Validate a caller's series label without combining component bases."""
    if measurement_type not in MEASUREMENT_TYPES:
        raise ValidationError(
            "measurement_type must be one of measured, scheduled, "
            "headway_estimated, or synthetic."
        )
    return measurement_type


__all__ = [
    "EmpiricalReliabilityResult",
    "calculate_journey_stability",
    "rank_journey_recommendations",
    "validate_measurement_type",
]
