"""Focused contract tests for P07-T03 commuting expenditure."""
from __future__ import annotations

import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.analytics.expenditure import (
    CommutingConfiguration,
    DiscountMetadata,
    FareComponent,
    calculate_commuting_expenditure,
)
from routify.engine.calculators import FareCalculationResult, calculate_mode_fare
from routify.exceptions import ValidationError
from routify.models.fare import FareRule


EFF_FROM = date(2026, 1, 1)
QUERY_DATE = date(2026, 6, 1)


def component(mode="BRTS", amount=Decimal("10.00"), status="VERIFIED", **kwargs):
    defaults = {"provenance": "source:A", "fare_rule_id": "rule:A", "effective_from": EFF_FROM}
    defaults.update(kwargs)
    return FareComponent(mode, amount, status, **defaults)


class TestCommutingConfiguration(unittest.TestCase):
    def test_week_days_are_explicit_month_days_default_to_24_and_round_trip_is_fixed(self):
        config = CommutingConfiguration(commuting_days_per_week=3)
        self.assertEqual(config.commuting_days_per_month, 24)
        self.assertEqual(config.round_trip_multiplier, 2)
        self.assertEqual(CommutingConfiguration(6, 18).commuting_days_per_month, 18)

    def test_invalid_day_counts_rejected_including_bool_and_non_integer(self):
        for value in (0, -1, True, False, 2.5, "5", None):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                CommutingConfiguration(value)
            with self.subTest(month=value), self.assertRaises(ValidationError):
                CommutingConfiguration(5, value)

    def test_round_trip_multiplier_cannot_be_overridden(self):
        with self.assertRaises(TypeError):
            CommutingConfiguration(5, round_trip_multiplier=3)


class TestCommutingExpenditure(unittest.TestCase):
    def setUp(self):
        self.config = CommutingConfiguration(commuting_days_per_week=5)

    def calculate(self, items, **kwargs):
        return calculate_commuting_expenditure(items, configuration=self.config, **kwargs)

    def test_independent_one_way_daily_weekly_monthly_example(self):
        result = self.calculate(
            [component(amount=Decimal("10.00")), component(mode="METRO", amount=Decimal("15.00"), provenance="source:B")],
            query_date=QUERY_DATE,
        )
        self.assertEqual(result.one_way_fare_inr, Decimal("25.00"))
        self.assertEqual(result.daily_commuting_expenditure_inr, Decimal("50.00"))
        self.assertEqual(result.weekly_expenditure_inr, Decimal("250.00"))
        self.assertEqual(result.monthly_expenditure_inr, Decimal("1200.00"))
        self.assertEqual(result.status, "VERIFIED")
        self.assertEqual(result.currency, "INR")
        self.assertTrue(result.is_available())

    def test_monthly_configuration_is_customizable(self):
        result = calculate_commuting_expenditure(
            [component(amount=Decimal("2.50"))],
            configuration=CommutingConfiguration(3, 10),
        )
        self.assertEqual(result.daily_commuting_expenditure_inr, Decimal("5.00"))
        self.assertEqual(result.weekly_expenditure_inr, Decimal("15.00"))
        self.assertEqual(result.monthly_expenditure_inr, Decimal("50.00"))

    def test_all_provisional_and_mixed_components_remain_provisional(self):
        for parts in (
            [component(status="PROVISIONAL"), component(mode="METRO", amount=Decimal("2"), status="PROVISIONAL")],
            [component(), component(mode="METRO", amount=Decimal("2"), status="PROVISIONAL")],
        ):
            with self.subTest(parts=parts):
                result = self.calculate(parts)
                self.assertEqual(result.status, "PROVISIONAL")
                self.assertEqual(result.one_way_fare_inr, Decimal("12.00"))

    def test_unavailable_component_makes_all_totals_unavailable_and_retains_components(self):
        parts = [component(), component(mode="AMTS", amount=None, status="UNAVAILABLE", provenance=None, unavailable_reason="official_fare_unavailable")]
        result = self.calculate(parts)
        self.assertEqual(result.status, "UNAVAILABLE")
        self.assertIsNone(result.one_way_fare_inr)
        self.assertIsNone(result.daily_commuting_expenditure_inr)
        self.assertIsNone(result.weekly_expenditure_inr)
        self.assertIsNone(result.monthly_expenditure_inr)
        self.assertEqual(len(result.components), 2)
        self.assertEqual(result.unavailable_reasons, ("official_fare_unavailable",))

    def test_empty_journey_is_unavailable_not_zero(self):
        result = self.calculate([])
        self.assertEqual(result.status, "UNAVAILABLE")
        self.assertIsNone(result.one_way_fare_inr)
        self.assertEqual(result.unavailable_reasons, ("journey_has_no_fare_components",))

    def test_decimal_sum_and_products_preserve_fractional_precision_without_rounding(self):
        first = Decimal("0.12345678901234567890123456789")
        result = calculate_commuting_expenditure(
            [component(amount=first), component(mode="METRO", amount=Decimal("0.00000000000000000000000000011"))],
            configuration=CommutingConfiguration(2, 24),
        )
        expected = Decimal("0.12345678901234567890123456800")
        self.assertEqual(result.one_way_fare_inr, expected)
        self.assertEqual(result.daily_commuting_expenditure_inr, expected * 2)
        self.assertEqual(result.monthly_expenditure_inr, expected * 48)
        self.assertIsInstance(result.monthly_expenditure_inr, Decimal)

    def test_rejects_float_negative_nan_infinity_invalid_decimal_and_unsupported_types(self):
        invalid = (-1, Decimal("-0.01"), Decimal("NaN"), Decimal("Infinity"), float("inf"), 0.1, "1.00", object())
        for amount in invalid:
            with self.subTest(amount=amount), self.assertRaises(ValidationError):
                component(amount=amount)
        with self.assertRaises(ValidationError):
            DiscountMetadata(Decimal("NaN"), False, False, "source")

    def test_provenance_and_effective_dates_are_retained_deterministically(self):
        parts = [
            component(provenance="source:B", effective_to=date(2027, 1, 1)),
            component(mode="METRO", provenance="source:A", effective_from=date(2026, 3, 1)),
        ]
        first = self.calculate(parts, query_date=QUERY_DATE)
        second = self.calculate(parts, query_date=QUERY_DATE)
        self.assertEqual(first, second)
        self.assertEqual(first.provenance, ("source:A", "source:B"))
        self.assertEqual(first.effective_dates, (date(2026, 1, 1), date(2026, 3, 1), date(2027, 1, 1)))
        self.assertIsNone(component(provenance=None, status="PROVISIONAL").provenance)

    def test_expired_or_not_yet_effective_rule_makes_total_unavailable(self):
        expired = self.calculate([component(effective_to=date(2026, 5, 31))], query_date=QUERY_DATE)
        future = self.calculate([component(effective_from=date(2026, 7, 1))], query_date=QUERY_DATE)
        self.assertEqual(expired.unavailable_reasons, ("component_0_fare_expired",))
        self.assertEqual(future.unavailable_reasons, ("component_0_fare_not_yet_effective",))
        self.assertIsNone(expired.monthly_expenditure_inr)

    def test_currency_conflict_rejected(self):
        with self.assertRaises(ValidationError):
            self.calculate([component(), component(mode="METRO", amount=Decimal("5"), currency="USD")])

    def test_discount_requires_verified_eligibility_and_is_reported(self):
        discount = DiscountMetadata(Decimal("10.00"), True, True, "official:card-rule")
        result = self.calculate([component(amount=Decimal("9.00"), discount=discount)])
        self.assertTrue(result.discounts_applied)
        self.assertEqual(result.status, "VERIFIED")
        self.assertEqual(result.one_way_fare_inr, Decimal("9.00"))
        with self.assertRaises(ValidationError):
            DiscountMetadata(Decimal("10"), True, False, "source")
        with self.assertRaises(ValidationError):
            component(status="PROVISIONAL", discount=discount)

    def test_unapplied_discount_is_retained_without_claiming_it_was_used(self):
        discount = DiscountMetadata(Decimal("10.00"), False, False, "official:published-policy")
        result = self.calculate([component(discount=discount)])
        self.assertFalse(result.discounts_applied)
        self.assertEqual(result.one_way_fare_inr, Decimal("10.00"))

    def test_phase6_adapter_preserves_status_and_does_not_invent_discount(self):
        phase6 = FareCalculationResult(
            status="PROVISIONAL", mode_id="METRO", amount_inr=Decimal("10.00"),
            base_fare_inr=Decimal("10.00"), discount_applied_pct=Decimal("0.00"),
            fare_rule_id="metro-review", effective_from=EFF_FROM,
            data_origin="manual_verified", review_status="REQUIRES_REVIEW", source_record_id="gmrc-source",
        )
        mapped = FareComponent.from_phase6_result(phase6)
        self.assertEqual(mapped.status, "PROVISIONAL")
        self.assertEqual(mapped.discount, None)
        result = self.calculate([mapped], query_date=QUERY_DATE)
        self.assertEqual(result.status, "PROVISIONAL")
        self.assertFalse(result.discounts_applied)
        self.assertEqual(result.provenance, ("gmrc-source",))

    def test_phase6_calculator_keeps_amts_unavailable_and_brtS_provisional(self):
        amts = calculate_mode_fare(mode_id="AMTS", rules=[], query_date=QUERY_DATE)
        self.assertEqual(FareComponent.from_phase6_result(amts).status, "UNAVAILABLE")
        rule = FareRule(
            fare_rule_id="community-brts", mode_id="BRTS", metric_type="FLAT",
            base_fare_inr=Decimal("12.00"), effective_from=EFF_FROM,
            data_origin="gtfs_community", source_record_id="gtfs-record",
            review_status="PARTIALLY_VERIFIED",
        )
        brts = calculate_mode_fare(mode_id="BRTS", rules=[rule], query_date=QUERY_DATE)
        mapped = FareComponent.from_phase6_result(brts)
        result = self.calculate([mapped], query_date=QUERY_DATE)
        self.assertEqual(result.status, "PROVISIONAL")
        self.assertEqual(result.one_way_fare_inr, Decimal("12.00"))

    def test_unavailable_component_shapes_and_invalid_metadata(self):
        with self.assertRaises(ValidationError):
            FareComponent("AMTS", Decimal("0"), "UNAVAILABLE")
        with self.assertRaises(ValidationError):
            FareComponent("BRTS", None, "VERIFIED")
        with self.assertRaises(ValidationError):
            FareComponent("BRTS", Decimal("1.00"), "VERIFIED", provenance=None)
        with self.assertRaises(ValidationError):
            FareComponent("AMTS", None, "UNAVAILABLE", currency="US")
        with self.assertRaises(ValidationError):
            FareComponent("AMTS", None, "UNAVAILABLE", effective_from=date(2026, 2, 1), effective_to=date(2026, 1, 1))
        with self.assertRaises(ValidationError):
            calculate_commuting_expenditure([component()], configuration=object())

    def test_phase6_adapter_does_not_upgrade_unverified_provenance(self):
        result = FareCalculationResult(
            status="VERIFIED", mode_id="BRTS", amount_inr=Decimal("10.00"),
            base_fare_inr=Decimal("10.00"), discount_applied_pct=Decimal("0.00"),
            fare_rule_id="synthetic-rule", effective_from=EFF_FROM,
            data_origin="synthetic", review_status="VERIFIED", source_record_id="synthetic-source",
        )
        mapped = FareComponent.from_phase6_result(result)
        self.assertEqual(mapped.status, "PROVISIONAL")
        self.assertEqual(mapped.provenance, "synthetic-source")


if __name__ == "__main__":
    unittest.main()
