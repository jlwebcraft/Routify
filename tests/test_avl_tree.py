"""Focused unit and structural-invariant tests for P05-T04 generic AVLTree."""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.dsa import AVLTree, PriorityQueue, Queue, Stack
from routify.dsa.avl_tree import AVLTree as DirectAVLTree
from routify.dsa.priority_queue import PriorityQueue as DirectPriorityQueue
from routify.dsa.queue import Queue as DirectQueue
from routify.dsa.stack import Stack as DirectStack


def _validate_avl_invariants(tc: unittest.TestCase, tree: AVLTree) -> None:
    """Recursively verify BST ordering, stored heights, balance factors, and exact node count."""

    def _check(node, low_bound, high_bound) -> tuple[int, int]:
        if node is None:
            return (-1, 0)  # (height, count)
        if low_bound is not None:
            tc.assertGreater(node.key, low_bound, f"BST lower bound violated at {node.key!r}")
        if high_bound is not None:
            tc.assertLess(node.key, high_bound, f"BST upper bound violated at {node.key!r}")

        left_h, left_c = _check(node.left, low_bound, node.key)
        right_h, right_c = _check(node.right, node.key, high_bound)

        expected_h = max(left_h, right_h) + 1
        tc.assertEqual(node.height, expected_h, f"Stored height mismatch at {node.key!r}")
        bf = left_h - right_h
        tc.assertIn(bf, (-1, 0, 1), f"AVL balance factor {bf} out of range at {node.key!r}")
        return (expected_h, left_c + right_c + 1)

    root_h, count = _check(tree._root, None, None)
    tc.assertEqual(tree.height(), root_h)
    tc.assertEqual(tree.size(), count)
    tc.assertEqual(len(tree), count)


class TestAVLTreeBasicAndRotations(unittest.TestCase):
    def test_imports_and_empty_initialization(self):
        t: AVLTree[int, str] = AVLTree()
        self.assertIs(AVLTree, DirectAVLTree)
        self.assertIs(Stack, DirectStack)
        self.assertIs(Queue, DirectQueue)
        self.assertIs(PriorityQueue, DirectPriorityQueue)
        self.assertTrue(t.is_empty())
        self.assertEqual(t.size(), 0)
        self.assertEqual(len(t), 0)
        self.assertEqual(t.height(), -1)
        self.assertEqual(t.in_order_traversal(), [])
        self.assertEqual(t.pre_order_traversal(), [])
        self.assertEqual(t.post_order_traversal(), [])
        self.assertEqual(list(t), [])
        self.assertEqual(repr(t), "AVLTree([], height=-1, size=0)")
        with self.assertRaises(IndexError):
            t.get_min()
        with self.assertRaises(IndexError):
            t.get_max()
        _validate_avl_invariants(self, t)

    def test_single_insert_search_contains_and_none_value(self):
        t: AVLTree[str, object] = AVLTree()
        t.insert("alpha", None)
        self.assertFalse(t.is_empty())
        self.assertEqual(t.size(), 1)
        self.assertEqual(t.height(), 0)
        self.assertTrue(t.contains("alpha"))
        self.assertIsNone(t.search("alpha"))
        self.assertFalse(t.contains("missing"))
        self.assertIsNone(t.search("missing"))
        self.assertEqual(t.get_min(), ("alpha", None))
        self.assertEqual(t.get_max(), ("alpha", None))

        # Duplicate key updates value without increasing size
        t.insert("alpha", "updated")
        self.assertEqual(t.size(), 1)
        self.assertEqual(t.search("alpha"), "updated")
        _validate_avl_invariants(self, t)

    def test_incompatible_key_type_raises_type_error(self):
        t: AVLTree[object, str] = AVLTree()
        t.insert(10, "int")
        with self.assertRaises(TypeError):
            t.insert("ten", "str")
        self.assertEqual(t.size(), 1)
        self.assertEqual(t.search(10), "int")
        _validate_avl_invariants(self, t)

    def test_incomparable_nan_and_partial_order_keys_rejected(self):
        # 1-3, 5: NaN vs ordinary numeric key must NOT overwrite, match, or delete existing node
        t_num: AVLTree[float, str] = AVLTree()
        t_num.insert(10.0, "ten")
        t_num.insert(5.0, "five")
        t_num.insert(15.0, "fifteen")
        snapshot = t_num.in_order_traversal()
        nan = float("nan")

        with self.assertRaises(TypeError):
            t_num.insert(nan, "should-not-overwrite")
        self.assertEqual(t_num.size(), 3)
        self.assertEqual(t_num.in_order_traversal(), snapshot)
        _validate_avl_invariants(self, t_num)

        with self.assertRaises(TypeError):
            t_num.search(nan)
        with self.assertRaises(TypeError):
            t_num.contains(nan)
        _validate_avl_invariants(self, t_num)

        with self.assertRaises(TypeError):
            t_num.delete(nan)
        self.assertEqual(t_num.size(), 3)
        self.assertEqual(t_num.in_order_traversal(), snapshot)
        _validate_avl_invariants(self, t_num)

        # 6: Genuine equal duplicate key still updates cleanly
        t_num.insert(10.0, "TEN-UPDATED")
        self.assertEqual(t_num.size(), 3)
        self.assertEqual(t_num.search(10.0), "TEN-UPDATED")
        _validate_avl_invariants(self, t_num)

        # 4: Custom partially ordered objects where <, >, and == are all False
        class _PartialKey:
            def __init__(self, tag: str) -> None:
                self.tag = tag

            def __lt__(self, other: object) -> bool:
                return False

            def __gt__(self, other: object) -> bool:
                return False

            def __eq__(self, other: object) -> bool:
                return False

        k1 = _PartialKey("a")
        k2 = _PartialKey("b")
        t_part: AVLTree[_PartialKey, str] = AVLTree()
        t_part.insert(k1, "first")

        with self.assertRaises(TypeError):
            t_part.insert(k2, "second")
        self.assertEqual(t_part.size(), 1)
        self.assertIs(t_part._root.key, k1)
        self.assertEqual(t_part._root.value, "first")
        _validate_avl_invariants(self, t_part)

        with self.assertRaises(TypeError):
            t_part.search(k2)
        with self.assertRaises(TypeError):
            t_part.contains(k2)
        with self.assertRaises(TypeError):
            t_part.delete(k2)
        self.assertEqual(t_part.size(), 1)
        _validate_avl_invariants(self, t_part)

    def test_ll_rotation(self):
        t: AVLTree[int, int] = AVLTree()
        for k in (30, 20, 10):
            t.insert(k, k)
        self.assertEqual(t._root.key, 20)
        self.assertEqual(t.height(), 1)
        self.assertEqual(t.in_order_traversal(), [(10, 10), (20, 20), (30, 30)])
        self.assertEqual(t.pre_order_traversal(), [(20, 20), (10, 10), (30, 30)])
        self.assertEqual(t.post_order_traversal(), [(10, 10), (30, 30), (20, 20)])
        _validate_avl_invariants(self, t)

    def test_rr_rotation(self):
        t: AVLTree[int, int] = AVLTree()
        for k in (10, 20, 30):
            t.insert(k, k)
        self.assertEqual(t._root.key, 20)
        self.assertEqual(t.height(), 1)
        self.assertEqual(t.in_order_traversal(), [(10, 10), (20, 20), (30, 30)])
        _validate_avl_invariants(self, t)

    def test_lr_rotation(self):
        t: AVLTree[int, int] = AVLTree()
        for k in (30, 10, 20):
            t.insert(k, k)
        self.assertEqual(t._root.key, 20)
        self.assertEqual(t.height(), 1)
        self.assertEqual(t.in_order_traversal(), [(10, 10), (20, 20), (30, 30)])
        _validate_avl_invariants(self, t)

    def test_rl_rotation(self):
        t: AVLTree[int, int] = AVLTree()
        for k in (10, 30, 20):
            t.insert(k, k)
        self.assertEqual(t._root.key, 20)
        self.assertEqual(t.height(), 1)
        self.assertEqual(t.in_order_traversal(), [(10, 10), (20, 20), (30, 30)])
        _validate_avl_invariants(self, t)


class TestAVLTreeDeletionTraversalsAndStress(unittest.TestCase):
    def test_deletion_cases_and_rebalancing(self):
        t: AVLTree[int, str] = AVLTree()
        for k in (50, 30, 70, 20, 40, 60, 80, 10, 65):
            t.insert(k, f"v{k}")
        _validate_avl_invariants(self, t)

        # Missing key
        self.assertFalse(t.delete(999))
        # Leaf node
        self.assertTrue(t.delete(10))
        _validate_avl_invariants(self, t)
        # Left-child only / right-child only / two-children / root
        t.insert(25, "v25")
        self.assertTrue(t.delete(20))  # right child only
        _validate_avl_invariants(self, t)
        t.insert(5, "v5")
        self.assertTrue(t.delete(25))  # left child only
        _validate_avl_invariants(self, t)
        self.assertTrue(t.delete(70))  # two children
        _validate_avl_invariants(self, t)
        root_key = t._root.key
        self.assertTrue(t.delete(root_key))  # root deletion
        self.assertFalse(t.contains(root_key))
        _validate_avl_invariants(self, t)

        # Rebalancing after deletion (delete leaf on shorter side forces rotation)
        r: AVLTree[int, int] = AVLTree()
        for k in (20, 10, 30, 40):
            r.insert(k, k)
        self.assertTrue(r.delete(10))
        self.assertEqual(r._root.key, 30)
        _validate_avl_invariants(self, r)

        # Drain completely
        for k, _ in list(t):
            self.assertTrue(t.delete(k))
            _validate_avl_invariants(self, t)
        self.assertTrue(t.is_empty())
        self.assertEqual(t.height(), -1)

    def test_traversals_and_non_destructive_iteration(self):
        t: AVLTree[str, int] = AVLTree()
        for k, v in (("delta", 4), ("alpha", 1), ("charlie", 3), ("bravo", 2)):
            t.insert(k, v)
        expected_in = [("alpha", 1), ("bravo", 2), ("charlie", 3), ("delta", 4)]
        self.assertEqual(t.in_order_traversal(), expected_in)
        self.assertEqual(list(t), expected_in)
        self.assertEqual(list(t), expected_in)
        self.assertEqual(t.size(), 4)
        self.assertEqual(t.get_min(), ("alpha", 1))
        self.assertEqual(t.get_max(), ("delta", 4))
        self.assertEqual(len(t.pre_order_traversal()), 4)
        self.assertEqual(len(t.post_order_traversal()), 4)
        self.assertIn("AVLTree(", repr(t))

    def test_large_deterministic_stress_and_clear_reuse(self):
        rng = random.Random(20261219)
        keys = list(range(500))
        rng.shuffle(keys)

        t: AVLTree[int, int] = AVLTree()
        reference: dict[int, int] = {}

        for idx, k in enumerate(keys):
            t.insert(k, k * 10)
            reference[k] = k * 10
            if idx % 25 == 0:
                _validate_avl_invariants(self, t)
        _validate_avl_invariants(self, t)
        self.assertIn("...", repr(t))
        self.assertIn(f"size={len(reference)}", repr(t))

        # Repeated updates & deletes
        for k in keys[:150]:
            t.insert(k, -k)
            reference[k] = -k
        for k in keys[150:400]:
            self.assertTrue(t.delete(k))
            del reference[k]
        _validate_avl_invariants(self, t)
        self.assertEqual(t.in_order_traversal(), sorted(reference.items()))

        # Clear and reuse
        t.clear()
        self.assertTrue(t.is_empty())
        self.assertEqual(t.size(), 0)
        self.assertEqual(t.height(), -1)
        _validate_avl_invariants(self, t)
        t.insert(42, 420)
        self.assertEqual(t.search(42), 420)
        _validate_avl_invariants(self, t)


if __name__ == "__main__":
    unittest.main()
