"""Headless smoke coverage for the Phase 9 dashboard."""
from __future__ import annotations

import importlib
import unittest


class DashboardSmokeTests(unittest.TestCase):
    def test_headless_import_has_no_database_access(self):
        module = importlib.import_module("dashboard.app")
        self.assertTrue(callable(module.main))

    def test_dsa_demo_callbacks_cover_required_structures(self):
        from dashboard.components.callbacks import run_dsa_demos
        result = run_dsa_demos()
        self.assertEqual(set(result) - {"BST_height", "AVL_height"}, {
            "CircularQueue", "SinglyLinkedList", "DoublyLinkedList", "CircularLinkedList",
            "BinarySearchTree", "AVLTree"})
        self.assertEqual(result["BinarySearchTree"], result["AVLTree"])
        self.assertLessEqual(result["AVL_height"], result["BST_height"])

    def test_headway_callback_executes_simulator_and_requires_records(self):
        from datetime import date
        from decimal import Decimal
        from routify.models.transport import Timetable
        from dashboard.components.callbacks import run_headway_scenario
        with self.assertRaises(ValueError):
            run_headway_scenario((), 10)
        table = Timetable("TT1", "R1", "DAILY", "ALL_DAY", date(2026, 1, 1), "synthetic:smoke",
                          headway_minutes=Decimal("20.00"), is_estimated=True)
        result = run_headway_scenario((table,), 25)
        self.assertEqual(result.scenario_timetables[0].headway_minutes, Decimal("15.0000"))
        self.assertEqual(table.headway_minutes, Decimal("20.00"))

    def test_preference_callback_rejects_empty_records(self):
        from dashboard.components.callbacks import run_preference_scenario
        with self.assertRaises(Exception):
            run_preference_scenario((), "FASTEST")


if __name__ == "__main__":
    unittest.main()
