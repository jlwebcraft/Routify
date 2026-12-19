"""Deterministic transportation journey calculators for Routify (P06-T02).

Provides small, focused, pure-Python calculation functions with strict validation
and honest missing-data semantics (never substituting ``0`` for unavailable data):
    - Walking duration (default ``4.5 km/h``; explicit units; never straight-line Haversine).
    - Expected headway waiting time (``H / 2`` random-arrival approximation).
    - Transit transfer counting (service changes by ``route_id``, not walk edges).
    - Mode-specific fare calculation delegating to existing ``FareRule`` /
      ``BRTSFareCalculator`` / ``MetroFareCalculator`` using exact ``Decimal`` arithmetic.

Evidence-based data limitations (see ``docs/data/PHASE1_*_AUDIT.md``):
    - **AMTS:** Zero verified fare rules exist (portals unreachable); AMTS fare
      queries always return ``status="UNAVAILABLE"`` (``reason="source_data_missing"``).
    - **BRTS (AJL):** ``FareRules`` stores ``PARTIALLY_VERIFIED`` ``ZONE_PAIR`` rules
      from ``gtfs_compat.zip`` / ``mdb-3131`` (``191``/``193`` stops mapped; ``0.00%``
      per-ride Smart Card discount). Official pass PDFs cover fixed unlimited passes
      (``INR 1,000`` monthly, ``INR 2,500`` quarterly, ``INR 75`` card fee), not a
      per-ride percentage discount.
    - **Metro (GMRC):** ``FareRules`` currently holds ``53`` ``REQUIRES_REVIEW``
      line-start-only ``ZONE_PAIR`` rules (``effective_from=2026-05-18``, ``0.00%``
      discount in DB). Official GMRC ``/fare-rules/``, ``/smart-cards/``, and ``/ncmc/``
      pages document a ``10%`` journey-completion discount for CSC Smart Card and NCMC,
      with Token/CSC restricted to Phase-1 only (cross-phase requires QR or NCMC).
    - **Headways:** ``Timetables`` in ``routify_db`` contains ``DAILY``/``ALL_DAY``
      estimated headways only (no ``PEAK``/``OFF_PEAK`` splits, zero Metro timetable rows).
"""
from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from routify.engine.graph import GraphEdge, TransitEdge, WalkEdge
from routify.exceptions import FareNotAvailableError, ValidationError
from routify.models._validation import (
    validate_bool,
    validate_choice,
    validate_date,
    validate_decimal,
    validate_non_empty_str,
)
from routify.models.fare import (
    BRTSFareCalculator,
    CURRENCY_INR,
    FareRule,
    MetroFareCalculator,
    RIDER_CATEGORIES,
)
from routify.models.journey import JourneySegment
from routify.models.transport import MODE_IDS, Timetable

DEFAULT_WALKING_SPEED_KMPH = 4.5
METRO_CARD_TYPES: tuple[str, ...] = ("NONE", "CSC", "NCMC")

# Evidence metadata from docs/data/PHASE1_METRO_AUDIT.md (not auto-injected into DB rules)
VERIFIED_METRO_CARD_DISCOUNT_PCT = Decimal("10.00")
VERIFIED_METRO_DISCOUNT_EFFECTIVE_FROM = date(2026, 5, 18)
VERIFIED_METRO_DISCOUNT_SOURCE_URL = "https://www.gujaratmetrorail.com/ahmedabad/fare-rules/"

_TWO_DP = Decimal("0.01")
_MINUTES_PER_HOUR = 60.0
_METERS_PER_KM = 1000.0
_STATUS_VERIFIED = "VERIFIED"
_STATUS_PROVISIONAL = "PROVISIONAL"
_STATUS_UNAVAILABLE = "UNAVAILABLE"


def _validate_finite_float(
    value: object,
    field_name: str,
    *,
    allow_none: bool = False,
    allow_zero: bool = True,
) -> float | None:
    """Validate finite numeric value (rejecting ``bool``, ``NaN``, ``Inf``, negatives)."""
    if value is None:
        if allow_none:
            return None
        raise ValidationError(f"{field_name} cannot be None.")
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ValidationError(f"{field_name} must be a finite numeric value (bool rejected).")
    if isinstance(value, Decimal) and not value.is_finite():
        raise ValidationError(f"{field_name} must be finite (NaN and Infinity rejected).")
    num = float(value)
    if math.isnan(num) or math.isinf(num):
        raise ValidationError(f"{field_name} must be finite (NaN and Infinity rejected).")
    if allow_zero:
        if num < 0.0:
            raise ValidationError(f"{field_name} must be >= 0.")
    else:
        if num <= 0.0:
            raise ValidationError(f"{field_name} must be strictly > 0.")
    return num


# -----------------------------------------------------------------------------
# Task A — Deterministic Walking Calculations
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class WalkingDurationResult:
    """Immutable walking-duration calculation output with explicit units & provenance."""

    status: str
    distance_m: float | None
    distance_km: float | None
    duration_minutes: float | None
    walking_speed_kmh: float
    distance_method: str | None
    reason: str | None = None

    def is_available(self) -> bool:
        return self.status == _STATUS_VERIFIED and self.duration_minutes is not None


def calculate_walking_duration(
    *,
    distance_m: float | int | Decimal | None = None,
    distance_km: float | int | Decimal | None = None,
    walking_speed_kmh: float | int | Decimal = DEFAULT_WALKING_SPEED_KMPH,
    distance_method: str | None = None,
) -> WalkingDurationResult:
    """Compute walking duration using ``(distance_km / walking_speed_kmh) * 60``.

    Exactly one unit (``distance_m`` or ``distance_km``) should be provided.
    If neither is supplied (or explicitly ``None``), returns ``status="UNAVAILABLE"``
    with ``duration_minutes=None`` instead of substituting ``0.0``.

    Rounding policy:
        Internal floating-point precision is preserved unrounded; callers/models
        round to 2 decimal places when serializing into ``JourneySegment``.
    """
    speed = _validate_finite_float(walking_speed_kmh, "walking_speed_kmh", allow_zero=False)
    assert speed is not None

    if distance_m is not None and distance_km is not None:
        raise ValidationError("Supply either distance_m or distance_km, not both.")

    if distance_m is None and distance_km is None:
        return WalkingDurationResult(
            status=_STATUS_UNAVAILABLE,
            distance_m=None,
            distance_km=None,
            duration_minutes=None,
            walking_speed_kmh=speed,
            distance_method=distance_method,
            reason="distance_unavailable",
        )

    if distance_m is not None:
        dm = _validate_finite_float(distance_m, "distance_m", allow_zero=True)
        assert dm is not None
        dkm = dm / _METERS_PER_KM
    else:
        dkm_val = _validate_finite_float(distance_km, "distance_km", allow_zero=True)
        assert dkm_val is not None
        dkm = dkm_val
        dm = dkm * _METERS_PER_KM

    duration_min = (dkm / speed) * _MINUTES_PER_HOUR
    return WalkingDurationResult(
        status=_STATUS_VERIFIED,
        distance_m=dm,
        distance_km=dkm,
        duration_minutes=duration_min,
        walking_speed_kmh=speed,
        distance_method=distance_method,
        reason=None,
    )


def walking_duration_from_edge(
    edge: WalkEdge,
    *,
    walking_speed_kmh: float | int | Decimal = DEFAULT_WALKING_SPEED_KMPH,
) -> WalkingDurationResult:
    """Compute walking duration from an explicit ``WalkEdge`` preserving its distance method."""
    if not isinstance(edge, WalkEdge):
        raise ValidationError("edge must be a WalkEdge instance.")
    return calculate_walking_duration(
        distance_m=edge.walk_distance_m,
        walking_speed_kmh=walking_speed_kmh,
        distance_method=edge.distance_method,
    )


# -----------------------------------------------------------------------------
# Task B — Expected Waiting-Time Calculations
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class WaitingTimeResult:
    """Immutable headway-derived expected waiting-time output."""

    status: str
    headway_minutes: float | None
    expected_wait_minutes: float | None
    is_estimated: bool | None
    basis: str
    day_type: str | None = None
    period_type: str | None = None
    source_record_id: str | None = None
    reason: str | None = None
    approximation_note: str = (
        "H/2 expected waiting-time approximation under uniform random commuter arrivals; "
        "not a guaranteed or live real-time wait."
    )

    def is_available(self) -> bool:
        return self.status == _STATUS_VERIFIED and self.expected_wait_minutes is not None


def calculate_waiting_time(
    headway_minutes: float | int | Decimal | None,
    *,
    is_estimated: bool = True,
    day_type: str | None = None,
    period_type: str | None = None,
    source_record_id: str | None = None,
) -> WaitingTimeResult:
    """Compute expected waiting time ``headway_minutes / 2`` (no arbitrary cap).

    Missing ``headway_minutes=None`` produces ``status="UNAVAILABLE"`` (never ``0.0``).
    """
    est = validate_bool(is_estimated, "is_estimated")

    if headway_minutes is None:
        return WaitingTimeResult(
            status=_STATUS_UNAVAILABLE,
            headway_minutes=None,
            expected_wait_minutes=None,
            is_estimated=None,
            basis="unavailable",
            day_type=day_type,
            period_type=period_type,
            source_record_id=source_record_id,
            reason="headway_unavailable",
        )

    hw = _validate_finite_float(headway_minutes, "headway_minutes", allow_zero=False)
    assert hw is not None
    expected = hw / 2.0

    return WaitingTimeResult(
        status=_STATUS_VERIFIED,
        headway_minutes=hw,
        expected_wait_minutes=expected,
        is_estimated=est,
        basis="headway_estimated" if est else "scheduled_headway",
        day_type=day_type,
        period_type=period_type,
        source_record_id=source_record_id,
        reason=None,
    )


def calculate_waiting_time_from_timetable(timetable: Timetable) -> WaitingTimeResult:
    """Compute expected wait from a ``Timetable`` preserving ``is_estimated`` & provenance."""
    if not isinstance(timetable, Timetable):
        raise ValidationError("timetable must be a Timetable instance.")
    return calculate_waiting_time(
        timetable.headway_minutes,
        is_estimated=timetable.is_estimated,
        day_type=timetable.day_type,
        period_type=timetable.period_type,
        source_record_id=timetable.source_record_id,
    )


# -----------------------------------------------------------------------------
# Task C — Transfer Count Calculations
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class TransferCountResult:
    """Immutable deterministic transfer-count summary over ordered journey items.

    Limitations:
        - Graph edges and ``JourneySegment`` carry ``route_id``, not individual vehicle
          ``trip_id``. Consecutive transit items sharing ``route_id`` are treated as a
          single continuous service.
        - ``JourneySegment`` does not expose ``mode_id``; when any transit item lacks
          ``mode_id``, ``mode_change_available`` is ``False`` and ``mode_change_count``
          is ``None`` (never an invented ``0``).
    """

    transfer_count: int
    transit_service_count: int
    mode_change_count: int | None
    mode_change_available: bool
    walk_segment_count: int


def count_transfers(items: Sequence[GraphEdge | JourneySegment]) -> TransferCountResult:
    """Count distinct transit-service changes across ordered edges or journey segments.

    Rules:
        - Empty or walk-only sequences yield ``transfer_count=0``.
        - Walking before the first transit service does not count as a transfer.
        - Walking between two different transit services counts the change **once**.
        - Consecutive transit items with the same ``route_id`` count as ``0`` transfers.
        - Switching ``route_id`` (same mode or different mode) counts as ``1`` transfer.
        - ``mode_change_count`` is computed only when every transit item exposes ``mode_id``;
          otherwise ``mode_change_available=False`` and ``mode_change_count=None``.
        - ``TRANSIT`` items missing a valid ``route_id`` raise ``ValidationError``.
    """
    if isinstance(items, (str, bytes)) or not isinstance(items, Sequence):
        raise ValidationError("items must be an ordered sequence of GraphEdge or JourneySegment objects.")

    transfer_count = 0
    transit_service_count = 0
    mode_change_count = 0
    mode_change_available = True
    walk_segment_count = 0
    last_route_id: str | None = None
    last_mode_id: str | None = None

    for item in items:
        if isinstance(item, WalkEdge):
            walk_segment_count += 1
            continue
        if isinstance(item, TransitEdge):
            rid = validate_non_empty_str(item.route_id, "route_id", min_length=1, max_length=48)
            mid: str | None = item.mode_id
        elif isinstance(item, JourneySegment):
            if not item.is_transit():
                walk_segment_count += 1
                continue
            if item.route_id is None:
                raise ValidationError("Transit JourneySegment is missing required route_id.")
            rid = validate_non_empty_str(item.route_id, "route_id", min_length=1, max_length=48)
            mid = None
        else:
            raise ValidationError(
                f"Unsupported item type {type(item).__name__!r}; expected GraphEdge or JourneySegment."
            )

        if mid is None:
            mode_change_available = False

        if last_route_id is None:
            transit_service_count = 1
        elif rid != last_route_id:
            transfer_count += 1
            transit_service_count += 1
            if mode_change_available and last_mode_id is not None and mid is not None and mid != last_mode_id:
                mode_change_count += 1
        last_route_id = rid
        if mid is not None:
            last_mode_id = mid

    return TransferCountResult(
        transfer_count=transfer_count,
        transit_service_count=transit_service_count,
        mode_change_count=mode_change_count if mode_change_available else None,
        mode_change_available=mode_change_available,
        walk_segment_count=walk_segment_count,
    )


# -----------------------------------------------------------------------------
# Task D — Mode-Specific Fare Calculations (Exact Decimal Arithmetic)
# -----------------------------------------------------------------------------
@dataclass(frozen=True)
class FareCalculationResult:
    """Immutable fare-calculation output distinguishing available vs unavailable fares."""

    status: str
    mode_id: str
    amount_inr: Decimal | None
    base_fare_inr: Decimal | None
    discount_applied_pct: Decimal
    currency: str = CURRENCY_INR
    metric_type: str | None = None
    rider_category: str | None = None
    fare_rule_id: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    data_origin: str | None = None
    review_status: str | None = None
    source_record_id: str | None = None
    reason: str | None = None
    detail: str | None = None

    def is_available(self) -> bool:
        """Return ``True`` when an amount exists (``VERIFIED`` or ``PROVISIONAL``, incl. INR 0.00)."""
        return self.status in (_STATUS_VERIFIED, _STATUS_PROVISIONAL) and self.amount_inr is not None

    def is_verified(self) -> bool:
        """Return ``True`` strictly when derived from a ``VERIFIED`` fare rule."""
        return self.status == _STATUS_VERIFIED and self.amount_inr is not None

    def is_provisional(self) -> bool:
        """Return ``True`` when derived from a ``PARTIALLY_VERIFIED`` or ``REQUIRES_REVIEW`` rule."""
        return self.status == _STATUS_PROVISIONAL and self.amount_inr is not None


def _unavailable_fare(
    mode_id: str,
    reason: str,
    detail: str,
    *,
    rider_category: str | None = None,
) -> FareCalculationResult:
    return FareCalculationResult(
        status=_STATUS_UNAVAILABLE,
        mode_id=mode_id,
        amount_inr=None,
        base_fare_inr=None,
        discount_applied_pct=Decimal("0.00"),
        rider_category=rider_category,
        reason=reason,
        detail=detail,
    )


def calculate_mode_fare(
    *,
    mode_id: str,
    rules: Iterable[FareRule],
    query_date: date,
    rider_category: str | None = None,
    uses_smart_card: bool = False,
    card_type: str = "NONE",
    is_cross_phase_metro: bool = False,
    from_zone: str | None = None,
    to_zone: str | None = None,
    metric_value: Decimal | int | str | None = None,
) -> FareCalculationResult:
    """Resolve mode-specific INR fare strictly from supplied verified ``FareRule`` records.

    Delegates rule selection and discount arithmetic to ``BRTSFareCalculator`` and
    ``MetroFareCalculator`` (reusing Phase 4 models rather than duplicating logic).
    Never converts unavailable or missing fares into ``Decimal("0.00")``.
    """
    mid = validate_choice(mode_id, "mode_id", MODE_IDS)
    qdate = validate_date(query_date, "query_date", allow_none=False)
    assert qdate is not None
    use_card = validate_bool(uses_smart_card, "uses_smart_card")
    ctype = validate_choice(card_type, "card_type", METRO_CARD_TYPES)
    cross_phase = validate_bool(is_cross_phase_metro, "is_cross_phase_metro")
    mv = validate_decimal(metric_value, "metric_value", allow_none=True, minimum=Decimal("0"), max_scale=2)
    if rider_category is not None:
        validate_choice(rider_category, "rider_category", RIDER_CATEGORIES)

    # Task D2: AMTS fares are unavailable — never fabricate or substitute zero.
    if mid == "AMTS":
        return _unavailable_fare(
            mid,
            "source_data_missing",
            "Official AMTS fare data is unavailable; no AMTS fare rules exist.",
            rider_category=rider_category,
        )

    # Enforce GMRC Phase-1 vs Phase-2 card restriction (docs/data/PHASE1_METRO_AUDIT.md)
    if mid == "METRO" and cross_phase and ctype == "CSC":
        raise ValidationError(
            "GMRC CSC Smart Card is restricted to Phase-1 stations; use QR or NCMC for cross-phase travel."
        )

    rule_list = list(rules)
    calculator = BRTSFareCalculator(rule_list) if mid == "BRTS" else MetroFareCalculator(rule_list)
    effective_category = calculator.default_rider_category if rider_category is None else rider_category

    try:
        rule = calculator._select_rule(
            query_date=qdate,
            rider_category=effective_category,
            from_zone=from_zone,
            to_zone=to_zone,
            metric_value=mv,
        )
    except FareNotAvailableError as exc:
        return _unavailable_fare(
            mid,
            "no_matching_rule",
            str(exc),
            rider_category=effective_category,
        )

    # Distinguish verified vs provisional fare rules strictly from review_status
    result_status = _STATUS_VERIFIED if rule.review_status == "VERIFIED" else _STATUS_PROVISIONAL

    # Apply card discount only when requested, eligible, and backed by a VERIFIED rule
    apply_card = use_card
    if mid == "METRO" and use_card and ctype == "NONE":
        detail_note: str | None = (
            "card_type='NONE' specified; card eligibility not asserted so base fare returned."
        )
        apply_card = False
    elif mid == "METRO" and use_card and rule.review_status != "VERIFIED":
        detail_note = (
            f"Rule review_status={rule.review_status!r} is unreconciled; card discount "
            "not applied to provisional Metro fare."
        )
        apply_card = False
    else:
        detail_note = None

    amount = calculator.calculate_fare(
        query_date=qdate,
        rider_category=effective_category,
        uses_smart_card=apply_card,
        from_zone=from_zone,
        to_zone=to_zone,
        metric_value=mv,
    )
    applied_pct = (
        rule.smart_card_discount_pct.quantize(_TWO_DP, rounding=ROUND_HALF_UP)
        if apply_card and rule.smart_card_discount_pct > Decimal("0")
        else Decimal("0.00")
    )
    if use_card and applied_pct == Decimal("0.00") and detail_note is None:
        detail_note = "Rule carries 0.00% verified per-ride smart card discount."

    return FareCalculationResult(
        status=result_status,
        mode_id=mid,
        amount_inr=amount,
        base_fare_inr=rule.base_fare_inr.quantize(_TWO_DP, rounding=ROUND_HALF_UP),
        discount_applied_pct=applied_pct,
        metric_type=rule.metric_type,
        rider_category=rule.rider_category,
        fare_rule_id=rule.fare_rule_id,
        effective_from=rule.effective_from,
        effective_to=rule.effective_to,
        data_origin=rule.data_origin,
        review_status=rule.review_status,
        source_record_id=rule.source_record_id,
        reason=None,
        detail=detail_note,
    )


__all__ = [
    "DEFAULT_WALKING_SPEED_KMPH",
    "METRO_CARD_TYPES",
    "VERIFIED_METRO_CARD_DISCOUNT_PCT",
    "VERIFIED_METRO_DISCOUNT_EFFECTIVE_FROM",
    "VERIFIED_METRO_DISCOUNT_SOURCE_URL",
    "WalkingDurationResult",
    "WaitingTimeResult",
    "TransferCountResult",
    "FareCalculationResult",
    "calculate_walking_duration",
    "walking_duration_from_edge",
    "calculate_waiting_time",
    "calculate_waiting_time_from_timetable",
    "count_transfers",
    "calculate_mode_fare",
]
