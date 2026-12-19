"""Contract tests for P07-T02 time-of-day comparisons."""
from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.analytics.peak_comparison import (
    DEFAULT_WINDOWS,
    Observation,
    TimeWindow,
    classify_service_time,
    compare_peak_cohorts,
    parse_service_time,
)
from routify.exceptions import ValidationError


class TestPeakComparison(unittest.TestCase):
    def obs(self, time, value, group="R1", kind="scheduled", provenance="feed-a"):
        return Observation(time, value, group, kind, "minutes", provenance)

    def test_default_boundaries_are_half_open_and_extended_times_do_not_wrap(self):
        cases = {
            "07:00:00": "MORNING_PEAK", "10:59:59": "MORNING_PEAK",
            "11:00:00": "OFF_PEAK", "16:59:59": "OFF_PEAK",
            "17:00:00": "EVENING_PEAK", "20:59:59": "EVENING_PEAK",
            "21:00:00": "OUTSIDE_DEFINED_WINDOWS", "25:15:00": "OUTSIDE_DEFINED_WINDOWS",
            None: "OUTSIDE_DEFINED_WINDOWS",
        }
        for time, cohort in cases.items():
            with self.subTest(time=time):
                self.assertEqual(classify_service_time(time), cohort)
        self.assertEqual(parse_service_time("25:15:00"), 90900)

    def test_custom_windows_and_validation(self):
        windows = (TimeWindow("MORNING_PEAK", "06:00:00", "09:00:00"),)
        self.assertEqual(classify_service_time("08:59:59", windows), "MORNING_PEAK")
        with self.assertRaises(ValidationError):
            TimeWindow("OFF_PEAK", "12:00:00", "11:00:00")
        overlapping = (DEFAULT_WINDOWS[0], TimeWindow("OFF_PEAK", "10:00:00", "13:00:00"))
        with self.assertRaises(ValidationError):
            classify_service_time("08:00:00", overlapping)
        with self.assertRaises(ValidationError):
            classify_service_time("7:00", DEFAULT_WINDOWS)

    def test_groups_are_separate_statistics_delegate_and_comparisons(self):
        values = [
            self.obs("08:00:00", 44), self.obs("09:00:00", 44),
            self.obs("12:00:00", 40), self.obs("17:00:00", 52),
            self.obs("21:00:00", 99), self.obs("08:30:00", 100, group="R2"),
        ]
        result = compare_peak_cohorts(values, grain="route", measurement_type="scheduled", unit="minutes")
        self.assertEqual([group.group_id for group in result.groups], ["R1", "R2"])
        first = result.groups[0]
        cohorts = {cohort.cohort: cohort for cohort in first.cohorts}
        self.assertEqual(cohorts["MORNING_PEAK"].statistics.mean, 44)
        self.assertEqual(cohorts["OFF_PEAK"].statistics.mean, 40)
        self.assertEqual(cohorts["OUTSIDE_DEFINED_WINDOWS"].statistics.mean, 99)
        self.assertEqual(cohorts["MORNING_PEAK"].provenance, ("feed-a",))
        self.assertEqual(first.comparisons[0].absolute_delta, 4)
        self.assertEqual(first.comparisons[0].percentage_delta, 10)
        self.assertEqual(first.comparisons[1].absolute_delta, 12)

    def test_missing_nan_and_empty_cohorts_are_reported_via_statistics_api(self):
        result = compare_peak_cohorts(
            [self.obs("08:00:00", None), self.obs("08:30:00", math.nan)],
            grain="stop_pair", measurement_type="scheduled", unit="minutes",
        )
        morning = result.groups[0].cohorts[0].statistics
        self.assertEqual(morning.status, "UNAVAILABLE")
        self.assertEqual(morning.missing_count, 1)
        self.assertEqual(morning.excluded_nan_count, 1)
        self.assertEqual(result.groups[0].comparisons[0].status, "UNAVAILABLE")

    def test_zero_baseline_and_metadata_validation(self):
        result = compare_peak_cohorts(
            [self.obs("08:00:00", 2), self.obs("12:00:00", 0)],
            grain="corridor", measurement_type="scheduled", unit="minutes",
        )
        self.assertIsNone(result.groups[0].comparisons[0].percentage_delta)
        with self.assertRaises(ValidationError):
            compare_peak_cohorts([self.obs("08:00:00", 2, kind="measured")], grain="route", measurement_type="scheduled", unit="minutes")
        with self.assertRaises(ValidationError):
            compare_peak_cohorts([], grain="network", measurement_type="scheduled", unit="minutes")
        with self.assertRaises(ValidationError):
            compare_peak_cohorts([self.obs("08:00:00", math.inf)], grain="route", measurement_type="scheduled", unit="minutes")

    def test_deterministic_result(self):
        data = [self.obs("08:00:00", 3), self.obs("12:00:00", 2)]
        self.assertEqual(
            compare_peak_cohorts(data, grain="route", measurement_type="scheduled", unit="minutes"),
            compare_peak_cohorts(data, grain="route", measurement_type="scheduled", unit="minutes"),
        )


if __name__ == "__main__":
    unittest.main()
