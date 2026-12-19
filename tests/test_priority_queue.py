"""Focused unit tests for P05-T03 manual binary min-heap PriorityQueue."""
from __future__ import annotations

import random
import sys
import unittest
import weakref
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.dsa import PriorityQueue, Queue, Stack
from routify.dsa.priority_queue import PriorityQueue as DirectPriorityQueue
from routify.dsa.queue import Queue as DirectQueue
from routify.dsa.stack import Stack as DirectStack


class _UnorderableItem:
    """Helper class with no ordering comparison operators and weakref support."""

    def __init__(self, label: str) -> None:
        self.label = label


def _assert_min_heap_invariant(tc: unittest.TestCase, pq: PriorityQueue) -> None:
    """Verify zero-based binary min-heap ordering over (priority, sequence)."""
    heap = pq._heap
    n = len(heap)
    for i in range(n):
        left = 2 * i + 1
        right = 2 * i + 2
        if left < n:
            tc.assertLessEqual(
                (heap[i].priority, heap[i].sequence),
                (heap[left].priority, heap[left].sequence),
                f"Heap invariant violated at parent {i} -> left {left}",
            )
        if right < n:
            tc.assertLessEqual(
                (heap[i].priority, heap[i].sequence),
                (heap[right].priority, heap[right].sequence),
                f"Heap invariant violated at parent {i} -> right {right}",
            )


class TestPriorityQueue(unittest.TestCase):
    def test_imports_and_empty_initialization(self):
        pq: PriorityQueue[str] = PriorityQueue()
        self.assertIs(PriorityQueue, DirectPriorityQueue)
        self.assertIs(Queue, DirectQueue)
        self.assertIs(Stack, DirectStack)
        self.assertTrue(pq.is_empty())
        self.assertEqual(pq.size(), 0)
        self.assertEqual(len(pq), 0)
        self.assertEqual(list(pq), [])
        self.assertEqual(repr(pq), "PriorityQueue([])")

    def test_single_insert_peek_and_dequeue(self):
        pq: PriorityQueue[str] = PriorityQueue()
        pq.enqueue("node_a", 5)
        self.assertFalse(pq.is_empty())
        self.assertEqual(pq.size(), 1)
        self.assertEqual(len(pq), 1)
        self.assertEqual(pq.peek(), "node_a")
        self.assertEqual(pq.peek_priority(), 5)
        self.assertEqual(pq.size(), 1)
        self.assertEqual(pq.dequeue(), "node_a")
        self.assertTrue(pq.is_empty())
        self.assertEqual(pq.size(), 0)

    def test_mixed_negative_zero_and_float_priorities(self):
        pq: PriorityQueue[str] = PriorityQueue()
        entries = [
            ("mid", 5.5),
            ("neg", -10),
            ("zero", 0),
            ("low_f", 0.25),
            ("high", 100),
            ("neg_f", -0.5),
        ]
        for label, prio in entries:
            pq.enqueue(label, prio)
            _assert_min_heap_invariant(self, pq)

        self.assertEqual(pq.size(), 6)
        self.assertEqual(pq.peek_priority(), -10)
        ordered = [pq.dequeue() for _ in range(6)]
        self.assertEqual(ordered, ["neg", "neg_f", "zero", "low_f", "mid", "high"])
        self.assertTrue(pq.is_empty())

    def test_equal_priority_fifo_and_non_comparable_items(self):
        pq: PriorityQueue[_UnorderableItem] = PriorityQueue()
        first = _UnorderableItem("first")
        second = _UnorderableItem("second")
        third = _UnorderableItem("third")
        urgent = _UnorderableItem("urgent")

        pq.enqueue(first, 10)
        pq.enqueue(second, 10)
        pq.enqueue(urgent, 1)
        pq.enqueue(third, 10)
        _assert_min_heap_invariant(self, pq)

        self.assertIs(pq.dequeue(), urgent)
        self.assertIs(pq.dequeue(), first)
        self.assertIs(pq.dequeue(), second)
        self.assertIs(pq.dequeue(), third)
        self.assertTrue(pq.is_empty())

    def test_decimal_priorities_and_mixed_type_guard(self):
        pq: PriorityQueue[str] = PriorityQueue()
        pq.enqueue("d2", Decimal("2.50"))
        pq.enqueue("i1", 1)
        pq.enqueue("d0", Decimal("0.75"))
        _assert_min_heap_invariant(self, pq)

        # Mixing float into a Decimal-bearing queue fails cleanly without corrupting state
        with self.assertRaises(TypeError):
            pq.enqueue("bad_mix", 1.5)
        self.assertEqual(pq.size(), 3)
        _assert_min_heap_invariant(self, pq)

        self.assertEqual(pq.dequeue(), "d0")
        self.assertEqual(pq.dequeue(), "i1")
        self.assertEqual(pq.dequeue(), "d2")
        self.assertTrue(pq.is_empty())

        # Once drained, float priorities are permitted cleanly again
        pq.enqueue("now_float", 1.5)
        self.assertEqual(pq.peek_priority(), 1.5)
        with self.assertRaises(TypeError):
            pq.enqueue("bad_dec_mix", Decimal("1.0"))
        self.assertEqual(pq.dequeue(), "now_float")

    def test_empty_exceptions(self):
        pq: PriorityQueue[int] = PriorityQueue()
        with self.assertRaises(IndexError) as c1:
            pq.dequeue()
        self.assertIn("empty", str(c1.exception).lower())
        with self.assertRaises(IndexError) as c2:
            pq.peek()
        self.assertIn("empty", str(c2.exception).lower())
        with self.assertRaises(IndexError) as c3:
            pq.peek_priority()
        self.assertIn("empty", str(c3.exception).lower())

    def test_clear_empty_populated_and_reuse_after_depletion(self):
        pq: PriorityQueue[_UnorderableItem] = PriorityQueue()
        pq.clear()
        self.assertTrue(pq.is_empty())

        a = _UnorderableItem("a")
        b = _UnorderableItem("b")
        ref_a = weakref.ref(a)
        ref_b = weakref.ref(b)
        pq.enqueue(a, 2)
        pq.enqueue(b, 1)
        del a, b

        pq.clear()
        self.assertTrue(pq.is_empty())
        self.assertEqual(pq.size(), 0)
        self.assertIsNone(ref_a())
        self.assertIsNone(ref_b())

        # Re-enqueue after clear/depletion works cleanly
        pq.enqueue(_UnorderableItem("c"), 3)
        pq.enqueue(_UnorderableItem("d"), 1)
        self.assertEqual(pq.dequeue().label, "d")
        self.assertEqual(pq.dequeue().label, "c")

    def test_invalid_priorities_rejected_without_corrupting_heap(self):
        pq: PriorityQueue[str] = PriorityQueue()
        pq.enqueue("valid", 5)

        for bad_type in (True, False, "5", None, 1 + 2j, [1]):
            with self.assertRaises(TypeError, msg=f"Should reject {bad_type!r}"):
                pq.enqueue("x", bad_type)  # type: ignore[arg-type]

        for bad_val in (
            float("nan"),
            float("inf"),
            float("-inf"),
            Decimal("NaN"),
            Decimal("Infinity"),
            Decimal("-Infinity"),
        ):
            with self.assertRaises(ValueError, msg=f"Should reject {bad_val!r}"):
                pq.enqueue("x", bad_val)

        self.assertEqual(pq.size(), 1)
        self.assertEqual(pq.peek(), "valid")
        _assert_min_heap_invariant(self, pq)

    def test_iteration_non_destructive_and_none_items(self):
        pq: PriorityQueue[str | None] = PriorityQueue()
        pq.enqueue("b", 2)
        pq.enqueue(None, 1)
        pq.enqueue("c", 3)

        snapshot1 = list(pq)
        snapshot2 = list(pq)
        self.assertEqual(snapshot1, snapshot2)
        self.assertEqual(pq.size(), 3)
        self.assertIsNone(pq.peek())
        self.assertIsNone(pq.dequeue())
        self.assertEqual(pq.dequeue(), "b")
        self.assertEqual(pq.dequeue(), "c")

    def test_large_volume_and_interleaved_heap_invariants_deterministic(self):
        rng = random.Random(20261219)
        pq: PriorityQueue[int] = PriorityQueue()
        reference: list[tuple[int, int, int]] = []
        seq = 0

        for step in range(1, 1501):
            prio = rng.randint(-500, 500)
            pq.enqueue(step, prio)
            reference.append((prio, seq, step))
            seq += 1
            if step % 3 == 0:
                reference.sort()
                expected = reference.pop(0)[2]
                self.assertEqual(pq.dequeue(), expected)
            if step % 50 == 0:
                _assert_min_heap_invariant(self, pq)

        self.assertIn(f"size={len(reference)}", repr(pq))
        reference.sort()
        while reference:
            self.assertEqual(pq.dequeue(), reference.pop(0)[2])
        self.assertTrue(pq.is_empty())
        self.assertEqual(len(pq), 0)


if __name__ == "__main__":
    unittest.main()
