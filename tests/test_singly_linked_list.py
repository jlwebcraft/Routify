"""Focused unit, invariant, memory-release, and stress tests for P05-T08 SinglyLinkedList."""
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
    CircularQueue,
    HashTable,
    MaxHeap,
    MinHeap,
    PriorityQueue,
    Queue,
    SinglyLinkedList,
    Stack,
)
from routify.dsa.singly_linked_list import SinglyLinkedList as DirectSinglyLinkedList


class _TrackedItem:
    """Weakref-capable object to verify removed/cleared nodes release stored values."""

    def __init__(self, label: str) -> None:
        self.label = label


def _assert_linked_invariants(tc: unittest.TestCase, sll: SinglyLinkedList) -> None:
    tc.assertEqual(sll.size(), sll._size)
    tc.assertEqual(len(sll), sll._size)
    tc.assertEqual(sll.is_empty(), sll._size == 0)

    if sll._size == 0:
        tc.assertIsNone(sll._head)
        tc.assertIsNone(sll._tail)
        return

    tc.assertIsNotNone(sll._head)
    tc.assertIsNotNone(sll._tail)
    tc.assertIsNone(sll._tail.next)

    if sll._size == 1:
        tc.assertIs(sll._head, sll._tail)

    seen_ids: set[int] = set()
    curr = sll._head
    count = 0
    last = None
    while curr is not None:
        node_id = id(curr)
        tc.assertNotIn(node_id, seen_ids, "Cycle detected in singly linked list")
        seen_ids.add(node_id)
        last = curr
        curr = curr.next
        count += 1

    tc.assertEqual(count, sll._size)
    tc.assertIs(last, sll._tail)


class TestSinglyLinkedList(unittest.TestCase):
    def test_imports_and_empty_list(self):
        self.assertIs(SinglyLinkedList, DirectSinglyLinkedList)
        self.assertTrue(
            all(
                x is not None
                for x in (Stack, Queue, PriorityQueue, AVLTree, MinHeap, MaxHeap, HashTable, CircularQueue)
            )
        )
        sll: SinglyLinkedList[int] = SinglyLinkedList()
        self.assertTrue(sll.is_empty())
        self.assertEqual(sll.size(), 0)
        self.assertEqual(len(sll), 0)
        self.assertEqual(list(sll), [])
        self.assertEqual(repr(sll), "SinglyLinkedList([])")
        _assert_linked_invariants(self, sll)

        with self.assertRaises(IndexError):
            sll.pop_front()
        with self.assertRaises(IndexError):
            sll.pop_back()
        with self.assertRaises(ValueError):
            sll.delete(1)
        with self.assertRaises(ValueError):
            sll.index(1)
        self.assertFalse(sll.search(1))
        _assert_linked_invariants(self, sll)

    def test_append_prepend_and_insert(self):
        sll: SinglyLinkedList[int] = SinglyLinkedList()
        sll.append(20)
        sll.append(30)
        sll.prepend(10)
        self.assertEqual(list(sll), [10, 20, 30])
        self.assertEqual(sll._head.value, 10)
        self.assertEqual(sll._tail.value, 30)
        _assert_linked_invariants(self, sll)

        sll.insert(0, 5)  # beginning
        sll.insert(2, 15)  # middle
        sll.insert(sll.size(), 40)  # end
        self.assertEqual(list(sll), [5, 10, 15, 20, 30, 40])
        self.assertEqual(sll.size(), 6)
        self.assertEqual(sll._head.value, 5)
        self.assertEqual(sll._tail.value, 40)
        _assert_linked_invariants(self, sll)

        # Insert into empty list at index 0
        empty: SinglyLinkedList[str] = SinglyLinkedList()
        empty.insert(0, "only")
        self.assertEqual(list(empty), ["only"])
        self.assertIs(empty._head, empty._tail)
        _assert_linked_invariants(self, empty)

    def test_deletion_head_middle_tail_single_duplicate_and_missing(self):
        sll: SinglyLinkedList[str] = SinglyLinkedList()
        for item in ("a", "b", "c", "b", "d", "e"):
            sll.append(item)

        # Delete first matching duplicate only
        sll.delete("b")
        self.assertEqual(list(sll), ["a", "c", "b", "d", "e"])
        _assert_linked_invariants(self, sll)

        # Delete head
        sll.delete("a")
        self.assertEqual(list(sll), ["c", "b", "d", "e"])
        self.assertEqual(sll._head.value, "c")
        _assert_linked_invariants(self, sll)

        # Delete tail
        sll.delete("e")
        self.assertEqual(list(sll), ["c", "b", "d"])
        self.assertEqual(sll._tail.value, "d")
        _assert_linked_invariants(self, sll)

        # Delete middle
        sll.delete("b")
        self.assertEqual(list(sll), ["c", "d"])
        _assert_linked_invariants(self, sll)

        # Missing value leaves list unchanged and raises ValueError
        with self.assertRaises(ValueError):
            sll.delete("missing")
        self.assertEqual(list(sll), ["c", "d"])
        _assert_linked_invariants(self, sll)

        # delete_at tail, pop_front single remaining node
        self.assertEqual(sll.delete_at(1), "d")
        self.assertEqual(list(sll), ["c"])
        self.assertIs(sll._head, sll._tail)
        _assert_linked_invariants(self, sll)

        self.assertEqual(sll.pop_front(), "c")
        self.assertTrue(sll.is_empty())
        _assert_linked_invariants(self, sll)

        # Single-node delete() and pop_back()
        sll.append("solo")
        sll.delete("solo")
        self.assertTrue(sll.is_empty())
        _assert_linked_invariants(self, sll)

        sll.append("first")
        sll.append("second")
        self.assertEqual(sll.pop_back(), "second")
        self.assertEqual(list(sll), ["first"])
        self.assertIs(sll._head, sll._tail)
        _assert_linked_invariants(self, sll)
        self.assertEqual(sll.pop_back(), "first")
        self.assertTrue(sll.is_empty())
        _assert_linked_invariants(self, sll)

        # delete_at head and middle
        for item in ("x", "y", "z"):
            sll.append(item)
        self.assertEqual(sll.delete_at(1), "y")
        self.assertEqual(list(sll), ["x", "z"])
        self.assertEqual(sll.delete_at(0), "x")
        self.assertEqual(list(sll), ["z"])
        _assert_linked_invariants(self, sll)

    def test_search_index_get_set_and_invalid_indices(self):
        sll: SinglyLinkedList[int] = SinglyLinkedList()
        for val in (10, 20, 30, 20, 40):
            sll.append(val)

        self.assertTrue(sll.search(30))
        self.assertFalse(sll.search(99))
        self.assertEqual(sll.index(20), 1)
        self.assertEqual(sll.index(40), 4)
        with self.assertRaises(ValueError):
            sll.index(99)

        self.assertEqual(sll.get(0), 10)
        self.assertEqual(sll.get(4), 40)
        sll.set(2, 300)
        self.assertEqual(list(sll), [10, 20, 300, 20, 40])
        _assert_linked_invariants(self, sll)

        snapshot = list(sll)
        for bad_type in (True, False, 1.0, "1", None):
            with self.assertRaises(TypeError):
                sll.get(bad_type)  # type: ignore[arg-type]
            with self.assertRaises(TypeError):
                sll.set(bad_type, 0)  # type: ignore[arg-type]
            with self.assertRaises(TypeError):
                sll.insert(bad_type, 0)  # type: ignore[arg-type]
            with self.assertRaises(TypeError):
                sll.delete_at(bad_type)  # type: ignore[arg-type]

        for bad_idx in (-1, -10, 5, 100):
            with self.assertRaises(IndexError):
                sll.get(bad_idx)
            with self.assertRaises(IndexError):
                sll.set(bad_idx, 0)
            with self.assertRaises(IndexError):
                sll.delete_at(bad_idx)

        for bad_insert_idx in (-1, -5, 6, 99):
            with self.assertRaises(IndexError):
                sll.insert(bad_insert_idx, 0)

        self.assertEqual(list(sll), snapshot)
        _assert_linked_invariants(self, sll)

    def test_reverse_variants_and_subsequent_end_updates(self):
        sll: SinglyLinkedList[int] = SinglyLinkedList()
        sll.reverse()
        self.assertEqual(list(sll), [])
        _assert_linked_invariants(self, sll)

        sll.append(42)
        sll.reverse()
        self.assertEqual(list(sll), [42])
        self.assertIs(sll._head, sll._tail)
        _assert_linked_invariants(self, sll)

        for v in (43, 44, 45):
            sll.append(v)
        sll.reverse()
        self.assertEqual(list(sll), [45, 44, 43, 42])
        self.assertEqual(sll._head.value, 45)
        self.assertEqual(sll._tail.value, 42)
        _assert_linked_invariants(self, sll)

        sll.reverse()
        self.assertEqual(list(sll), [42, 43, 44, 45])
        self.assertEqual(sll._head.value, 42)
        self.assertEqual(sll._tail.value, 45)
        _assert_linked_invariants(self, sll)

        sll.reverse()
        sll.append(41)
        sll.prepend(46)
        self.assertEqual(list(sll), [46, 45, 44, 43, 42, 41])
        self.assertEqual(sll._head.value, 46)
        self.assertEqual(sll._tail.value, 41)
        _assert_linked_invariants(self, sll)

    def test_none_and_duplicates(self):
        sll: SinglyLinkedList[object] = SinglyLinkedList()
        sll.append(None)
        sll.append("dup")
        sll.append(None)
        sll.append(7)
        sll.append("dup")
        sll.append(7)

        self.assertTrue(sll.search(None))
        self.assertEqual(sll.index(None), 0)
        self.assertEqual(sll.index("dup"), 1)
        self.assertEqual(sll.index(7), 3)

        sll.delete(None)
        self.assertEqual(list(sll), ["dup", None, 7, "dup", 7])
        self.assertEqual(sll.index(None), 1)
        sll.delete(7)
        self.assertEqual(list(sll), ["dup", None, "dup", 7])
        sll.delete("dup")
        self.assertEqual(list(sll), [None, "dup", 7])
        _assert_linked_invariants(self, sll)

    def test_clear_reuse_and_weakref_release(self):
        sll: SinglyLinkedList[_TrackedItem] = SinglyLinkedList()
        # Clear empty list is safe
        sll.clear()
        self.assertTrue(sll.is_empty())
        _assert_linked_invariants(self, sll)

        # Removed nodes release stored values via delete / pop_front / pop_back / delete_at
        a, b, c, d, e = (_TrackedItem(k) for k in ("a", "b", "c", "d", "e"))
        ref_a, ref_b, ref_c, ref_d, ref_e = (weakref.ref(x) for x in (a, b, c, d, e))
        for obj in (a, b, c, d, e):
            sll.append(obj)
        del obj, a, b, c, d, e

        removed = sll.pop_front()
        del removed
        self.assertIsNone(ref_a())

        removed = sll.pop_back()
        del removed
        self.assertIsNone(ref_e())

        removed = sll.delete_at(1)
        del removed
        self.assertIsNone(ref_c())

        sll.delete(sll.get(0))
        self.assertIsNone(ref_b())
        self.assertIsNotNone(ref_d())

        # Clear releases remaining references and allows reuse
        sll.clear()
        self.assertIsNone(ref_d())
        self.assertTrue(sll.is_empty())
        _assert_linked_invariants(self, sll)

        objs = [_TrackedItem(str(i)) for i in range(5)]
        refs = [weakref.ref(o) for o in objs]
        for o in objs:
            sll.append(o)
        del o, objs
        sll.clear()
        self.assertTrue(all(r() is None for r in refs))
        _assert_linked_invariants(self, sll)

        # Reuse after clear
        sll.append(_TrackedItem("fresh"))
        self.assertEqual(sll.size(), 1)
        self.assertEqual(sll.get(0).label, "fresh")
        _assert_linked_invariants(self, sll)

    def test_iteration_non_destructive_and_repr_capping(self):
        sll: SinglyLinkedList[int] = SinglyLinkedList()
        for i in range(5):
            sll.append(i)
        self.assertEqual(list(sll), [0, 1, 2, 3, 4])
        self.assertEqual(list(sll), [0, 1, 2, 3, 4])
        self.assertEqual(repr(sll), "SinglyLinkedList([0, 1, 2, 3, 4])")

        for i in range(5, 10):
            sll.append(i)
        self.assertEqual(repr(sll), "SinglyLinkedList([0, 1, 2, 3, 4, 5, 6, 7, 8, 9])")

        for i in range(10, 25):
            sll.append(i)
        r = repr(sll)
        self.assertEqual(
            r,
            "SinglyLinkedList([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, ...], size=25)",
        )
        self.assertEqual(sll.size(), 25)
        _assert_linked_invariants(self, sll)

    def test_deterministic_stress_against_list_reference(self):
        rng = random.Random(20261219)
        sll: SinglyLinkedList[int | None] = SinglyLinkedList()
        ref: list[int | None] = []

        for step in range(1, 2501):
            op = rng.random()
            val: int | None = None if step % 17 == 0 else rng.randint(0, 40)

            if op < 0.20:
                sll.append(val)
                ref.append(val)
            elif op < 0.35:
                sll.prepend(val)
                ref.insert(0, val)
            elif op < 0.48:
                idx = rng.randint(0, len(ref))
                sll.insert(idx, val)
                ref.insert(idx, val)
            elif op < 0.57:
                if ref:
                    self.assertEqual(sll.pop_front(), ref.pop(0))
                else:
                    with self.assertRaises(IndexError):
                        sll.pop_front()
            elif op < 0.65:
                if ref:
                    self.assertEqual(sll.pop_back(), ref.pop())
                else:
                    with self.assertRaises(IndexError):
                        sll.pop_back()
            elif op < 0.74:
                if ref:
                    idx = rng.randrange(len(ref))
                    self.assertEqual(sll.delete_at(idx), ref.pop(idx))
                else:
                    with self.assertRaises(IndexError):
                        sll.delete_at(0)
            elif op < 0.83:
                if val in ref:
                    sll.delete(val)
                    ref.remove(val)
                else:
                    with self.assertRaises(ValueError):
                        sll.delete(val)
            elif op < 0.89:
                if ref:
                    idx = rng.randrange(len(ref))
                    self.assertEqual(sll.get(idx), ref[idx])
                    sll.set(idx, val)
                    ref[idx] = val
            elif op < 0.94:
                self.assertEqual(sll.search(val), val in ref)
                if val in ref:
                    self.assertEqual(sll.index(val), ref.index(val))
                else:
                    with self.assertRaises(ValueError):
                        sll.index(val)
            elif op < 0.985:
                sll.reverse()
                ref.reverse()
            else:
                sll.clear()
                ref.clear()

            # Verify every invariant after every operation
            self.assertEqual(list(sll), ref)
            if ref:
                self.assertEqual(sll._head.value, ref[0])
                self.assertEqual(sll._tail.value, ref[-1])
            _assert_linked_invariants(self, sll)


if __name__ == "__main__":
    unittest.main()
