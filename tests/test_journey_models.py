"""Pure unit tests for Phase 4 Checkpoint D: Journey and JourneySegment domain models.

All fixtures below are synthetic test records and require no live PostgreSQL connection.
"""
from __future__ import annotations

import sys
import unittest
from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.exceptions import ValidationError
from routify.models import Journey, JourneySegment, TransitSegment, WalkSegment


def _walk(**overrides) -> WalkSegment:
    base = dict(
        segment_order=1,
        from_stop_id="STOP_A",
        to_stop_id="STOP_B",
        duration_min=Decimal("4.50"),
        distance_m=Decimal("320.00"),
        wait_min=Decimal("0.00"),
        duration_basis="walk_estimated",
        fare_inr=None,
    )
    base.update(overrides)
    return WalkSegment(**base)


def _transit(**overrides) -> TransitSegment:
    base = dict(
        segment_order=2,
        route_id="BRTS_TEST_1",
        from_stop_id="STOP_B",
        to_stop_id="STOP_C",
        duration_min=Decimal("18.00"),
        distance_m=Decimal("5200.00"),
        wait_min=Decimal("6.00"),
        duration_basis="headway_estimated",
        fare_inr=Decimal("10.00"),
    )
    base.update(overrides)
    return TransitSegment(**base)


def _journey(**overrides) -> Journey:
    base = dict(
        origin_stop_id="STOP_A",
        destination_stop_id="STOP_C",
        period_type="ALL_DAY",
        total_duration_min=Decimal("28.50"),
        total_walk_m=Decimal("320.00"),
        total_wait_min=Decimal("6.00"),
        transfer_count=0,
        total_fare_inr=Decimal("10.00"),
        composite_score=Decimal("78.50"),
        heuristic_stability_indicator=Decimal("65.25"),
        segments=[_walk(), _transit()],
        created_at=datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc),
    )
    base.update(overrides)
    return Journey(**base)


class TestJourneySegmentHierarchy(unittest.TestCase):
    def test_abc_cannot_be_instantiated_and_inheritance(self):
        with self.assertRaises(TypeError):
            JourneySegment(  # type: ignore[abstract]
                segment_order=1,
                from_stop_id="A",
                to_stop_id="B",
                duration_min=Decimal("1.00"),
                distance_m=Decimal("10.00"),
                wait_min=Decimal("0.00"),
                duration_basis="walk_estimated",
            )

        w = _walk()
        t = _transit()
        self.assertIsInstance(w, JourneySegment)
        self.assertIsInstance(t, JourneySegment)
        self.assertEqual(w.segment_type, "WALK")
        self.assertEqual(t.segment_type, "TRANSIT")
        self.assertFalse(w.is_transit())
        self.assertTrue(t.is_transit())
        self.assertIsNone(w.route_id)
        self.assertEqual(t.route_id, "BRTS_TEST_1")

        # Immutability
        with self.assertRaises(FrozenInstanceError):
            w.route_id = "BRTS_TEST_1"  # type: ignore[misc]

    def test_walk_segment_validation(self):
        w_sched = _walk(duration_basis="scheduled", fare_inr=Decimal("0.00"))
        self.assertEqual(w_sched.duration_basis, "scheduled")
        self.assertEqual(w_sched.fare_inr, Decimal("0.00"))

        w_none = _walk(fare_inr=None)
        self.assertIsNone(w_none.fare_inr)

        for overrides in (
            {"route_id": "BRTS_1"},
            {"route_id": ""},
            {"duration_basis": "live_gps"},
            {"duration_min": Decimal("-0.01")},
            {"distance_m": Decimal("-1.00")},
            {"wait_min": Decimal("-0.50")},
            {"fare_inr": Decimal("-5.00")},
            {"segment_order": 0},
            {"segment_order": True},
        ):
            with self.assertRaises(ValidationError, msg=f"Should reject {overrides}"):
                _walk(**overrides)

    def test_transit_segment_validation(self):
        t_unpriced = _transit(fare_inr=None, duration_basis="scheduled")
        self.assertIsNone(t_unpriced.fare_inr)
        self.assertEqual(t_unpriced.duration_basis, "scheduled")

        for overrides in (
            {"route_id": ""},
            {"route_id": "   "},
            {"route_id": None},
            {"route_id": "R" * 49},
            {"duration_basis": "estimated"},
            {"duration_min": Decimal("-1.00")},
            {"distance_m": Decimal("-1.00")},
            {"wait_min": Decimal("-1.00")},
            {"fare_inr": Decimal("-1.00")},
        ):
            with self.assertRaises(ValidationError, msg=f"Should reject {overrides}"):
                _transit(**overrides)

    def test_procedure_payload_contract(self):
        p_walk = _walk().to_procedure_payload()
        self.assertEqual(p_walk["segment_type"], "WALK")
        self.assertIsNone(p_walk["route_id"])
        self.assertIsNone(p_walk["fare_inr"])

        p_tr = _transit().to_procedure_payload()
        self.assertEqual(p_tr["segment_type"], "TRANSIT")
        self.assertEqual(p_tr["route_id"], "BRTS_TEST_1")
        self.assertEqual(p_tr["fare_inr"], "10.00")


class TestJourneyAggregate(unittest.TestCase):
    def test_valid_journey_ordering_and_external_mutation_isolation(self):
        segs = [_walk(), _transit()]
        j = _journey(segments=segs, user_id=None, journey_id=42)
        self.assertEqual(j.journey_id, 42)
        self.assertIsNone(j.user_id)
        self.assertIsInstance(j.segments, tuple)
        self.assertEqual(len(j.segments), 2)
        self.assertTrue(j.has_known_fare())

        # Mutating caller list cannot mutate aggregate
        segs.clear()
        self.assertEqual(len(j.segments), 2)
        self.assertEqual(len(j.to_procedure_segments_payload()), 2)

        # Does not silently recalculate or overwrite caller-supplied totals
        j_diff = _journey(total_duration_min=Decimal("99.00"), total_fare_inr=Decimal("25.00"))
        self.assertEqual(j_diff.total_duration_min, Decimal("99.00"))
        self.assertEqual(j_diff.total_fare_inr, Decimal("25.00"))

    def test_segment_order_continuity_and_type_rejections(self):
        # Empty or invalid collection
        for bad_segs in ([], (), "not-segments", [object()], [_walk(), "bad"]):
            with self.assertRaises(ValidationError):
                _journey(segments=bad_segs)

        # Duplicate segment_order
        with self.assertRaises(ValidationError):
            _journey(segments=[_walk(segment_order=1), _transit(segment_order=1)])

        # Out-of-order segment_order
        with self.assertRaises(ValidationError):
            _journey(
                origin_stop_id="STOP_B",
                destination_stop_id="STOP_B",
                segments=[
                    _transit(segment_order=2, from_stop_id="STOP_B", to_stop_id="STOP_C"),
                    _walk(segment_order=1, from_stop_id="STOP_C", to_stop_id="STOP_B"),
                ],
            )

        # Wrong origin / destination
        with self.assertRaises(ValidationError):
            _journey(origin_stop_id="WRONG_ORIGIN")
        with self.assertRaises(ValidationError):
            _journey(destination_stop_id="WRONG_DEST")

        # Discontinuous consecutive segments
        with self.assertRaises(ValidationError):
            _journey(segments=[_walk(to_stop_id="STOP_X"), _transit(from_stop_id="STOP_B")])

    def test_nullable_vs_zero_fare_integrity(self):
        j_unknown = _journey(total_fare_inr=None, segments=[_walk(fare_inr=None), _transit(fare_inr=None)])
        self.assertIsNone(j_unknown.total_fare_inr)
        self.assertFalse(j_unknown.has_known_fare())

        j_free = _journey(total_fare_inr=Decimal("0.00"), segments=[_walk(fare_inr=None), _transit(fare_inr=Decimal("0.00"))])
        self.assertEqual(j_free.total_fare_inr, Decimal("0.00"))
        self.assertTrue(j_free.has_known_fare())

    def test_numeric_precision_bounds_and_invalid_numeric_types(self):
        # Maximum valid SQL numeric boundaries accepted
        w_max = _walk(
            duration_min=Decimal("99999.99"),
            distance_m=Decimal("999999.99"),
            wait_min=Decimal("99999.99"),
            fare_inr=Decimal("999999.99"),
        )
        self.assertEqual(w_max.duration_min, Decimal("99999.99"))
        self.assertEqual(w_max.distance_m, Decimal("999999.99"))

        j_max = _journey(
            total_duration_min=Decimal("99999.99"),
            total_walk_m=Decimal("999999.99"),
            total_wait_min=Decimal("99999.99"),
            total_fare_inr=Decimal("999999.99"),
            composite_score=Decimal("100.00"),
            heuristic_stability_indicator=Decimal("100.00"),
        )
        self.assertEqual(j_max.composite_score, Decimal("100.00"))

        # Overflows, negatives, floats, bools, NaN, Infinity, excess scale rejected
        for overrides in (
            {"total_duration_min": Decimal("100000.00")},
            {"total_duration_min": Decimal("-0.01")},
            {"total_duration_min": 28.5},
            {"total_duration_min": True},
            {"total_duration_min": Decimal("NaN")},
            {"total_duration_min": Decimal("Infinity")},
            {"total_duration_min": Decimal("10.123")},
            {"total_walk_m": Decimal("1000000.00")},
            {"total_walk_m": Decimal("-1.00")},
            {"total_wait_min": Decimal("100000.00")},
            {"total_fare_inr": Decimal("1000000.00")},
            {"total_fare_inr": Decimal("-0.01")},
            {"composite_score": Decimal("100.01")},
            {"composite_score": Decimal("-0.01")},
            {"heuristic_stability_indicator": Decimal("100.01")},
            {"heuristic_stability_indicator": Decimal("-0.01")},
            {"transfer_count": -1},
            {"transfer_count": False},
            {"period_type": "WEEKEND"},
            {"user_id": 0},
            {"user_id": True},
            {"journey_id": 0},
            {"journey_id": False},
        ):
            with self.assertRaises(ValidationError, msg=f"Should reject {overrides}"):
                _journey(**overrides)

    def test_datetime_timezone_awareness_enforced(self):
        ist = timezone(timedelta(hours=5, minutes=30))
        j_aware = _journey(created_at=datetime(2026, 12, 19, 15, 30, tzinfo=ist))
        self.assertEqual(j_aware.created_at.utcoffset(), timedelta(hours=5, minutes=30))

        with self.assertRaises(ValidationError):
            _journey(created_at=datetime(2026, 12, 19, 15, 30))

        with self.assertRaises(ValidationError):
            _journey(created_at="2026-12-19T15:30:00+05:30")  # type: ignore[arg-type]

    def test_models_stay_pure_domain(self):
        src = (ROOT / "src" / "routify" / "models" / "journey.py").read_text(encoding="utf-8")
        self.assertNotIn("psycopg", src)
        self.assertNotIn("os.environ", src)


if __name__ == "__main__":
    unittest.main()
