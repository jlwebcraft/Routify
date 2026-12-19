"""Deterministic, explainable journey scoring and recommendation ranking (P06-T04).

The five cost/benefit metrics are normalized across the supplied candidate set.
Duration, verified INR fare, walking distance (or duration), and transfers use
min-max cost normalization; stability uses min-max benefit normalization.
Equal values, including a single available candidate, score 100. A metric that
is unavailable for every candidate has no normalized score and is omitted from
the composite for every candidate. If a metric is available for some candidates
but missing/provisional for another, the latter receives score 0 for that metric
(a disclosed conservative penalty), while its raw value/status remains explicit.
Only strictly verified fares participate in fare normalization. Provisional fare
amounts remain visible but are never compared as verified fares.

Weights are accepted as exact Decimal-compatible inputs, retained as supplied,
and normalized at Decimal context precision. A candidate's composite is the
weighted mean over metrics that have at least one comparable value in the input
set. If no positively weighted metric is comparable, its composite is 0 with an
explanation. No mode identity contributes to score or tie-breaking.

Ranking uses Phase 5 ``MaxHeap`` in O(n log n) time and O(n) space for n
candidates; metric normalization and stability calculation take O(n*m + s),
where m=5 metrics and s is the total number of transit services inspected.
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from types import MappingProxyType
from typing import Literal

from routify.dsa import MaxHeap
from routify.engine.calculators import calculate_waiting_time_from_timetable
from routify.engine.graph import TransitEdge
from routify.engine.planner import JourneyPlan
from routify.exceptions import ValidationError
from routify.models._validation import validate_choice, validate_date
from routify.models.transport import DAY_TYPES, PERIOD_TYPES, Timetable
from routify.models.user import UserPreferences

_WEIGHT_FIELDS = ("duration", "cost", "walking", "transfers", "stability")


def _as_decimal(value: object, field_name: str, *, minimum: Decimal = Decimal("0")) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (Decimal, int, float)):
        raise ValidationError(f"{field_name} must be a finite numeric value; booleans are rejected.")
    try:
        numeric = value if isinstance(value, Decimal) else Decimal(str(value))
    except (ValueError, ArithmeticError) as exc:
        raise ValidationError(f"{field_name} must be a finite numeric value.") from exc
    if not numeric.is_finite() or numeric < minimum:
        raise ValidationError(f"{field_name} must be finite and >= {minimum}.")
    if not math.isfinite(float(numeric)):
        raise ValidationError(f"{field_name} is outside the supported finite numeric range.")
    return numeric


@dataclass(frozen=True)
class PreferenceWeights:
    """Immutable exact preference weights; equal defaults avoid modal preference.

    Input values are retained as ``Decimal`` without rounding. ``normalized``
    divides each exact input by the positive total at Decimal precision 28.
    """

    duration: Decimal | int | float = Decimal("0.2")
    cost: Decimal | int | float = Decimal("0.2")
    walking: Decimal | int | float = Decimal("0.2")
    transfers: Decimal | int | float = Decimal("0.2")
    stability: Decimal | int | float = Decimal("0.2")

    def __post_init__(self) -> None:
        for name in _WEIGHT_FIELDS:
            object.__setattr__(self, name, _as_decimal(getattr(self, name), f"{name} weight"))
        if sum((getattr(self, name) for name in _WEIGHT_FIELDS), Decimal("0")) <= 0:
            raise ValidationError("Preference weights must have a positive total.")

    @classmethod
    def from_user_preferences(cls, preferences: UserPreferences) -> PreferenceWeights:
        """Adapt the existing persisted preference model without requiring an account here."""
        if not isinstance(preferences, UserPreferences):
            raise ValidationError("preferences must be a UserPreferences instance.")
        return cls(
            duration=preferences.weight_duration,
            cost=preferences.weight_cost,
            walking=preferences.weight_walking,
            transfers=preferences.weight_transfers,
            stability=preferences.weight_stability,
        )

    @property
    def input_weights(self) -> Mapping[str, Decimal]:
        """Return an immutable view of the exact retained input weights."""
        return MappingProxyType({name: getattr(self, name) for name in _WEIGHT_FIELDS})

    @property
    def normalized(self) -> Mapping[str, Decimal]:
        """Return deterministic weights summing to one at Decimal precision 28."""
        total = sum((getattr(self, name) for name in _WEIGHT_FIELDS), Decimal("0"))
        with localcontext() as context:
            context.prec = 28
            return MappingProxyType({name: getattr(self, name) / total for name in _WEIGHT_FIELDS})


@dataclass(frozen=True)
class StabilityParameters:
    """Configurable assumptions for the heuristic stability indicator."""

    reference_headway_min: Decimal | int | float = 10.0
    fallback_headway_min: Decimal | int | float = 20.0
    transfer_penalty: Decimal | int | float = 10.0
    headway_penalty_per_min: Decimal | int | float = 1.0
    estimate_penalty: Decimal | int | float = 5.0

    def __post_init__(self) -> None:
        for name in (
            "reference_headway_min",
            "fallback_headway_min",
            "transfer_penalty",
            "headway_penalty_per_min",
            "estimate_penalty",
        ):
            minimum = Decimal("0") if name.endswith("penalty") or name == "headway_penalty_per_min" else Decimal("0.0000001")
            object.__setattr__(self, name, _as_decimal(getattr(self, name), name, minimum=minimum))


@dataclass(frozen=True)
class StabilityIndicator:
    """Inspectable heuristic stability result; never empirical reliability."""

    score: float
    transit_service_count: int
    available_headway_count: int
    effective_mean_headway_min: float | None
    estimated_missing_fraction: float
    stability_basis: str
    classification: str = "HEURISTIC_ESTIMATED"
    is_heuristic: bool = True

    @property
    def label(self) -> str:
        return "Heuristic Journey Stability Indicator (Estimated — Not Live Reliability)"


@dataclass(frozen=True)
class MetricScore:
    """Raw metric, normalized higher-is-better score, availability, and explanation."""

    metric: str
    raw_value: Decimal | float | int | None
    normalized_score: float | None
    availability: str
    units: str
    explanation: str


@dataclass(frozen=True)
class JourneyRecommendation:
    """Ranked view that references, but never mutates, the source JourneyPlan."""

    journey: JourneyPlan
    composite_score: float
    metric_scores: tuple[MetricScore, ...]
    stability: StabilityIndicator
    ranking_position: int
    normalized_weights: Mapping[str, Decimal]
    explanation: tuple[str, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "normalized_weights", MappingProxyType(dict(self.normalized_weights)))

    @property
    def metric_availability(self) -> Mapping[str, str]:
        return MappingProxyType({metric.metric: metric.availability for metric in self.metric_scores})

    def metric(self, name: str) -> MetricScore:
        for metric in self.metric_scores:
            if metric.metric == name:
                return metric
        raise KeyError(name)


@dataclass(frozen=True)
class _CandidateMetrics:
    journey: JourneyPlan
    raw: Mapping[str, Decimal | None]
    availability: Mapping[str, str]
    stability: StabilityIndicator


def _service_route_ids(journey: JourneyPlan) -> tuple[str, ...]:
    """Mirror planner service grouping: route changes create boardings; walks are ignored."""
    services: list[str] = []
    active_route: str | None = None
    for edge in journey.segments:
        if not isinstance(edge, TransitEdge):
            continue
        if edge.route_id != active_route:
            services.append(edge.route_id)
            active_route = edge.route_id
    return tuple(services)


def _select_timetable(
    route_id: str,
    timetables: tuple[Timetable, ...],
    *,
    query_date: date | None,
    day_type: str,
    period_type: str,
) -> Timetable | None:
    if query_date is None:
        return None
    matches = [
        item
        for item in timetables
        if item.route_id == route_id
        and item.is_effective_on(query_date)
        and item.day_type in (day_type, "DAILY")
        and item.period_type in (period_type, "ALL_DAY")
        and item.headway_minutes is not None
    ]
    if not matches:
        return None
    matches.sort(
        key=lambda item: (
            item.day_type == day_type,
            item.period_type == period_type,
            item.effective_from,
            item.timetable_id,
        ),
        reverse=True,
    )
    return matches[0]


def calculate_stability_indicator(
    journey: JourneyPlan,
    timetables: Iterable[Timetable] = (),
    *,
    query_date: date | None = None,
    day_type: str = "DAILY",
    period_type: str = "ALL_DAY",
    parameters: StabilityParameters | None = None,
) -> StabilityIndicator:
    """Calculate the documented heuristic from effective scheduled headways.

    Missing headways are excluded from the available-headway mean and included
    in the estimated/missing fraction. Timetable values tagged ``is_estimated``
    remain in the mean and also count in that fraction. With no transit services,
    headway exposure is inapplicable and score is 100 with an explicit basis.
    """
    if not isinstance(journey, JourneyPlan):
        raise ValidationError("journey must be a JourneyPlan instance.")
    if not isinstance(parameters, (StabilityParameters, type(None))):
        raise ValidationError("parameters must be StabilityParameters or None.")
    params = parameters or StabilityParameters()
    if query_date is not None:
        query_date = validate_date(query_date, "query_date", allow_none=False)
    day_type = validate_choice(day_type, "day_type", DAY_TYPES)
    period_type = validate_choice(period_type, "period_type", PERIOD_TYPES)
    timetable_items = tuple(timetables)
    if any(not isinstance(item, Timetable) for item in timetable_items):
        raise ValidationError("timetables must contain only Timetable instances.")

    route_ids = _service_route_ids(journey)
    transfer_count = journey.transfer_count
    if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
        raise ValidationError("journey transfer_count must be a non-negative integer.")
    service_count = len(route_ids)
    if service_count == 0:
        return StabilityIndicator(100.0, 0, 0, None, 0.0, "no_transit_services")

    headways: list[float] = []
    estimated_or_missing = 0
    for route_id in route_ids:
        timetable = _select_timetable(
            route_id,
            timetable_items,
            query_date=query_date,
            day_type=day_type,
            period_type=period_type,
        )
        if timetable is None:
            estimated_or_missing += 1
            continue
        wait_result = calculate_waiting_time_from_timetable(timetable)
        if wait_result.headway_minutes is None:
            estimated_or_missing += 1
            continue
        headways.append(wait_result.headway_minutes)
        if timetable.is_estimated:
            estimated_or_missing += 1

    available_count = len(headways)
    fraction = estimated_or_missing / service_count
    if not headways:
        effective_headway = float(params.fallback_headway_min)
        basis = "fallback_all_headways_missing"
    else:
        effective_headway = math.fsum(headways) / available_count
        if estimated_or_missing:
            basis = "available_headways_with_missing_or_estimated_values"
        else:
            basis = "scheduled_headways_available"

    raw_score = (
        100.0
        - float(params.transfer_penalty) * transfer_count
        - float(params.headway_penalty_per_min) * max(0.0, effective_headway - float(params.reference_headway_min))
        - float(params.estimate_penalty) * fraction
    )
    score = min(100.0, max(0.0, raw_score))
    return StabilityIndicator(
        score=score,
        transit_service_count=service_count,
        available_headway_count=available_count,
        effective_mean_headway_min=effective_headway,
        estimated_missing_fraction=fraction,
        stability_basis=basis,
    )


class JourneyScorer:
    """Normalize candidate metrics and rank deterministic journey recommendations."""

    def __init__(
        self,
        weights: PreferenceWeights | UserPreferences | None = None,
        *,
        stability_parameters: StabilityParameters | None = None,
        walking_metric: Literal["distance", "duration"] = "distance",
    ) -> None:
        self._weights = _coerce_weights(weights)
        self._stability_parameters = stability_parameters or StabilityParameters()
        if walking_metric not in ("distance", "duration"):
            raise ValidationError("walking_metric must be 'distance' or 'duration'.")
        self._walking_metric = walking_metric

    def rank(
        self,
        journeys: Iterable[JourneyPlan],
        *,
        weights: PreferenceWeights | UserPreferences | None = None,
        timetables: Iterable[Timetable] = (),
        query_date: date | None = None,
        day_type: str = "DAILY",
        period_type: str = "ALL_DAY",
    ) -> tuple[JourneyRecommendation, ...]:
        """Return recommendations ordered by descending score, then route identity.

        Candidate input is snapshotted and never mutated. Fare comparison is
        strict to VERIFIED INR results; provisional/unavailable fare criteria get
        an explicit conservative zero score only when verified comparison values
        exist among peers. When all fares are non-verified, cost is unavailable
        for the set and does not affect the composite.
        """
        candidates = tuple(journeys)
        if any(not isinstance(item, JourneyPlan) for item in candidates):
            raise ValidationError("journeys must contain only JourneyPlan instances.")
        if not candidates:
            return ()
        selected_weights = self._weights if weights is None else _coerce_weights(weights)
        normalized_weights = selected_weights.normalized
        timetable_items = tuple(timetables)
        if any(not isinstance(item, Timetable) for item in timetable_items):
            raise ValidationError("timetables must contain only Timetable instances.")
        if query_date is not None:
            query_date = validate_date(query_date, "query_date", allow_none=False)
        day_type = validate_choice(day_type, "day_type", DAY_TYPES)
        period_type = validate_choice(period_type, "period_type", PERIOD_TYPES)

        metrics = tuple(
            self._measure(
                journey,
                timetable_items,
                query_date=query_date,
                day_type=day_type,
                period_type=period_type,
            )
            for journey in candidates
        )
        metric_names = ("duration", "cost", "walking", "transfers", "stability")
        scores_by_candidate: list[dict[str, MetricScore]] = [dict() for _ in candidates]
        for metric_name in metric_names:
            entries = [item.raw[metric_name] for item in metrics]
            available_values = [value for value in entries if value is not None]
            if not available_values:
                for index, item in enumerate(metrics):
                    scores_by_candidate[index][metric_name] = MetricScore(
                        metric=metric_name,
                        raw_value=None,
                        normalized_score=None,
                        availability=item.availability[metric_name],
                        units=_metric_units(metric_name, self._walking_metric),
                        explanation="No comparable values are available for this metric in the candidate set.",
                    )
                continue
            low, high = min(available_values), max(available_values)
            is_stability = metric_name == "stability"
            for index, item in enumerate(metrics):
                value = item.raw[metric_name]
                if value is None:
                    score = 0.0
                    if metric_name == "cost" and item.availability[metric_name] == "AVAILABLE_PROVISIONAL_NOT_COMPARABLE":
                        explanation = (
                            "The provisional INR amount is retained but is not compared as verified; "
                            "this candidate receives the conservative worst-end score because verified peer fares exist."
                        )
                    else:
                        explanation = (
                            "Unavailable metric; conservatively scored at the worst end of this comparison "
                            "because comparable peer values exist."
                        )
                elif low == high or len(candidates) == 1:
                    score = 100.0
                    explanation = "All comparable candidate values are equal, or this is the only candidate."
                elif is_stability:
                    score = float((value - low) * Decimal("100") / (high - low))
                    explanation = "Higher stability is better; min-max benefit normalization across candidates."
                else:
                    score = float((high - value) * Decimal("100") / (high - low))
                    explanation = "Lower values are better; min-max cost normalization across candidates."
                scores_by_candidate[index][metric_name] = MetricScore(
                    metric=metric_name,
                    raw_value=value if value is not None else _raw_for_unavailable(metrics[index].journey, metric_name),
                    normalized_score=score,
                    availability=item.availability[metric_name],
                    units=_metric_units(metric_name, self._walking_metric),
                    explanation=explanation,
                )

        active_metrics = tuple(
            name for name in metric_names
            if normalized_weights[name] > 0
            and any(scores_by_candidate[index][name].normalized_score is not None for index in range(len(candidates)))
        )
        active_total = sum((normalized_weights[name] for name in active_metrics), Decimal("0"))
        if active_total > 0:
            composite_weights = MappingProxyType(
                {
                    name: normalized_weights[name] / active_total if name in active_metrics else Decimal("0")
                    for name in metric_names
                }
            )
        else:
            composite_weights = MappingProxyType({name: Decimal("0") for name in metric_names})
        composites: list[float] = []
        explanations: list[tuple[str, ...]] = []
        for index in range(len(candidates)):
            if active_total == 0:
                composites.append(0.0)
                explanations.append(("No positively weighted metric is comparable; composite score is 0.0.",))
                continue
            weighted = Decimal("0")
            for name in active_metrics:
                normalized_value = scores_by_candidate[index][name].normalized_score
                assert normalized_value is not None
                weighted += composite_weights[name] * Decimal(str(normalized_value))
            composite = min(100.0, max(0.0, float(weighted)))
            composites.append(composite)
            used = ", ".join(active_metrics)
            explanations.append((f"Weighted mean of normalized metrics ({used}); weights renormalized over comparable metrics.",))

        # Give lexicographically smaller route identities a larger heap tie key.
        identity_order = sorted(range(len(candidates)), key=lambda index: (candidates[index].route_identity, index))
        tie_key = {candidate_index: len(candidates) - position for position, candidate_index in enumerate(identity_order)}
        ranking_heap: MaxHeap[tuple[float, int, int]] = MaxHeap()
        for index, composite in enumerate(composites):
            ranking_heap.insert((composite, tie_key[index], index))
        ranked_indices: list[int] = []
        while not ranking_heap.is_empty():
            ranked_indices.append(ranking_heap.extract_max()[2])

        recommendations: list[JourneyRecommendation] = []
        for position, index in enumerate(ranked_indices, start=1):
            item = metrics[index]
            recommendations.append(
                JourneyRecommendation(
                    journey=item.journey,
                    composite_score=composites[index],
                    metric_scores=tuple(scores_by_candidate[index][name] for name in metric_names),
                    stability=item.stability,
                    ranking_position=position,
                    normalized_weights=composite_weights,
                    explanation=explanations[index],
                )
            )
        return tuple(recommendations)

    def _measure(
        self,
        journey: JourneyPlan,
        timetables: tuple[Timetable, ...],
        *,
        query_date: date | None,
        day_type: str,
        period_type: str,
    ) -> _CandidateMetrics:
        duration = _optional_metric(journey.total_duration_min, "total_duration_min")
        raw_fare: Decimal | None = None
        fare_availability = "UNAVAILABLE"
        if journey.fare_status == "VERIFIED" and journey.fare_amount_inr is not None and journey.fare_currency == "INR":
            raw_fare = _as_decimal(journey.fare_amount_inr, "fare_amount_inr")
            fare_availability = "AVAILABLE_VERIFIED"
        elif journey.fare_status == "PROVISIONAL" and journey.fare_amount_inr is not None:
            fare_availability = "AVAILABLE_PROVISIONAL_NOT_COMPARABLE"
            raw_fare = _as_decimal(journey.fare_amount_inr, "fare_amount_inr")
        elif journey.fare_status not in ("UNAVAILABLE", "VERIFIED", "PROVISIONAL"):
            raise ValidationError(f"Unsupported journey fare_status {journey.fare_status!r}.")

        walking_value = journey.walking_distance_m if self._walking_metric == "distance" else journey.walking_duration_min
        walking = _as_decimal(walking_value, f"walking_{self._walking_metric}")
        transfer_count = journey.transfer_count
        if isinstance(transfer_count, bool) or not isinstance(transfer_count, int) or transfer_count < 0:
            raise ValidationError("journey transfer_count must be a non-negative integer.")
        stability = calculate_stability_indicator(
            journey,
            timetables,
            query_date=query_date,
            day_type=day_type,
            period_type=period_type,
            parameters=self._stability_parameters,
        )
        stability_value = _as_decimal(stability.score, "stability score")
        raw: dict[str, Decimal | None] = {
            "duration": duration,
            "cost": raw_fare if fare_availability == "AVAILABLE_VERIFIED" else None,
            "walking": walking,
            "transfers": Decimal(transfer_count),
            "stability": stability_value,
        }
        availability = {
            "duration": "AVAILABLE" if duration is not None else "UNAVAILABLE_MISSING_DURATION",
            "cost": fare_availability,
            "walking": "AVAILABLE",
            "transfers": "AVAILABLE_EXACT",
            "stability": "AVAILABLE_HEURISTIC_ESTIMATED",
        }
        return _CandidateMetrics(journey, MappingProxyType(raw), MappingProxyType(availability), stability)


def _optional_metric(value: object, name: str) -> Decimal | None:
    if value is None:
        return None
    return _as_decimal(value, name)


def _raw_for_unavailable(journey: JourneyPlan, metric: str) -> Decimal | float | int | None:
    if metric == "duration":
        return journey.total_duration_min
    if metric == "cost":
        return journey.fare_amount_inr
    if metric == "walking":
        return journey.walking_distance_m
    if metric == "transfers":
        return journey.transfer_count
    if metric == "stability":
        return None
    return None


def _metric_units(metric: str, walking_metric: str) -> str:
    return {
        "duration": "minutes",
        "cost": "INR",
        "walking": "meters" if walking_metric == "distance" else "minutes",
        "transfers": "count",
        "stability": "index_0_100",
    }[metric]


def _coerce_weights(weights: PreferenceWeights | UserPreferences | None) -> PreferenceWeights:
    if weights is None:
        return PreferenceWeights()
    if isinstance(weights, PreferenceWeights):
        return weights
    if isinstance(weights, UserPreferences):
        return PreferenceWeights.from_user_preferences(weights)
    raise ValidationError("weights must be PreferenceWeights, UserPreferences, or None.")


__all__ = [
    "PreferenceWeights",
    "StabilityParameters",
    "StabilityIndicator",
    "MetricScore",
    "JourneyRecommendation",
    "JourneyScorer",
    "calculate_stability_indicator",
]
