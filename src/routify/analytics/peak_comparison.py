"""Deterministic, provenance-aware comparison of time-of-day cohorts.

The default windows are analyst-defined comparison cohorts, not published
operator peak periods. Values remain homogeneous by measurement type and unit.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Literal, cast

from routify.analytics.numpy_stats import MeasurementType, StatisticsResult, calculate_statistics
from routify.exceptions import ValidationError

AggregationGrain = Literal["stop_pair", "route", "corridor"]
Cohort = Literal["MORNING_PEAK", "OFF_PEAK", "EVENING_PEAK", "OUTSIDE_DEFINED_WINDOWS"]
BASELINE_COHORTS = ("OFF_PEAK",)
_TIME_RE = re.compile(r"^(\d{2,}):([0-5]\d):([0-5]\d)$")


def parse_service_time(value: object) -> int:
    """Parse an exact GTFS service-day time into seconds without 24h wrapping."""
    if not isinstance(value, str):
        raise ValidationError("service time must be an HH:MM:SS string.")
    match = _TIME_RE.fullmatch(value)
    if match is None:
        raise ValidationError("service time must use GTFS HH:MM:SS format.")
    hours, minutes, seconds = (int(part) for part in match.groups())
    return hours * 3600 + minutes * 60 + seconds


@dataclass(frozen=True, slots=True)
class TimeWindow:
    """A named half-open interval over GTFS service-day seconds."""

    name: str
    start: str
    end: str

    def __post_init__(self) -> None:
        if self.name not in ("MORNING_PEAK", "OFF_PEAK", "EVENING_PEAK"):
            raise ValidationError("window name must identify morning, off-peak, or evening cohort.")
        start = parse_service_time(self.start)
        end = parse_service_time(self.end)
        if start >= end:
            raise ValidationError("window start must be earlier than window end.")


DEFAULT_WINDOWS = (
    TimeWindow("MORNING_PEAK", "07:00:00", "11:00:00"),
    TimeWindow("OFF_PEAK", "11:00:00", "17:00:00"),
    TimeWindow("EVENING_PEAK", "17:00:00", "21:00:00"),
)


@dataclass(frozen=True, slots=True)
class Observation:
    """One classified measurement with explicit group identity and provenance."""

    service_time: str | None
    value: object
    group_id: str
    measurement_type: MeasurementType
    unit: str
    provenance: str | None = None


@dataclass(frozen=True, slots=True)
class CohortSummary:
    cohort: Cohort
    statistics: StatisticsResult
    provenance: tuple[str, ...]
    source_times: tuple[str | None, ...]


@dataclass(frozen=True, slots=True)
class CohortComparison:
    cohort: str
    baseline_cohort: str
    absolute_delta: float | None
    percentage_delta: float | None
    status: Literal["AVAILABLE", "UNAVAILABLE"]


@dataclass(frozen=True, slots=True)
class GroupComparison:
    grain: AggregationGrain
    group_id: str
    cohorts: tuple[CohortSummary, ...]
    comparisons: tuple[CohortComparison, ...]


@dataclass(frozen=True, slots=True)
class PeakComparisonResult:
    grain: AggregationGrain
    measurement_type: MeasurementType
    unit: str
    windows: tuple[TimeWindow, ...]
    groups: tuple[GroupComparison, ...]


def classify_service_time(service_time: str | None, windows: tuple[TimeWindow, ...] = DEFAULT_WINDOWS) -> Cohort:
    """Assign a service-day time to one half-open window, or outside."""
    _validate_windows(windows)
    if service_time is None:
        return "OUTSIDE_DEFINED_WINDOWS"
    second = parse_service_time(service_time)
    for window in windows:
        if parse_service_time(window.start) <= second < parse_service_time(window.end):
            return window.name  # type: ignore[return-value]
    return "OUTSIDE_DEFINED_WINDOWS"


def compare_peak_cohorts(
    observations: object,
    *,
    grain: AggregationGrain,
    measurement_type: MeasurementType,
    unit: str,
    windows: tuple[TimeWindow, ...] = DEFAULT_WINDOWS,
    baseline_cohort: str = "OFF_PEAK",
) -> PeakComparisonResult:
    """Summarize every cohort per supplied group and compare peak means to baseline.

    Each value series is sent to P07-T01 once per group/cohort. No group IDs are
    inferred, no records are pooled across groups, and outside-window values
    remain visible in their own cohort.
    """
    if grain not in ("stop_pair", "route", "corridor"):
        raise ValidationError("grain must be stop_pair, route, or corridor.")
    _validate_windows(windows)
    if baseline_cohort not in {window.name for window in windows}:
        raise ValidationError("baseline_cohort must name one configured comparison window.")
    if not isinstance(unit, str) or not unit.strip():
        raise ValidationError("unit must be a non-empty string.")
    try:
        supplied: tuple[Observation, ...] = tuple(observations)  # type: ignore[arg-type]
    except TypeError as exc:
        raise ValidationError("observations must be iterable.") from exc
    if any(not isinstance(item, Observation) for item in supplied):
        raise ValidationError("observations must contain Observation instances.")
    grouped: dict[str, dict[str, list[Observation]]] = {}
    for item in supplied:
        if not isinstance(item.group_id, str) or not item.group_id.strip():
            raise ValidationError("group_id must be a non-empty string.")
        if item.measurement_type != measurement_type or item.unit != unit:
            raise ValidationError("all observations must match the declared measurement_type and unit.")
        cohort = classify_service_time(item.service_time, windows)
        grouped.setdefault(item.group_id, {}).setdefault(cohort, []).append(item)

    names: tuple[Cohort, ...] = tuple(cast(Cohort, window.name) for window in windows) + ("OUTSIDE_DEFINED_WINDOWS",)
    result_groups: list[GroupComparison] = []
    for group_id in sorted(grouped):
        buckets = grouped[group_id]
        summaries: list[CohortSummary] = []
        for cohort in names:
            records = buckets.get(cohort, [])
            provenance = tuple(sorted({item.provenance for item in records if item.provenance is not None}))
            stats = calculate_statistics(
                (item.value for item in records),
                measurement_type=measurement_type,
                unit=unit,
                provenance="; ".join(provenance) if len(provenance) == 1 else None,
            )
            summaries.append(CohortSummary(cohort, stats, provenance, tuple(item.service_time for item in records)))  # type: ignore[arg-type]
        by_name = {summary.cohort: summary for summary in summaries}
        baseline_mean = by_name[cast(Cohort, baseline_cohort)].statistics.mean
        comparisons: list[CohortComparison] = []
        for window in windows:
            if window.name == baseline_cohort:
                continue
            peak_mean = by_name[cast(Cohort, window.name)].statistics.mean
            if peak_mean is None or baseline_mean is None:
                comparisons.append(CohortComparison(window.name, baseline_cohort, None, None, "UNAVAILABLE"))
            else:
                absolute = peak_mean - baseline_mean
                percentage = None if baseline_mean == 0 else absolute / abs(baseline_mean) * 100.0
                if not math.isfinite(absolute) or (percentage is not None and not math.isfinite(percentage)):
                    raise ValidationError("comparison outputs are outside the finite float range.")
                comparisons.append(CohortComparison(window.name, baseline_cohort, absolute, percentage, "AVAILABLE"))
        result_groups.append(GroupComparison(grain, group_id, tuple(summaries), tuple(comparisons)))
    return PeakComparisonResult(grain, measurement_type, unit, windows, tuple(result_groups))


def _validate_windows(windows: object) -> None:
    if not isinstance(windows, tuple) or not windows or any(not isinstance(item, TimeWindow) for item in windows):
        raise ValidationError("windows must be a non-empty tuple of TimeWindow values.")
    names: set[str] = set()
    intervals: list[tuple[int, int]] = []
    for window in windows:
        start, end = parse_service_time(window.start), parse_service_time(window.end)
        if window.name in names:
            raise ValidationError("window names must be unique.")
        names.add(window.name)
        intervals.append((start, end))
    intervals.sort()
    if any(current[0] < previous[1] for previous, current in zip(intervals, intervals[1:])):
        raise ValidationError("comparison windows must not overlap.")


__all__ = ["AggregationGrain", "Cohort", "TimeWindow", "DEFAULT_WINDOWS", "Observation", "CohortSummary", "CohortComparison", "GroupComparison", "PeakComparisonResult", "parse_service_time", "classify_service_time", "compare_peak_cohorts"]
