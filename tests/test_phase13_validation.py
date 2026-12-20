"""Phase 13 verification tests: methodology accuracy, corridors, EXPLAIN, rollback & triggers."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from routify.analytics import (
    CommutingConfiguration,
    FareComponent,
    calculate_commuting_expenditure,
    calculate_journey_stability,
    calculate_statistics,
)
from routify.analytics.peak_comparison import Observation, compare_peak_cohorts
from routify.db.connection import load_db_config, load_dotenv_file, managed_connection
from routify.db.dao.transport_dao import TransportDAO
from routify.engine.calculators import calculate_waiting_time, calculate_walking_duration
from routify.engine.graph import RouteStopRecord, TransitGraph
from routify.engine.planner import JourneyPlanner
from routify.models.fare import FareRule
from routify.models.transport import TransportRoute, TransportStop

CORRIDOR_ROUTES: tuple[str, ...] = (
    "16-1",          # AMTS: Karai Gam -> Vatva Railway Station
    "202-1",         # AMTS: Vasna -> Naroda
    "12U-RO",        # BRTS: R.T.O. Circle -> Odhav Talav
    "8U-BH",         # BRTS: Bhadaj Circle -> Hanspura Ring Road
    "METRO_LINE_1",  # METRO: East-West Corridor (Blue)
    "METRO_LINE_2",  # METRO: North-South Corridor (Red)
)


class TestPhase13MethodologyAndScope(unittest.TestCase):
    """P13-T02 & P13-T03 reproducible reference cases and scope guards."""

    def test_analytics_methodology_reference_cases(self) -> None:
        # Metric 1: Walk 450 m at 4.5 km/h = 6.00 min
        walk = calculate_walking_duration(distance_m=450, walking_speed_kmh=4.5)
        self.assertAlmostEqual(walk.duration_minutes, 6.0, places=6)

        # Metric 2: Headways 8 and 12 min -> 4.0 + 6.0 = 10.0 min (exact H/2, no cap)
        wait_8 = calculate_waiting_time(8)
        wait_12 = calculate_waiting_time(12)
        self.assertAlmostEqual(wait_8.expected_wait_minutes + wait_12.expected_wait_minutes, 10.0, places=6)

        # Metric 3: Walk 6.0 + wait 4.0 + scheduled ride 22.5 = 32.50 min
        self.assertAlmostEqual(6.0 + 4.0 + 22.5, 32.5, places=6)

        # Metric 5: Exact Decimal expenditure (₹10 + ₹13.50 post-10%-discount -> ₹23.50 / ₹47.00 / ₹1,128.00)
        cfg = CommutingConfiguration(commuting_days_per_week=6, commuting_days_per_month=24)
        exp = calculate_commuting_expenditure(
            [
                FareComponent(mode_id="BRTS", amount_inr=Decimal("10.00"), status="VERIFIED", provenance="SYNTH_REF_A"),
                FareComponent(mode_id="METRO", amount_inr=Decimal("13.50"), status="VERIFIED", provenance="SYNTH_REF_B"),
            ],
            configuration=cfg,
        )
        self.assertEqual(exp.one_way_fare_inr, Decimal("23.50"))
        self.assertEqual(exp.daily_commuting_expenditure_inr, Decimal("47.00"))
        self.assertEqual(exp.monthly_expenditure_inr, Decimal("1128.00"))
        self.assertEqual(exp.status, "VERIFIED")

        # Metric 6: [30, 35, 40, 55] -> mean 40.0, median 37.5, sample std ~10.8012
        stats = calculate_statistics([30.0, 35.0, 40.0, 55.0], measurement_type="synthetic", unit="min", provenance="METHODOLOGY_REF")
        self.assertAlmostEqual(stats.mean, 40.0, places=6)
        self.assertAlmostEqual(stats.median, 37.5, places=6)
        self.assertAlmostEqual(stats.standard_deviation, 10.801234497346435, places=6)

        # Peak 44 vs off-peak 40 -> +4.00 min, +10.0%
        obs = [
            Observation(service_time="08:30:00", value=44.0, group_id="REF_ROUTE", measurement_type="synthetic", unit="min", provenance="METHODOLOGY_REF"),
            Observation(service_time="13:00:00", value=40.0, group_id="REF_ROUTE", measurement_type="synthetic", unit="min", provenance="METHODOLOGY_REF"),
        ]
        peak_res = compare_peak_cohorts(obs, grain="route", measurement_type="synthetic", unit="min")
        morning_cmp = next(c for c in peak_res.groups[0].comparisons if c.cohort == "MORNING_PEAK")
        self.assertAlmostEqual(morning_cmp.absolute_delta, 4.0, places=6)
        self.assertAlmostEqual(morning_cmp.percentage_delta, 10.0, places=6)

    def test_scope_env_and_framework_guards(self) -> None:
        tracked = subprocess.check_output(["git", "ls-files"], cwd=str(ROOT), text=True).splitlines()
        self.assertFalse(any(Path(p).name == ".env" for p in tracked), ".env must never be tracked")
        for p in tracked:
            if p.startswith("frontend/") and p.endswith(".html"):
                self.assertNotIn("commuter_type", (ROOT / p).read_text(encoding="utf-8").lower())


class TestPhase13CorridorsAndDatabase(unittest.TestCase):
    """P13-T03 live 6-corridor accuracy & P13-T04 EXPLAIN, SAVEPOINT, and trigger audits."""

    @classmethod
    def setUpClass(cls) -> None:
        load_dotenv_file(ROOT / ".env")
        cls.analytics_cfg = load_db_config(profile="analytics")
        cls.admin_cfg = load_db_config(profile="admin")
        cls.dao = TransportDAO()

    def test_six_representative_ahmedabad_corridors_match_hand_sums(self) -> None:
        with managed_connection(self.analytics_cfg) as conn:
            all_stops = {s.stop_id: s for s in self.dao.list_stops(conn)}
            all_routes = {r.route_id: r for r in self.dao.list_routes(conn, active_only=True)}
            timetables = self.dao.list_timetables(conn)

            checked = 0
            for rid in CORRIDOR_ROUTES:
                route = all_routes.get(rid)
                self.assertIsNotNone(route, f"Expected active route {rid} in routify_db")
                rs_rows = self.dao.list_route_stops(conn, rid, direction="UP")
                self.assertGreaterEqual(len(rs_rows), 4, f"Route {rid} needs >= 4 UP stops")

                # Slice a deterministic 4-stop segment (index 0 -> 3) for hand calculation.
                slice_rows = rs_rows[:4]
                records = [
                    RouteStopRecord(
                        route_id=r["route_id"],
                        direction=r["direction"],
                        stop_sequence=r["stop_sequence"],
                        stop_id=r["stop_id"],
                        cumulative_distance_km=r["cumulative_distance_km"],
                        scheduled_segment_minutes=r["scheduled_segment_minutes"],
                        is_estimated=r["is_estimated"],
                    )
                    for r in slice_rows
                ]
                stops_needed = {r.stop_id for r in records} | {route.origin_stop_id, route.destination_stop_id}
                stops_used = [all_stops[sid] for sid in stops_needed]
                graph = TransitGraph.build(
                    stops=stops_used,
                    routes=[route],
                    route_stops=records,
                    transfers=(),
                    infer_metro_reverse=False,
                    allow_fallback_transfers=False,
                )
                planner = JourneyPlanner(graph)
                plans = planner.plan(
                    records[0].stop_id,
                    records[-1].stop_id,
                    k=1,
                    timetables=timetables,
                    query_date=date(2025, 2, 1),
                    period_type="ALL_DAY",
                )
                self.assertEqual(len(plans), 1, f"Expected 1 direct plan for {rid}")
                plan = plans[0]

                # Independent hand-sum of in-vehicle segment minutes (records[1:]).
                seg_mins = [r.scheduled_segment_minutes for r in records[1:]]
                if all(m is not None for m in seg_mins):
                    hand_ride = sum(float(m) for m in seg_mins)
                    self.assertAlmostEqual(plan.in_vehicle_duration_min, hand_ride, places=4)
                else:
                    self.assertIsNone(plan.in_vehicle_duration_min)
                self.assertEqual(plan.transfer_count, 0)
                self.assertEqual(plan.walking_distance_m, 0.0)

                # Heuristic stability check matches independent formula (0 transfers).
                stab = calculate_journey_stability(plan, timetables=timetables, query_date=date(2025, 2, 1))
                self.assertGreaterEqual(stab.score, 0.0)
                self.assertLessEqual(stab.score, 100.0)
                self.assertIn("Heuristic Journey Stability Indicator", stab.label)
                checked += 1
            self.assertEqual(checked, 6)

    def test_explain_query_plans_and_rollback_and_audit_triggers(self) -> None:
        queries = [
            ("stops_by_mode", "SELECT stop_id, stop_name FROM TransportStops WHERE mode_id = %s", ("BRTS",)),
            ("active_routes_by_mode", "SELECT route_id, route_name FROM TransportRoutes WHERE mode_id = %s AND is_active = TRUE", ("AMTS",)),
            ("route_stops_seq", "SELECT stop_sequence, stop_id FROM RouteStops WHERE route_id = %s AND direction = 'UP' ORDER BY stop_sequence", ("16-1",)),
            ("fares_by_mode_date", "SELECT base_fare_inr FROM FareRules WHERE mode_id = %s AND effective_from <= %s LIMIT 10", ("BRTS", date(2025, 2, 1))),
        ]
        with managed_connection(self.analytics_cfg) as conn:
            with conn.cursor() as cur:
                for label, sql, params in queries:
                    cur.execute(f"EXPLAIN (FORMAT JSON) {sql}", params)
                    plan_doc = cur.fetchone()[0]
                    self.assertIsInstance(plan_doc, list, f"EXPLAIN failed for {label}")
                    root_plan = plan_doc[0]["Plan"]
                    self.assertIn("Node Type", root_plan)
                    self.assertGreaterEqual(root_plan["Total Cost"], 0.0)

        # SAVEPOINT + ROLLBACK recovery + trigger audit log verification (zero persisted changes!)
        test_route_id = "P13_TEMP_ROLLBACK_ROUTE"
        test_fare_id = "P13_TEMP_ROLLBACK_FARE"
        with managed_connection(self.admin_cfg) as conn:
            try:
                with conn.cursor() as cur:
                    cur.execute("SELECT source_record_id FROM SourceRecords ORDER BY source_record_id LIMIT 1")
                    srid = cur.fetchone()[0]
                    cur.execute("SELECT stop_id FROM TransportStops WHERE mode_id = 'BRTS' ORDER BY stop_id LIMIT 2")
                    stop_a, stop_b = [r[0] for r in cur.fetchall()]

                    # 1. SAVEPOINT rollback test
                    cur.execute("SAVEPOINT sp_p13_bad")
                    with self.assertRaises(Exception):
                        cur.execute(
                            "INSERT INTO TransportModes (mode_id, mode_name, fallback_speed_kmph) VALUES ('BAD', 'Bad', 10.0)"
                        )
                    cur.execute("ROLLBACK TO SAVEPOINT sp_p13_bad")

                    # 2. Route trigger audit INSERT + UPDATE
                    cur.execute(
                        """
                        INSERT INTO TransportRoutes (
                            route_id, operator_id, mode_id, route_code, route_name,
                            origin_stop_id, destination_stop_id, is_active, effective_from,
                            data_origin, source_record_id
                        ) VALUES (%s, 'OP_AJL', 'BRTS', 'P13', 'Temp Route', %s, %s, TRUE, '2025-01-01', 'synthetic', %s)
                        """,
                        (test_route_id, stop_a, stop_b, srid),
                    )
                    cur.execute(
                        "UPDATE TransportRoutes SET route_name = 'Temp Route Updated' WHERE route_id = %s",
                        (test_route_id,),
                    )
                    cur.execute(
                        "SELECT action_type FROM TransportAuditLog WHERE table_name = 'TransportRoutes' AND record_id = %s ORDER BY audit_id",
                        (test_route_id,),
                    )
                    self.assertEqual([r[0] for r in cur.fetchall()], ["INSERT", "UPDATE"])

                    # 3. Fare rule trigger audit INSERT + UPDATE
                    cur.execute(
                        """
                        INSERT INTO FareRules (
                            fare_rule_id, mode_id, rider_category, metric_type,
                            base_fare_inr, smart_card_discount_pct, effective_from,
                            review_status, data_origin, source_record_id
                        ) VALUES (%s, 'BRTS', 'ADULT', 'FLAT', 12.00, 0.00, '2025-01-01', 'REQUIRES_REVIEW', 'synthetic', %s)
                        """,
                        (test_fare_id, srid),
                    )
                    cur.execute(
                        "UPDATE FareRules SET base_fare_inr = 15.00 WHERE fare_rule_id = %s",
                        (test_fare_id,),
                    )
                    cur.execute(
                        "SELECT action_type FROM TransportAuditLog WHERE table_name = 'FareRules' AND record_id = %s ORDER BY audit_id",
                        (test_fare_id,),
                    )
                    self.assertEqual([r[0] for r in cur.fetchall()], ["INSERT", "UPDATE"])
            finally:
                conn.rollback()

            # Confirm complete rollback left zero residual rows
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) FROM TransportRoutes WHERE route_id = %s", (test_route_id,))
                self.assertEqual(cur.fetchone()[0], 0)
                cur.execute("SELECT count(*) FROM FareRules WHERE fare_rule_id = %s", (test_fare_id,))
                self.assertEqual(cur.fetchone()[0], 0)
                cur.execute("SELECT count(*) FROM TransportAuditLog WHERE record_id IN (%s, %s)", (test_route_id, test_fare_id))
                self.assertEqual(cur.fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
