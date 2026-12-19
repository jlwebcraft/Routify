"""Focused unit and structural-invariant tests for P05-T05 MinHeap and MaxHeap."""
from __future__ import annotations

import random
import sys
import unittest
from decimal import Decimal
from functools import total_ordering
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.dsa import AVLTree, MaxHeap, MinHeap, PriorityQueue, Queue, Stack
from routify.dsa.heaps import MaxHeap as DirectMaxHeap
from routify.dsa.heaps import MinHeap as DirectMinHeap


@total_ordering
class _ComparableMetric:
    """Custom mutually comparable object for generic heap testing."""

    def __init__(self, score: int, label: str) -> None:
        self.score = score
        self.label = label

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _ComparableMetric):
            return NotImplemented
        return (self.score, self.label) == (other.score, other.label)

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, _ComparableMetric):
            return NotImplemented
        return (self.score, self.label) < (other.score, other.label)


class _PartialOrderItem:
    """Custom object where <, >, and == are all False."""

    def __lt__(self, other: object) -> bool:
        return False

    def __gt__(self, other: object) -> bool:
        return False

    def __eq__(self, other: object) -> bool:
        return False


def _assert_min_heap(tc: unittest.TestCase, heap: MinHeap) -> None:
    data = heap._data
    n = len(data)
    for i in range(n):
        left = 2 * i + 1
        right = 2 * i + 2
        if left < n:
            tc.assertLessEqual(data[i], data[left], f"MinHeap invariant broken at {i}->{left}")
        if right < n:
            tc.assertLessEqual(data[i], data[right], f"MinHeap invariant broken at {i}->{right}")


def _assert_max_heap(tc: unittest.TestCase, heap: MaxHeap) -> None:
    data = heap._data
    n = len(data)
    for i in range(n):
        left = 2 * i + 1
        right = 2 * i + 2
        if left < n:
            tc.assertGreaterEqual(data[i], data[left], f"MaxHeap invariant broken at {i}->{left}")
        if right < n:
            tc.assertGreaterEqual(data[i], data[right], f"MaxHeap invariant broken at {i}->{right}")


class TestMinHeap(unittest.TestCase):
    def test_imports_and_empty_state(self):
        self.assertIs(MinHeap, DirectMinHeap)
        self.assertIs(MaxHeap, DirectMaxHeap)
        self.assertTrue(all(x is not None for x in (Stack, Queue, PriorityQueue, AVLTree)))

        h: MinHeap[int] = MinHeap()
        self.assertTrue(h.is_empty())
        self.assertEqual(h.size(), 0)
        self.assertEqual(len(h), 0)
        self.assertEqual(list(h), [])
        self.assertEqual(repr(h), "MinHeap([])")
        with self.assertRaises(IndexError):
            h.extract_min()
        with self.assertRaises(IndexError):
            h.peek()

    def test_basic_negative_zero_float_and_duplicates(self):
        h: MinHeap[int | float] = MinHeap()
        values = [10, -5, 0, 2.5, -5, 0.0, 100, -1.25]
        for v in values:
            h.insert(v)
            _assert_min_heap(self, h)
        self.assertEqual(h.size(), len(values))
        self.assertEqual(h.peek(), -5)
        self.assertEqual(list(h), list(h))  # non-destructive
        self.assertEqual(h.size(), len(values))

        extracted = [h.extract_min() for _ in range(len(values))]
        self.assertEqual(extracted, sorted(values))
        self.assertTrue(h.is_empty())

    def test_clear_and_reuse(self):
        h: MinHeap[int] = MinHeap()
        h.clear()
        self.assertTrue(h.is_empty())
        for v in (9, 3, 7, 1):
            h.insert(v)
        h.clear()
        self.assertTrue(h.is_empty())
        self.assertEqual(h.size(), 0)
        h.insert(4)
        h.insert(2)
        _assert_min_heap(self, h)
        self.assertEqual(h.extract_min(), 2)
        self.assertEqual(h.extract_min(), 4)

    def test_large_deterministic_interleaved_stress(self):
        rng = random.Random(20261219)
        h: MinHeap[int] = MinHeap()
        ref: list[int] = []
        for step in range(1, 1001):
            val = rng.randint(-500, 500)
            h.insert(val)
            ref.append(val)
            if step % 3 == 0:
                ref.sort()
                self.assertEqual(h.extract_min(), ref.pop(0))
            if step % 40 == 0:
                _assert_min_heap(self, h)
        self.assertIn("...", repr(h))
        self.assertIn(f"size={len(ref)}", repr(h))
        ref.sort()
        self.assertEqual([h.extract_min() for _ in range(len(ref))], ref)
        self.assertTrue(h.is_empty())


class TestMaxHeap(unittest.TestCase):
    def test_empty_state(self):
        h: MaxHeap[int] = MaxHeap()
        self.assertTrue(h.is_empty())
        self.assertEqual(h.size(), 0)
        self.assertEqual(len(h), 0)
        self.assertEqual(list(h), [])
        self.assertEqual(repr(h), "MaxHeap([])")
        with self.assertRaises(IndexError):
            h.extract_max()
        with self.assertRaises(IndexError):
            h.peek()

    def test_basic_negative_zero_float_and_duplicates(self):
        h: MaxHeap[int | float] = MaxHeap()
        values = [10, -5, 0, 2.5, 10, 0.0, 100, -1.25]
        for v in values:
            h.insert(v)
            _assert_max_heap(self, h)
        self.assertEqual(h.size(), len(values))
        self.assertEqual(h.peek(), 100)
        self.assertEqual(list(h), list(h))
        self.assertEqual(h.size(), len(values))

        extracted = [h.extract_max() for _ in range(len(values))]
        self.assertEqual(extracted, sorted(values, reverse=True))
        self.assertTrue(h.is_empty())

    def test_clear_and_reuse(self):
        h: MaxHeap[int] = MaxHeap()
        h.clear()
        for v in (1, 9, 4, 7):
            h.insert(v)
        h.clear()
        self.assertTrue(h.is_empty())
        self.assertEqual(h.size(), 0)
        h.insert(2)
        h.insert(8)
        _assert_max_heap(self, h)
        self.assertEqual(h.extract_max(), 8)
        self.assertEqual(h.extract_max(), 2)

    def test_large_deterministic_interleaved_stress(self):
        rng = random.Random(20261219)
        h: MaxHeap[int] = MaxHeap()
        ref: list[int] = []
        for step in range(1, 1001):
            val = rng.randint(-500, 500)
            h.insert(val)
            ref.append(val)
            if step % 3 == 0:
                ref.sort(reverse=True)
                self.assertEqual(h.extract_max(), ref.pop(0))
            if step % 40 == 0:
                _assert_max_heap(self, h)
        self.assertIn("...", repr(h))
        self.assertIn(f"size={len(ref)}", repr(h))
        ref.sort(reverse=True)
        self.assertEqual([h.extract_max() for _ in range(len(ref))], ref)
        self.assertTrue(h.is_empty())


class TestHeapComparisonsAndValidation(unittest.TestCase):
    def test_none_nan_incompatible_and_partial_order_rejected_without_corruption(self):
        min_h: MinHeap[object] = MinHeap()
        max_h: MaxHeap[object] = MaxHeap()
        min_h.insert(10)
        max_h.insert(10)

        for heap in (min_h, max_h):
            with self.assertRaises(TypeError):
                heap.insert(None)
            with self.assertRaises(ValueError):
                heap.insert(float("nan"))
            with self.assertRaises(ValueError):
                heap.insert(Decimal("NaN"))
            with self.assertRaises(TypeError):
                heap.insert("ten")
            self.assertEqual(heap.size(), 1)
            self.assertEqual(heap.peek(), 10)

        _assert_min_heap(self, min_h)
        _assert_max_heap(self, max_h)

        # Custom partial-order objects rejected cleanly
        p_min: MinHeap[_PartialOrderItem] = MinHeap()
        p_max: MaxHeap[_PartialOrderItem] = MaxHeap()
        a, b = _PartialOrderItem(), _PartialOrderItem()
        p_min.insert(a)
        p_max.insert(a)
        with self.assertRaises(TypeError):
            p_min.insert(b)
        with self.assertRaises(TypeError):
            p_max.insert(b)
        self.assertEqual(p_min.size(), 1)
        self.assertEqual(p_max.size(), 1)

    def test_custom_comparable_objects(self):
        min_h: MinHeap[_ComparableMetric] = MinHeap()
        max_h: MaxHeap[_ComparableMetric] = MaxHeap()
        items = [
            _ComparableMetric(30, "c"),
            _ComparableMetric(10, "a"),
            _ComparableMetric(20, "b"),
            _ComparableMetric(10, "b"),
        ]
        for item in items:
            min_h.insert(item)
            max_h.insert(item)
        _assert_min_heap(self, min_h)
        _assert_max_heap(self, max_h)
        self.assertEqual(min_h.extract_min().label, "a")
        self.assertEqual(max_h.extract_max().label, "c")

    def test_nested_incompatible_tuple_rolls_back_sift_up(self):
        min_h: MinHeap[tuple] = MinHeap()
        min_h.insert((1, "a"))
        min_h.insert((5, "e"))
        min_h.insert((10, "j"))
        snapshot = list(min_h)
        with self.assertRaises(TypeError):
            min_h.insert((1, 999))  # compares fine against (10,"j") & (5,"e"), fails against (1,"a")!
        self.assertEqual(list(min_h), snapshot)
        self.assertEqual(min_h.size(), 3)
        _assert_min_heap(self, min_h)

    def test_extract_min_and_max_preserve_exact_state_on_sift_down_error(self):
        class _FaultyError(RuntimeError):
            pass

        class _ToggleItem:
            def __init__(self, value: int, state: dict[str, bool]) -> None:
                self.value = value
                self._state = state

            def __eq__(self, other: object) -> bool:
                if not isinstance(other, _ToggleItem):
                    return NotImplemented
                return self.value == other.value

            def __lt__(self, other: object) -> bool:
                if not isinstance(other, _ToggleItem):
                    return NotImplemented
                if self._state["fail"] or other._state["fail"]:
                    raise _FaultyError("deliberate sift-down failure")
                return self.value < other.value

            def __gt__(self, other: object) -> bool:
                if not isinstance(other, _ToggleItem):
                    return NotImplemented
                if self._state["fail"] or other._state["fail"]:
                    raise _FaultyError("deliberate sift-down failure")
                return self.value > other.value

            def __le__(self, other: object) -> bool:
                if not isinstance(other, _ToggleItem):
                    return NotImplemented
                if self._state["fail"] or other._state["fail"]:
                    raise _FaultyError("deliberate sift-down failure")
                return self.value <= other.value

            def __ge__(self, other: object) -> bool:
                if not isinstance(other, _ToggleItem):
                    return NotImplemented
                if self._state["fail"] or other._state["fail"]:
                    raise _FaultyError("deliberate sift-down failure")
                return self.value >= other.value

        # MinHeap extraction exception safety
        min_state = {"fail": False}
        min_h: MinHeap[_ToggleItem] = MinHeap()
        for val in (10, 30, 20, 50, 40, 60):
            min_h.insert(_ToggleItem(val, min_state))
        min_snapshot = list(min_h._data)
        min_root = min_h.peek()

        min_state["fail"] = True
        with self.assertRaises(_FaultyError):
            min_h.extract_min()
        self.assertEqual(min_h._data, min_snapshot)
        self.assertEqual(min_h.size(), 6)
        self.assertIs(min_h.peek(), min_root)

        min_state["fail"] = False
        _assert_min_heap(self, min_h)
        self.assertEqual([min_h.extract_min().value for _ in range(6)], [10, 20, 30, 40, 50, 60])
        self.assertTrue(min_h.is_empty())

        # MaxHeap extraction exception safety
        max_state = {"fail": False}
        max_h: MaxHeap[_ToggleItem] = MaxHeap()
        for val in (60, 40, 50, 20, 30, 10):
            max_h.insert(_ToggleItem(val, max_state))
        max_snapshot = list(max_h._data)
        max_root = max_h.peek()

        max_state["fail"] = True
        with self.assertRaises(_FaultyError):
            max_h.extract_max()
        self.assertEqual(max_h._data, max_snapshot)
        self.assertEqual(max_h.size(), 6)
        self.assertIs(max_h.peek(), max_root)

        max_state["fail"] = False
        _assert_max_heap(self, max_h)
        self.assertEqual([max_h.extract_max().value for _ in range(6)], [60, 50, 40, 30, 20, 10])
        self.assertTrue(max_h.is_empty())


if __name__ == "__main__":
    unittest.main()
