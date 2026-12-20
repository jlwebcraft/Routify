"""Smoke and contract tests for the Phase 8 Matplotlib chart generators."""
from __future__ import annotations

import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from typing import Literal, cast

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from matplotlib.figure import Figure

from routify.analytics import (
    CommutingConfiguration,
    FareComponent,
    Observation,
    calculate_commuting_expenditure,
    compare_peak_cohorts,
)
from routify.engine.scoring import StabilityIndicator
from routify.exceptions import ValidationError
from routify.viz import (
    CostDurationPoint,
    JourneyBreakdown,
    StabilityObservation,
    plot_cost_duration_tradeoff,
    plot_journey_breakdown,
    plot_monthly_expenditure,
    plot_peak_offpeak_comparison,
    plot_stability_distribution,
)


class VisualizationTests(unittest.TestCase):
    def assert_png(self, figure: Figure) -> None:
        self.assertIsInstance(figure, Figure)
        self.assertEqual(figure.canvas.__class__.__name__, "FigureCanvasAgg")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "chart.png"
            figure.savefig(path, format="png")
            self.assertGreater(path.stat().st_size, 0)

    @staticmethod
    def text_content(figure: Figure) -> str:
        parts: list[str] = []
        for axis in figure.axes:
            parts.extend(text.get_text() for text in [*axis.texts, axis.title, axis.xaxis.label, axis.yaxis.label])
            parts.extend(text.get_text() for text in [*axis.get_xticklabels(), *axis.get_yticklabels()])
            legend = axis.get_legend()
            if legend is not None:
                parts.extend(text.get_text() for text in legend.get_texts())
                if legend.get_title() is not None:
                    parts.append(legend.get_title().get_text())
        return " ".join(parts)

    def test_journey_breakdown_has_component_units_badge_and_png(self) -> None:
        figure = plot_journey_breakdown([
            JourneyBreakdown("AMTS + walk", 24, 8, 6, "scheduled", "synthetic:test_visualizations"),
            JourneyBreakdown("Metro", 18, None, 4, "headway_estimated", "synthetic:test_visualizations"),
        ])
        content = self.text_content(figure)
        self.assertIn("Scheduled Ride", content)
        self.assertIn("Headway-Estimated Wait", content)
        self.assertIn("Estimated Walk", content)
        self.assertIn("minutes", content)
        self.assertIn("synthetic:test_visualizations", content)
        self.assertIn("unavailable", content)
        self.assert_png(figure)

    def test_cost_duration_tradeoff_preserves_fare_status_and_provenance(self) -> None:
        figure = plot_cost_duration_tradeoff([
            CostDurationPoint("Bus", "AMTS", 32, Decimal("12.00"), "PROVISIONAL", "scheduled", "synthetic:test_visualizations"),
            CostDurationPoint("Rail", "Metro", None, None, "UNAVAILABLE", "headway_estimated", "synthetic:test_visualizations"),
            CostDurationPoint("Combined", "BRTS + Metro", 28, Decimal("20"), "VERIFIED", "measured", "synthetic:test_visualizations"),
        ])
        content = self.text_content(figure)
        self.assertIn("minutes", content)
        self.assertIn("INR", content)
        self.assertIn("fare provisional", content.lower())
        self.assertIn("fare unavailable", content.lower())
        self.assertIn("synthetic:test_visualizations", content)
        self.assert_png(figure)

    def test_peak_offpeak_comparison_has_analyst_window_badge_and_png(self) -> None:
        def result(kind: str, values: tuple[tuple[str, float], ...]):
            measurement_type = cast("Literal['scheduled', 'headway_estimated']", kind)
            return compare_peak_cohorts(
                [Observation(time, value, "corridor-A", measurement_type, "minutes", "synthetic:test_visualizations") for time, value in values],
                grain="corridor", measurement_type=measurement_type, unit="minutes",
            )

        scheduled = result("scheduled", (("07:30:00", 30), ("12:30:00", 28), ("18:00:00", 34)))
        waiting = result("headway_estimated", (("07:30:00", 8), ("12:30:00", 12), ("18:00:00", 10)))
        figure = plot_peak_offpeak_comparison(scheduled, waiting, group_id="corridor-A")
        content = self.text_content(figure)
        self.assertIn("Scheduled", content)
        self.assertIn("Headway-Estimated", content)
        self.assertIn("Analyst-defined windows", content)
        self.assertIn("minutes", content)
        self.assert_png(figure)

    def test_monthly_expenditure_shows_day_counts_status_and_unknown(self) -> None:
        standard = calculate_commuting_expenditure(
            [FareComponent("AMTS", Decimal("20"), "PROVISIONAL", "synthetic:test_visualizations")],
            configuration=CommutingConfiguration(5, 20),
        )
        smart_card_unavailable = calculate_commuting_expenditure(
            [FareComponent("AMTS", None, "UNAVAILABLE", unavailable_reason="no verified smart-card rule")],
            configuration=CommutingConfiguration(5, 22),
        )
        figure = plot_monthly_expenditure(standard, smart_card_unavailable)
        content = self.text_content(figure)
        self.assertIn("20 commute days", content)
        self.assertIn("22 commute days", content)
        self.assertIn("Provisional", content)
        self.assertIn("UNAVAILABLE", content)
        self.assertIn("INR", content)
        self.assert_png(figure)

    def test_stability_distribution_is_explicitly_heuristic_and_png(self) -> None:
        figure = plot_stability_distribution([
            StabilityObservation("Route A", StabilityIndicator(82.0, 2, 2, 12.0, 0.0, "synthetic fixture"), "synthetic:test_visualizations"),
            StabilityObservation("Route B", StabilityIndicator(64.0, 3, 2, 18.0, 0.33, "synthetic fixture"), "synthetic:test_visualizations"),
        ])
        content = self.text_content(figure)
        self.assertIn("Heuristic Journey Stability Indicator", content)
        self.assertIn("Heuristic / estimated", content)
        self.assertIn("not empirical reliability", content)
        self.assertIn("synthetic:test_visualizations", content)
        self.assert_png(figure)

    def test_invalid_or_ambiguous_chart_inputs_are_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            JourneyBreakdown("bad", float("nan"), 1, 1, "scheduled")
        with self.assertRaises(ValidationError):
            CostDurationPoint("bad", "AMTS", 12, Decimal("1"), "UNAVAILABLE", "scheduled")
        with self.assertRaises(ValidationError):
            plot_peak_offpeak_comparison(
                compare_peak_cohorts([], grain="corridor", measurement_type="scheduled", unit="minutes"),
                compare_peak_cohorts([], grain="corridor", measurement_type="scheduled", unit="minutes"),
                group_id="missing",
            )


if __name__ == "__main__":
    unittest.main()
