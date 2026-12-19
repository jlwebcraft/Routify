"""FareRule domain model and polymorphic fare calculators for Routify.

Mirrors PostgreSQL ``FareRules`` and the selection semantics of
``fn_calculate_fare()`` without executing SQL or importing database drivers.

Key integrity guarantees:
- All monetary arithmetic uses ``Decimal`` rounded ``ROUND_HALF_UP`` to 2 dp (INR).
- Missing fare rules **always** raise ``FareNotAvailableError`` (never return
  ``Decimal("0.00")``). A genuine ``base_fare_inr == Decimal("0.00")`` rule
  remains distinguishable and legitimately returns ``Decimal("0.00")``.
- ``FareRules.data_origin`` excludes ``'openstreetmap'`` to match the SQL
  ``CHECK`` constraint in ``database/01_schema.sql``.
- No fabricated AMTS fare calculator is provided because AMTS currently has
  zero verified fare rules in ``routify_db``.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from routify.exceptions import FareNotAvailableError, ValidationError
from routify.models._validation import (
    validate_bool,
    validate_choice,
    validate_date,
    validate_decimal,
    validate_non_empty_str,
    validate_optional_str,
)
from routify.models.transport import MODE_IDS

CURRENCY_INR = "INR"
RIDER_CATEGORIES: tuple[str, ...] = ("ADULT", "CHILD", "LUGGAGE", "STANDARD")
METRIC_TYPES: tuple[str, ...] = ("STATION_COUNT", "DISTANCE_KM", "ZONE_PAIR", "FLAT")
FARE_REVIEW_STATUSES: tuple[str, ...] = ("VERIFIED", "PARTIALLY_VERIFIED", "REQUIRES_REVIEW")
FARE_DATA_ORIGINS: tuple[str, ...] = ("official", "gtfs_community", "manual_verified", "synthetic")

_TWO_DP = Decimal("0.01")
_HUNDRED = Decimal("100.00")
_METRIC_VALUE_MAX = Decimal("99999.99")   # PostgreSQL NUMERIC(7, 2)
_BASE_FARE_MAX = Decimal("999999.99")     # PostgreSQL NUMERIC(8, 2)


@dataclass(frozen=True)
class FareRule:
    """Immutable fare rule mapped to PostgreSQL ``FareRules`` (currency: INR)."""

    fare_rule_id: str
    mode_id: str
    metric_type: str
    base_fare_inr: Decimal
    effective_from: date
    data_origin: str
    source_record_id: str
    rider_category: str = "ADULT"
    from_zone: str | None = None
    to_zone: str | None = None
    min_value: Decimal | None = None
    max_value: Decimal | None = None
    smart_card_discount_pct: Decimal = Decimal("0.00")
    effective_to: date | None = None
    review_status: str = "VERIFIED"

    def __post_init__(self) -> None:
        frid = validate_non_empty_str(self.fare_rule_id, "fare_rule_id", min_length=1, max_length=80)
        mid = validate_choice(self.mode_id, "mode_id", MODE_IDS)
        cat = validate_choice(self.rider_category, "rider_category", RIDER_CATEGORIES)
        mtype = validate_choice(self.metric_type, "metric_type", METRIC_TYPES)
        fzone = validate_optional_str(self.from_zone, "from_zone", max_length=40)
        tzone = validate_optional_str(self.to_zone, "to_zone", max_length=40)
        if mtype == "ZONE_PAIR" and (fzone is None or tzone is None):
            raise ValidationError("ZONE_PAIR fare rules require both from_zone and to_zone.")

        min_val = validate_decimal(
            self.min_value,
            "min_value",
            allow_none=True,
            minimum=Decimal("0"),
            maximum=_METRIC_VALUE_MAX,
            max_scale=2,
        )
        max_val = validate_decimal(
            self.max_value,
            "max_value",
            allow_none=True,
            minimum=Decimal("0"),
            maximum=_METRIC_VALUE_MAX,
            max_scale=2,
        )
        if min_val is not None and max_val is not None and max_val < min_val:
            raise ValidationError("max_value must be >= min_value.")

        base = validate_decimal(
            self.base_fare_inr,
            "base_fare_inr",
            allow_none=False,
            minimum=Decimal("0"),
            maximum=_BASE_FARE_MAX,
            max_scale=2,
        )
        discount = validate_decimal(
            self.smart_card_discount_pct,
            "smart_card_discount_pct",
            allow_none=False,
            minimum=Decimal("0"),
            maximum=Decimal("100"),
            max_scale=2,
        )
        eff_from = validate_date(self.effective_from, "effective_from", allow_none=False)
        eff_to = validate_date(self.effective_to, "effective_to", allow_none=True)
        if eff_to is not None and eff_to < eff_from:
            raise ValidationError("effective_to must be on or after effective_from.")
        rev = validate_choice(self.review_status, "review_status", FARE_REVIEW_STATUSES)
        origin = validate_choice(self.data_origin, "data_origin", FARE_DATA_ORIGINS)
        srid = validate_non_empty_str(self.source_record_id, "source_record_id", min_length=1, max_length=40)

        object.__setattr__(self, "fare_rule_id", frid)
        object.__setattr__(self, "mode_id", mid)
        object.__setattr__(self, "rider_category", cat)
        object.__setattr__(self, "metric_type", mtype)
        object.__setattr__(self, "from_zone", fzone)
        object.__setattr__(self, "to_zone", tzone)
        object.__setattr__(self, "min_value", min_val)
        object.__setattr__(self, "max_value", max_val)
        object.__setattr__(self, "base_fare_inr", base)
        object.__setattr__(self, "smart_card_discount_pct", discount)
        object.__setattr__(self, "effective_from", eff_from)
        object.__setattr__(self, "effective_to", eff_to)
        object.__setattr__(self, "review_status", rev)
        object.__setattr__(self, "data_origin", origin)
        object.__setattr__(self, "source_record_id", srid)

    @property
    def currency(self) -> str:
        return CURRENCY_INR

    def is_effective_on(self, query_date: date) -> bool:
        target = validate_date(query_date, "query_date", allow_none=False)
        return self.effective_from <= target and (self.effective_to is None or self.effective_to >= target)

    def apply_discount(self, *, uses_smart_card: bool = False) -> Decimal:
        """Return final INR fare rounded half-up to 2 decimal places."""
        use_card = validate_bool(uses_smart_card, "uses_smart_card")
        if use_card and self.smart_card_discount_pct > Decimal("0"):
            discounted = self.base_fare_inr * (Decimal("1.00") - (self.smart_card_discount_pct / _HUNDRED))
            return discounted.quantize(_TWO_DP, rounding=ROUND_HALF_UP)
        return self.base_fare_inr.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


class FareCalculator(ABC):
    """Abstract base class for mode-specific fare calculation over ``FareRule`` sets.

    Operates strictly in memory over supplied ``FareRule`` instances; performs
    no SQL queries and never fabricates a ``0.00`` fare when rules are absent.
    """

    def __init__(self, rules: Iterable[FareRule]) -> None:
        validated: list[FareRule] = []
        for rule in rules:
            if not isinstance(rule, FareRule):
                raise ValidationError("All entries in rules must be FareRule instances.")
            if rule.mode_id != self.mode_id:
                raise ValidationError(
                    f"{type(self).__name__} accepts only {self.mode_id!r} rules (got {rule.mode_id!r})."
                )
            validated.append(rule)
        self._rules: tuple[FareRule, ...] = tuple(validated)

    @property
    @abstractmethod
    def mode_id(self) -> str:
        """Supported Routify transport mode identifier."""

    @property
    @abstractmethod
    def default_rider_category(self) -> str:
        """Default rider category for this transport mode."""

    @abstractmethod
    def calculate_fare(
        self,
        *,
        query_date: date,
        rider_category: str | None = None,
        uses_smart_card: bool = False,
        from_zone: str | None = None,
        to_zone: str | None = None,
        metric_value: Decimal | int | str | None = None,
    ) -> Decimal:
        """Compute active INR fare or raise ``FareNotAvailableError``."""

    def _select_rule(
        self,
        *,
        query_date: date,
        rider_category: str,
        from_zone: str | None,
        to_zone: str | None,
        metric_value: Decimal | None,
    ) -> FareRule:
        target_date = validate_date(query_date, "query_date", allow_none=False)
        cat = validate_choice(rider_category, "rider_category", RIDER_CATEGORIES)

        if from_zone is not None and to_zone is not None:
            fz = validate_non_empty_str(from_zone, "from_zone", min_length=1, max_length=40)
            tz = validate_non_empty_str(to_zone, "to_zone", min_length=1, max_length=40)
            candidates = [
                r
                for r in self._rules
                if r.metric_type == "ZONE_PAIR"
                and r.rider_category == cat
                and r.from_zone == fz
                and r.to_zone == tz
                and r.is_effective_on(target_date)
            ]
            candidates.sort(key=lambda r: r.effective_from, reverse=True)
        elif metric_value is not None:
            mv = validate_decimal(metric_value, "metric_value", allow_none=False, minimum=Decimal("0"), max_scale=2)
            candidates = [
                r
                for r in self._rules
                if r.metric_type in ("DISTANCE_KM", "STATION_COUNT")
                and r.rider_category == cat
                and r.min_value is not None
                and r.min_value <= mv
                and (r.max_value is None or r.max_value >= mv)
                and r.is_effective_on(target_date)
            ]
            candidates.sort(key=lambda r: (r.effective_from, r.min_value), reverse=True)
        else:
            candidates = [
                r
                for r in self._rules
                if r.metric_type == "FLAT"
                and r.rider_category == cat
                and r.is_effective_on(target_date)
            ]
            candidates.sort(key=lambda r: r.effective_from, reverse=True)

        if not candidates:
            raise FareNotAvailableError(
                f"No active {self.mode_id} fare rule for category={cat}, "
                f"from={from_zone}, to={to_zone}, metric={metric_value} on {target_date}."
            )
        return candidates[0]


class BRTSFareCalculator(FareCalculator):
    """BRTS (Janmarg) fare calculator supporting zone-pair and valid BRTS rules."""

    @property
    def mode_id(self) -> str:
        return "BRTS"

    @property
    def default_rider_category(self) -> str:
        return "ADULT"

    def calculate_fare(
        self,
        *,
        query_date: date,
        rider_category: str | None = None,
        uses_smart_card: bool = False,
        from_zone: str | None = None,
        to_zone: str | None = None,
        metric_value: Decimal | int | str | None = None,
    ) -> Decimal:
        cat = self.default_rider_category if rider_category is None else rider_category
        mv = validate_decimal(metric_value, "metric_value", allow_none=True, minimum=Decimal("0"), max_scale=2)
        rule = self._select_rule(
            query_date=query_date,
            rider_category=cat,
            from_zone=from_zone,
            to_zone=to_zone,
            metric_value=mv,
        )
        return rule.apply_discount(uses_smart_card=uses_smart_card)


class MetroFareCalculator(FareCalculator):
    """Ahmedabad Metro fare calculator supporting zone-pair and slab rules."""

    @property
    def mode_id(self) -> str:
        return "METRO"

    @property
    def default_rider_category(self) -> str:
        return "STANDARD"

    def calculate_fare(
        self,
        *,
        query_date: date,
        rider_category: str | None = None,
        uses_smart_card: bool = False,
        from_zone: str | None = None,
        to_zone: str | None = None,
        metric_value: Decimal | int | str | None = None,
    ) -> Decimal:
        cat = self.default_rider_category if rider_category is None else rider_category
        mv = validate_decimal(metric_value, "metric_value", allow_none=True, minimum=Decimal("0"), max_scale=2)
        rule = self._select_rule(
            query_date=query_date,
            rider_category=cat,
            from_zone=from_zone,
            to_zone=to_zone,
            metric_value=mv,
        )
        return rule.apply_discount(uses_smart_card=uses_smart_card)


__all__ = [
    "CURRENCY_INR",
    "RIDER_CATEGORIES",
    "METRIC_TYPES",
    "FARE_REVIEW_STATUSES",
    "FARE_DATA_ORIGINS",
    "FareRule",
    "FareCalculator",
    "BRTSFareCalculator",
    "MetroFareCalculator",
]
