"""Focused unit, wrap-around, invariant, and stress tests for P05-T07 CircularQueue."""
from __future__ import annotations

import collections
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
    Stack,
)
from routify.dsa.circular_queue import CircularQueue as DirectCircularQueue


class _TrackedItem:
    """Weakref-capable object to confirm dequeue() and clear() release references."""


def _assert_ring_invariants(tc: unittest.TestCase, cq: CircularQueue) -> None:
    cap = cq._capacity
    tc.assertEqual(len(cq._buffer), cap)
    tc.assertGreaterEqual(cq._size, 0)
    tc.assertLessEqual(cq._size, cap)
    tc.assertGreaterEqual(cq._front, 0)
    tc.assertLess(cq._front, cap)
    tc.assertGreaterEqual(cq._rear, 0)
    tc.assertLess(cq._rear, cap)
    tc.assertEqual(cq._rear, (cq._front + cq._size) % cap)
    tc.assertEqual(cq.size(), cq._size)
    tc.assertEqual(len(cq), cq._size)
    tc.assertEqual(cq.capacity(), cap)
    tc.assertEqual(cq.is_empty(), cq._size == 0)
    tc.assertEqual(cq.is_full(), cq._size == cap)

    # Confirm all unoccupied slots are cleared to None (no stale references)
    occupied = {(cq._front + offset) % cap for offset in range(cq._size)}
    for idx in range(cap):
        if idx not in occupied:
            tc.assertIsNone(cq._buffer[idx], f"Unoccupied slot {idx} retained stale reference")


class TestCircularQueue(unittest.TestCase):
    def test_imports_and_constructor_validation(self):
        self.assertIs(CircularQueue, DirectCircularQueue)
        self.assertTrue(
            all(x is not None for x in (Stack, Queue, PriorityQueue, AVLTree, MinHeap, MaxHeap, HashTable))
        )

        cq: CircularQueue[int] = CircularQueue(5)
        self.assertEqual(cq.capacity(), 5)
        self.assertTrue(cq.is_empty())
        self.assertFalse(cq.is_full())
        self.assertEqual(cq.size(), 0)
        self.assertEqual(len(cq), 0)
        self.assertEqual(repr(cq), "CircularQueue([], capacity=5)")
        _assert_ring_invariants(self, cq)

        for bad_val in (0, -1, -100):
            with self.assertRaises(ValueError):
                CircularQueue(bad_val)
        for bad_type in (True, False, 5.0, "5", None):
            with self.assertRaises(TypeError):
                CircularQueue(bad_type)  # type: ignore[arg-type]

    def test_basic_fifo_full_and_empty_behavior(self):
        cq: CircularQueue[int] = CircularQueue(3)
        with self.assertRaises(IndexError):
            cq.dequeue()
        with self.assertRaises(IndexError):
            cq.peek()
        _assert_ring_invariants(self, cq)

        cq.enqueue(10)
        cq.enqueue(20)
        cq.enqueue(30)
        self.assertTrue(cq.is_full())
        self.assertFalse(cq.is_empty())
        self.assertEqual(cq.size(), 3)
        self.assertEqual(cq.peek(), 10)
        self.assertEqual(cq.size(), 3)

        # Failed enqueue on full queue must leave state unchanged
        with self.assertRaises(OverflowError):
            cq.enqueue(40)
        self.assertEqual(list(cq), [10, 20, 30])
        self.assertEqual(cq.size(), 3)
        _assert_ring_invariants(self, cq)

        self.assertEqual(cq.dequeue(), 10)
        self.assertEqual(cq.dequeue(), 20)
        self.assertEqual(cq.dequeue(), 30)
        self.assertTrue(cq.is_empty())
        with self.assertRaises(IndexError):
            cq.dequeue()
        _assert_ring_invariants(self, cq)

    def test_explicit_circular_wrap_around_and_repeated_cycles(self):
        cq: CircularQueue[int] = CircularQueue(5)
        for v in (1, 2, 3, 4, 5):
            cq.enqueue(v)
        self.assertEqual([cq.dequeue() for _ in range(3)], [1, 2, 3])
        for v in (6, 7, 8):
            cq.enqueue(v)
        self.assertEqual(list(cq), [4, 5, 6, 7, 8])
        self.assertTrue(cq.is_full())
        self.assertEqual(repr(cq), "CircularQueue([4, 5, 6, 7, 8], capacity=5)")
        _assert_ring_invariants(self, cq)
        self.assertEqual([cq.dequeue() for _ in range(5)], [4, 5, 6, 7, 8])
        self.assertTrue(cq.is_empty())

        # Repeat multiple wrap-around cycles
        expected = 100
        for _ in range(10):
            cq.enqueue(expected)
            cq.enqueue(expected + 1)
            cq.enqueue(expected + 2)
            _assert_ring_invariants(self, cq)
            self.assertEqual(cq.dequeue(), expected)
            self.assertEqual(cq.dequeue(), expected + 1)
            self.assertEqual(cq.dequeue(), expected + 2)
            expected += 3
        self.assertTrue(cq.is_empty())
        _assert_ring_invariants(self, cq)

    def test_none_values_and_duplicates(self):
        cq: CircularQueue[object] = CircularQueue(4)
        cq.enqueue(None)
        cq.enqueue("dup")
        cq.enqueue(None)
        cq.enqueue("dup")
        self.assertTrue(cq.is_full())
        self.assertIsNone(cq.peek())
        self.assertEqual(list(cq), [None, "dup", None, "dup"])
        _assert_ring_invariants(self, cq)

        self.assertIsNone(cq.dequeue())
        self.assertEqual(cq.dequeue(), "dup")
        self.assertIsNone(cq.dequeue())
        self.assertEqual(cq.dequeue(), "dup")
        self.assertTrue(cq.is_empty())
        _assert_ring_invariants(self, cq)

    def test_clear_and_reference_release(self):
        cq: CircularQueue[_TrackedItem] = CircularQueue(3)
        a, b = _TrackedItem(), _TrackedItem()
        ref_a, ref_b = weakref.ref(a), weakref.ref(b)
        cq.enqueue(a)
        cq.enqueue(b)
        del a, b

        # Dequeue releases single slot
        removed = cq.dequeue()
        del removed
        self.assertIsNone(ref_a())
        self.assertIsNotNone(ref_b())

        # Clear partial queue releases remaining objects and keeps capacity
        cq.clear()
        self.assertIsNone(ref_b())
        self.assertTrue(cq.is_empty())
        self.assertEqual(cq.capacity(), 3)
        _assert_ring_invariants(self, cq)

        # Fill, clear full queue, then reuse
        objs = [_TrackedItem() for _ in range(3)]
        refs = [weakref.ref(o) for o in objs]
        for o in objs:
            cq.enqueue(o)
        del o, objs
        cq.clear()
        self.assertTrue(all(r() is None for r in refs))
        self.assertEqual(cq.capacity(), 3)
        self.assertTrue(cq.is_empty())
        cq.enqueue(_TrackedItem())
        self.assertEqual(cq.size(), 1)
        _assert_ring_invariants(self, cq)

    def test_iteration_non_destructive_and_large_repr(self):
        cq: CircularQueue[int] = CircularQueue(15)
        for i in range(12):
            cq.enqueue(i)
        self.assertEqual(list(cq), list(range(12)))
        self.assertEqual(list(cq), list(range(12)))
        self.assertEqual(cq.size(), 12)
        self.assertIn("...", repr(cq))
        self.assertIn("size=12", repr(cq))
        self.assertIn("capacity=15", repr(cq))

    def test_deterministic_stress_against_deque_reference(self):
        rng = random.Random(20261219)
        cap = 17
        cq: CircularQueue[int | None] = CircularQueue(cap)
        ref: collections.deque[int | None] = collections.deque(maxlen=cap)

        for step in range(1, 3001):
            action = rng.random()
            if action < 0.55:
                val: int | None = None if step % 13 == 0 else step
                if len(ref) == cap:
                    with self.assertRaises(OverflowError):
                        cq.enqueue(val)
                else:
                    cq.enqueue(val)
                    ref.append(val)
            else:
                if not ref:
                    with self.assertRaises(IndexError):
                        cq.dequeue()
                else:
                    self.assertEqual(cq.dequeue(), ref.popleft())

            self.assertEqual(cq.size(), len(ref))
            self.assertEqual(cq.is_empty(), len(ref) == 0)
            self.assertEqual(cq.is_full(), len(ref) == cap)
            if step % 100 == 0:
                self.assertEqual(list(cq), list(ref))
                _assert_ring_invariants(self, cq)

        self.assertEqual(list(cq), list(ref))
        _assert_ring_invariants(self, cq)


if __name__ == "__main__":
    unittest.main()
