"""Pure unit tests for Phase 4 Checkpoint C: transport and fare domain models.

All fixtures below are synthetic test records clearly tagged with ``data_origin='synthetic'``
where applicable and require no live PostgreSQL connection.
"""
from __future__ import annotations

import sys
import unittest
from datetime import date, datetime, time, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.exceptions import FareNotAvailableError, ValidationError
from routify.models import (
    CURRENCY_INR,
    BRTSFareCalculator,
    FareCalculator,
    FareRule,
    MetroFareCalculator,
    SourceRecord,
    Timetable,
    TransportMode,
    TransportOperator,
    TransportRoute,
    TransportStop,
)


class TestSourceRecordModel(unittest.TestCase):
    def test_valid_source_records_and_helpers(self):
        sha = "a" * 64
        official = SourceRecord(
            source_record_id="SRC_TEST_OFFICIAL",
            source_id="DS-01",
            source_name="Test Official Source",
            source_url="https://example.org/data",
            retrieved_at=date(2026, 12, 18),
            effective_date=date(2026, 12, 1),
            checksum_sha256=sha,
            data_origin="official",
            verification_status="VERIFIED",
            notes="Unit test fixture",
        )
        self.assertTrue(official.is_verified())
        self.assertTrue(official.is_official())
        self.assertEqual(official.checksum_sha256, sha)

        unverified = SourceRecord(
            source_record_id="SRC_TEST_UNVER",
            source_id="DS-09",
            source_name="Test Unverified Feed",
            retrieved_at=date(2026, 12, 18),
            data_origin="gtfs_community",
            verification_status="PARTIALLY_VERIFIED",
        )
        self.assertFalse(unverified.is_verified())
        self.assertFalse(unverified.is_official())
        self.assertIsNone(unverified.checksum_sha256)
        self.assertIsNone(unverified.source_url)

    def test_invalid_source_record_fields_rejected(self):
        base = dict(
            source_record_id="SRC_TEST_01",
            source_id="DS-01",
            source_name="Test Source",
            retrieved_at=date(2026, 12, 18),
            data_origin="synthetic",
            verification_status="VERIFIED",
        )
        for overrides in (
            {"source_record_id": ""},
            {"source_id": "DS-1"},
            {"source_id": "BAD-01"},
            {"source_name": "   "},
            {"retrieved_at": datetime.now(timezone.utc)},
            {"retrieved_at": "2026-12-18"},
            {"effective_date": datetime.now(timezone.utc)},
            {"checksum_sha256": "A" * 64},
            {"checksum_sha256": "abc"},
            {"data_origin": "scraped"},
            {"verification_status": "ASSUMED_VALID"},
        ):
            kw = {**base, **overrides}
            with self.assertRaises(ValidationError, msg=f"Should reject {overrides}"):
                SourceRecord(**kw)


class TestOperatorAndModeModels(unittest.TestCase):
    def test_operator_open_to_future_valid_ids(self):
        future_op = TransportOperator(
            operator_id="OP_FUTURE_LINE_2",
            operator_name="Future Ahmedabad Transit",
            short_name="FAT",
            website_url="https://example.org",
        )
        self.assertEqual(future_op.operator_id, "OP_FUTURE_LINE_2")

        no_url = TransportOperator("OP_AMTS", "Ahmedabad Municipal Transport Service", "AMTS")
        self.assertIsNone(no_url.website_url)

        for bad in (
            dict(operator_id="AMTS", operator_name="X", short_name="X"),
            dict(operator_id="OP_lower", operator_name="X", short_name="X"),
            dict(operator_id="OP_TEST", operator_name="", short_name="X"),
            dict(operator_id="OP_TEST", operator_name="X", short_name=" "),
            dict(operator_id="OP_TEST", operator_name="X", short_name="X", website_url="ftp://bad"),
        ):
            with self.assertRaises(ValidationError):
                TransportOperator(**bad)

    def test_transport_mode_validation(self):
        brts = TransportMode("BRTS", "Ahmedabad Janmarg BRTS", Decimal("22.00"))
        self.assertEqual(brts.fallback_speed_kmph, Decimal("22.00"))
        self.assertFalse(hasattr(brts, "base_reliability_score"))

        for bad in (
            ("TRAM", "Tram", Decimal("20.00")),
            ("BRTS", " ", Decimal("22.00")),
            ("BRTS", "BRTS", Decimal("4.99")),
            ("BRTS", "BRTS", Decimal("80.01")),
            ("BRTS", "BRTS", 22.0),
            ("BRTS", "BRTS", True),
        ):
            with self.assertRaises(ValidationError):
                TransportMode(*bad)  # type: ignore[arg-type]


class TestStopAndRouteModels(unittest.TestCase):
    def test_stop_null_coordinates_preserved_and_bounds_enforced(self):
        metro_no_coords = TransportStop(
            stop_id="METRO_TEST_1",
            stop_name="Test Metro Station",
            mode_id="METRO",
            data_origin="synthetic",
            source_record_id="SRC_TEST",
            latitude=None,
            longitude=None,
            is_interchange=True,
        )
        self.assertIsNone(metro_no_coords.latitude)
        self.assertIsNone(metro_no_coords.longitude)
        self.assertFalse(metro_no_coords.has_coordinates())

        brts_with_coords = TransportStop(
            stop_id="BRTS_TEST_1",
            stop_name="Test BRTS Stop",
            mode_id="BRTS",
            data_origin="synthetic",
            source_record_id="SRC_TEST",
            latitude=Decimal("23.022505"),
            longitude=Decimal("72.571362"),
            zone_code="BRTS_AREA_1",
        )
        self.assertTrue(brts_with_coords.has_coordinates())

        # Paired NULL rule: one present and one None must fail
        with self.assertRaises(ValidationError):
            TransportStop("S1", "Stop", "BRTS", "synthetic", "SRC", latitude=Decimal("23.022505"), longitude=None)
        with self.assertRaises(ValidationError):
            TransportStop("S1", "Stop", "BRTS", "synthetic", "SRC", latitude=None, longitude=Decimal("72.571362"))

        # Zero / out-of-bounds / float coordinates rejected
        for lat, lon in (
            (Decimal("0"), Decimal("0")),
            (Decimal("22.799999"), Decimal("72.571362")),
            (Decimal("23.360001"), Decimal("72.571362")),
            (Decimal("23.022505"), Decimal("72.239999")),
            (Decimal("23.022505"), Decimal("72.880001")),
            (23.0225, 72.5713),
        ):
            with self.assertRaises(ValidationError):
                TransportStop("S1", "Stop", "BRTS", "synthetic", "SRC", latitude=lat, longitude=lon)  # type: ignore[arg-type]

        with self.assertRaises(ValidationError):
            TransportStop("S1", "Stop", "BRTS", "synthetic", "SRC", is_interchange="yes")  # type: ignore[arg-type]

    def test_route_corridor_section_and_revision_window(self):
        route = TransportRoute(
            route_id="METRO_CORR_TEST_V1",
            operator_id="OP_GMRC",
            mode_id="METRO",
            route_code="EW",
            route_name="East-West Test Corridor",
            corridor_name="East-West Corridor",
            operational_section="Section A",
            origin_stop_id="METRO_1",
            destination_stop_id="METRO_2",
            is_active=True,
            effective_from=date(2026, 1, 1),
            effective_to=date(2026, 12, 31),
            data_origin="synthetic",
            source_record_id="SRC_TEST",
        )
        self.assertTrue(route.has_corridor_metadata())
        self.assertTrue(route.is_effective_on(date(2026, 6, 15)))
        self.assertFalse(route.is_effective_on(date(2027, 1, 1)))
        self.assertFalse(route.is_effective_on(date(2025, 12, 31)))

        with self.assertRaises(ValidationError):
            TransportRoute(
                route_id="R_BAD",
                operator_id="OP_GMRC",
                mode_id="METRO",
                route_code="EW",
                route_name="Bad Dates",
                origin_stop_id="M1",
                destination_stop_id="M2",
                effective_from=date(2026, 6, 1),
                effective_to=date(2026, 5, 31),
                data_origin="synthetic",
                source_record_id="SRC_TEST",
            )


class TestTimetableModel(unittest.TestCase):
    def test_extended_gtfs_service_day_times_preserved_without_wrapping(self):
        tt = Timetable(
            timetable_id="TT_EXT_TEST",
            route_id="BRTS_1",
            day_type="DAILY",
            period_type="ALL_DAY",
            first_departure="23:30:00",
            last_departure="25:30:00",
            headway_minutes=Decimal("15.00"),
            effective_from=date(2026, 1, 1),
            is_estimated=True,
            source_record_id="SRC_TEST",
        )
        self.assertEqual(tt.first_departure, "23:30:00")
        self.assertEqual(tt.last_departure, "25:30:00")
        self.assertTrue(tt.has_extended_service_time())
        self.assertFalse(tt.fits_sql_time_column())
        self.assertTrue(tt.is_estimated)

        # Standard datetime.time inputs fit SQL TIME
        tt_std = Timetable(
            timetable_id="TT_STD_TEST",
            route_id="BRTS_1",
            day_type="WEEKDAY",
            period_type="ALL_DAY",
            first_departure=time(6, 0, 0),  # type: ignore[arg-type]
            last_departure=time(22, 30, 0),  # type: ignore[arg-type]
            headway_minutes=None,
            effective_from=date(2026, 1, 1),
            is_estimated=False,
            source_record_id="SRC_TEST",
        )
        self.assertEqual(tt_std.first_departure, "06:00:00")
        self.assertIsNone(tt_std.headway_minutes)
        self.assertTrue(tt_std.fits_sql_time_column())

    def test_invalid_timetable_inputs_rejected(self):
        base = dict(
            timetable_id="TT_1",
            route_id="R1",
            day_type="DAILY",
            period_type="ALL_DAY",
            effective_from=date(2026, 1, 1),
            source_record_id="SRC_TEST",
        )
        for overrides in (
            {"day_type": "MONTHLY"},
            {"period_type": "NIGHT"},
            {"first_departure": "10:60:00"},
            {"first_departure": "10:00:99"},
            {"first_departure": "-01:00:00"},
            {"first_departure": "25:30:00", "last_departure": "24:30:00"},
            {"headway_minutes": Decimal("0.50")},
            {"headway_minutes": Decimal("361.00")},
            {"headway_minutes": 10.0},
            {"effective_to": date(2025, 12, 31)},
            {"is_estimated": 1},
        ):
            with self.assertRaises(ValidationError, msg=f"Should reject {overrides}"):
                Timetable(**{**base, **overrides})


class TestFareModelsAndPolymorphism(unittest.TestCase):
    def test_fare_rule_validation_and_openstreetmap_excluded(self):
        rule = FareRule(
            fare_rule_id="FR_TEST_BRTS_1",
            mode_id="BRTS",
            rider_category="ADULT",
            metric_type="ZONE_PAIR",
            from_zone="Z1",
            to_zone="Z2",
            base_fare_inr=Decimal("15.00"),
            smart_card_discount_pct=Decimal("10.00"),
            effective_from=date(2026, 1, 1),
            data_origin="synthetic",
            source_record_id="SRC_TEST",
        )
        self.assertEqual(rule.currency, CURRENCY_INR)
        self.assertEqual(rule.apply_discount(uses_smart_card=False), Decimal("15.00"))
        self.assertEqual(rule.apply_discount(uses_smart_card=True), Decimal("13.50"))

        # Genuine zero-fare rule remains valid and returns 0.00 (distinct from missing rule!)
        free_rule = FareRule(
            fare_rule_id="FR_TEST_FREE",
            mode_id="BRTS",
            rider_category="CHILD",
            metric_type="FLAT",
            base_fare_inr=Decimal("0.00"),
            effective_from=date(2026, 1, 1),
            data_origin="synthetic",
            source_record_id="SRC_TEST",
        )
        self.assertEqual(free_rule.apply_discount(uses_smart_card=False), Decimal("0.00"))

        for overrides in (
            dict(fare_rule_id="X", mode_id="BRTS", metric_type="ZONE_PAIR", from_zone="Z1", to_zone=None, base_fare_inr=Decimal("5.00"), effective_from=date(2026, 1, 1), data_origin="synthetic", source_record_id="S"),
            dict(fare_rule_id="X", mode_id="BRTS", metric_type="DISTANCE_KM", min_value=Decimal("5"), max_value=Decimal("2"), base_fare_inr=Decimal("5.00"), effective_from=date(2026, 1, 1), data_origin="synthetic", source_record_id="S"),
            dict(fare_rule_id="X", mode_id="BRTS", metric_type="FLAT", base_fare_inr=Decimal("-1.00"), effective_from=date(2026, 1, 1), data_origin="synthetic", source_record_id="S"),
            dict(fare_rule_id="X", mode_id="BRTS", metric_type="FLAT", base_fare_inr=5.0, effective_from=date(2026, 1, 1), data_origin="synthetic", source_record_id="S"),
            dict(fare_rule_id="X", mode_id="BRTS", metric_type="FLAT", base_fare_inr=Decimal("5.00"), smart_card_discount_pct=Decimal("101.00"), effective_from=date(2026, 1, 1), data_origin="synthetic", source_record_id="S"),
            dict(fare_rule_id="X", mode_id="BRTS", metric_type="FLAT", base_fare_inr=Decimal("5.00"), effective_from=date(2026, 1, 1), data_origin="openstreetmap", source_record_id="S"),
            dict(fare_rule_id="X", mode_id="BRTS", metric_type="FLAT", base_fare_inr=Decimal("5.00"), effective_from=date(2026, 6, 1), effective_to=date(2026, 5, 1), data_origin="synthetic", source_record_id="S"),
        ):
            with self.assertRaises(ValidationError):
                FareRule(**overrides)  # type: ignore[arg-type]

    def test_fare_rule_numeric_schema_bounds(self):
        base_kw = dict(
            fare_rule_id="FR_TEST_BOUNDS",
            mode_id="BRTS",
            metric_type="DISTANCE_KM",
            base_fare_inr=Decimal("10.00"),
            effective_from=date(2026, 1, 1),
            data_origin="synthetic",
            source_record_id="SRC_TEST",
        )
        # Accepted upper boundaries matching PostgreSQL NUMERIC(7,2) and NUMERIC(8,2)
        r_min_max = FareRule(**{**base_kw, "min_value": Decimal("99999.99"), "max_value": Decimal("99999.99")})
        self.assertEqual(r_min_max.min_value, Decimal("99999.99"))
        self.assertEqual(r_min_max.max_value, Decimal("99999.99"))

        r_base = FareRule(**{**base_kw, "metric_type": "FLAT", "base_fare_inr": Decimal("999999.99")})
        self.assertEqual(r_base.base_fare_inr, Decimal("999999.99"))

        # Rejected overflow values
        with self.assertRaises(ValidationError):
            FareRule(**{**base_kw, "min_value": Decimal("100000.00")})
        with self.assertRaises(ValidationError):
            FareRule(**{**base_kw, "max_value": Decimal("100000.00")})
        with self.assertRaises(ValidationError):
            FareRule(**{**base_kw, "metric_type": "FLAT", "base_fare_inr": Decimal("1000000.00")})

    def test_polymorphic_calculators_and_missing_fare_raises(self):
        brts_old = FareRule(
            fare_rule_id="FR_BRTS_OLD",
            mode_id="BRTS",
            rider_category="ADULT",
            metric_type="ZONE_PAIR",
            from_zone="BRTS_A1",
            to_zone="BRTS_A2",
            base_fare_inr=Decimal("5.00"),
            effective_from=date(2025, 1, 1),
            effective_to=date(2025, 12, 31),
            data_origin="synthetic",
            source_record_id="SRC_TEST",
        )
        brts_new = FareRule(
            fare_rule_id="FR_BRTS_NEW",
            mode_id="BRTS",
            rider_category="ADULT",
            metric_type="ZONE_PAIR",
            from_zone="BRTS_A1",
            to_zone="BRTS_A2",
            base_fare_inr=Decimal("10.00"),
            smart_card_discount_pct=Decimal("10.00"),
            effective_from=date(2026, 1, 1),
            data_origin="synthetic",
            source_record_id="SRC_TEST",
        )
        metro_slab = FareRule(
            fare_rule_id="FR_METRO_SLAB",
            mode_id="METRO",
            rider_category="STANDARD",
            metric_type="STATION_COUNT",
            min_value=Decimal("1"),
            max_value=Decimal("4"),
            base_fare_inr=Decimal("10.00"),
            smart_card_discount_pct=Decimal("5.00"),
            effective_from=date(2026, 1, 1),
            data_origin="synthetic",
            source_record_id="SRC_TEST",
        )

        brts_calc = BRTSFareCalculator([brts_old, brts_new])
        metro_calc = MetroFareCalculator([metro_slab])
        self.assertIsInstance(brts_calc, FareCalculator)
        self.assertIsInstance(metro_calc, FareCalculator)
        self.assertEqual(brts_calc.default_rider_category, "ADULT")
        self.assertEqual(metro_calc.default_rider_category, "STANDARD")

        # Polymorphic dispatch respects effective dates and default rider category
        self.assertEqual(
            brts_calc.calculate_fare(query_date=date(2025, 6, 1), from_zone="BRTS_A1", to_zone="BRTS_A2"),
            Decimal("5.00"),
        )
        self.assertEqual(
            brts_calc.calculate_fare(query_date=date(2026, 6, 1), from_zone="BRTS_A1", to_zone="BRTS_A2", uses_smart_card=True),
            Decimal("9.00"),
        )
        self.assertEqual(
            metro_calc.calculate_fare(query_date=date(2026, 6, 1), metric_value=3, uses_smart_card=True),
            Decimal("9.50"),
        )

        # Missing rule ALWAYS raises FareNotAvailableError (never returns 0.00)
        with self.assertRaises(FareNotAvailableError):
            brts_calc.calculate_fare(query_date=date(2026, 6, 1), from_zone="BRTS_A1", to_zone="BRTS_UNKNOWN")
        with self.assertRaises(FareNotAvailableError):
            metro_calc.calculate_fare(query_date=date(2026, 6, 1), metric_value=12)

        # Rejects mismatched mode rules inside calculator constructor
        with self.assertRaises(ValidationError):
            BRTSFareCalculator([metro_slab])
        with self.assertRaises(ValidationError):
            MetroFareCalculator([brts_new])

    def test_models_stay_pure_domain(self):
        for name in ("_validation.py", "transport.py", "fare.py", "user.py", "__init__.py"):
            src = (ROOT / "src" / "routify" / "models" / name).read_text(encoding="utf-8")
            self.assertNotIn("psycopg", src)
            self.assertNotIn("os.environ", src)


if __name__ == "__main__":
    unittest.main()
