"""Generic LIFO Stack implemented with private linked nodes (zero list/deque wrappers).

Intended for future Routify integrations (shortest-path parent-pointer backtracking,
journey reconstruction, comparison-history undo), kept fully generic and standalone.

Time & Space Complexity:
    - ``push(item)``:  O(1) time, O(1) auxiliary space
    - ``pop()``:       O(1) time, O(1) auxiliary space
    - ``peek()``:      O(1) time, O(1) auxiliary space
    - ``is_empty()``:  O(1) time, O(1) auxiliary space
    - ``size()``:      O(1) time, O(1) auxiliary space
    - ``__len__()``:   O(1) time, O(1) auxiliary space
    - ``clear()``:     O(n) time (explicitly unlinks nodes to release references)
    - ``__iter__()``:  O(n) time (non-destructive top-to-bottom traversal)
    - Space overall:   O(n) for ``n`` stored elements
"""
from __future__ import annotations

from collections.abc import Iterator

_REPR_PREVIEW_LIMIT = 10


class _StackNode[T]:
    """Private singly linked node holding one stacked value and link to the node below."""

    __slots__ = ("value", "next")

    def __init__(self, value: T, next_node: _StackNode[T] | None = None) -> None:
        self.value = value
        self.next = next_node


class Stack[T]:
    """Generic Last-In, First-Out (LIFO) Stack backed by manually linked nodes.

    Supports duplicate values and ``None`` as legitimate elements.
    """

    __slots__ = ("_top", "_size")

    def __init__(self) -> None:
        self._top: _StackNode[T] | None = None
        self._size: int = 0

    def push(self, item: T) -> None:
        """Insert ``item`` onto the top of the stack. Complexity: O(1)."""
        self._top = _StackNode(item, self._top)
        self._size += 1

    def pop(self) -> T:
        """Remove and return the top item. Complexity: O(1).

        Raises:
            IndexError: If the stack is empty.
        """
        if self._top is None:
            raise IndexError("Cannot pop from an empty stack.")
        node = self._top
        self._top = node.next
        node.next = None
        self._size -= 1
        return node.value

    def peek(self) -> T:
        """Return the top item without removing it. Complexity: O(1).

        Raises:
            IndexError: If the stack is empty.
        """
        if self._top is None:
            raise IndexError("Cannot peek into an empty stack.")
        return self._top.value

    def is_empty(self) -> bool:
        """Return ``True`` when the stack contains zero items. Complexity: O(1)."""
        return self._top is None

    def size(self) -> int:
        """Return the number of items currently stored. Complexity: O(1)."""
        return self._size

    def clear(self) -> None:
        """Remove all items and explicitly unlink stored nodes. Complexity: O(n)."""
        current = self._top
        while current is not None:
            nxt = current.next
            current.next = None
            current = nxt
        self._top = None
        self._size = 0

    def __len__(self) -> int:
        """Return the number of items currently stored. Complexity: O(1)."""
        return self._size

    def __iter__(self) -> Iterator[T]:
        """Yield items from top to bottom without modifying the stack. Complexity: O(n)."""
        current = self._top
        while current is not None:
            yield current.value
            current = current.next

    def __repr__(self) -> str:
        """Return a concise top-to-bottom representation (capped for large stacks)."""
        if self._size == 0:
            return "Stack([])"
        preview: list[str] = []
        current = self._top
        count = 0
        while current is not None and count < _REPR_PREVIEW_LIMIT:
            preview.append(repr(current.value))
            current = current.next
            count += 1
        items = ", ".join(preview)
        if self._size > _REPR_PREVIEW_LIMIT:
            return f"Stack([{items}, ...], size={self._size})"
        return f"Stack([{items}])"


__all__ = ["Stack"]
