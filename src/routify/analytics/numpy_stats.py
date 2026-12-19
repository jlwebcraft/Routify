"""NumPy-backed descriptive statistics for homogeneous Routify measurements.

Missing ``None`` values and NaN observations are counted separately. NaN is
excluded from calculations; invalid numeric values and infinities are rejected.
Empty valid input is represented by an immutable unavailable result.
"""
from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from numbers import Real
from typing import Literal

import numpy as np

from routify.exceptions import ValidationError

MeasurementType = Literal["measured", "scheduled", "headway_estimated", "synthetic"]
MEASUREMENT_TYPES: tuple[MeasurementType, ...] = (
    "measured",
    "scheduled",
    "headway_estimated",
    "synthetic",
)
StatisticsStatus = Literal["AVAILABLE", "UNAVAILABLE"]


@dataclass(frozen=True, slots=True)
class StatisticsResult:
    """Immutable statistics and input accounting for one homogeneous series.

    ``provenance`` is copied verbatim from the caller and is ``None`` when the
    caller supplied no provenance. Statistical values are all ``None`` when
    ``status`` is ``"UNAVAILABLE"``; zero is never used as a missing result.
    """

    status: StatisticsStatus
    measurement_type: MeasurementType
    unit: str
    provenance: str | None
    input_count: int
    valid_count: int
    missing_count: int
    excluded_nan_count: int
    mean: float | None
    median: float | None
    standard_deviation: float | None
    p25: float | None
    p50: float | None
    p75: float | None
    p90: float | None
    p95: float | None

    def is_available(self) -> bool:
        """Return whether the result contains calculated statistics."""
        return self.status == "AVAILABLE"


def calculate_statistics(
    values: Iterable[object],
    *,
    measurement_type: MeasurementType,
    unit: str,
    provenance: str | None = None,
    measurement_types: Iterable[MeasurementType] | None = None,
) -> StatisticsResult:
    """Calculate mean, median, sample standard deviation, and fixed percentiles.

    The series must have one explicitly declared Routify measurement type and
    unit. Pass provenance only when known; the function never derives or
    fabricates source metadata. ``None`` entries count as missing. NaN entries
    are counted and excluded. An empty iterable or one with no valid numeric
    observations returns an unavailable result. When per-observation
    ``measurement_types`` are supplied, they must match the series type one for
    one; this allows tagged input to be checked for accidental mixed series.

    Raises:
        ValidationError: If metadata or any non-missing, non-NaN observation
            is invalid, non-finite, or outside the supported finite float range.
    """
    _validate_metadata(measurement_type, unit, provenance)
    try:
        supplied = tuple(values)
    except TypeError as exc:
        raise ValidationError("values must be an iterable of numeric observations.") from exc
    if measurement_types is not None:
        try:
            supplied_types = tuple(measurement_types)
        except TypeError as exc:
            raise ValidationError("measurement_types must be an iterable of measurement types.") from exc
        if len(supplied_types) != len(supplied):
            raise ValidationError("measurement_types must contain one type for every supplied observation.")
        if any(not isinstance(item, str) or item not in MEASUREMENT_TYPES for item in supplied_types):
            raise ValidationError(f"measurement_types entries must be one of {MEASUREMENT_TYPES}.")
        if any(item != measurement_type for item in supplied_types):
            raise ValidationError("all observations must have the declared homogeneous measurement_type.")

    numeric_values: list[float] = []
    missing_count = 0
    excluded_nan_count = 0
    for index, value in enumerate(supplied):
        if value is None:
            missing_count += 1
            continue
        if isinstance(value, bool) or not isinstance(value, (Real, Decimal)):
            raise ValidationError(
                f"values[{index}] must be a real numeric value, None, or NaN; got {type(value).__name__}."
            )
        try:
            numeric_value = float(value)
        except (OverflowError, TypeError, ValueError) as exc:
            raise ValidationError(f"values[{index}] cannot be represented as a finite float.") from exc
        if math.isnan(numeric_value):
            excluded_nan_count += 1
            continue
        if not math.isfinite(numeric_value):
            raise ValidationError(f"values[{index}] must be finite; infinity is not allowed.")
        numeric_values.append(numeric_value)

    if not numeric_values:
        return _unavailable_result(
            measurement_type=measurement_type,
            unit=unit,
            provenance=provenance,
            input_count=len(supplied),
            missing_count=missing_count,
            excluded_nan_count=excluded_nan_count,
        )

    array = np.asarray(numeric_values, dtype=np.float64)
    # Scaling keeps NumPy's intermediate sum/squared-difference calculations
    # finite for large, individually finite values. Any unrepresentable final
    # statistic is rejected by the output invariant below.
    scale = float(np.max(np.abs(array)))
    scaled = array if scale == 0.0 else array / scale
    ddof = 1 if len(numeric_values) > 1 else 0
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        mean = float(np.mean(scaled) * (scale if scale != 0.0 else 1.0))
        median = float(np.median(scaled) * (scale if scale != 0.0 else 1.0))
        standard_deviation = float(np.std(scaled, ddof=ddof) * (scale if scale != 0.0 else 1.0))
        percentiles = np.percentile(
            scaled,
            (25, 50, 75, 90, 95),
            method="linear",
        ) * (scale if scale != 0.0 else 1.0)

    results = (mean, median, standard_deviation, *(float(value) for value in percentiles))
    if not all(math.isfinite(value) for value in results):
        raise ValidationError("statistics are outside the supported finite float range.")

    return StatisticsResult(
        status="AVAILABLE",
        measurement_type=measurement_type,
        unit=unit,
        provenance=provenance,
        input_count=len(supplied),
        valid_count=len(numeric_values),
        missing_count=missing_count,
        excluded_nan_count=excluded_nan_count,
        mean=mean,
        median=median,
        standard_deviation=standard_deviation,
        p25=results[3],
        p50=results[4],
        p75=results[5],
        p90=results[6],
        p95=results[7],
    )


def _validate_metadata(
    measurement_type: object,
    unit: object,
    provenance: object,
) -> None:
    if not isinstance(measurement_type, str) or measurement_type not in MEASUREMENT_TYPES:
        raise ValidationError(f"measurement_type must be one of {MEASUREMENT_TYPES}.")
    if not isinstance(unit, str) or not unit.strip():
        raise ValidationError("unit must be a non-empty string.")
    if provenance is not None and (not isinstance(provenance, str) or not provenance.strip()):
        raise ValidationError("provenance must be a non-empty string or None.")


def _unavailable_result(
    *,
    measurement_type: MeasurementType,
    unit: str,
    provenance: str | None,
    input_count: int,
    missing_count: int,
    excluded_nan_count: int,
) -> StatisticsResult:
    return StatisticsResult(
        status="UNAVAILABLE",
        measurement_type=measurement_type,
        unit=unit,
        provenance=provenance,
        input_count=input_count,
        valid_count=0,
        missing_count=missing_count,
        excluded_nan_count=excluded_nan_count,
        mean=None,
        median=None,
        standard_deviation=None,
        p25=None,
        p50=None,
        p75=None,
        p90=None,
        p95=None,
    )


__all__ = [
    "MEASUREMENT_TYPES",
    "MeasurementType",
    "StatisticsResult",
    "StatisticsStatus",
    "calculate_statistics",
]
