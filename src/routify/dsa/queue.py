"""Generic FIFO Queue implemented with private linked nodes (zero shortcut wrappers).

Intended for future BFS-based unweighted hop-minimal stop reachability exploration
(kept distinct from weighted shortest-time or lowest-cost journey planning).
Implemented purely with manual singly linked nodes; standalone and generic.

Time & Space Complexity:
    - ``enqueue(item)``: O(1) time, O(1) auxiliary space
    - ``dequeue()``:     O(1) time, O(1) auxiliary space
    - ``peek()``:        O(1) time, O(1) auxiliary space
    - ``is_empty()``:    O(1) time, O(1) auxiliary space
    - ``size()``:        O(1) time, O(1) auxiliary space
    - ``__len__()``:     O(1) time, O(1) auxiliary space
    - ``clear()``:       O(n) time (explicitly unlinks nodes to release references)
    - ``__iter__()``:    O(n) time (non-destructive front-to-rear traversal)
    - Space overall:     O(n) for ``n`` stored elements
"""
from __future__ import annotations

from collections.abc import Iterator

_REPR_PREVIEW_LIMIT = 10


class _QueueNode[T]:
    """Private singly linked node holding one queued value and link to the node behind."""

    __slots__ = ("value", "next")

    def __init__(self, value: T, next_node: _QueueNode[T] | None = None) -> None:
        self.value = value
        self.next = next_node


class Queue[T]:
    """Generic First-In, First-Out (FIFO) Queue backed by manually linked nodes.

    Supports duplicate values and ``None`` as legitimate stored elements.
    """

    __slots__ = ("_front", "_rear", "_size")

    def __init__(self) -> None:
        self._front: _QueueNode[T] | None = None
        self._rear: _QueueNode[T] | None = None
        self._size: int = 0

    def enqueue(self, item: T) -> None:
        """Insert ``item`` at the rear of the queue. Complexity: O(1)."""
        node = _QueueNode(item)
        if self._rear is None:
            self._front = node
            self._rear = node
        else:
            self._rear.next = node
            self._rear = node
        self._size += 1

    def dequeue(self) -> T:
        """Remove and return the front item. Complexity: O(1).

        Raises:
            IndexError: If the queue is empty.
        """
        if self._front is None:
            raise IndexError("Cannot dequeue from an empty queue.")
        node = self._front
        self._front = node.next
        if self._front is None:
            self._rear = None
        node.next = None
        self._size -= 1
        return node.value

    def peek(self) -> T:
        """Return the front item without removing it. Complexity: O(1).

        Raises:
            IndexError: If the queue is empty.
        """
        if self._front is None:
            raise IndexError("Cannot peek into an empty queue.")
        return self._front.value

    def is_empty(self) -> bool:
        """Return ``True`` when the queue contains zero items. Complexity: O(1)."""
        return self._front is None

    def size(self) -> int:
        """Return the number of items currently stored. Complexity: O(1)."""
        return self._size

    def clear(self) -> None:
        """Remove all items and explicitly unlink stored nodes. Complexity: O(n)."""
        current = self._front
        while current is not None:
            nxt = current.next
            current.next = None
            current = nxt
        self._front = None
        self._rear = None
        self._size = 0

    def __len__(self) -> int:
        """Return the number of items currently stored. Complexity: O(1)."""
        return self._size

    def __iter__(self) -> Iterator[T]:
        """Yield items from front to rear without modifying the queue. Complexity: O(n)."""
        current = self._front
        while current is not None:
            yield current.value
            current = current.next

    def __repr__(self) -> str:
        """Return a concise front-to-rear representation (capped for large queues)."""
        if self._size == 0:
            return "Queue([])"
        preview: list[str] = []
        current = self._front
        count = 0
        while current is not None and count < _REPR_PREVIEW_LIMIT:
            preview.append(repr(current.value))
            current = current.next
            count += 1
        items = ", ".join(preview)
        if self._size > _REPR_PREVIEW_LIMIT:
            return f"Queue([{items}, ...], size={self._size})"
        return f"Queue([{items}])"


__all__ = ["Queue"]
