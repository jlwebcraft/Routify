"""Deterministic, non-destructive what-if scenarios for transit analytics.

Scenario outputs are labeled ``SCENARIO`` independently of measurement type.
Headway changes create copied timetable inputs; walking-radius changes only
reclassify geographic candidates; preference presets delegate to Phase 6 scoring.
No scenario writes to storage, creates pedestrian edges, or invents observations.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from decimal import Decimal
from types import MappingProxyType
from typing import Literal, Mapping

from routify.analytics.reliability import rank_journey_recommendations
from routify.engine.calculators import calculate_waiting_time
from routify.engine.directory import NearbyConnectionsResult, StopDirectory
from routify.engine.planner import JourneyPlan
from routify.engine.scoring import JourneyRecommendation, PreferenceWeights
from routify.exceptions import ValidationError
from routify.models.transport import Timetable

ScenarioKind = Literal["HEADWAY_REDUCTION", "WALKING_RADIUS", "PREFERENCE_PROFILE"]
PreferenceProfile = Literal["FASTEST", "LOW_COST", "MIN_TRANSFER", "BALANCED"]

_PROFILE_WEIGHTS: Mapping[str, PreferenceWeights] = MappingProxyType({
    "FASTEST": PreferenceWeights(1, 0, 0, 0, 0),
    "LOW_COST": PreferenceWeights(0, 1, 0, 0, 0),
    "MIN_TRANSFER": PreferenceWeights(0, 0, 0, 1, 0),
    "BALANCED": PreferenceWeights(),
})


def _scenario_id(kind: str, parameters: Mapping[str, object], provenance: tuple[str, ...]) -> str:
    payload = json.dumps(
        {"kind": kind, "parameters": dict(parameters), "provenance": provenance},
        sort_keys=True, separators=(",", ":"), default=str,
    ).encode("utf-8")
    return "SCN-" + hashlib.sha256(payload).hexdigest()[:20]


@dataclass(frozen=True)
class ScenarioMetadata:
    """Stable scenario identity, inputs, assumptions, and availability."""

    scenario_id: str
    kind: ScenarioKind
    classification: str
    baseline_reference: str
    changed_parameters: Mapping[str, object]
    unchanged_parameters: Mapping[str, object]
    input_provenance: tuple[str, ...]
    assumptions: tuple[str, ...]
    metric_availability: Mapping[str, str]
    comparable_to_baseline: bool

    def __post_init__(self) -> None:
        object.__setattr__(self, "changed_parameters", MappingProxyType(dict(self.changed_parameters)))
        object.__setattr__(self, "unchanged_parameters", MappingProxyType(dict(self.unchanged_parameters)))
        object.__setattr__(self, "metric_availability", MappingProxyType(dict(self.metric_availability)))


@dataclass(frozen=True)
class HeadwayScenarioResult:
    metadata: ScenarioMetadata
    baseline_timetables: tuple[Timetable, ...]
    scenario_timetables: tuple[Timetable, ...]
    expected_wait_minutes: Mapping[str, float | None]
    baseline_expected_wait_minutes: Mapping[str, float | None]

    def __post_init__(self) -> None:
        object.__setattr__(self, "expected_wait_minutes", MappingProxyType(dict(self.expected_wait_minutes)))
        object.__setattr__(self, "baseline_expected_wait_minutes", MappingProxyType(dict(self.baseline_expected_wait_minutes)))


@dataclass(frozen=True)
class RadiusScenarioResult:
    metadata: ScenarioMetadata
    baseline: NearbyConnectionsResult
    scenario: NearbyConnectionsResult


@dataclass(frozen=True)
class PreferenceScenarioResult:
    metadata: ScenarioMetadata
    recommendations: tuple[JourneyRecommendation, ...]
    profile: PreferenceProfile


@dataclass(frozen=True)
class MetricDelta:
    metric: str
    baseline_value: Decimal | float | int | None
    scenario_value: Decimal | float | int | None
    absolute_delta: float | None
    percentage_delta: float | None
    status: str


def compare_metric_values(
    baseline: Mapping[str, Decimal | float | int | None],
    scenario: Mapping[str, Decimal | float | int | None],
) -> tuple[MetricDelta, ...]:
    """Compare only present values; unavailable and zero-denominator semantics stay explicit."""
    if set(baseline) != set(scenario):
        raise ValidationError("baseline and scenario must have identical metric names.")
    results = []
    for name in sorted(baseline):
        first, second = baseline[name], scenario[name]
        if first is None or second is None:
            results.append(MetricDelta(name, first, second, None, None, "UNAVAILABLE"))
            continue
        delta = float(second) - float(first)
        percentage = None if float(first) == 0 else delta / float(first) * 100
        results.append(MetricDelta(name, first, second, delta, percentage, "AVAILABLE"))
    return tuple(results)


class WhatIfSimulator:
    """Build deterministic scenario inputs/results without mutating source objects."""

    @staticmethod
    def reduce_headways(
        timetables: tuple[Timetable, ...] | list[Timetable],
        reduction_pct: Decimal | int | float,
        *,
        baseline_reference: str = "caller_supplied_timetables",
    ) -> HeadwayScenarioResult:
        items = tuple(timetables)
        if not items or any(not isinstance(item, Timetable) for item in items):
            raise ValidationError("timetables must be a non-empty collection of Timetable instances.")
        if isinstance(reduction_pct, bool) or not isinstance(reduction_pct, (Decimal, int, float)):
            raise ValidationError("reduction_pct must be a finite numeric value in [0, 100).")
        try:
            reduction = Decimal(str(reduction_pct))
        except Exception as exc:
            raise ValidationError("reduction_pct must be finite and in [0, 100).") from exc
        if not reduction.is_finite() or reduction < 0 or reduction >= 100:
            raise ValidationError("reduction_pct must be finite and in [0, 100).")
        factor = Decimal("1") - reduction / Decimal("100")
        adjusted = []
        baseline_wait = {}
        scenario_wait = {}
        for item in items:
            baseline_wait[item.timetable_id] = calculate_waiting_time(
                item.headway_minutes, is_estimated=item.is_estimated, source_record_id=item.source_record_id
            ).expected_wait_minutes
            headway = None if item.headway_minutes is None else item.headway_minutes * factor
            if headway is not None and headway < Decimal("1.00"):
                raise ValidationError(f"reduced headway for {item.timetable_id!r} falls below the supported 1-minute minimum.")
            adjusted_item = replace(item, headway_minutes=headway)
            adjusted.append(adjusted_item)
            scenario_wait[item.timetable_id] = calculate_waiting_time(
                headway, is_estimated=item.is_estimated, source_record_id=item.source_record_id
            ).expected_wait_minutes
        provenance = tuple(sorted({item.source_record_id for item in items}))
        params = {"reduction_pct": str(reduction)}
        metadata = ScenarioMetadata(
            _scenario_id("HEADWAY_REDUCTION", params, provenance), "HEADWAY_REDUCTION", "SCENARIO",
            baseline_reference, params,
            {"day_type": tuple(item.day_type for item in items), "period_type": tuple(item.period_type for item in items)},
            provenance,
            ("Headways are adjusted proportionally as an explicit what-if input.", "Scheduled versus estimated status and source record IDs are retained."),
            {"headway_minutes": "AVAILABLE" if any(item.headway_minutes is not None for item in adjusted) else "UNAVAILABLE",
             "expected_wait_minutes": "AVAILABLE" if any(value is not None for value in scenario_wait.values()) else "UNAVAILABLE"},
            True,
        )
        return HeadwayScenarioResult(metadata, items, tuple(adjusted), scenario_wait, baseline_wait)

    @staticmethod
    def walking_radius(
        directory: StopDirectory,
        stop_id: str,
        *,
        baseline_radius_m: float = 500.0,
        scenario_radius_m: float,
        baseline_reference: str = "caller_supplied_stop_directory",
    ) -> RadiusScenarioResult:
        if not isinstance(directory, StopDirectory):
            raise ValidationError("directory must be a StopDirectory instance.")
        baseline = directory.find_nearby_connections(stop_id, radius_m=baseline_radius_m)
        scenario = directory.find_nearby_connections(stop_id, radius_m=scenario_radius_m)
        params = {"baseline_radius_m": baseline.radius_m, "scenario_radius_m": scenario.radius_m}
        provenance = tuple(sorted({baseline.origin_stop.source_record_id} | {c.nearby_stop.source_record_id for c in baseline.candidates + scenario.candidates}))
        metadata = ScenarioMetadata(
            _scenario_id("WALKING_RADIUS", params, provenance), "WALKING_RADIUS", "SCENARIO",
            baseline_reference, {"radius_m": scenario.radius_m}, {"distance_method": scenario.distance_method},
            provenance,
            ("Radius changes geographic candidate eligibility only.", "Candidates are not verified pedestrian connections and no graph edges are created."),
            {"nearby_candidates": "AVAILABLE" if scenario.status == "AVAILABLE" else "UNAVAILABLE_MISSING_ORIGIN_COORDINATES"},
            baseline.status == scenario.status == "AVAILABLE",
        )
        return RadiusScenarioResult(metadata, baseline, scenario)

    @staticmethod
    def preference_profile(
        journeys: tuple[JourneyPlan, ...] | list[JourneyPlan],
        profile: PreferenceProfile,
        *,
        timetables: tuple[Timetable, ...] | list[Timetable] = (),
        baseline_reference: str = "caller_supplied_journeys",
    ) -> PreferenceScenarioResult:
        if profile not in _PROFILE_WEIGHTS:
            raise ValidationError("profile must be FASTEST, LOW_COST, MIN_TRANSFER, or BALANCED.")
        items = tuple(journeys)
        if not items or any(not isinstance(item, JourneyPlan) for item in items):
            raise ValidationError("journeys must be a non-empty collection of JourneyPlan instances.")
        recommendations = rank_journey_recommendations(items, weights=_PROFILE_WEIGHTS[profile], timetables=timetables)
        provenance = tuple(sorted({edge.source_record_id for journey in items for edge in journey.segments}))
        params = {"profile": profile, "weights": {key: str(value) for key, value in _PROFILE_WEIGHTS[profile].input_weights.items()}}
        metadata = ScenarioMetadata(
            _scenario_id("PREFERENCE_PROFILE", params, provenance), "PREFERENCE_PROFILE", "SCENARIO",
            baseline_reference, {"profile": profile}, {"candidate_count": len(items)}, provenance,
            ("Phase 6 JourneyScorer owns normalization and composite scoring.", "Ranking changes do not alter journey plans."),
            {"ranking": "AVAILABLE" if recommendations else "UNAVAILABLE"}, True,
        )
        return PreferenceScenarioResult(metadata, recommendations, profile)


__all__ = [
    "ScenarioKind", "PreferenceProfile", "ScenarioMetadata", "HeadwayScenarioResult",
    "RadiusScenarioResult", "PreferenceScenarioResult", "MetricDelta", "compare_metric_values", "WhatIfSimulator",
]
