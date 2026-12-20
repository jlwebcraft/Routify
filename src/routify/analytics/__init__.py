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
from routify.analytics.expenditure import (
    CommutingConfiguration,
    DiscountMetadata,
    ExpenditureResult,
    FareComponent,
    FareStatus,
    calculate_commuting_expenditure,
)
from routify.analytics.simulator import (
    HeadwayScenarioResult,
    MetricDelta,
    PreferenceScenarioResult,
    RadiusScenarioResult,
    ScenarioMetadata,
    WhatIfSimulator,
    compare_metric_values,
)
from routify.analytics.reliability import (
    EmpiricalReliabilityResult,
    calculate_journey_stability,
    rank_journey_recommendations,
    validate_measurement_type,
)

__all__ = [
    "MEASUREMENT_TYPES", "StatisticsResult", "calculate_statistics",
    "DEFAULT_WINDOWS", "CohortComparison", "CohortSummary", "GroupComparison",
    "Observation", "PeakComparisonResult", "TimeWindow", "classify_service_time",
    "compare_peak_cohorts", "parse_service_time",
    "CommutingConfiguration", "DiscountMetadata", "ExpenditureResult",
    "FareComponent", "FareStatus", "calculate_commuting_expenditure",
    "EmpiricalReliabilityResult", "calculate_journey_stability",
    "rank_journey_recommendations", "validate_measurement_type",
    "HeadwayScenarioResult", "MetricDelta", "PreferenceScenarioResult",
    "RadiusScenarioResult", "ScenarioMetadata", "WhatIfSimulator", "compare_metric_values",
]
