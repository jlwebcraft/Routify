"""Exact Decimal, provenance-aware commuting expenditure calculations.

This module aggregates fares already resolved by callers (or by the Phase 6
fare calculator adapter). It does not select fare rules or infer eligibility.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, localcontext
from typing import Literal

from routify.engine.calculators import FareCalculationResult
from routify.exceptions import ValidationError
from routify.models._validation import validate_date
from routify.models.transport import MODE_IDS

FareStatus = Literal["VERIFIED", "PROVISIONAL", "UNAVAILABLE"]
_ZERO = Decimal("0")
_HUNDRED = Decimal("100")


def _money(value: object, field_name: str, *, allow_none: bool = False) -> Decimal | None:
    if value is None and allow_none:
        return None
    if not isinstance(value, Decimal):
        raise ValidationError(f"{field_name} must be a Decimal" + (" or None." if allow_none else "."))
    if not value.is_finite():
        raise ValidationError(f"{field_name} must be finite; NaN and Infinity are not valid fares.")
    if value < _ZERO:
        raise ValidationError(f"{field_name} must be non-negative.")
    return value


def _positive_days(value: object, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValidationError(f"{field_name} must be a positive integer (bool is not accepted).")
    return value


@dataclass(frozen=True, slots=True)
class DiscountMetadata:
    """Explicit discount calculation and eligibility evidence for one fare."""

    percentage: Decimal
    applied: bool
    eligibility_verified: bool
    provenance: str

    def __post_init__(self) -> None:
        percentage = _money(self.percentage, "discount percentage")
        assert percentage is not None
        if percentage > _HUNDRED:
            raise ValidationError("discount percentage must be at most 100.")
        if not isinstance(self.applied, bool) or not isinstance(self.eligibility_verified, bool):
            raise ValidationError("discount applied and eligibility_verified must be bool values.")
        if not isinstance(self.provenance, str) or not self.provenance.strip():
            raise ValidationError("discount provenance must be a non-empty string.")
        if self.applied and (percentage == _ZERO or not self.eligibility_verified):
            raise ValidationError("an applied discount requires a positive percentage and verified eligibility.")
        object.__setattr__(self, "provenance", self.provenance.strip())


@dataclass(frozen=True, slots=True)
class FareComponent:
    """One explicitly calculated fare component; unavailable fares have no amount."""

    mode_id: str
    amount_inr: Decimal | None
    status: FareStatus
    provenance: str | None = None
    route_id: str | None = None
    fare_rule_id: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    discount: DiscountMetadata | None = None
    currency: str = "INR"
    unavailable_reason: str | None = None

    def __post_init__(self) -> None:
        if self.mode_id not in MODE_IDS:
            raise ValidationError(f"mode_id must be one of {MODE_IDS}.")
        if self.status not in ("VERIFIED", "PROVISIONAL", "UNAVAILABLE"):
            raise ValidationError("status must be VERIFIED, PROVISIONAL, or UNAVAILABLE.")
        if not isinstance(self.currency, str) or len(self.currency) != 3 or not self.currency.isalpha() or not self.currency.isupper():
            raise ValidationError("currency must be a three-letter uppercase code.")
        amount = _money(self.amount_inr, "amount_inr", allow_none=True)
        if self.status == "UNAVAILABLE" and amount is not None:
            raise ValidationError("UNAVAILABLE fare components must not carry a usable amount.")
        if self.status != "UNAVAILABLE" and amount is None:
            raise ValidationError("VERIFIED and PROVISIONAL fare components require an amount.")
        if self.provenance is not None and (not isinstance(self.provenance, str) or not self.provenance.strip()):
            raise ValidationError("provenance must be a non-empty string or None.")
        if self.status == "VERIFIED" and self.provenance is None:
            raise ValidationError("VERIFIED fare components require source provenance.")
        for name, value in (("route_id", self.route_id), ("fare_rule_id", self.fare_rule_id)):
            if value is not None and (not isinstance(value, str) or not value.strip()):
                raise ValidationError(f"{name} must be a non-empty string or None.")
        start = validate_date(self.effective_from, "effective_from", allow_none=True)
        end = validate_date(self.effective_to, "effective_to", allow_none=True)
        if start is not None and end is not None and end < start:
            raise ValidationError("effective_to must be on or after effective_from.")
        if self.discount is not None and not isinstance(self.discount, DiscountMetadata):
            raise ValidationError("discount must be DiscountMetadata or None.")
        if self.discount is not None and self.discount.applied and self.status != "VERIFIED":
            raise ValidationError("discounts may only be applied to VERIFIED fare components.")
        if self.status == "UNAVAILABLE" and self.discount is not None and self.discount.applied:
            raise ValidationError("an unavailable fare cannot have an applied discount.")
        if self.unavailable_reason is not None and (
            not isinstance(self.unavailable_reason, str) or not self.unavailable_reason.strip()
        ):
            raise ValidationError("unavailable_reason must be a non-empty string or None.")
        object.__setattr__(self, "amount_inr", amount)
        object.__setattr__(self, "effective_from", start)
        object.__setattr__(self, "effective_to", end)
        if self.provenance is not None:
            object.__setattr__(self, "provenance", self.provenance.strip())
        if self.route_id is not None:
            object.__setattr__(self, "route_id", self.route_id.strip())
        if self.fare_rule_id is not None:
            object.__setattr__(self, "fare_rule_id", self.fare_rule_id.strip())
        if self.unavailable_reason is not None:
            object.__setattr__(self, "unavailable_reason", self.unavailable_reason.strip())

    @classmethod
    def from_phase6_result(
        cls,
        result: FareCalculationResult,
        *,
        route_id: str | None = None,
        discount_provenance: str | None = None,
    ) -> FareComponent:
        """Adapt a Phase 6 resolved fare without reselecting a rule or inventing data."""
        if not isinstance(result, FareCalculationResult):
            raise ValidationError("result must be a Phase 6 FareCalculationResult.")
        status: FareStatus = result.status  # type: ignore[assignment]
        if status not in ("VERIFIED", "PROVISIONAL", "UNAVAILABLE"):
            raise ValidationError("Phase 6 result has an unsupported fare status.")
        if status == "VERIFIED" and (
            result.review_status != "VERIFIED"
            or result.data_origin not in ("official", "manual_verified")
            or not result.source_record_id
        ):
            status = "PROVISIONAL"
        discount = None
        if result.discount_applied_pct > _ZERO:
            if status != "VERIFIED":
                raise ValidationError("Phase 6 applied discount lacks verified fare provenance.")
            evidence = discount_provenance or result.source_record_id
            if not evidence:
                raise ValidationError("discount provenance is required when Phase 6 reports an applied discount.")
            discount = DiscountMetadata(
                percentage=result.discount_applied_pct,
                applied=True,
                eligibility_verified=status == "VERIFIED",
                provenance=evidence,
            )
        return cls(
            mode_id=result.mode_id,
            amount_inr=result.amount_inr,
            status=status,
            provenance=result.source_record_id,
            route_id=route_id,
            fare_rule_id=result.fare_rule_id,
            effective_from=result.effective_from,
            effective_to=result.effective_to,
            discount=discount,
            currency=result.currency,
            unavailable_reason=result.reason if status == "UNAVAILABLE" else None,
        )


@dataclass(frozen=True, slots=True)
class CommutingConfiguration:
    """Immutable commute frequency; weekly days are explicit, monthly defaults to 24."""

    commuting_days_per_week: int
    commuting_days_per_month: int = 24
    round_trip_multiplier: int = field(default=2, init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "commuting_days_per_week", _positive_days(self.commuting_days_per_week, "commuting_days_per_week"))
        object.__setattr__(self, "commuting_days_per_month", _positive_days(self.commuting_days_per_month, "commuting_days_per_month"))


@dataclass(frozen=True, slots=True)
class ExpenditureResult:
    """Immutable fare aggregation and daily, weekly, and monthly estimates."""

    status: FareStatus
    one_way_fare_inr: Decimal | None
    daily_commuting_expenditure_inr: Decimal | None
    weekly_expenditure_inr: Decimal | None
    monthly_expenditure_inr: Decimal | None
    currency: str
    configuration: CommutingConfiguration
    components: tuple[FareComponent, ...]
    provenance: tuple[str, ...]
    effective_dates: tuple[date, ...]
    discounts_applied: bool
    unavailable_reasons: tuple[str, ...]

    def is_available(self) -> bool:
        return self.status != "UNAVAILABLE" and self.one_way_fare_inr is not None


def calculate_commuting_expenditure(
    components: Iterable[FareComponent],
    *,
    configuration: CommutingConfiguration,
    query_date: date | None = None,
) -> ExpenditureResult:
    """Aggregate one-way journey fares and calculate round-trip weekly/monthly cost.

    Any unavailable/inapplicable required component makes every total unavailable.
    An all-known mixed verified/provisional sum is labelled PROVISIONAL.
    """
    if not isinstance(configuration, CommutingConfiguration):
        raise ValidationError("configuration must be a CommutingConfiguration instance.")
    target_date = validate_date(query_date, "query_date", allow_none=True)
    if isinstance(components, (str, bytes)):
        raise ValidationError("components must be an iterable of FareComponent instances.")
    try:
        supplied = tuple(components)
    except TypeError as exc:
        raise ValidationError("components must be iterable.") from exc
    if any(not isinstance(component, FareComponent) for component in supplied):
        raise ValidationError("components must contain only FareComponent instances.")
    currencies = {component.currency for component in supplied}
    if len(currencies) > 1:
        raise ValidationError("fare components use conflicting currencies; conversion is not supported.")
    currency = next(iter(currencies), "INR")

    reasons: list[str] = []
    for index, component in enumerate(supplied):
        if component.status == "UNAVAILABLE":
            reasons.append(component.unavailable_reason or f"component_{index}_fare_unavailable")
        if target_date is not None:
            if component.effective_from is not None and target_date < component.effective_from:
                reasons.append(f"component_{index}_fare_not_yet_effective")
            if component.effective_to is not None and target_date > component.effective_to:
                reasons.append(f"component_{index}_fare_expired")
    if not supplied:
        reasons.append("journey_has_no_fare_components")

    provenance = tuple(sorted({component.provenance for component in supplied if component.provenance is not None}))
    effective_dates = tuple(sorted({d for component in supplied for d in (component.effective_from, component.effective_to) if d is not None}))
    discounts_applied = any(component.discount is not None and component.discount.applied for component in supplied)

    if reasons:
        return ExpenditureResult(
            "UNAVAILABLE", None, None, None, None, currency, configuration, supplied,
            provenance, effective_dates, discounts_applied, tuple(dict.fromkeys(reasons)),
        )

    assert all(component.amount_inr is not None for component in supplied)
    amounts = tuple(component.amount_inr for component in supplied if component.amount_inr is not None)
    # Raise the active Decimal precision enough to preserve every supplied digit
    # plus carry digits from aggregation and configured integer multipliers.
    precision = sum(len(amount.as_tuple().digits) for amount in amounts)
    precision += len(str(len(amounts))) + len(str(configuration.commuting_days_per_week))
    precision += len(str(configuration.commuting_days_per_month)) + 4
    with localcontext() as context:
        context.prec = max(context.prec, precision)
        one_way = sum(amounts, _ZERO)
        daily = one_way * configuration.round_trip_multiplier
        weekly = daily * configuration.commuting_days_per_week
        monthly = daily * configuration.commuting_days_per_month
    status: FareStatus = "PROVISIONAL" if any(component.status == "PROVISIONAL" for component in supplied) else "VERIFIED"
    return ExpenditureResult(
        status, one_way, daily, weekly, monthly, currency, configuration, supplied,
        provenance, effective_dates, discounts_applied, (),
    )


__all__ = [
    "FareStatus", "DiscountMetadata", "FareComponent", "CommutingConfiguration",
    "ExpenditureResult", "calculate_commuting_expenditure",
]
