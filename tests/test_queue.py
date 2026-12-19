"""Focused unit tests for P05-T02 generic linked-node Queue."""
from __future__ import annotations

import sys
import unittest
import weakref
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.dsa import Queue, Stack
from routify.dsa.queue import Queue as DirectQueue


class _TrackedItem:
    """Helper object supporting weak references to verify clear() and dequeue() release items."""


class TestQueue(unittest.TestCase):
    def test_imports_and_empty_queue_initialization(self):
        q: Queue[int] = Queue()
        self.assertIs(Queue, DirectQueue)
        self.assertIsNotNone(Stack)
        self.assertTrue(q.is_empty())
        self.assertEqual(q.size(), 0)
        self.assertEqual(len(q), 0)
        self.assertEqual(list(q), [])
        self.assertEqual(repr(q), "Queue([])")

    def test_enqueue_one_and_peek_without_removing(self):
        q: Queue[str] = Queue()
        q.enqueue("STOP_A")
        self.assertFalse(q.is_empty())
        self.assertEqual(q.size(), 1)
        self.assertEqual(len(q), 1)
        self.assertEqual(q.peek(), "STOP_A")
        self.assertEqual(q.size(), 1)
        self.assertEqual(q.dequeue(), "STOP_A")
        self.assertTrue(q.is_empty())
        self.assertEqual(q.size(), 0)

    def test_enqueue_multiple_and_fifo_ordering(self):
        q: Queue[int] = Queue()
        for value in (10, 20, 30, 40):
            q.enqueue(value)
        self.assertEqual(q.size(), 4)
        self.assertEqual(q.peek(), 10)
        dequeued = [q.dequeue() for _ in range(4)]
        self.assertEqual(dequeued, [10, 20, 30, 40])
        self.assertTrue(q.is_empty())
        self.assertEqual(len(q), 0)

    def test_dequeue_and_peek_empty_raise_index_error(self):
        q: Queue[int] = Queue()
        with self.assertRaises(IndexError) as deq_ctx:
            q.dequeue()
        self.assertIn("empty", str(deq_ctx.exception).lower())

        with self.assertRaises(IndexError) as peek_ctx:
            q.peek()
        self.assertIn("empty", str(peek_ctx.exception).lower())

    def test_duplicates_and_none_values(self):
        q: Queue[object] = Queue()
        q.enqueue(None)
        q.enqueue("dup")
        q.enqueue(None)
        q.enqueue("dup")

        self.assertEqual(q.size(), 4)
        self.assertFalse(q.is_empty())
        self.assertIsNone(q.peek())
        self.assertEqual(list(q), [None, "dup", None, "dup"])
        self.assertIsNone(q.dequeue())
        self.assertEqual(q.dequeue(), "dup")
        self.assertIsNone(q.dequeue())
        self.assertEqual(q.dequeue(), "dup")
        self.assertTrue(q.is_empty())

    def test_clear_empty_populated_and_releases_references(self):
        q: Queue[_TrackedItem] = Queue()
        q.clear()
        self.assertTrue(q.is_empty())
        self.assertEqual(q.size(), 0)

        a = _TrackedItem()
        b = _TrackedItem()
        ref_a = weakref.ref(a)
        ref_b = weakref.ref(b)
        q.enqueue(a)
        q.enqueue(b)
        del a, b

        self.assertIsNotNone(ref_a())
        self.assertIsNotNone(ref_b())
        q.clear()
        self.assertTrue(q.is_empty())
        self.assertEqual(q.size(), 0)
        self.assertEqual(list(q), [])
        self.assertIsNone(ref_a())
        self.assertIsNone(ref_b())

    def test_enqueue_after_complete_depletion_and_no_stale_rear(self):
        q: Queue[_TrackedItem] = Queue()
        item = _TrackedItem()
        ref = weakref.ref(item)
        q.enqueue(item)
        removed = q.dequeue()
        del item, removed
        self.assertIsNone(ref())
        self.assertTrue(q.is_empty())

        # Subsequent enqueue after draining must maintain clean FIFO order
        replacement = _TrackedItem()
        second = _TrackedItem()
        q.enqueue(replacement)
        q.enqueue(second)
        self.assertEqual(q.size(), 2)
        self.assertIs(q.peek(), replacement)
        self.assertIs(q.dequeue(), replacement)
        self.assertIs(q.dequeue(), second)
        self.assertTrue(q.is_empty())

    def test_iteration_front_to_rear_and_non_destructive(self):
        q: Queue[str] = Queue()
        for label in ("first", "second", "third"):
            q.enqueue(label)
        self.assertEqual(list(q), ["first", "second", "third"])
        self.assertEqual(list(q), ["first", "second", "third"])
        self.assertEqual(q.size(), 3)
        self.assertEqual(q.peek(), "first")
        self.assertEqual(repr(q), "Queue(['first', 'second', 'third'])")

    def test_large_volume_enqueue_dequeue_and_repr_preview(self):
        count = 5_000
        q: Queue[int] = Queue()
        for i in range(count):
            q.enqueue(i)
        self.assertEqual(q.size(), count)
        self.assertEqual(q.peek(), 0)
        self.assertIn(f"size={count}", repr(q))
        self.assertIn("...", repr(q))

        for expected in range(count):
            self.assertEqual(q.dequeue(), expected)
        self.assertTrue(q.is_empty())
        self.assertEqual(len(q), 0)

    def test_interleaved_operations_and_generic_usage(self):
        q: Queue[tuple[str, int]] = Queue()
        q.enqueue(("a", 1))
        self.assertEqual(q.peek(), ("a", 1))
        q.enqueue(("b", 2))
        self.assertEqual(q.dequeue(), ("a", 1))
        self.assertEqual(q.size(), 1)
        q.enqueue(("c", 3))
        q.enqueue(("d", 4))
        self.assertEqual(list(q), [("b", 2), ("c", 3), ("d", 4)])
        q.clear()
        self.assertTrue(q.is_empty())
        q.enqueue(("e", 5))
        self.assertEqual(q.size(), 1)
        self.assertEqual(q.dequeue(), ("e", 5))
        self.assertTrue(q.is_empty())


if __name__ == "__main__":
    unittest.main()
