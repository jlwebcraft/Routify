"""Generic Min-Priority Queue implemented with a manual binary min-heap.

Intended for future Dijkstra / weighted multimodal journey search integration.
Implemented standalone with zero third-party or built-in priority-queue modules.

Time & Space Complexity:
    - ``enqueue(item, priority)``: O(log n) time, O(1) auxiliary space (amortized list append)
    - ``dequeue()``:               O(log n) time, O(1) auxiliary space
    - ``peek()``:                  O(1) time, O(1) auxiliary space
    - ``peek_priority()``:         O(1) time, O(1) auxiliary space
    - ``is_empty()``:              O(1) time, O(1) auxiliary space
    - ``size()``:                  O(1) time, O(1) auxiliary space
    - ``__len__()``:               O(1) time, O(1) auxiliary space
    - ``clear()``:                 O(n) time (releases stored entry references)
    - ``__iter__()``:              O(n) time (non-destructive HEAP STORAGE ORDER, NOT sorted)
    - Space overall:               O(n) for ``n`` stored entries

Tie-breaking policy:
    Entries compare lexicographically by ``(priority, insertion_sequence)`` so equal
    priorities dequeue strictly in deterministic FIFO order. Stored ``item`` objects
    are never compared with each other.
"""
from __future__ import annotations

import math
from collections.abc import Iterator
from decimal import Decimal

type Priority = int | float | Decimal

_REPR_PREVIEW_LIMIT = 10


def _validate_priority(priority: object) -> Priority:
    """Validate that ``priority`` is a finite ``int``, ``float``, or ``Decimal``."""
    if isinstance(priority, bool):
        raise TypeError("Priority cannot be a boolean.")
    if isinstance(priority, int):
        return priority
    if isinstance(priority, float):
        if math.isnan(priority) or math.isinf(priority):
            raise ValueError("Priority must be a finite number (NaN and Infinity are rejected).")
        return priority
    if isinstance(priority, Decimal):
        if not priority.is_finite():
            raise ValueError("Priority must be a finite Decimal (NaN and Infinity are rejected).")
        return priority
    raise TypeError("Priority must be an int, float, or Decimal.")


class _PriorityEntry[T]:
    """Private binary-heap entry carrying priority, FIFO sequence, and stored item."""

    __slots__ = ("priority", "sequence", "item")

    def __init__(self, priority: Priority, sequence: int, item: T) -> None:
        self.priority = priority
        self.sequence = sequence
        self.item = item


class PriorityQueue[T]:
    """Generic Min-Priority Queue backed by a manual zero-based binary min-heap.

    Supports ``int``, ``float``, and ``Decimal`` priorities. ``int`` interoperates
    with either ``float`` or ``Decimal``; mixing ``float`` and ``Decimal`` while
    incompatible entries coexist raises ``TypeError`` without corrupting heap state.
    """

    __slots__ = ("_heap", "_seq", "_float_count", "_decimal_count")

    def __init__(self) -> None:
        self._heap: list[_PriorityEntry[T]] = []
        self._seq: int = 0
        self._float_count: int = 0
        self._decimal_count: int = 0

    @staticmethod
    def _parent(index: int) -> int:
        return (index - 1) // 2

    @staticmethod
    def _left_child(index: int) -> int:
        return 2 * index + 1

    @staticmethod
    def _right_child(index: int) -> int:
        return 2 * index + 2

    @staticmethod
    def _has_higher_priority(left: _PriorityEntry[T], right: _PriorityEntry[T]) -> bool:
        """Return ``True`` if ``left`` precedes ``right`` by ``(priority, sequence)``."""
        if left.priority < right.priority:
            return True
        if left.priority == right.priority:
            return left.sequence < right.sequence
        return False

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, index: int) -> None:
        while index > 0:
            parent_idx = self._parent(index)
            if self._has_higher_priority(self._heap[index], self._heap[parent_idx]):
                self._swap(index, parent_idx)
                index = parent_idx
            else:
                break

    def _sift_down(self, index: int) -> None:
        heap_len = len(self._heap)
        while True:
            smallest = index
            left_idx = self._left_child(index)
            right_idx = self._right_child(index)

            if left_idx < heap_len and self._has_higher_priority(self._heap[left_idx], self._heap[smallest]):
                smallest = left_idx
            if right_idx < heap_len and self._has_higher_priority(self._heap[right_idx], self._heap[smallest]):
                smallest = right_idx
            if smallest == index:
                break
            self._swap(index, smallest)
            index = smallest

    def _track_priority_type_add(self, priority: Priority) -> None:
        if isinstance(priority, float):
            if self._decimal_count > 0:
                raise TypeError("Cannot mix float and Decimal priorities in the same PriorityQueue.")
            self._float_count += 1
        elif isinstance(priority, Decimal):
            if self._float_count > 0:
                raise TypeError("Cannot mix Decimal and float priorities in the same PriorityQueue.")
            self._decimal_count += 1

    def _track_priority_type_remove(self, priority: Priority) -> None:
        if isinstance(priority, float):
            self._float_count -= 1
        elif isinstance(priority, Decimal):
            self._decimal_count -= 1

    def enqueue(self, item: T, priority: Priority) -> None:
        """Insert ``item`` with validated ``priority``. Complexity: O(log n)."""
        valid_priority = _validate_priority(priority)
        self._track_priority_type_add(valid_priority)

        entry = _PriorityEntry(valid_priority, self._seq, item)
        self._seq += 1
        self._heap.append(entry)
        self._sift_up(len(self._heap) - 1)

    def dequeue(self) -> T:
        """Remove and return the minimum-priority item (FIFO on ties). Complexity: O(log n).

        Raises:
            IndexError: If the priority queue is empty.
        """
        if not self._heap:
            raise IndexError("Cannot dequeue from an empty priority queue.")
        root = self._heap[0]
        last = self._heap.pop()
        if self._heap:
            self._heap[0] = last
            self._sift_down(0)
        self._track_priority_type_remove(root.priority)
        return root.item

    def peek(self) -> T:
        """Return the minimum-priority item without removing it. Complexity: O(1).

        Raises:
            IndexError: If the priority queue is empty.
        """
        if not self._heap:
            raise IndexError("Cannot peek into an empty priority queue.")
        return self._heap[0].item

    def peek_priority(self) -> Priority:
        """Return the priority of the minimum entry without removing it. Complexity: O(1).

        Raises:
            IndexError: If the priority queue is empty.
        """
        if not self._heap:
            raise IndexError("Cannot peek priority of an empty priority queue.")
        return self._heap[0].priority

    def is_empty(self) -> bool:
        """Return ``True`` when the priority queue contains zero entries. Complexity: O(1)."""
        return len(self._heap) == 0

    def size(self) -> int:
        """Return the number of entries currently stored. Complexity: O(1)."""
        return len(self._heap)

    def clear(self) -> None:
        """Remove all entries and reset type tracking and sequence counter. Complexity: O(n)."""
        self._heap.clear()
        self._seq = 0
        self._float_count = 0
        self._decimal_count = 0

    def __len__(self) -> int:
        """Return the number of entries currently stored. Complexity: O(1)."""
        return len(self._heap)

    def __iter__(self) -> Iterator[T]:
        """Yield items in internal heap storage order (NOT sorted priority order). Complexity: O(n)."""
        for entry in self._heap:
            yield entry.item

    def __repr__(self) -> str:
        """Return a concise representation in heap storage order (capped for large queues)."""
        count = len(self._heap)
        if count == 0:
            return "PriorityQueue([])"
        preview = [f"({e.priority!r}, {e.item!r})" for e in self._heap[:_REPR_PREVIEW_LIMIT]]
        items = ", ".join(preview)
        if count > _REPR_PREVIEW_LIMIT:
            return f"PriorityQueue([{items}, ...], size={count})"
        return f"PriorityQueue([{items}])"


__all__ = ["Priority", "PriorityQueue"]
