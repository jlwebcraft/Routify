"""Generic manual MinHeap and MaxHeap implemented with zero-based binary heaps.

Intended for future Routify top-k ranking (``MinHeap`` for lowest-duration/cost
journeys; ``MaxHeap`` for highest composite-score recommendations). Implemented
standalone with zero third-party or built-in heap modules and zero sorting calls.

Comparison Policy:
    - Items must be mutually orderable using Python's ``<``, ``>``, and ``==``.
    - ``None`` is rejected with ``TypeError``.
    - ``float('nan')`` and ``Decimal('NaN')`` are rejected with ``ValueError``.
    - Mixed ``int`` and ``float`` values work naturally; ``bool`` remains supported
      as an ordinary Python comparable value.
    - Incompatible or partially ordered items (where ``<``, ``>``, and ``==`` all
      return ``False``) raise ``TypeError`` without corrupting heap state.
    - Never coerces items using ``str()`` or ``repr()``.

Time & Space Complexity (both ``MinHeap`` and ``MaxHeap``):
    - ``insert(item)``:               O(log n) time
    - ``extract_min()`` / ``extract_max()``: O(log n) time
    - ``peek()``:                     O(1) time
    - ``is_empty()``:                 O(1) time
    - ``size()`` / ``__len__()``:     O(1) time
    - ``clear()``:                    O(n) time (releases element references)
    - ``__iter__()``:                 O(n) time (non-destructive HEAP STORAGE ORDER, NOT sorted)
    - Overall storage space:          O(n)
"""
from __future__ import annotations

import math
from collections.abc import Iterator
from decimal import Decimal

_REPR_PREVIEW_LIMIT = 10


def _parent(index: int) -> int:
    return (index - 1) // 2


def _left_child(index: int) -> int:
    return 2 * index + 1


def _right_child(index: int) -> int:
    return 2 * index + 2


def _validate_item(item: object) -> None:
    """Reject ``None`` and ``NaN`` values that cannot participate in total ordering."""
    if item is None:
        raise TypeError("Heap items cannot be None.")
    if isinstance(item, float) and math.isnan(item):
        raise ValueError("Heap items cannot be NaN.")
    if isinstance(item, Decimal) and item.is_nan():
        raise ValueError("Heap items cannot be NaN.")


def _validate_orderable_pair(candidate: object, reference: object) -> None:
    """Ensure ``candidate`` and ``reference`` satisfy strict trichotomy (``<``, ``>``, or ``==``)."""
    lt = candidate < reference  # type: ignore[operator]
    gt = candidate > reference  # type: ignore[operator]
    eq = candidate == reference
    if not (lt or gt or eq):
        raise TypeError(
            f"Heap items {candidate!r} and {reference!r} are not mutually orderable."
        )


def _format_heap_repr(class_name: str, data: list[object]) -> str:
    count = len(data)
    if count == 0:
        return f"{class_name}([])"
    preview = ", ".join(repr(item) for item in data[:_REPR_PREVIEW_LIMIT])
    if count > _REPR_PREVIEW_LIMIT:
        return f"{class_name}([{preview}, ...], size={count})"
    return f"{class_name}([{preview}])"


class MinHeap[T]:
    """Generic binary min-heap keeping the smallest item at the root."""

    __slots__ = ("_data",)

    def __init__(self) -> None:
        self._data: list[T] = []

    def _swap(self, i: int, j: int) -> None:
        self._data[i], self._data[j] = self._data[j], self._data[i]

    def _sift_up(self, index: int) -> None:
        swapped_children: list[int] = []
        try:
            while index > 0:
                parent_idx = _parent(index)
                _validate_orderable_pair(self._data[index], self._data[parent_idx])
                if self._data[index] < self._data[parent_idx]:  # type: ignore[operator]
                    self._swap(index, parent_idx)
                    swapped_children.append(index)
                    index = parent_idx
                else:
                    break
        except Exception:
            for child_idx in reversed(swapped_children):
                self._swap(child_idx, _parent(child_idx))
            self._data.pop()
            raise

    def _plan_sift_down(self, candidate: T, new_len: int) -> list[int]:
        """Compute sift-down promotion indices without mutating ``self._data``.

        Runs in O(log n) time and O(log n) auxiliary space so every comparison
        executes strictly once; if any comparison raises, ``self._data`` remains
        completely untouched.
        """
        path: list[int] = []
        index = 0
        while True:
            left_idx = _left_child(index)
            if left_idx >= new_len:
                break
            right_idx = _right_child(index)
            smallest_idx = left_idx
            if right_idx < new_len and self._data[right_idx] < self._data[left_idx]:  # type: ignore[operator]
                smallest_idx = right_idx
            if self._data[smallest_idx] < candidate:  # type: ignore[operator]
                path.append(smallest_idx)
                index = smallest_idx
            else:
                break
        return path

    def insert(self, item: T) -> None:
        """Insert ``item`` while preserving the min-heap invariant. Complexity: O(log n)."""
        _validate_item(item)
        if self._data:
            _validate_orderable_pair(item, self._data[0])
        self._data.append(item)
        self._sift_up(len(self._data) - 1)

    def extract_min(self) -> T:
        """Remove and return the smallest item (exception-safe).

        Complexity: O(log n) time, O(log n) auxiliary space for the read-only
        sift-down plan so failed comparisons never mutate the heap.

        Raises:
            IndexError: If the heap is empty.
        """
        if not self._data:
            raise IndexError("Cannot extract minimum from an empty MinHeap.")
        if len(self._data) == 1:
            return self._data.pop()

        root = self._data[0]
        candidate = self._data[-1]
        path = self._plan_sift_down(candidate, len(self._data) - 1)

        # Commit phase: pure index updates + pop (zero user comparisons)
        self._data.pop()
        hole = 0
        for child_idx in path:
            self._data[hole] = self._data[child_idx]
            hole = child_idx
        self._data[hole] = candidate
        return root

    def peek(self) -> T:
        """Return the smallest item without removing it. Complexity: O(1).

        Raises:
            IndexError: If the heap is empty.
        """
        if not self._data:
            raise IndexError("Cannot peek into an empty MinHeap.")
        return self._data[0]

    def is_empty(self) -> bool:
        """Return ``True`` when the heap contains zero items. Complexity: O(1)."""
        return len(self._data) == 0

    def size(self) -> int:
        """Return the number of items stored. Complexity: O(1)."""
        return len(self._data)

    def clear(self) -> None:
        """Remove all stored items. Complexity: O(n)."""
        self._data.clear()

    def __len__(self) -> int:
        """Return the number of items stored. Complexity: O(1)."""
        return len(self._data)

    def __iter__(self) -> Iterator[T]:
        """Yield items in heap storage order (NOT sorted order). Complexity: O(n)."""
        for item in self._data:
            yield item

    def __repr__(self) -> str:
        """Return a concise representation in heap storage order."""
        return _format_heap_repr("MinHeap", self._data)


class MaxHeap[T]:
    """Generic binary max-heap keeping the largest item at the root."""

    __slots__ = ("_data",)

    def __init__(self) -> None:
        self._data: list[T] = []

    def _swap(self, i: int, j: int) -> None:
        self._data[i], self._data[j] = self._data[j], self._data[i]

    def _sift_up(self, index: int) -> None:
        swapped_children: list[int] = []
        try:
            while index > 0:
                parent_idx = _parent(index)
                _validate_orderable_pair(self._data[index], self._data[parent_idx])
                if self._data[index] > self._data[parent_idx]:  # type: ignore[operator]
                    self._swap(index, parent_idx)
                    swapped_children.append(index)
                    index = parent_idx
                else:
                    break
        except Exception:
            for child_idx in reversed(swapped_children):
                self._swap(child_idx, _parent(child_idx))
            self._data.pop()
            raise

    def _plan_sift_down(self, candidate: T, new_len: int) -> list[int]:
        """Compute sift-down promotion indices without mutating ``self._data``.

        Runs in O(log n) time and O(log n) auxiliary space so every comparison
        executes strictly once; if any comparison raises, ``self._data`` remains
        completely untouched.
        """
        path: list[int] = []
        index = 0
        while True:
            left_idx = _left_child(index)
            if left_idx >= new_len:
                break
            right_idx = _right_child(index)
            largest_idx = left_idx
            if right_idx < new_len and self._data[right_idx] > self._data[left_idx]:  # type: ignore[operator]
                largest_idx = right_idx
            if self._data[largest_idx] > candidate:  # type: ignore[operator]
                path.append(largest_idx)
                index = largest_idx
            else:
                break
        return path

    def insert(self, item: T) -> None:
        """Insert ``item`` while preserving the max-heap invariant. Complexity: O(log n)."""
        _validate_item(item)
        if self._data:
            _validate_orderable_pair(item, self._data[0])
        self._data.append(item)
        self._sift_up(len(self._data) - 1)

    def extract_max(self) -> T:
        """Remove and return the largest item (exception-safe).

        Complexity: O(log n) time, O(log n) auxiliary space for the read-only
        sift-down plan so failed comparisons never mutate the heap.

        Raises:
            IndexError: If the heap is empty.
        """
        if not self._data:
            raise IndexError("Cannot extract maximum from an empty MaxHeap.")
        if len(self._data) == 1:
            return self._data.pop()

        root = self._data[0]
        candidate = self._data[-1]
        path = self._plan_sift_down(candidate, len(self._data) - 1)

        # Commit phase: pure index updates + pop (zero user comparisons)
        self._data.pop()
        hole = 0
        for child_idx in path:
            self._data[hole] = self._data[child_idx]
            hole = child_idx
        self._data[hole] = candidate
        return root

    def peek(self) -> T:
        """Return the largest item without removing it. Complexity: O(1).

        Raises:
            IndexError: If the heap is empty.
        """
        if not self._data:
            raise IndexError("Cannot peek into an empty MaxHeap.")
        return self._data[0]

    def is_empty(self) -> bool:
        """Return ``True`` when the heap contains zero items. Complexity: O(1)."""
        return len(self._data) == 0

    def size(self) -> int:
        """Return the number of items stored. Complexity: O(1)."""
        return len(self._data)

    def clear(self) -> None:
        """Remove all stored items. Complexity: O(n)."""
        self._data.clear()

    def __len__(self) -> int:
        """Return the number of items stored. Complexity: O(1)."""
        return len(self._data)

    def __iter__(self) -> Iterator[T]:
        """Yield items in heap storage order (NOT sorted order). Complexity: O(n)."""
        for item in self._data:
            yield item

    def __repr__(self) -> str:
        """Return a concise representation in heap storage order."""
        return _format_heap_repr("MaxHeap", self._data)


__all__ = ["MinHeap", "MaxHeap"]
