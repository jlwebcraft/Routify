"""Focused unit tests for P07-T01 NumPy statistics contracts."""
from __future__ import annotations

import math
import sys
import unittest
from dataclasses import FrozenInstanceError
from decimal import Decimal
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.analytics.numpy_stats import MEASUREMENT_TYPES, calculate_statistics
from routify.exceptions import ValidationError


class TestNumpyStatistics(unittest.TestCase):
    def calculate(self, values, **metadata):
        return calculate_statistics(values, measurement_type="measured", unit="minutes", **metadata)

    def test_methodology_reference_statistics_and_linear_percentiles(self):
        result = self.calculate([30, 35, 40, 55], provenance="verified_source_record")

        self.assertEqual(result.status, "AVAILABLE")
        self.assertEqual(result.mean, 40.0)
        self.assertEqual(result.median, 37.5)
        self.assertAlmostEqual(result.standard_deviation, 10.801234497346433, places=12)
        # Independently computed linear positions are (n - 1) * q.
        self.assertEqual(result.p25, 33.75)
        self.assertEqual(result.p50, 37.5)
        self.assertEqual(result.p75, 43.75)
        self.assertEqual(result.p90, 50.5)
        self.assertAlmostEqual(result.p95, 52.75, places=12)
        self.assertEqual(result.input_count, 4)
        self.assertEqual(result.valid_count, 4)
        self.assertEqual(result.provenance, "verified_source_record")
        self.assertTrue(result.is_available())

    def test_all_measurement_types_and_provenance_are_retained(self):
        for measurement_type in MEASUREMENT_TYPES:
            with self.subTest(measurement_type=measurement_type):
                result = calculate_statistics(
                    [1, 2],
                    measurement_type=measurement_type,
                    unit="minutes",
                    provenance=None,
                )
                self.assertEqual(result.measurement_type, measurement_type)
                self.assertIsNone(result.provenance)

        source = "source:GTFS-trip-42"
        self.assertEqual(self.calculate([1], provenance=source).provenance, source)

    def test_per_observation_measurement_types_must_be_homogeneous(self):
        accepted = calculate_statistics(
            [1, 2, 3],
            measurement_type="scheduled",
            measurement_types=["scheduled", "scheduled", "scheduled"],
            unit="minutes",
        )
        self.assertTrue(accepted.is_available())
        with self.assertRaises(ValidationError):
            calculate_statistics(
                [1, 2],
                measurement_type="measured",
                measurement_types=["measured", "scheduled"],
                unit="minutes",
            )
        with self.assertRaises(ValidationError):
            calculate_statistics(
                [1, 2],
                measurement_type=["measured", "scheduled"],
                unit="minutes",
            )
        with self.assertRaises(ValidationError):
            calculate_statistics(
                [1, 2],
                measurement_type="measured",
                measurement_types=["measured", object()],
                unit="minutes",
            )
        with self.assertRaises(ValidationError):
            calculate_statistics(
                [1, 2],
                measurement_type="measured",
                measurement_types=["measured"],
                unit="minutes",
            )

    def test_nan_is_excluded_and_counted_separately_from_missing(self):
        result = self.calculate([10.0, math.nan, None, 20.0, float("nan")])
        self.assertEqual(result.input_count, 5)
        self.assertEqual(result.valid_count, 2)
        self.assertEqual(result.missing_count, 1)
        self.assertEqual(result.excluded_nan_count, 2)
        self.assertEqual(result.mean, 15.0)

    def test_only_nan_is_unavailable_and_reports_exclusions(self):
        result = self.calculate([np.nan, float("nan")])
        self.assertEqual(result.status, "UNAVAILABLE")
        self.assertFalse(result.is_available())
        self.assertEqual(result.input_count, 2)
        self.assertEqual(result.valid_count, 0)
        self.assertEqual(result.excluded_nan_count, 2)
        self.assertIsNone(result.mean)
        self.assertIsNone(result.standard_deviation)

    def test_initially_empty_input_is_unavailable_not_zero(self):
        result = self.calculate([])
        self.assertEqual(result.status, "UNAVAILABLE")
        self.assertEqual(result.input_count, 0)
        self.assertEqual(result.valid_count, 0)
        self.assertEqual(result.missing_count, 0)
        self.assertEqual(result.excluded_nan_count, 0)
        self.assertIsNone(result.mean)

    def test_none_is_missing_and_not_a_nan(self):
        result = self.calculate([None, 4.0, None])
        self.assertEqual(result.missing_count, 2)
        self.assertEqual(result.excluded_nan_count, 0)
        self.assertEqual(result.valid_count, 1)
        self.assertEqual(result.standard_deviation, 0.0)

    def test_positive_and_negative_infinity_are_rejected(self):
        for values in ([math.inf], [-math.inf], [1.0, math.inf], [-math.inf, 1.0]):
            with self.subTest(values=values), self.assertRaises(ValidationError):
                self.calculate(values)

    def test_invalid_observation_types_are_rejected(self):
        for value in ("12", object(), True, False, 1 + 2j, Decimal("Infinity")):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                self.calculate([1, value])

    def test_non_iterable_and_invalid_metadata_are_rejected(self):
        with self.assertRaises(ValidationError):
            self.calculate(None)
        for measurement_type in ("MEASURED", "live", None, 3):
            with self.subTest(measurement_type=measurement_type), self.assertRaises(ValidationError):
                calculate_statistics([1], measurement_type=measurement_type, unit="minutes")
        for unit in ("", "   ", None):
            with self.subTest(unit=unit), self.assertRaises(ValidationError):
                calculate_statistics([1], measurement_type="measured", unit=unit)
        with self.assertRaises(ValidationError):
            calculate_statistics([1], measurement_type="measured", unit="minutes", provenance=" ")

    def test_one_two_negative_and_repeated_observations(self):
        one = self.calculate([7])
        self.assertEqual(one.mean, 7.0)
        self.assertEqual(one.standard_deviation, 0.0)

        two = self.calculate([1, 3])
        self.assertEqual(two.mean, 2.0)
        self.assertEqual(two.median, 2.0)
        self.assertAlmostEqual(two.standard_deviation, math.sqrt(2.0))

        negative = self.calculate([-4, -2, 0])
        self.assertEqual(negative.mean, -2.0)
        repeated = self.calculate([5, 5, 5, 5])
        self.assertEqual(repeated.standard_deviation, 0.0)
        self.assertEqual(repeated.p95, 5.0)

    def test_large_finite_values_and_unrepresentable_outputs(self):
        large = self.calculate([1e300, 1e300])
        self.assertEqual(large.mean, 1e300)
        self.assertEqual(large.standard_deviation, 0.0)
        with self.assertRaises(ValidationError):
            self.calculate([-1.7e308, 1.7e308])

    def test_all_returned_statistics_are_finite_and_deterministic(self):
        first = self.calculate([0.1, 0.2, 0.3, 0.4, 0.5])
        second = self.calculate([0.1, 0.2, 0.3, 0.4, 0.5])
        fields = (
            first.mean,
            first.median,
            first.standard_deviation,
            first.p25,
            first.p50,
            first.p75,
            first.p90,
            first.p95,
        )
        self.assertTrue(all(value is not None and math.isfinite(value) for value in fields))
        self.assertEqual(first, second)

    def test_result_is_immutable(self):
        result = self.calculate([1, 2])
        with self.assertRaises(FrozenInstanceError):
            result.mean = 100.0


if __name__ == "__main__":
    unittest.main()
