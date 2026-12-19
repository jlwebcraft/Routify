"""Focused unit, cyclic-ring invariant, memory-release, and stress tests for P05-T10."""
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
from routify.dsa.circular_linked_list import CircularLinkedList as DirectCircularLinkedList


class _TrackedItem:
    """Weakref-capable object to verify removed/cleared nodes release stored values."""

    def __init__(self, label: str) -> None:
        self.label = label


def _assert_circular_invariants(tc: unittest.TestCase, cll: CircularLinkedList) -> None:
    tc.assertEqual(cll.size(), cll._size)
    tc.assertEqual(len(cll), cll._size)
    tc.assertEqual(cll.is_empty(), cll._size == 0)

    if cll._size == 0:
        tc.assertIsNone(cll._head)
        tc.assertIsNone(cll._tail)
        tc.assertEqual(list(cll), [])
        return

    tc.assertIsNotNone(cll._head)
    tc.assertIsNotNone(cll._tail)
    tc.assertIs(cll._tail.next, cll._head, "Ring broken: _tail.next must be _head")

    if cll._size == 1:
        tc.assertIs(cll._head, cll._tail)
        tc.assertIs(cll._head.next, cll._head)

    # Bounded walk: guard against infinite loops in case of premature or missing closure
    seen_ids: set[int] = set()
    walked_values = []
    curr = cll._head
    last_node = None
    max_steps = cll._size + 1
    steps = 0
    while steps < max_steps:
        tc.assertIsNotNone(curr, "Unexpected None link inside non-empty circular list")
        node_id = id(curr)
        if node_id in seen_ids:
            # Must return specifically to _head after exactly _size steps
            tc.assertIs(curr, cll._head, "Premature cycle not returning to _head")
            tc.assertEqual(steps, cll._size, "Cycle length does not match _size")
            break
        seen_ids.add(node_id)
        walked_values.append(curr.value)
        last_node = curr
        curr = curr.next
        steps += 1
    else:
        tc.fail("Bounded walk exceeded _size + 1 without closing back to _head")

    tc.assertEqual(len(seen_ids), cll._size)
    tc.assertIs(last_node, cll._tail)
    tc.assertIs(last_node.next, cll._head)

    # Bounded iteration must yield exactly _size values matching the walk
    iter_values = []
    it = iter(cll)
    for _ in range(cll._size + 2):
        try:
            iter_values.append(next(it))
        except StopIteration:
            break
    else:
        tc.fail("Iterator yielded more than _size elements")
    tc.assertEqual(len(iter_values), cll._size)
    tc.assertEqual(iter_values, walked_values)


class TestCircularLinkedList(unittest.TestCase):
    def test_imports_and_empty_list(self):
        self.assertIs(CircularLinkedList, DirectCircularLinkedList)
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
                )
            )
        )
        cll: CircularLinkedList[int] = CircularLinkedList()
        self.assertTrue(cll.is_empty())
        self.assertEqual(cll.size(), 0)
        self.assertEqual(len(cll), 0)
        self.assertEqual(repr(cll), "CircularLinkedList([])")
        _assert_circular_invariants(self, cll)

        with self.assertRaises(IndexError):
            cll.pop_front()
        with self.assertRaises(IndexError):
            cll.pop_back()
        with self.assertRaises(ValueError):
            cll.delete(1)
        with self.assertRaises(ValueError):
            cll.index(1)
        self.assertFalse(cll.search(1))
        _assert_circular_invariants(self, cll)

    def test_append_prepend_and_insert(self):
        cll: CircularLinkedList[int] = CircularLinkedList()
        cll.append(20)
        _assert_circular_invariants(self, cll)
        cll.append(30)
        _assert_circular_invariants(self, cll)
        cll.prepend(10)
        _assert_circular_invariants(self, cll)
        cll.prepend(5)
        self.assertEqual(list(cll), [5, 10, 20, 30])
        self.assertEqual(cll._head.value, 5)
        self.assertEqual(cll._tail.value, 30)
        self.assertIs(cll._tail.next, cll._head)
        _assert_circular_invariants(self, cll)

        cll.insert(0, 1)  # beginning
        _assert_circular_invariants(self, cll)
        cll.insert(3, 15)  # middle
        _assert_circular_invariants(self, cll)
        cll.insert(cll.size(), 40)  # end
        self.assertEqual(list(cll), [1, 5, 10, 15, 20, 30, 40])
        self.assertEqual(cll.size(), 7)
        self.assertIs(cll._tail.next, cll._head)
        _assert_circular_invariants(self, cll)

        # Insert into empty list at index 0
        empty: CircularLinkedList[str] = CircularLinkedList()
        empty.insert(0, "only")
        self.assertEqual(list(empty), ["only"])
        self.assertIs(empty._head, empty._tail)
        self.assertIs(empty._head.next, empty._head)
        _assert_circular_invariants(self, empty)

    def test_deletion_head_middle_tail_single_two_node_duplicate_and_missing(self):
        cll: CircularLinkedList[str] = CircularLinkedList()
        for item in ("a", "b", "c", "b", "d", "e"):
            cll.append(item)

        # First matching duplicate only
        cll.delete("b")
        self.assertEqual(list(cll), ["a", "c", "b", "d", "e"])
        _assert_circular_invariants(self, cll)

        # Head
        cll.delete("a")
        self.assertEqual(list(cll), ["c", "b", "d", "e"])
        self.assertEqual(cll._head.value, "c")
        _assert_circular_invariants(self, cll)

        # Tail
        cll.delete("e")
        self.assertEqual(list(cll), ["c", "b", "d"])
        self.assertEqual(cll._tail.value, "d")
        _assert_circular_invariants(self, cll)

        # Middle
        cll.delete("b")
        self.assertEqual(list(cll), ["c", "d"])
        _assert_circular_invariants(self, cll)

        # Missing value leaves ring intact and raises ValueError
        with self.assertRaises(ValueError):
            cll.delete("missing")
        self.assertEqual(list(cll), ["c", "d"])
        _assert_circular_invariants(self, cll)

        # Two-node edge cases: delete head -> single node, then delete single node
        cll.delete("c")
        self.assertEqual(list(cll), ["d"])
        _assert_circular_invariants(self, cll)
        cll.delete("d")
        self.assertTrue(cll.is_empty())
        _assert_circular_invariants(self, cll)

        # Two-node edge case: delete tail -> single node, then pop_back
        cll.append("x")
        cll.append("y")
        cll.delete("y")
        self.assertEqual(list(cll), ["x"])
        _assert_circular_invariants(self, cll)
        self.assertEqual(cll.pop_back(), "x")
        self.assertTrue(cll.is_empty())
        _assert_circular_invariants(self, cll)

        # Two-node pop_front and pop_back
        cll.append("p")
        cll.append("q")
        self.assertEqual(cll.pop_front(), "p")
        self.assertEqual(list(cll), ["q"])
        _assert_circular_invariants(self, cll)
        self.assertEqual(cll.pop_front(), "q")
        self.assertTrue(cll.is_empty())
        _assert_circular_invariants(self, cll)

        # delete_at beginning, middle, end
        for item in ("m1", "m2", "m3", "m4"):
            cll.append(item)
        self.assertEqual(cll.delete_at(0), "m1")
        _assert_circular_invariants(self, cll)
        self.assertEqual(cll.delete_at(1), "m3")
        _assert_circular_invariants(self, cll)
        self.assertEqual(cll.delete_at(1), "m4")
        self.assertEqual(list(cll), ["m2"])
        _assert_circular_invariants(self, cll)

    def test_search_index_get_set_and_invalid_indices(self):
        cll: CircularLinkedList[int] = CircularLinkedList()
        for val in (10, 20, 30, 20, 40):
            cll.append(val)

        self.assertTrue(cll.search(30))
        self.assertFalse(cll.search(99))
        self.assertEqual(cll.index(20), 1)
        self.assertEqual(cll.index(40), 4)
        with self.assertRaises(ValueError):
            cll.index(99)

        self.assertEqual(cll.get(0), 10)
        self.assertEqual(cll.get(2), 30)
        self.assertEqual(cll.get(4), 40)
        cll.set(0, 100)
        cll.set(2, 300)
        cll.set(4, 400)
        self.assertEqual(list(cll), [100, 20, 300, 20, 400])
        _assert_circular_invariants(self, cll)

        snapshot = list(cll)
        for bad_type in (True, False, 1.5, "1", None):
            with self.assertRaises(TypeError):
                cll.get(bad_type)  # type: ignore[arg-type]
            with self.assertRaises(TypeError):
                cll.set(bad_type, 0)  # type: ignore[arg-type]
            with self.assertRaises(TypeError):
                cll.insert(bad_type, 0)  # type: ignore[arg-type]
            with self.assertRaises(TypeError):
                cll.delete_at(bad_type)  # type: ignore[arg-type]

        for bad_idx in (-1, -10, 5, 100):
            with self.assertRaises(IndexError):
                cll.get(bad_idx)
            with self.assertRaises(IndexError):
                cll.set(bad_idx, 0)
            with self.assertRaises(IndexError):
                cll.delete_at(bad_idx)

        for bad_insert_idx in (-1, -5, 6, 99):
            with self.assertRaises(IndexError):
                cll.insert(bad_insert_idx, 0)

        self.assertEqual(list(cll), snapshot)
        _assert_circular_invariants(self, cll)

    def test_reverse_and_non_destructive_iteration(self):
        cll: CircularLinkedList[int] = CircularLinkedList()
        cll.reverse()
        _assert_circular_invariants(self, cll)

        cll.append(42)
        cll.reverse()
        self.assertEqual(list(cll), [42])
        _assert_circular_invariants(self, cll)

        cll.append(43)
        cll.reverse()
        self.assertEqual(list(cll), [43, 42])
        _assert_circular_invariants(self, cll)

        for v in (41, 40, 39):
            cll.append(v)
        cll.reverse()
        self.assertEqual(list(cll), [39, 40, 41, 42, 43])
        self.assertEqual(cll._head.value, 39)
        self.assertEqual(cll._tail.value, 43)
        _assert_circular_invariants(self, cll)

        cll.reverse()
        self.assertEqual(list(cll), [43, 42, 41, 40, 39])
        _assert_circular_invariants(self, cll)

        cll.append(38)
        cll.prepend(44)
        self.assertEqual(list(cll), [44, 43, 42, 41, 40, 39, 38])
        _assert_circular_invariants(self, cll)

        # Repeated iteration must yield exactly size elements without mutation
        self.assertEqual(list(cll), [44, 43, 42, 41, 40, 39, 38])
        self.assertEqual(list(cll), [44, 43, 42, 41, 40, 39, 38])
        self.assertEqual(cll.size(), 7)

    def test_none_duplicates_and_repr_capping(self):
        cll: CircularLinkedList[object] = CircularLinkedList()
        cll.append(None)
        cll.append("dup")
        cll.append(None)
        cll.append(7)
        cll.append("dup")
        self.assertTrue(cll.search(None))
        self.assertEqual(cll.index(None), 0)
        self.assertEqual(cll.index("dup"), 1)
        cll.delete(None)
        self.assertEqual(list(cll), ["dup", None, 7, "dup"])
        cll.delete("dup")
        self.assertEqual(list(cll), [None, 7, "dup"])
        _assert_circular_invariants(self, cll)

        big: CircularLinkedList[int] = CircularLinkedList()
        for i in range(10):
            big.append(i)
        self.assertEqual(repr(big), "CircularLinkedList([0, 1, 2, 3, 4, 5, 6, 7, 8, 9])")
        for i in range(10, 22):
            big.append(i)
        self.assertEqual(
            repr(big),
            "CircularLinkedList([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, ...], size=22)",
        )
        _assert_circular_invariants(self, big)

    def test_clear_reuse_and_weakref_release(self):
        cll: CircularLinkedList[_TrackedItem] = CircularLinkedList()
        cll.clear()
        self.assertTrue(cll.is_empty())
        _assert_circular_invariants(self, cll)

        a, b, c, d, e = (_TrackedItem(k) for k in ("a", "b", "c", "d", "e"))
        ref_a, ref_b, ref_c, ref_d, ref_e = (weakref.ref(x) for x in (a, b, c, d, e))
        for obj in (a, b, c, d, e):
            cll.append(obj)
        del obj, a, b, c, d, e

        removed = cll.pop_front()
        del removed
        self.assertIsNone(ref_a())

        removed = cll.pop_back()
        del removed
        self.assertIsNone(ref_e())

        removed = cll.delete_at(1)
        del removed
        self.assertIsNone(ref_c())

        cll.delete(cll.get(0))
        self.assertIsNone(ref_b())
        self.assertIsNotNone(ref_d())

        # Clear breaks ring cycles and releases remaining value immediately
        cll.clear()
        self.assertIsNone(ref_d())
        self.assertTrue(cll.is_empty())
        _assert_circular_invariants(self, cll)

        objs = [_TrackedItem(str(i)) for i in range(6)]
        refs = [weakref.ref(o) for o in objs]
        for o in objs:
            cll.append(o)
        del o, objs
        cll.clear()
        self.assertTrue(all(r() is None for r in refs))
        _assert_circular_invariants(self, cll)

        cll.append(_TrackedItem("reused"))
        self.assertEqual(cll.size(), 1)
        self.assertEqual(cll.get(0).label, "reused")
        _assert_circular_invariants(self, cll)

    def test_deterministic_stress_against_list_reference(self):
        rng = random.Random(20261221)
        cll: CircularLinkedList[int | None] = CircularLinkedList()
        ref: list[int | None] = []

        for step in range(1, 2501):
            op = rng.random()
            val: int | None = None if step % 17 == 0 else rng.randint(0, 40)

            if op < 0.20:
                cll.append(val)
                ref.append(val)
            elif op < 0.35:
                cll.prepend(val)
                ref.insert(0, val)
            elif op < 0.48:
                idx = rng.randint(0, len(ref))
                cll.insert(idx, val)
                ref.insert(idx, val)
            elif op < 0.57:
                if ref:
                    self.assertEqual(cll.pop_front(), ref.pop(0))
                else:
                    with self.assertRaises(IndexError):
                        cll.pop_front()
            elif op < 0.65:
                if ref:
                    self.assertEqual(cll.pop_back(), ref.pop())
                else:
                    with self.assertRaises(IndexError):
                        cll.pop_back()
            elif op < 0.74:
                if ref:
                    idx = rng.randrange(len(ref))
                    self.assertEqual(cll.delete_at(idx), ref.pop(idx))
                else:
                    with self.assertRaises(IndexError):
                        cll.delete_at(0)
            elif op < 0.83:
                if val in ref:
                    cll.delete(val)
                    ref.remove(val)
                else:
                    with self.assertRaises(ValueError):
                        cll.delete(val)
            elif op < 0.89:
                if ref:
                    idx = rng.randrange(len(ref))
                    self.assertEqual(cll.get(idx), ref[idx])
                    cll.set(idx, val)
                    ref[idx] = val
            elif op < 0.94:
                self.assertEqual(cll.search(val), val in ref)
                if val in ref:
                    self.assertEqual(cll.index(val), ref.index(val))
                else:
                    with self.assertRaises(ValueError):
                        cll.index(val)
            elif op < 0.985:
                cll.reverse()
                ref.reverse()
            else:
                cll.clear()
                ref.clear()

            # Verify contents, head/tail, ring closure, and bounded node count after every op
            self.assertEqual(list(cll), ref)
            if ref:
                self.assertEqual(cll._head.value, ref[0])
                self.assertEqual(cll._tail.value, ref[-1])
            _assert_circular_invariants(self, cll)


if __name__ == "__main__":
    unittest.main()
