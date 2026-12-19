"""Deterministic statistical analytics for Routify."""

from routify.analytics.numpy_stats import (
    MEASUREMENT_TYPES,
    StatisticsResult,
    calculate_statistics,
)
from routify.analytics.peak_comparison import (
    DEFAULT_WINDOWS,
    CohortComparison,
    CohortSummary,
    GroupComparison,
    Observation,
    PeakComparisonResult,
    TimeWindow,
    classify_service_time,
    compare_peak_cohorts,
    parse_service_time,
)

__all__ = [
    "MEASUREMENT_TYPES", "StatisticsResult", "calculate_statistics",
    "DEFAULT_WINDOWS", "CohortComparison", "CohortSummary", "GroupComparison",
    "Observation", "PeakComparisonResult", "TimeWindow", "classify_service_time",
    "compare_peak_cohorts", "parse_service_time",
]
