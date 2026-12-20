"""Headless Matplotlib chart generators for provenance-aware Routify analytics.

Figures use the non-interactive Agg canvas. Inputs are caller-supplied analytics
results; this module does not load datasets, infer missing values, calculate fares,
or convert scheduled and estimated measurements into observed performance.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Iterable

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from routify.analytics.expenditure import ExpenditureResult
from routify.analytics.peak_comparison import PeakComparisonResult
from routify.analytics.numpy_stats import MEASUREMENT_TYPES, MeasurementType
from routify.engine.scoring import StabilityIndicator
from routify.exceptions import ValidationError

_COLORS = {"scheduled": "#2864a5", "headway_estimated": "#d97904", "synthetic": "#7b4ab5", "measured": "#25855a"}
_COMPONENT_COLORS = {"Scheduled Ride": "#2864a5", "Headway-Estimated Wait": "#d97904", "Estimated Walk": "#6c9f43"}
_FARE_MARKERS = {"VERIFIED": "o", "PROVISIONAL": "s", "UNAVAILABLE": "x"}


def _figure(*, width: float = 9.0, height: float = 5.2) -> Figure:
    figure = Figure(figsize=(width, height), constrained_layout=True, facecolor="white")
    FigureCanvasAgg(figure)
    return figure


def _nonempty(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field} must be a non-empty string.")
    return value.strip()


def _measurement(value: object) -> MeasurementType:
    if not isinstance(value, str) or value not in MEASUREMENT_TYPES:
        raise ValidationError(f"measurement_type must be one of {MEASUREMENT_TYPES}.")
    return value  # type: ignore[return-value]


def _optional_nonnegative(value: object, field: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValidationError(f"{field} must be a finite non-negative number or None.")
    try:
        numeric = float(value)
    except (OverflowError, ValueError) as exc:
        raise ValidationError(f"{field} must be a finite non-negative number or None.") from exc
    if not math.isfinite(numeric) or numeric < 0:
        raise ValidationError(f"{field} must be a finite non-negative number or None.")
    return numeric


def _finish(figure: Figure, axis, *, provenance: Iterable[str], badge: str | None = None) -> Figure:
    known = tuple(sorted({_nonempty(item, "provenance") for item in provenance if item is not None}))
    labels = []
    if badge:
        labels.append(badge)
    labels.extend(known)
    axis.text(0.0, -0.2, " | ".join(labels) if labels else "Source/provenance: unavailable", transform=axis.transAxes,
              ha="left", va="top", fontsize=8, color="#444444", wrap=True)
    axis.grid(axis="x", alpha=0.2)
    return figure


@dataclass(frozen=True, slots=True)
class JourneyBreakdown:
    """Explicitly classified component inputs for one route alternative.

    None means unavailable and is displayed as such; it is never plotted as zero.
    Component bases are fixed to the labels required by the Phase 8 contract.
    """

    label: str
    scheduled_ride_min: float | None
    headway_estimated_wait_min: float | None
    estimated_walk_min: float | None
    measurement_type: MeasurementType
    provenance: str | None = None

    def __post_init__(self) -> None:
        _nonempty(self.label, "label")
        _measurement(self.measurement_type)
        for name in ("scheduled_ride_min", "headway_estimated_wait_min", "estimated_walk_min"):
            _optional_nonnegative(getattr(self, name), name)
        if self.provenance is not None:
            _nonempty(self.provenance, "provenance")


def plot_journey_breakdown(alternatives: Iterable[JourneyBreakdown]) -> Figure:
    """Show ride, headway-estimated wait, and estimated walking by alternative."""
    items = tuple(alternatives)
    if any(not isinstance(item, JourneyBreakdown) for item in items):
        raise ValidationError("alternatives must contain JourneyBreakdown values.")
    if not items:
        raise ValidationError("alternatives must not be empty.")
    if len({item.label for item in items}) != len(items):
        raise ValidationError("alternative labels must be unique.")
    figure = _figure(height=max(4.8, 0.65 * len(items) + 2.0))
    axis = figure.subplots()
    positions = list(range(len(items)))
    left = [0.0] * len(items)
    components = (
        ("Scheduled Ride", "scheduled_ride_min"),
        ("Headway-Estimated Wait", "headway_estimated_wait_min"),
        ("Estimated Walk", "estimated_walk_min"),
    )
    for title, field in components:
        values = [getattr(item, field) for item in items]
        available_positions = [index for index, value in enumerate(values) if value is not None]
        axis.barh([positions[index] for index in available_positions], [values[index] for index in available_positions],
                  left=[left[index] for index in available_positions], color=_COMPONENT_COLORS[title], label=title)
        for index, value in enumerate(values):
            if value is None:
                axis.annotate(f"{title}: unavailable", (left[index], positions[index]), xytext=(5, 0),
                              textcoords="offset points", va="center", fontsize=7, color="#555555")
            else:
                left[index] += value
    axis.set_yticks(positions, [f"{item.label} [{item.measurement_type}]" for item in items])
    axis.invert_yaxis()
    axis.set_xlabel("Duration (minutes)")
    axis.set_ylabel("Journey alternative and measurement type")
    axis.set_title("Journey Duration Breakdown by Component")
    axis.legend(loc="best", frameon=False)
    provenance = (item.provenance for item in items if item.provenance is not None)
    return _finish(figure, axis, provenance=provenance)


@dataclass(frozen=True, slots=True)
class CostDurationPoint:
    """One caller-resolved alternative; fare status is never inferred or upgraded."""

    label: str
    mode_combination: str
    duration_min: float | None
    fare_inr: Decimal | None
    fare_status: str
    measurement_type: MeasurementType
    provenance: str | None = None

    def __post_init__(self) -> None:
        _nonempty(self.label, "label")
        _nonempty(self.mode_combination, "mode_combination")
        _optional_nonnegative(self.duration_min, "duration_min")
        if self.fare_status not in ("VERIFIED", "PROVISIONAL", "UNAVAILABLE"):
            raise ValidationError("fare_status must be VERIFIED, PROVISIONAL, or UNAVAILABLE.")
        if self.fare_status == "UNAVAILABLE" and self.fare_inr is not None:
            raise ValidationError("UNAVAILABLE fare must have fare_inr=None.")
        if self.fare_status != "UNAVAILABLE" and (
            not isinstance(self.fare_inr, Decimal)
            or not self.fare_inr.is_finite()
            or self.fare_inr < 0
            or not math.isfinite(float(self.fare_inr))
        ):
            raise ValidationError("available fare must be a finite, plottable non-negative Decimal.")
        _measurement(self.measurement_type)
        if self.provenance is not None:
            _nonempty(self.provenance, "provenance")


def plot_cost_duration_tradeoff(points: Iterable[CostDurationPoint]) -> Figure:
    """Plot explicit duration/fare pairs, distinguishing fare verification status."""
    items = tuple(points)
    if any(not isinstance(item, CostDurationPoint) for item in items):
        raise ValidationError("points must contain CostDurationPoint values.")
    if not items:
        raise ValidationError("points must not be empty.")
    figure = _figure()
    axis = figure.subplots()
    plotted: set[tuple[str, str]] = set()
    unavailable = []
    provenance = []
    for item in items:
        if item.provenance:
            provenance.append(item.provenance)
        if item.fare_status == "UNAVAILABLE" or item.duration_min is None or item.fare_inr is None:
            unavailable.append(f"{item.label}: fare {item.fare_status.lower()}, duration {'unavailable' if item.duration_min is None else 'available'}")
            continue
        key = (item.measurement_type, item.fare_status)
        axis.scatter(item.duration_min, float(item.fare_inr), color=_COLORS[item.measurement_type],
                     marker=_FARE_MARKERS[item.fare_status], s=64, label=f"{item.measurement_type} / fare {item.fare_status.lower()}")
        axis.annotate(item.label, (item.duration_min, float(item.fare_inr)), xytext=(5, 4), textcoords="offset points", fontsize=8)
        plotted.add(key)
    if not plotted:
        axis.text(0.5, 0.55, "No comparable duration and fare values available", transform=axis.transAxes, ha="center")
    if unavailable:
        axis.text(0.01, 0.01, "Not plotted: " + "; ".join(unavailable), transform=axis.transAxes, va="bottom", fontsize=8, wrap=True)
    if plotted:
        axis.legend(loc="best", frameon=False)
    axis.set_xlabel("Total journey duration (minutes)")
    axis.set_ylabel("One-way fare (₹ INR)")
    axis.set_title("Journey Cost–Duration Tradeoff by Mode Combination")
    axis.text(0.0, 1.02, "Fare status and measurement type shown separately; provisional fares are not verified.",
              transform=axis.transAxes, fontsize=8, va="bottom")
    axis.grid(alpha=0.2)
    return _finish(figure, axis, provenance=provenance)


def plot_peak_offpeak_comparison(
    scheduled: PeakComparisonResult,
    headway_estimated: PeakComparisonResult,
    *,
    group_id: str,
) -> Figure:
    """Compare scheduled durations and headway-estimated waits in separate panels."""
    group = _nonempty(group_id, "group_id")
    for result, expected in ((scheduled, "scheduled"), (headway_estimated, "headway_estimated")):
        if not isinstance(result, PeakComparisonResult) or result.measurement_type != expected:
            raise ValidationError(f"comparison input must be a {expected} PeakComparisonResult.")
    if scheduled.unit != "minutes" or headway_estimated.unit != "minutes":
        raise ValidationError("scheduled and headway-estimated comparison units must both be minutes.")
    if scheduled.windows != headway_estimated.windows:
        raise ValidationError("scheduled and headway-estimated comparisons must use identical windows.")
    figure = _figure(height=7.0)
    axes = figure.subplots(2, 1, sharex=True)
    cohort_names = [window.name for window in scheduled.windows]
    for axis, result, panel_title in (
        (axes[0], scheduled, "Scheduled Journey Duration"),
        (axes[1], headway_estimated, "Headway-Estimated Waiting Time"),
    ):
        match = next((item for item in result.groups if item.group_id == group), None)
        if match is None:
            raise ValidationError(f"group_id {group!r} is absent from the supplied comparison.")
        means: dict[str, float | None] = {item.cohort: item.statistics.mean for item in match.cohorts}
        values = [means.get(name) for name in cohort_names]
        present = [(index, value) for index, value in enumerate(values) if value is not None]
        if present:
            axis.bar([index for index, _ in present], [value for _, value in present], color=_COLORS[result.measurement_type],
                     label=f"{result.measurement_type} (minutes)")
            axis.legend(loc="best", frameon=False)
        missing = [cohort_names[index] for index, value in enumerate(values) if value is None]
        if missing:
            axis.text(0.99, 0.95, "Unavailable: " + ", ".join(missing), transform=axis.transAxes, ha="right", va="top", fontsize=8)
        axis.set_title(panel_title)
        axis.set_ylabel("Mean (minutes)")
        axis.set_xticks(range(len(cohort_names)), [name.replace("_", " ").title() for name in cohort_names])
    axes[1].set_xlabel("Analyst-defined service-day cohort (not operator-published peak periods)")
    axes[0].set_title("Scheduled Duration — " + scheduled.measurement_type)
    axes[1].set_title("Headway-Estimated Wait — " + headway_estimated.measurement_type)
    figure.suptitle(f"Peak and Off-Peak Comparison for {group}")
    provenance = tuple(source for result in (scheduled, headway_estimated) for item in result.groups if item.group_id == group
                       for cohort in item.cohorts for source in cohort.provenance)
    for axis in axes:
        axis.grid(axis="y", alpha=0.2)
    return _finish(figure, axes[1], provenance=provenance, badge="Analyst-defined windows")


def plot_monthly_expenditure(standard: ExpenditureResult, smart_card: ExpenditureResult) -> Figure:
    """Compare supplied monthly totals while retaining each fare status and day count."""
    results = (("Standard", standard), ("Smart Card", smart_card))
    if any(not isinstance(result, ExpenditureResult) for _, result in results):
        raise ValidationError("standard and smart_card must be ExpenditureResult values.")
    figure = _figure()
    axis = figure.subplots()
    labels = []
    bars = []
    statuses = []
    for label, result in results:
        day_count = result.configuration.commuting_days_per_month
        labels.append(f"{label}\n{day_count} commute days")
        amount = result.monthly_expenditure_inr
        bars.append(amount)
        statuses.append(result.status)
    for index, (amount, status) in enumerate(zip(bars, statuses)):
        if amount is None or status == "UNAVAILABLE":
            axis.text(index, 0.5, f"{status}\nmonthly total unavailable", transform=axis.get_xaxis_transform(), ha="center", va="center")
        else:
            patch = axis.bar(index, float(amount), color="#25855a" if status == "VERIFIED" else "#c98219",
                             hatch="" if status == "VERIFIED" else "//", label=f"{status.title()}" if status not in axis.get_legend_handles_labels()[1] else None)
            axis.bar_label(patch, labels=[f"₹{amount}"])
    axis.set_xticks(range(len(labels)), labels)
    axis.set_ylabel("Monthly commuting expenditure (₹ INR)")
    axis.set_title("Monthly Commuting Expenditure: Standard vs. Smart Card")
    axis.text(0.0, 1.02, "Caller-supplied fare results; smart-card discounts are not inferred.", transform=axis.transAxes, fontsize=8, va="bottom")
    if axis.get_legend_handles_labels()[0]:
        axis.legend(loc="best", frameon=False, title="Fare status")
    axis.grid(axis="y", alpha=0.2)
    provenance = tuple(source for _, result in results for source in result.provenance)
    return _finish(figure, axis, provenance=provenance)


@dataclass(frozen=True, slots=True)
class StabilityObservation:
    """One Phase 6 heuristic indicator and its optional source provenance."""

    label: str
    indicator: StabilityIndicator
    provenance: str | None = None

    def __post_init__(self) -> None:
        _nonempty(self.label, "label")
        if not isinstance(self.indicator, StabilityIndicator) or not self.indicator.is_heuristic:
            raise ValidationError("indicator must be a Phase 6 heuristic StabilityIndicator.")
        if not math.isfinite(self.indicator.score) or not 0 <= self.indicator.score <= 100:
            raise ValidationError("stability score must be finite and between 0 and 100.")
        if self.provenance is not None:
            _nonempty(self.provenance, "provenance")


def plot_stability_distribution(observations: Iterable[StabilityObservation], *, bins: int = 10) -> Figure:
    """Plot a histogram explicitly labeled as a heuristic indicator, never reliability."""
    if isinstance(bins, bool) or not isinstance(bins, int) or bins < 1:
        raise ValidationError("bins must be a positive integer.")
    items = tuple(observations)
    if any(not isinstance(item, StabilityObservation) for item in items):
        raise ValidationError("observations must contain StabilityObservation values.")
    figure = _figure()
    axis = figure.subplots()
    if items:
        values = [item.indicator.score for item in items]
        axis.hist(values, bins=bins, range=(0, 100), color="#586fa8", edgecolor="white")
    else:
        axis.text(0.5, 0.5, "No stability indicators available", transform=axis.transAxes, ha="center", va="center")
    axis.set_xlim(0, 100)
    axis.set_xlabel("Heuristic Journey Stability Indicator (index 0–100)")
    axis.set_ylabel("Journey count")
    axis.set_title("Heuristic Journey Stability Indicator Distribution")
    axis.text(0.0, 1.02, "Heuristic / estimated; not empirical reliability or live-delay prediction.",
              transform=axis.transAxes, fontsize=8, va="bottom")
    measurement_types = sorted({item.indicator.classification for item in items})
    provenance = tuple(item.provenance for item in items if item.provenance is not None)
    return _finish(figure, axis, provenance=provenance, badge="; ".join(measurement_types) if measurement_types else "No input series")


__all__ = [
    "JourneyBreakdown", "CostDurationPoint", "StabilityObservation", "plot_journey_breakdown",
    "plot_cost_duration_tradeoff", "plot_peak_offpeak_comparison", "plot_monthly_expenditure",
    "plot_stability_distribution",
]
