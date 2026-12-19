"""Focused unit, invariant, BST-vs-AVL comparison, and stress tests for P05-T11."""
from __future__ import annotations

import random
import sys
import unittest
import weakref
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.dsa import (
    AVLTree,
    BinarySearchTree,
    CircularLinkedList,
    CircularQueue,
    DoublyLinkedList,
    HashTable,
    MaxHeap,
    MinHeap,
    PriorityQueue,
    Queue,
    SinglyLinkedList,
    Stack,
)
from routify.dsa.bst import BinarySearchTree as DirectBinarySearchTree


class _PartialOrderKey:
    """Custom key where distinct instances are incomparable (<, >, == all False)."""

    def __init__(self, tag: str) -> None:
        self.tag = tag

    def __lt__(self, other: object) -> bool:
        return False

    def __gt__(self, other: object) -> bool:
        return False

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _PartialOrderKey):
            return NotImplemented
        return self.tag == other.tag


class _TrackedValue:
    """Weakref-capable object to verify deletion and clear() release references."""

    def __init__(self, label: str) -> None:
        self.label = label


def _assert_bst_invariants(tc: unittest.TestCase, bst: BinarySearchTree) -> None:
    tc.assertEqual(bst.size(), bst._size)
    tc.assertEqual(len(bst), bst._size)
    tc.assertEqual(bst.is_empty(), bst._size == 0)

    if bst._root is None:
        tc.assertEqual(bst._size, 0)
        tc.assertEqual(bst.height(), -1)
        tc.assertEqual(bst.in_order_traversal(), [])
        return

    # Iterative DFS with explicit visited set and (low, high) strict BST bounds
    seen_ids: set[int] = set()
    max_depth = 0
    pending = [(bst._root, None, None, 0)]
    while pending:
        node, low, high, depth = pending.pop()
        node_id = id(node)
        tc.assertNotIn(node_id, seen_ids, "Cycle or shared node detected in BST")
        seen_ids.add(node_id)
        if depth > max_depth:
            max_depth = depth
        if low is not None:
            tc.assertGreater(node.key, low, "Left/right BST bound violated (node <= low)")
        if high is not None:
            tc.assertLess(node.key, high, "Left/right BST bound violated (node >= high)")
        if node.left is not None:
            tc.assertLess(node.left.key, node.key, "Left child is not strictly smaller than parent")
            pending.append((node.left, low, node.key, depth + 1))
        if node.right is not None:
            tc.assertGreater(node.right.key, node.key, "Right child is not strictly larger than parent")
            pending.append((node.right, node.key, high, depth + 1))

    tc.assertEqual(len(seen_ids), bst._size, "Reachable node count does not match _size")
    tc.assertEqual(bst.height(), max_depth)

    # Strictly ascending in-order traversal with no duplicate keys
    items = bst.in_order_traversal()
    tc.assertEqual(len(items), bst._size)
    for idx in range(1, len(items)):
        tc.assertLess(items[idx - 1][0], items[idx][0], "In-order keys are not strictly ascending")


def _avl_balance_ok(tree: AVLTree) -> bool:
    root = tree._root
    if root is None:
        return True
    pending = [root]
    seen: set[int] = set()
    while pending:
        node = pending.pop()
        if id(node) in seen:
            return False
        seen.add(id(node))
        lh = -1 if node.left is None else node.left.height
        rh = -1 if node.right is None else node.right.height
        if abs(lh - rh) > 1:
            return False
        if node.left is not None:
            pending.append(node.left)
        if node.right is not None:
            pending.append(node.right)
    return True


class TestBinarySearchTree(unittest.TestCase):
    def test_imports_empty_and_basic_operations(self):
        self.assertIs(BinarySearchTree, DirectBinarySearchTree)
        self.assertTrue(
            all(
                x is not None
                for x in (
                    Stack,
                    Queue,
                    PriorityQueue,
                    AVLTree,
                    MinHeap,
                    MaxHeap,
                    HashTable,
                    CircularQueue,
                    SinglyLinkedList,
                    DoublyLinkedList,
                    CircularLinkedList,
                )
            )
        )

        bst: BinarySearchTree[int, str | None] = BinarySearchTree()
        self.assertTrue(bst.is_empty())
        self.assertEqual(bst.size(), 0)
        self.assertEqual(len(bst), 0)
        self.assertEqual(bst.height(), -1)
        self.assertIsNone(bst.search(10))
        self.assertFalse(bst.contains(10))
        self.assertEqual(repr(bst), "BinarySearchTree([], height=-1, size=0)")
        with self.assertRaises(KeyError):
            bst.delete(10)
        with self.assertRaises(IndexError):
            bst.get_min()
        with self.assertRaises(IndexError):
            bst.get_max()
        _assert_bst_invariants(self, bst)

        # Single node
        bst.insert(50, "root")
        self.assertFalse(bst.is_empty())
        self.assertEqual(bst.size(), 1)
        self.assertEqual(bst.height(), 0)
        self.assertEqual(bst.search(50), "root")
        self.assertTrue(bst.contains(50))
        self.assertIsNone(bst.search(99))
        self.assertFalse(bst.contains(99))
        self.assertEqual(bst.get_min(), (50, "root"))
        self.assertEqual(bst.get_max(), (50, "root"))
        _assert_bst_invariants(self, bst)

        # Insert multiple and update duplicate (including None value)
        for k, v in ((30, "a"), (70, "b"), (20, "c"), (40, "d"), (60, "e"), (80, "f")):
            bst.insert(k, v)
        self.assertEqual(bst.size(), 7)
        bst.insert(40, "updated")
        bst.insert(60, None)
        self.assertEqual(bst.size(), 7)
        self.assertEqual(bst.search(40), "updated")
        self.assertIsNone(bst.search(60))
        self.assertTrue(bst.contains(60))
        self.assertEqual(bst.get_min(), (20, "c"))
        self.assertEqual(bst.get_max(), (80, "f"))
        _assert_bst_invariants(self, bst)

    def test_traversals_empty_single_multi_and_non_destructive(self):
        bst: BinarySearchTree[int, int] = BinarySearchTree()
        self.assertEqual(bst.in_order_traversal(), [])
        self.assertEqual(bst.pre_order_traversal(), [])
        self.assertEqual(bst.post_order_traversal(), [])
        self.assertEqual(list(bst), [])

        bst.insert(10, 10)
        self.assertEqual(bst.in_order_traversal(), [(10, 10)])
        self.assertEqual(bst.pre_order_traversal(), [(10, 10)])
        self.assertEqual(bst.post_order_traversal(), [(10, 10)])
        self.assertEqual(list(bst), [(10, 10)])

        for k in (5, 15, 2, 7, 12, 20):
            bst.insert(k, k)
        expected_in = [(k, k) for k in (2, 5, 7, 10, 12, 15, 20)]
        expected_pre = [(k, k) for k in (10, 5, 2, 7, 15, 12, 20)]
        expected_post = [(k, k) for k in (2, 7, 5, 12, 20, 15, 10)]

        self.assertEqual(bst.in_order_traversal(), expected_in)
        self.assertEqual(bst.pre_order_traversal(), expected_pre)
        self.assertEqual(bst.post_order_traversal(), expected_post)
        self.assertEqual(list(bst), expected_in)
        # Repeat to verify non-destructive
        self.assertEqual(bst.in_order_traversal(), expected_in)
        self.assertEqual(bst.pre_order_traversal(), expected_pre)
        self.assertEqual(bst.post_order_traversal(), expected_post)
        _assert_bst_invariants(self, bst)

    def test_deletion_all_cases_and_missing(self):
        bst: BinarySearchTree[int, str] = BinarySearchTree()
        for k in (50, 30, 70, 20, 40, 60, 80, 10, 65):
            bst.insert(k, str(k))

        # Missing key raises KeyError and preserves state
        with self.assertRaises(KeyError):
            bst.delete(999)
        self.assertEqual(bst.size(), 9)
        _assert_bst_invariants(self, bst)

        # Leaf node (40)
        bst.delete(40)
        self.assertFalse(bst.contains(40))
        _assert_bst_invariants(self, bst)

        # One left child (20 has only left child 10)
        bst.delete(20)
        self.assertFalse(bst.contains(20))
        self.assertTrue(bst.contains(10))
        _assert_bst_invariants(self, bst)

        # One right child (60 has only right child 65)
        bst.delete(60)
        self.assertFalse(bst.contains(60))
        self.assertTrue(bst.contains(65))
        _assert_bst_invariants(self, bst)

        # Two children — root (50), replaced by in-order successor (65)
        bst.delete(50)
        self.assertFalse(bst.contains(50))
        self.assertEqual(bst._root.key, 65)
        _assert_bst_invariants(self, bst)

        # Delete min and max
        min_k, _ = bst.get_min()
        max_k, _ = bst.get_max()
        bst.delete(min_k)
        bst.delete(max_k)
        self.assertEqual(min_k, 10)
        self.assertEqual(max_k, 80)
        _assert_bst_invariants(self, bst)

        # Delete remaining nodes down to single node and empty
        for k in (30, 65):
            bst.delete(k)
            _assert_bst_invariants(self, bst)
        self.assertEqual(bst.size(), 1)
        bst.delete(70)
        self.assertTrue(bst.is_empty())
        self.assertEqual(bst.height(), -1)
        _assert_bst_invariants(self, bst)

        # Two-child deletion where successor is immediate right child
        for k in (10, 5, 15, 20):
            bst.insert(k, str(k))
        bst.delete(10)
        self.assertEqual(bst._root.key, 15)
        _assert_bst_invariants(self, bst)

    def test_incomparable_and_nan_keys_rejected_without_corruption(self):
        bst: BinarySearchTree[object, str] = BinarySearchTree()
        bst.insert(10, "ten")
        bst.insert(5, "five")
        bst.insert(15, "fifteen")
        snapshot = bst.pre_order_traversal()

        for bad_key in (float("nan"), "ten"):
            with self.assertRaises(TypeError):
                bst.insert(bad_key, "bad")
            with self.assertRaises(TypeError):
                bst.search(bad_key)
            with self.assertRaises(TypeError):
                bst.contains(bad_key)
            with self.assertRaises(TypeError):
                bst.delete(bad_key)
            self.assertEqual(bst.pre_order_traversal(), snapshot)
            _assert_bst_invariants(self, bst)

        # Partially ordered custom keys where <, >, and == are all False for distinct tags
        pbst: BinarySearchTree[_PartialOrderKey, str] = BinarySearchTree()
        k1 = _PartialOrderKey("a")
        k2 = _PartialOrderKey("b")
        pbst.insert(k1, "first")
        with self.assertRaises(TypeError):
            pbst.insert(k2, "second")
        with self.assertRaises(TypeError):
            pbst.search(k2)
        with self.assertRaises(TypeError):
            pbst.contains(k2)
        with self.assertRaises(TypeError):
            pbst.delete(k2)
        self.assertEqual(pbst.size(), 1)
        self.assertEqual(pbst.search(k1), "first")
        # Genuine equal key still updates value without increasing size
        pbst.insert(_PartialOrderKey("a"), "updated")
        self.assertEqual(pbst.size(), 1)
        self.assertEqual(pbst.search(k1), "updated")

    def test_clear_reuse_weakref_release_and_repr_capping(self):
        bst: BinarySearchTree[int, _TrackedValue] = BinarySearchTree()
        bst.clear()
        self.assertTrue(bst.is_empty())
        _assert_bst_invariants(self, bst)

        v1, v2, v3, v4 = (_TrackedValue(f"v{i}") for i in range(1, 5))
        r1, r2, r3, r4 = (weakref.ref(v) for v in (v1, v2, v3, v4))
        bst.insert(20, v1)
        bst.insert(10, v2)
        bst.insert(30, v3)
        bst.insert(25, v4)
        del v1, v2, v3, v4

        # Deleting a leaf releases its value
        bst.delete(10)
        self.assertIsNone(r2())

        # Deleting two-child root replaces value and releases old root value
        bst.delete(20)
        self.assertIsNone(r1())
        self.assertIsNotNone(r4())
        self.assertIsNotNone(r3())

        # Clear releases all remaining references
        bst.clear()
        self.assertIsNone(r3())
        self.assertIsNone(r4())
        self.assertTrue(bst.is_empty())
        _assert_bst_invariants(self, bst)

        # Reuse after clear and repr capping
        int_bst: BinarySearchTree[int, int] = BinarySearchTree()
        for i in range(15):
            int_bst.insert(i, i)
        r = repr(int_bst)
        self.assertIn("...", r)
        self.assertIn("height=14", r)
        self.assertIn("size=15", r)
        _assert_bst_invariants(self, int_bst)

    def test_bst_vs_avl_height_and_traversal_comparison(self):
        scenarios = {
            "ascending": list(range(1, 32)),
            "descending": list(range(31, 0, -1)),
            "balanced": [16, 8, 24, 4, 12, 20, 28, 2, 6, 10, 14, 18, 22, 26, 30],
        }
        for name, keys in scenarios.items():
            bst: BinarySearchTree[int, int] = BinarySearchTree()
            avl: AVLTree[int, int] = AVLTree()
            for k in keys:
                bst.insert(k, k)
                avl.insert(k, k)

            _assert_bst_invariants(self, bst)
            self.assertTrue(_avl_balance_ok(avl), f"AVL violated balance in {name}")
            self.assertEqual(bst.size(), avl.size())
            self.assertEqual(bst.in_order_traversal(), avl.in_order_traversal())

            if name in ("ascending", "descending"):
                # Degenerate chain height == n - 1 vs AVL height == O(log n)
                self.assertEqual(bst.height(), len(keys) - 1)
                self.assertLessEqual(avl.height(), 5)
                self.assertGreater(bst.height(), avl.height())
            else:
                self.assertEqual(bst.height(), 3)
                self.assertEqual(avl.height(), 3)

    def test_deterministic_stress_against_dict_reference(self):
        rng = random.Random(20261222)
        bst: BinarySearchTree[int, int | None] = BinarySearchTree()
        ref: dict[int, int | None] = {}

        for step in range(1, 2201):
            op = rng.random()
            key = rng.randint(0, 120)
            val: int | None = None if step % 19 == 0 else step

            if op < 0.50:
                bst.insert(key, val)
                ref[key] = val
            elif op < 0.72:
                self.assertEqual(bst.contains(key), key in ref)
                self.assertEqual(bst.search(key), ref.get(key))
            elif op < 0.96:
                if key in ref:
                    bst.delete(key)
                    del ref[key]
                else:
                    with self.assertRaises(KeyError):
                        bst.delete(key)
            else:
                if ref:
                    self.assertEqual(bst.get_min(), (min(ref), ref[min(ref)]))
                    self.assertEqual(bst.get_max(), (max(ref), ref[max(ref)]))
                else:
                    with self.assertRaises(IndexError):
                        bst.get_min()
                    with self.assertRaises(IndexError):
                        bst.get_max()

            self.assertEqual(bst.size(), len(ref))
            self.assertEqual(bst.in_order_traversal(), sorted(ref.items()))
            _assert_bst_invariants(self, bst)


if __name__ == "__main__":
    unittest.main()
