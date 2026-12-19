"""Generic fixed-capacity CircularQueue (ring buffer) — Category B educational structure.

Demonstrates:
    - FIFO queue operations over fixed-capacity contiguous storage.
    - Circular indexing and wrap-around using modulo arithmetic.
    - Explicit full and empty conditions tracked via ``_size`` (never ``None``).
    - Reference-safe slot clearing and reuse of previously occupied positions.

Kept standalone and educational; not integrated into the Routify journey engine.
Zero ``collections.deque``, ``queue``, or third-party queue implementations used.

Invariants (maintained after every operation):
    - ``0 <= _size <= _capacity``
    - ``0 <= _front < _capacity``
    - ``0 <= _rear < _capacity``
    - ``_rear == (_front + _size) % _capacity``

Time & Space Complexity:
    - ``enqueue(item)``:          O(1) time, O(1) auxiliary space
    - ``dequeue()``:              O(1) time, O(1) auxiliary space
    - ``peek()``:                 O(1) time, O(1) auxiliary space
    - ``is_empty()`` / ``is_full()``: O(1) time
    - ``size()`` / ``capacity()`` / ``__len__()``: O(1) time
    - ``clear()``:                O(n + capacity) time (clears slots to release references)
    - ``__iter__()``:             O(n) time (non-destructive FIFO traversal across wrap-around)
    - Storage complexity:         O(capacity)
"""
from __future__ import annotations

from collections.abc import Iterator

_REPR_PREVIEW_LIMIT = 10


def _validate_capacity(capacity: object) -> int:
    if isinstance(capacity, bool) or not isinstance(capacity, int):
        raise TypeError("capacity must be a positive integer.")
    if capacity < 1:
        raise ValueError("capacity must be greater than zero.")
    return capacity


class CircularQueue[T]:
    """Generic fixed-capacity FIFO ring buffer using modulo circular indexing.

    ``_front`` points to the current front slot; ``_rear`` points to the next
    insertion slot. Occupancy is tracked strictly by ``_size`` so ``None`` is
    fully supported as a legitimate stored item.
    """

    __slots__ = ("_buffer", "_capacity", "_front", "_rear", "_size")

    def __init__(self, capacity: int) -> None:
        valid_capacity = _validate_capacity(capacity)
        self._capacity: int = valid_capacity
        self._buffer: list[T | None] = [None] * valid_capacity
        self._front: int = 0
        self._rear: int = 0
        self._size: int = 0

    def enqueue(self, item: T) -> None:
        """Insert ``item`` at the rear slot and advance modulo capacity. Complexity: O(1).

        Raises:
            OverflowError: If the circular queue is full.
        """
        if self._size == self._capacity:
            raise OverflowError("Cannot enqueue into a full circular queue.")
        self._buffer[self._rear] = item
        self._rear = (self._rear + 1) % self._capacity
        self._size += 1

    def dequeue(self) -> T:
        """Remove and return the front item, clearing its slot. Complexity: O(1).

        Raises:
            IndexError: If the circular queue is empty.
        """
        if self._size == 0:
            raise IndexError("Cannot dequeue from an empty circular queue.")
        item = self._buffer[self._front]
        self._buffer[self._front] = None
        self._front = (self._front + 1) % self._capacity
        self._size -= 1
        return item  # type: ignore[return-value]

    def peek(self) -> T:
        """Return the front item without removing it. Complexity: O(1).

        Raises:
            IndexError: If the circular queue is empty.
        """
        if self._size == 0:
            raise IndexError("Cannot peek into an empty circular queue.")
        return self._buffer[self._front]  # type: ignore[return-value]

    def is_empty(self) -> bool:
        """Return ``True`` when the queue holds zero items. Complexity: O(1)."""
        return self._size == 0

    def is_full(self) -> bool:
        """Return ``True`` when the queue holds ``capacity`` items. Complexity: O(1)."""
        return self._size == self._capacity

    def size(self) -> int:
        """Return the number of occupied items. Complexity: O(1)."""
        return self._size

    def capacity(self) -> int:
        """Return the fixed buffer capacity. Complexity: O(1)."""
        return self._capacity

    def clear(self) -> None:
        """Release stored references and reset indices while preserving capacity. O(n + capacity)."""
        for idx in range(self._capacity):
            self._buffer[idx] = None
        self._front = 0
        self._rear = 0
        self._size = 0

    def __len__(self) -> int:
        """Return the number of occupied items. Complexity: O(1)."""
        return self._size

    def __iter__(self) -> Iterator[T]:
        """Yield items in FIFO order without mutating state (handles wrap-around). O(n)."""
        for offset in range(self._size):
            yield self._buffer[(self._front + offset) % self._capacity]  # type: ignore[misc]

    def __repr__(self) -> str:
        """Return a concise FIFO representation including capacity."""
        if self._size == 0:
            return f"CircularQueue([], capacity={self._capacity})"
        preview: list[str] = []
        limit = self._size if self._size < _REPR_PREVIEW_LIMIT else _REPR_PREVIEW_LIMIT
        for offset in range(limit):
            preview.append(repr(self._buffer[(self._front + offset) % self._capacity]))
        items = ", ".join(preview)
        if self._size > _REPR_PREVIEW_LIMIT:
            return f"CircularQueue([{items}, ...], size={self._size}, capacity={self._capacity})"
        return f"CircularQueue([{items}], capacity={self._capacity})"


__all__ = ["CircularQueue"]
