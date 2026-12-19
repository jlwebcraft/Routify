"""Focused unit tests for P06-T02 deterministic journey calculators.

Uses explicitly documented synthetic test fixtures for slab/discount mechanics
alongside verified data-integrity rules (AMTS unavailable, zero invented discounts).
"""
from __future__ import annotations

import math
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.engine.calculators import (
    DEFAULT_WALKING_SPEED_KMPH,
    VERIFIED_METRO_CARD_DISCOUNT_PCT,
    VERIFIED_METRO_DISCOUNT_EFFECTIVE_FROM,
    calculate_mode_fare,
    calculate_waiting_time,
    calculate_waiting_time_from_timetable,
    calculate_walking_duration,
    count_transfers,
    walking_duration_from_edge,
)
from routify.engine.graph import TransitEdge, WalkEdge
from routify.exceptions import ValidationError
from routify.models.fare import FareRule
from routify.models.journey import TransitSegment, WalkSegment
from routify.models.transport import Timetable

_EFF_DATE = date(2026, 5, 18)


def _transit_edge(route_id: str, mode_id: str, src: str, dst: str) -> TransitEdge:
    return TransitEdge(
        route_id=route_id,
        from_stop_id=src,
        to_stop_id=dst,
        mode_id=mode_id,
        direction="UP",
        source_direction="UP",
        from_sequence=1,
        to_sequence=2,
        duration_min=3.0,
        distance_km=1.0,
        duration_basis="scheduled",
        is_estimated=False,
        is_inferred_direction=False,
        data_origin="synthetic",
        source_record_id="SRC_SYN_TEST",
    )


def _walk_edge(src: str, dst: str, dist_m: float = 200.0, method: str = "OSM_NETWORK_DERIVED") -> WalkEdge:
    return WalkEdge(
        from_stop_id=src,
        to_stop_id=dst,
        walk_distance_m=dist_m,
        walk_duration_min=None,
        source_record_id="SRC_SYN_HUB",
        data_origin="manual_verified",
        routing_eligible=True,
        is_fallback=False,
        distance_method=method,
        validation_status="VALIDATED_NETWORK_PATH",
        is_inferred_direction=False,
    )


class TestWalkingCalculations(unittest.TestCase):
    def test_default_custom_zero_units_and_edge(self):
        # Reference case: 450 m at 4.5 km/h == 6.0 min
        res = calculate_walking_duration(distance_m=450, distance_method="OSM_NETWORK_DERIVED")
        self.assertTrue(res.is_available())
        self.assertAlmostEqual(res.duration_minutes, 6.0)
        self.assertAlmostEqual(res.distance_km, 0.45)
        self.assertEqual(res.walking_speed_kmh, DEFAULT_WALKING_SPEED_KMPH)
        self.assertEqual(res.distance_method, "OSM_NETWORK_DERIVED")

        res_km = calculate_walking_duration(distance_km=0.45)
        self.assertAlmostEqual(res_km.duration_minutes, 6.0)
        self.assertAlmostEqual(res_km.distance_m, 450.0)

        custom = calculate_walking_duration(distance_km=1.0, walking_speed_kmh=6.0)
        self.assertAlmostEqual(custom.duration_minutes, 10.0)

        zero = calculate_walking_duration(distance_m=0)
        self.assertTrue(zero.is_available())
        self.assertEqual(zero.duration_minutes, 0.0)

        edge_res = walking_duration_from_edge(_walk_edge("A", "B", 225.0))
        self.assertAlmostEqual(edge_res.duration_minutes, 3.0)
        self.assertEqual(edge_res.distance_method, "OSM_NETWORK_DERIVED")

    def test_missing_and_invalid_walking_inputs(self):
        missing = calculate_walking_duration()
        self.assertFalse(missing.is_available())
        self.assertEqual(missing.status, "UNAVAILABLE")
        self.assertIsNone(missing.duration_minutes)
        self.assertEqual(missing.reason, "distance_unavailable")

        with self.assertRaises(ValidationError):
            calculate_walking_duration(distance_m=100, distance_km=0.1)

        for bad_dist in (-1.0, math.nan, math.inf, -math.inf, True, False, "100"):
            with self.assertRaises(ValidationError):
                calculate_walking_duration(distance_m=bad_dist)  # type: ignore[arg-type]

        for bad_speed in (0.0, -4.5, math.nan, math.inf, True, False, "4.5"):
            with self.assertRaises(ValidationError):
                calculate_walking_duration(distance_m=100, walking_speed_kmh=bad_speed)  # type: ignore[arg-type]


class TestWaitingTimeCalculations(unittest.TestCase):
    def test_valid_multiple_missing_and_timetable(self):
        w1 = calculate_waiting_time(8.0)
        w2 = calculate_waiting_time(12.0)
        self.assertTrue(w1.is_available())
        self.assertAlmostEqual(w1.expected_wait_minutes, 4.0)
        self.assertAlmostEqual(w2.expected_wait_minutes, 6.0)
        self.assertEqual(w1.basis, "headway_estimated")
        self.assertTrue(w1.is_estimated)

        # Exact H/2 with no arbitrary cap
        no_cap = calculate_waiting_time(80.0)
        self.assertEqual(no_cap.expected_wait_minutes, 40.0)
        with self.assertRaises(TypeError):
            calculate_waiting_time(80.0, max_wait_minutes=30.0)  # type: ignore[call-arg]

        # Missing headway stays unavailable (never 0.0)
        missing = calculate_waiting_time(None)
        self.assertFalse(missing.is_available())
        self.assertEqual(missing.status, "UNAVAILABLE")
        self.assertIsNone(missing.expected_wait_minutes)
        self.assertEqual(missing.reason, "headway_unavailable")

        # Timetable preserves estimated flag and provenance
        tt_est = Timetable(
            timetable_id="TT_1",
            route_id="R1",
            day_type="DAILY",
            period_type="ALL_DAY",
            headway_minutes=Decimal("10.00"),
            effective_from=_EFF_DATE,
            is_estimated=True,
            source_record_id="SRC_GTFS_COMPAT",
        )
        tt_res = calculate_waiting_time_from_timetable(tt_est)
        self.assertAlmostEqual(tt_res.expected_wait_minutes, 5.0)
        self.assertTrue(tt_res.is_estimated)
        self.assertEqual(tt_res.day_type, "DAILY")
        self.assertEqual(tt_res.period_type, "ALL_DAY")
        self.assertEqual(tt_res.source_record_id, "SRC_GTFS_COMPAT")

        tt_ver = Timetable(
            timetable_id="TT_2",
            route_id="R2",
            day_type="WEEKDAY",
            period_type="PEAK",
            headway_minutes=Decimal("7.00"),
            effective_from=_EFF_DATE,
            is_estimated=False,
            source_record_id="SRC_GMRC",
        )
        ver_res = calculate_waiting_time_from_timetable(tt_ver)
        self.assertAlmostEqual(ver_res.expected_wait_minutes, 3.5)
        self.assertFalse(ver_res.is_estimated)
        self.assertEqual(ver_res.basis, "scheduled_headway")

    def test_invalid_headways_rejected(self):
        for bad in (0, -5, math.nan, math.inf, -math.inf, True, False, "10"):
            with self.assertRaises(ValidationError):
                calculate_waiting_time(bad)  # type: ignore[arg-type]


class TestTransferCountCalculations(unittest.TestCase):
    def test_all_transfer_edge_cases(self):
        self.assertEqual(count_transfers([]).transfer_count, 0)
        self.assertEqual(count_transfers([_walk_edge("A", "B")]).transfer_count, 0)
        self.assertEqual(count_transfers([_walk_edge("A", "B"), _walk_edge("B", "C")]).transfer_count, 0)

        # Single service across multiple segments -> 0 transfers
        same_svc = [
            _transit_edge("R_AMTS_1", "AMTS", "A1", "A2"),
            _transit_edge("R_AMTS_1", "AMTS", "A2", "A3"),
        ]
        r_same = count_transfers(same_svc)
        self.assertEqual(r_same.transfer_count, 0)
        self.assertEqual(r_same.transit_service_count, 1)
        self.assertEqual(r_same.mode_change_count, 0)

        # Different services within same mode -> 1 transfer, 0 mode changes
        diff_svc_same_mode = [
            _transit_edge("R_AMTS_1", "AMTS", "A1", "A2"),
            _transit_edge("R_AMTS_2", "AMTS", "A2", "A3"),
        ]
        r_diff = count_transfers(diff_svc_same_mode)
        self.assertEqual(r_diff.transfer_count, 1)
        self.assertEqual(r_diff.transit_service_count, 2)
        self.assertEqual(r_diff.mode_change_count, 0)

        # Walk before boarding + AMTS -> WALK -> BRTS -> WALK -> METRO == 2 transfers
        multi = [
            _walk_edge("O", "A1"),
            _transit_edge("R_AMTS", "AMTS", "A1", "A2"),
            _walk_edge("A2", "B1"),
            _transit_edge("R_BRTS", "BRTS", "B1", "B2"),
            _walk_edge("B2", "M1"),
            _transit_edge("R_METRO", "METRO", "M1", "M2"),
            _walk_edge("M2", "D"),
        ]
        r_multi = count_transfers(multi)
        self.assertEqual(r_multi.transfer_count, 2)
        self.assertEqual(r_multi.transit_service_count, 3)
        self.assertTrue(r_multi.mode_change_available)
        self.assertEqual(r_multi.mode_change_count, 2)
        self.assertEqual(r_multi.walk_segment_count, 4)

        # JourneySegment inputs do not expose mode_id -> mode_change_count must stay None
        segs = [
            WalkSegment(segment_order=1, from_stop_id="S0", to_stop_id="S1", duration_min=Decimal("2.00"), distance_m=Decimal("150.00"), wait_min=Decimal("0.00")),
            TransitSegment(segment_order=2, route_id="R1", from_stop_id="S1", to_stop_id="S2", duration_min=Decimal("10.00"), distance_m=Decimal("1000.00"), wait_min=Decimal("4.00"), duration_basis="scheduled"),
            TransitSegment(segment_order=3, route_id="R2", from_stop_id="S2", to_stop_id="S3", duration_min=Decimal("8.00"), distance_m=Decimal("900.00"), wait_min=Decimal("5.00"), duration_basis="scheduled"),
        ]
        r_segs = count_transfers(segs)
        self.assertEqual(r_segs.transfer_count, 1)
        self.assertFalse(r_segs.mode_change_available)
        self.assertIsNone(r_segs.mode_change_count)
        self.assertEqual(r_segs.walk_segment_count, 1)

        # Invalid item type rejected
        with self.assertRaises(ValidationError):
            count_transfers(["not-an-edge"])  # type: ignore[list-item]


class TestFareCalculations(unittest.TestCase):
    def test_amts_unavailable_and_never_zero(self):
        res = calculate_mode_fare(mode_id="AMTS", rules=[], query_date=_EFF_DATE)
        self.assertFalse(res.is_available())
        self.assertEqual(res.status, "UNAVAILABLE")
        self.assertIsNone(res.amount_inr)
        self.assertEqual(res.reason, "source_data_missing")

    def test_brts_zone_pair_and_no_invented_smart_card_discount(self):
        brts_rule = FareRule(
            fare_rule_id="BRTS_Z1_Z2_ADULT",
            mode_id="BRTS",
            rider_category="ADULT",
            metric_type="ZONE_PAIR",
            from_zone="BRTS_AREA_1",
            to_zone="BRTS_AREA_2",
            base_fare_inr=Decimal("15.00"),
            smart_card_discount_pct=Decimal("0.00"),
            effective_from=date(2026, 9, 30),
            review_status="PARTIALLY_VERIFIED",
            data_origin="gtfs_community",
            source_record_id="SRC_GTFS_COMPAT_20260930",
        )
        std = calculate_mode_fare(
            mode_id="BRTS",
            rules=[brts_rule],
            query_date=date(2026, 12, 19),
            from_zone="BRTS_AREA_1",
            to_zone="BRTS_AREA_2",
            uses_smart_card=True,
        )
        self.assertTrue(std.is_available())
        self.assertFalse(std.is_verified())
        self.assertTrue(std.is_provisional())
        self.assertEqual(std.status, "PROVISIONAL")
        self.assertEqual(std.amount_inr, Decimal("15.00"))
        self.assertEqual(std.discount_applied_pct, Decimal("0.00"))
        self.assertEqual(std.review_status, "PARTIALLY_VERIFIED")
        self.assertEqual(std.source_record_id, "SRC_GTFS_COMPAT_20260930")

        missing = calculate_mode_fare(
            mode_id="BRTS",
            rules=[brts_rule],
            query_date=date(2026, 12, 19),
            from_zone="BRTS_AREA_1",
            to_zone="BRTS_AREA_999",
        )
        self.assertFalse(missing.is_available())
        self.assertFalse(missing.is_verified())
        self.assertFalse(missing.is_provisional())
        self.assertEqual(missing.status, "UNAVAILABLE")
        self.assertIsNone(missing.amount_inr)
        self.assertEqual(missing.reason, "no_matching_rule")

    def test_metro_unreconciled_db_rule_remains_provisional_and_undiscounted(self):
        # Mirrors actual routify_db Metro FareRules row (REQUIRES_REVIEW, 0.00% discount)
        unreconciled = FareRule(
            fare_rule_id="METRO_LINE_1_METRO_1_METRO_11",
            mode_id="METRO",
            rider_category="STANDARD",
            metric_type="ZONE_PAIR",
            from_zone="METRO_1",
            to_zone="METRO_11",
            base_fare_inr=Decimal("20.00"),
            smart_card_discount_pct=Decimal("0.00"),
            effective_from=VERIFIED_METRO_DISCOUNT_EFFECTIVE_FROM,
            review_status="REQUIRES_REVIEW",
            data_origin="manual_verified",
            source_record_id="SRC_METRO_BASELINE_20261218",
        )
        res = calculate_mode_fare(
            mode_id="METRO",
            rules=[unreconciled],
            query_date=date(2026, 12, 19),
            from_zone="METRO_1",
            to_zone="METRO_11",
            uses_smart_card=True,
            card_type="NCMC",
            is_cross_phase_metro=True,
        )
        self.assertTrue(res.is_available())
        self.assertFalse(res.is_verified())
        self.assertTrue(res.is_provisional())
        self.assertEqual(res.status, "PROVISIONAL")
        self.assertEqual(res.amount_inr, Decimal("20.00"))
        self.assertEqual(res.base_fare_inr, Decimal("20.00"))
        self.assertEqual(res.discount_applied_pct, Decimal("0.00"))

        # Even if a REQUIRES_REVIEW rule carries 10%, it must NOT produce a verified discounted fare
        unreconciled_disc = FareRule(
            fare_rule_id="METRO_UNREC_DISC",
            mode_id="METRO",
            rider_category="STANDARD",
            metric_type="ZONE_PAIR",
            from_zone="METRO_1",
            to_zone="METRO_11",
            base_fare_inr=Decimal("20.00"),
            smart_card_discount_pct=VERIFIED_METRO_CARD_DISCOUNT_PCT,
            effective_from=VERIFIED_METRO_DISCOUNT_EFFECTIVE_FROM,
            review_status="REQUIRES_REVIEW",
            data_origin="synthetic",
            source_record_id="SRC_SYN_METRO",
        )
        res_disc = calculate_mode_fare(
            mode_id="METRO",
            rules=[unreconciled_disc],
            query_date=date(2026, 12, 19),
            from_zone="METRO_1",
            to_zone="METRO_11",
            uses_smart_card=True,
            card_type="NCMC",
        )
        self.assertFalse(res_disc.is_verified())
        self.assertTrue(res_disc.is_provisional())
        self.assertEqual(res_disc.amount_inr, Decimal("20.00"))
        self.assertEqual(res_disc.discount_applied_pct, Decimal("0.00"))

    def test_metro_zone_pair_verified_discount_and_phase_restriction_mechanism_only(self):
        # MECHANISM-ONLY synthetic test fixture illustrating verified-rule discount & CSC check
        metro_rule = FareRule(
            fare_rule_id="METRO_SYN_1_11",
            mode_id="METRO",
            rider_category="STANDARD",
            metric_type="ZONE_PAIR",
            from_zone="METRO_1",
            to_zone="METRO_11",
            base_fare_inr=Decimal("20.00"),
            smart_card_discount_pct=VERIFIED_METRO_CARD_DISCOUNT_PCT,
            effective_from=VERIFIED_METRO_DISCOUNT_EFFECTIVE_FROM,
            review_status="VERIFIED",
            data_origin="synthetic",
            source_record_id="SRC_SYN_METRO",
        )
        # Eligible NCMC on cross-phase receives 10% discount
        ncmc = calculate_mode_fare(
            mode_id="METRO",
            rules=[metro_rule],
            query_date=date(2026, 12, 19),
            from_zone="METRO_1",
            to_zone="METRO_11",
            uses_smart_card=True,
            card_type="NCMC",
            is_cross_phase_metro=True,
        )
        self.assertTrue(ncmc.is_available())
        self.assertTrue(ncmc.is_verified())
        self.assertFalse(ncmc.is_provisional())
        self.assertEqual(ncmc.status, "VERIFIED")
        self.assertEqual(ncmc.amount_inr, Decimal("18.00"))
        self.assertEqual(ncmc.discount_applied_pct, Decimal("10.00"))

        # CSC restricted to Phase-1 only (cross-phase raises ValidationError)
        with self.assertRaises(ValidationError):
            calculate_mode_fare(
                mode_id="METRO",
                rules=[metro_rule],
                query_date=date(2026, 12, 19),
                from_zone="METRO_1",
                to_zone="METRO_11",
                uses_smart_card=True,
                card_type="CSC",
                is_cross_phase_metro=True,
            )

        # card_type='NONE' does not grant unverified discount
        no_card = calculate_mode_fare(
            mode_id="METRO",
            rules=[metro_rule],
            query_date=date(2026, 12, 19),
            from_zone="METRO_1",
            to_zone="METRO_11",
            uses_smart_card=True,
            card_type="NONE",
        )
        self.assertEqual(no_card.amount_inr, Decimal("20.00"))
        self.assertEqual(no_card.discount_applied_pct, Decimal("0.00"))

    def test_slab_boundaries_and_determinism(self):
        # Explicitly synthetic distance & station-count slab fixtures (not real DB tariffs)
        dist_rules = [
            FareRule(
                fare_rule_id="SYN_DIST_1",
                mode_id="BRTS",
                metric_type="DISTANCE_KM",
                min_value=Decimal("0.00"),
                max_value=Decimal("5.00"),
                base_fare_inr=Decimal("10.00"),
                effective_from=_EFF_DATE,
                data_origin="synthetic",
                source_record_id="SRC_SYN",
            ),
            FareRule(
                fare_rule_id="SYN_DIST_2",
                mode_id="BRTS",
                metric_type="DISTANCE_KM",
                min_value=Decimal("5.01"),
                max_value=Decimal("10.00"),
                base_fare_inr=Decimal("20.00"),
                effective_from=_EFF_DATE,
                data_origin="synthetic",
                source_record_id="SRC_SYN",
            ),
        ]
        r_low = calculate_mode_fare(mode_id="BRTS", rules=dist_rules, query_date=_EFF_DATE, metric_value=Decimal("5.00"))
        r_high = calculate_mode_fare(mode_id="BRTS", rules=dist_rules, query_date=_EFF_DATE, metric_value=Decimal("5.01"))
        self.assertEqual(r_low.amount_inr, Decimal("10.00"))
        self.assertEqual(r_high.amount_inr, Decimal("20.00"))

        # Determinism check
        r_repeat = calculate_mode_fare(mode_id="BRTS", rules=dist_rules, query_date=_EFF_DATE, metric_value=Decimal("5.01"))
        self.assertEqual(r_high, r_repeat)

        # Synthetic station-count slab boundary test
        stn_rules = [
            FareRule(
                fare_rule_id="SYN_STN_1",
                mode_id="METRO",
                rider_category="STANDARD",
                metric_type="STATION_COUNT",
                min_value=Decimal("1.00"),
                max_value=Decimal("3.00"),
                base_fare_inr=Decimal("5.00"),
                effective_from=_EFF_DATE,
                data_origin="synthetic",
                source_record_id="SRC_SYN",
            ),
            FareRule(
                fare_rule_id="SYN_STN_2",
                mode_id="METRO",
                rider_category="STANDARD",
                metric_type="STATION_COUNT",
                min_value=Decimal("4.00"),
                max_value=Decimal("6.00"),
                base_fare_inr=Decimal("10.00"),
                effective_from=_EFF_DATE,
                data_origin="synthetic",
                source_record_id="SRC_SYN",
            ),
        ]
        self.assertEqual(
            calculate_mode_fare(mode_id="METRO", rules=stn_rules, query_date=_EFF_DATE, metric_value=3).amount_inr,
            Decimal("5.00"),
        )
        self.assertEqual(
            calculate_mode_fare(mode_id="METRO", rules=stn_rules, query_date=_EFF_DATE, metric_value=4).amount_inr,
            Decimal("10.00"),
        )

        # Invalid negative metric rejected
        with self.assertRaises(ValidationError):
            calculate_mode_fare(mode_id="BRTS", rules=dist_rules, query_date=_EFF_DATE, metric_value=Decimal("-1.00"))


if __name__ == "__main__":
    unittest.main()
