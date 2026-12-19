"""Focused unit, bidirectional invariant, memory-release, and stress tests for P05-T09."""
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
    DoublyLinkedList,
    HashTable,
    MaxHeap,
    MinHeap,
    PriorityQueue,
    Queue,
    SinglyLinkedList,
    Stack,
)
from routify.dsa.doubly_linked_list import DoublyLinkedList as DirectDoublyLinkedList


class _TrackedItem:
    """Weakref-capable object to verify removed/cleared nodes release stored values."""

    def __init__(self, label: str) -> None:
        self.label = label


def _assert_doubly_invariants(tc: unittest.TestCase, dll: DoublyLinkedList) -> None:
    tc.assertEqual(dll.size(), dll._size)
    tc.assertEqual(len(dll), dll._size)
    tc.assertEqual(dll.is_empty(), dll._size == 0)

    if dll._size == 0:
        tc.assertIsNone(dll._head)
        tc.assertIsNone(dll._tail)
        tc.assertEqual(list(dll), [])
        tc.assertEqual(list(reversed(dll)), [])
        return

    tc.assertIsNotNone(dll._head)
    tc.assertIsNotNone(dll._tail)
    tc.assertIsNone(dll._head.prev)
    tc.assertIsNone(dll._tail.next)

    if dll._size == 1:
        tc.assertIs(dll._head, dll._tail)
        tc.assertIsNone(dll._head.prev)
        tc.assertIsNone(dll._head.next)

    # Forward walk with cycle detection and next->prev symmetry
    fwd_ids: list[int] = []
    seen_fwd: set[int] = set()
    fwd_values = []
    curr = dll._head
    last_fwd = None
    while curr is not None:
        node_id = id(curr)
        tc.assertNotIn(node_id, seen_fwd, "Forward cycle detected in doubly linked list")
        seen_fwd.add(node_id)
        fwd_ids.append(node_id)
        fwd_values.append(curr.value)
        if curr.next is not None:
            tc.assertIs(curr.next.prev, curr, "Broken backward link: curr.next.prev is not curr")
        last_fwd = curr
        curr = curr.next

    tc.assertEqual(len(fwd_ids), dll._size)
    tc.assertIs(last_fwd, dll._tail)

    # Backward walk with cycle detection and prev->next symmetry
    bwd_ids: list[int] = []
    seen_bwd: set[int] = set()
    bwd_values = []
    curr = dll._tail
    last_bwd = None
    while curr is not None:
        node_id = id(curr)
        tc.assertNotIn(node_id, seen_bwd, "Backward cycle detected in doubly linked list")
        seen_bwd.add(node_id)
        bwd_ids.append(node_id)
        bwd_values.append(curr.value)
        if curr.prev is not None:
            tc.assertIs(curr.prev.next, curr, "Broken forward link: curr.prev.next is not curr")
        last_bwd = curr
        curr = curr.prev

    tc.assertEqual(len(bwd_ids), dll._size)
    tc.assertIs(last_bwd, dll._head)
    tc.assertEqual(fwd_ids, list(reversed(bwd_ids)))
    tc.assertEqual(list(dll), fwd_values)
    tc.assertEqual(list(reversed(dll)), bwd_values)
    tc.assertEqual(bwd_values, list(reversed(fwd_values)))


class TestDoublyLinkedList(unittest.TestCase):
    def test_imports_and_empty_list(self):
        self.assertIs(DoublyLinkedList, DirectDoublyLinkedList)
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
                )
            )
        )
        dll: DoublyLinkedList[int] = DoublyLinkedList()
        self.assertTrue(dll.is_empty())
        self.assertEqual(dll.size(), 0)
        self.assertEqual(len(dll), 0)
        self.assertEqual(repr(dll), "DoublyLinkedList([])")
        _assert_doubly_invariants(self, dll)

        with self.assertRaises(IndexError):
            dll.pop_front()
        with self.assertRaises(IndexError):
            dll.pop_back()
        with self.assertRaises(ValueError):
            dll.delete(1)
        with self.assertRaises(ValueError):
            dll.index(1)
        self.assertFalse(dll.search(1))
        _assert_doubly_invariants(self, dll)

    def test_append_prepend_and_insert(self):
        dll: DoublyLinkedList[int] = DoublyLinkedList()
        dll.append(20)
        dll.append(30)
        dll.prepend(10)
        dll.prepend(5)
        self.assertEqual(list(dll), [5, 10, 20, 30])
        self.assertEqual(list(reversed(dll)), [30, 20, 10, 5])
        self.assertEqual(dll._head.value, 5)
        self.assertEqual(dll._tail.value, 30)
        _assert_doubly_invariants(self, dll)

        dll.insert(0, 1)  # beginning
        dll.insert(3, 15)  # middle (nearer head/tail split)
        dll.insert(dll.size(), 40)  # end
        dll.insert(5, 25)  # middle (nearer tail)
        self.assertEqual(list(dll), [1, 5, 10, 15, 20, 25, 30, 40])
        self.assertEqual(dll.size(), 8)
        _assert_doubly_invariants(self, dll)

        # Insert into empty list at index 0
        empty: DoublyLinkedList[str] = DoublyLinkedList()
        empty.insert(0, "only")
        self.assertEqual(list(empty), ["only"])
        self.assertIs(empty._head, empty._tail)
        _assert_doubly_invariants(self, empty)

    def test_deletion_head_middle_tail_single_duplicate_and_missing(self):
        dll: DoublyLinkedList[str] = DoublyLinkedList()
        for item in ("a", "b", "c", "b", "d", "e"):
            dll.append(item)

        # First matching duplicate only
        dll.delete("b")
        self.assertEqual(list(dll), ["a", "c", "b", "d", "e"])
        _assert_doubly_invariants(self, dll)

        # Head
        dll.delete("a")
        self.assertEqual(list(dll), ["c", "b", "d", "e"])
        self.assertEqual(dll._head.value, "c")
        _assert_doubly_invariants(self, dll)

        # Tail
        dll.delete("e")
        self.assertEqual(list(dll), ["c", "b", "d"])
        self.assertEqual(dll._tail.value, "d")
        _assert_doubly_invariants(self, dll)

        # Middle
        dll.delete("b")
        self.assertEqual(list(dll), ["c", "d"])
        _assert_doubly_invariants(self, dll)

        # Missing value raises ValueError and preserves state
        with self.assertRaises(ValueError):
            dll.delete("missing")
        self.assertEqual(list(dll), ["c", "d"])
        _assert_doubly_invariants(self, dll)

        # delete_at beginning, middle, end
        dll.append("e")
        dll.append("f")
        self.assertEqual(dll.delete_at(0), "c")
        self.assertEqual(dll.delete_at(1), "e")
        self.assertEqual(dll.delete_at(dll.size() - 1), "f")
        self.assertEqual(list(dll), ["d"])
        _assert_doubly_invariants(self, dll)

        # Single-node delete() / pop_front() / pop_back()
        dll.delete("d")
        self.assertTrue(dll.is_empty())
        _assert_doubly_invariants(self, dll)

        dll.append("solo_front")
        self.assertEqual(dll.pop_front(), "solo_front")
        self.assertTrue(dll.is_empty())
        _assert_doubly_invariants(self, dll)

        dll.append("solo_back")
        self.assertEqual(dll.pop_back(), "solo_back")
        self.assertTrue(dll.is_empty())
        _assert_doubly_invariants(self, dll)

    def test_search_index_get_set_and_invalid_indices(self):
        dll: DoublyLinkedList[int] = DoublyLinkedList()
        for val in (10, 20, 30, 20, 40, 50, 60):
            dll.append(val)

        self.assertTrue(dll.search(30))
        self.assertFalse(dll.search(99))
        self.assertEqual(dll.index(20), 1)
        self.assertEqual(dll.index(60), 6)
        with self.assertRaises(ValueError):
            dll.index(99)

        # Beginning, middle, end (exercises both nearer-head and nearer-tail paths)
        for i, expected in enumerate((10, 20, 30, 20, 40, 50, 60)):
            self.assertEqual(dll.get(i), expected)
        dll.set(0, 100)
        dll.set(3, 200)
        dll.set(6, 600)
        self.assertEqual(list(dll), [100, 20, 30, 200, 40, 50, 600])
        _assert_doubly_invariants(self, dll)

        snapshot = list(dll)
        for bad_type in (True, False, 1.5, "1", None):
            with self.assertRaises(TypeError):
                dll.get(bad_type)  # type: ignore[arg-type]
            with self.assertRaises(TypeError):
                dll.set(bad_type, 0)  # type: ignore[arg-type]
            with self.assertRaises(TypeError):
                dll.insert(bad_type, 0)  # type: ignore[arg-type]
            with self.assertRaises(TypeError):
                dll.delete_at(bad_type)  # type: ignore[arg-type]

        for bad_idx in (-1, -10, 7, 100):
            with self.assertRaises(IndexError):
                dll.get(bad_idx)
            with self.assertRaises(IndexError):
                dll.set(bad_idx, 0)
            with self.assertRaises(IndexError):
                dll.delete_at(bad_idx)

        for bad_insert_idx in (-1, -5, 8, 99):
            with self.assertRaises(IndexError):
                dll.insert(bad_insert_idx, 0)

        self.assertEqual(list(dll), snapshot)
        _assert_doubly_invariants(self, dll)

    def test_reverse_and_bidirectional_traversal(self):
        dll: DoublyLinkedList[int] = DoublyLinkedList()
        dll.reverse()
        _assert_doubly_invariants(self, dll)

        dll.append(42)
        dll.reverse()
        self.assertEqual(list(dll), [42])
        self.assertEqual(list(reversed(dll)), [42])
        _assert_doubly_invariants(self, dll)

        for v in (43, 44, 45, 46):
            dll.append(v)
        dll.reverse()
        self.assertEqual(list(dll), [46, 45, 44, 43, 42])
        self.assertEqual(list(reversed(dll)), [42, 43, 44, 45, 46])
        _assert_doubly_invariants(self, dll)

        dll.reverse()
        self.assertEqual(list(dll), [42, 43, 44, 45, 46])
        _assert_doubly_invariants(self, dll)

        dll.reverse()
        dll.append(41)
        dll.prepend(47)
        self.assertEqual(list(dll), [47, 46, 45, 44, 43, 42, 41])
        self.assertEqual(list(reversed(dll)), [41, 42, 43, 44, 45, 46, 47])
        _assert_doubly_invariants(self, dll)

        # Repeated forward and backward traversals must be non-destructive
        self.assertEqual(list(dll), [47, 46, 45, 44, 43, 42, 41])
        self.assertEqual(list(reversed(dll)), [41, 42, 43, 44, 45, 46, 47])
        self.assertEqual(dll.size(), 7)

    def test_none_duplicates_and_repr_capping(self):
        dll: DoublyLinkedList[object] = DoublyLinkedList()
        dll.append(None)
        dll.append("dup")
        dll.append(None)
        dll.append(7)
        dll.append("dup")
        self.assertTrue(dll.search(None))
        self.assertEqual(dll.index(None), 0)
        self.assertEqual(dll.index("dup"), 1)
        dll.delete(None)
        self.assertEqual(list(dll), ["dup", None, 7, "dup"])
        dll.delete("dup")
        self.assertEqual(list(dll), [None, 7, "dup"])
        _assert_doubly_invariants(self, dll)

        big: DoublyLinkedList[int] = DoublyLinkedList()
        for i in range(10):
            big.append(i)
        self.assertEqual(repr(big), "DoublyLinkedList([0, 1, 2, 3, 4, 5, 6, 7, 8, 9])")
        for i in range(10, 22):
            big.append(i)
        self.assertEqual(
            repr(big),
            "DoublyLinkedList([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, ...], size=22)",
        )
        _assert_doubly_invariants(self, big)

    def test_clear_reuse_and_weakref_release(self):
        dll: DoublyLinkedList[_TrackedItem] = DoublyLinkedList()
        dll.clear()
        self.assertTrue(dll.is_empty())
        _assert_doubly_invariants(self, dll)

        a, b, c, d, e = (_TrackedItem(k) for k in ("a", "b", "c", "d", "e"))
        ref_a, ref_b, ref_c, ref_d, ref_e = (weakref.ref(x) for x in (a, b, c, d, e))
        for obj in (a, b, c, d, e):
            dll.append(obj)
        del obj, a, b, c, d, e

        removed = dll.pop_front()
        del removed
        self.assertIsNone(ref_a())

        removed = dll.pop_back()
        del removed
        self.assertIsNone(ref_e())

        removed = dll.delete_at(1)
        del removed
        self.assertIsNone(ref_c())

        dll.delete(dll.get(0))
        self.assertIsNone(ref_b())
        self.assertIsNotNone(ref_d())

        dll.clear()
        self.assertIsNone(ref_d())
        self.assertTrue(dll.is_empty())
        _assert_doubly_invariants(self, dll)

        objs = [_TrackedItem(str(i)) for i in range(6)]
        refs = [weakref.ref(o) for o in objs]
        for o in objs:
            dll.append(o)
        del o, objs
        dll.clear()
        self.assertTrue(all(r() is None for r in refs))
        _assert_doubly_invariants(self, dll)

        dll.append(_TrackedItem("reused"))
        self.assertEqual(dll.size(), 1)
        self.assertEqual(dll.get(0).label, "reused")
        _assert_doubly_invariants(self, dll)

    def test_deterministic_stress_against_list_reference(self):
        rng = random.Random(20261220)
        dll: DoublyLinkedList[int | None] = DoublyLinkedList()
        ref: list[int | None] = []

        for step in range(1, 2501):
            op = rng.random()
            val: int | None = None if step % 17 == 0 else rng.randint(0, 40)

            if op < 0.20:
                dll.append(val)
                ref.append(val)
            elif op < 0.35:
                dll.prepend(val)
                ref.insert(0, val)
            elif op < 0.48:
                idx = rng.randint(0, len(ref))
                dll.insert(idx, val)
                ref.insert(idx, val)
            elif op < 0.57:
                if ref:
                    self.assertEqual(dll.pop_front(), ref.pop(0))
                else:
                    with self.assertRaises(IndexError):
                        dll.pop_front()
            elif op < 0.65:
                if ref:
                    self.assertEqual(dll.pop_back(), ref.pop())
                else:
                    with self.assertRaises(IndexError):
                        dll.pop_back()
            elif op < 0.74:
                if ref:
                    idx = rng.randrange(len(ref))
                    self.assertEqual(dll.delete_at(idx), ref.pop(idx))
                else:
                    with self.assertRaises(IndexError):
                        dll.delete_at(0)
            elif op < 0.83:
                if val in ref:
                    dll.delete(val)
                    ref.remove(val)
                else:
                    with self.assertRaises(ValueError):
                        dll.delete(val)
            elif op < 0.89:
                if ref:
                    idx = rng.randrange(len(ref))
                    self.assertEqual(dll.get(idx), ref[idx])
                    dll.set(idx, val)
                    ref[idx] = val
            elif op < 0.94:
                self.assertEqual(dll.search(val), val in ref)
                if val in ref:
                    self.assertEqual(dll.index(val), ref.index(val))
                else:
                    with self.assertRaises(ValueError):
                        dll.index(val)
            elif op < 0.985:
                dll.reverse()
                ref.reverse()
            else:
                dll.clear()
                ref.clear()

            # Verify contents, head/tail, and full bidirectional invariants after every op
            self.assertEqual(list(dll), ref)
            if ref:
                self.assertEqual(dll._head.value, ref[0])
                self.assertEqual(dll._tail.value, ref[-1])
            _assert_doubly_invariants(self, dll)


if __name__ == "__main__":
    unittest.main()
