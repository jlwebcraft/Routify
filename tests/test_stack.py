"""Focused unit tests for P05-T01 generic linked-node Stack."""
from __future__ import annotations

import sys
import unittest
import weakref
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.dsa import Stack
from routify.dsa.stack import Stack as DirectStack


class _TrackedItem:
    """Helper object supporting weak references to verify clear() releases items."""


class TestStack(unittest.TestCase):
    def test_empty_stack_initialization(self):
        s: Stack[int] = Stack()
        self.assertIs(Stack, DirectStack)
        self.assertTrue(s.is_empty())
        self.assertEqual(s.size(), 0)
        self.assertEqual(len(s), 0)
        self.assertEqual(list(s), [])
        self.assertEqual(repr(s), "Stack([])")

    def test_push_one_and_peek_without_removing(self):
        s: Stack[str] = Stack()
        s.push("STOP_A")
        self.assertFalse(s.is_empty())
        self.assertEqual(s.size(), 1)
        self.assertEqual(len(s), 1)
        self.assertEqual(s.peek(), "STOP_A")
        self.assertEqual(s.size(), 1)
        self.assertEqual(s.pop(), "STOP_A")
        self.assertTrue(s.is_empty())
        self.assertEqual(s.size(), 0)

    def test_push_multiple_and_lifo_ordering(self):
        s: Stack[int] = Stack()
        for value in (10, 20, 30, 40):
            s.push(value)
        self.assertEqual(s.size(), 4)
        self.assertEqual(s.peek(), 40)
        popped = [s.pop() for _ in range(4)]
        self.assertEqual(popped, [40, 30, 20, 10])
        self.assertTrue(s.is_empty())
        self.assertEqual(len(s), 0)

    def test_pop_and_peek_empty_raise_index_error(self):
        s: Stack[int] = Stack()
        with self.assertRaises(IndexError) as pop_ctx:
            s.pop()
        self.assertIn("empty", str(pop_ctx.exception).lower())

        with self.assertRaises(IndexError) as peek_ctx:
            s.peek()
        self.assertIn("empty", str(peek_ctx.exception).lower())

    def test_duplicates_and_none_values(self):
        s: Stack[object] = Stack()
        s.push(None)
        s.push("dup")
        s.push(None)
        s.push("dup")

        self.assertEqual(s.size(), 4)
        self.assertFalse(s.is_empty())
        self.assertEqual(s.peek(), "dup")
        self.assertEqual(list(s), ["dup", None, "dup", None])
        self.assertEqual(s.pop(), "dup")
        self.assertIsNone(s.pop())
        self.assertEqual(s.pop(), "dup")
        self.assertIsNone(s.pop())
        self.assertTrue(s.is_empty())

    def test_clear_empty_and_populated_releases_references(self):
        s: Stack[_TrackedItem] = Stack()
        s.clear()
        self.assertTrue(s.is_empty())
        self.assertEqual(s.size(), 0)

        a = _TrackedItem()
        b = _TrackedItem()
        ref_a = weakref.ref(a)
        ref_b = weakref.ref(b)
        s.push(a)
        s.push(b)
        del a, b

        self.assertIsNotNone(ref_a())
        self.assertIsNotNone(ref_b())
        s.clear()
        self.assertTrue(s.is_empty())
        self.assertEqual(s.size(), 0)
        self.assertEqual(list(s), [])
        self.assertIsNone(ref_a())
        self.assertIsNone(ref_b())

    def test_iteration_top_to_bottom_and_non_destructive(self):
        s: Stack[str] = Stack()
        for ch in ("first", "second", "third"):
            s.push(ch)
        self.assertEqual(list(s), ["third", "second", "first"])
        self.assertEqual(list(s), ["third", "second", "first"])
        self.assertEqual(s.size(), 3)
        self.assertEqual(s.peek(), "third")
        self.assertEqual(repr(s), "Stack(['third', 'second', 'first'])")

    def test_large_volume_push_pop_and_repr_preview(self):
        count = 5_000
        s: Stack[int] = Stack()
        for i in range(count):
            s.push(i)
        self.assertEqual(s.size(), count)
        self.assertEqual(s.peek(), count - 1)
        self.assertIn(f"size={count}", repr(s))
        self.assertIn("...", repr(s))

        for expected in range(count - 1, -1, -1):
            self.assertEqual(s.pop(), expected)
        self.assertTrue(s.is_empty())
        self.assertEqual(len(s), 0)

    def test_interleaved_operations_and_generic_usage(self):
        s: Stack[tuple[str, int]] = Stack()
        s.push(("a", 1))
        self.assertEqual(s.peek(), ("a", 1))
        s.push(("b", 2))
        self.assertEqual(s.pop(), ("b", 2))
        self.assertEqual(s.size(), 1)
        s.push(("c", 3))
        s.push(("d", 4))
        self.assertEqual(list(s), [("d", 4), ("c", 3), ("a", 1)])
        s.clear()
        self.assertTrue(s.is_empty())
        s.push(("e", 5))
        self.assertEqual(s.size(), 1)
        self.assertEqual(s.pop(), ("e", 5))
        self.assertTrue(s.is_empty())


if __name__ == "__main__":
    unittest.main()
