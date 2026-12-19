"""Generic manually linked CircularLinkedList — Category B educational structure.

Demonstrates:
    - Cyclic singly linked node-ring storage with ``_head``, ``_tail``, and ``_size``.
    - Explicit ring-closure maintenance (``_tail.next is _head`` while non-empty).
    - Bounded traversal yielding exactly ``_size`` elements (never looping indefinitely).
    - In-place cyclic ring reversal in O(n) time and O(1) auxiliary space.
    - Explicit cycle-breaking cleanup in ``clear()`` and removed-node unlinking.

Kept standalone and educational; not integrated into the Routify journey engine
and not modeled after BRTS or any real-world transport route topology.
Zero Python ``list``, ``deque``, ``dict``, or third-party linked-list storage used.

Invariants (maintained after every operation):
    - Empty list: ``_head is None and _tail is None and _size == 0``
    - Non-empty list: ``_head is not None and _tail is not None and _tail.next is _head``
    - Single-node list: ``_head is _tail and _head.next is _head and _size == 1``
    - Exactly ``_size`` distinct nodes are reachable from ``_head`` before returning to ``_head``.

Time & Space Complexity:
    - ``append(value)``:          O(1) time, O(1) auxiliary space
    - ``prepend(value)``:         O(1) time, O(1) auxiliary space
    - ``insert(index, value)``:   O(n) time (O(1) at either end), O(1) auxiliary space
    - ``delete(value)``:          O(n) time, O(1) auxiliary space
    - ``delete_at(index)``:       O(n) time (O(1) at head), O(1) auxiliary space
    - ``pop_front()``:            O(1) time, O(1) auxiliary space
    - ``pop_back()``:             O(n) time (singly linked; must locate tail predecessor), O(1) space
    - ``search(value)``:          O(n) time, O(1) auxiliary space
    - ``index(value)``:           O(n) time, O(1) auxiliary space
    - ``get(index)``:             O(n) time, O(1) auxiliary space
    - ``set(index, value)``:      O(n) time, O(1) auxiliary space
    - ``reverse()``:              O(n) time, O(1) auxiliary space
    - ``clear()``:                O(n) time, O(1) auxiliary space
    - ``is_empty()``:             O(1) time
    - ``size()`` / ``__len__()``: O(1) time
    - ``__iter__()`` (traversal): O(n) time (yields exactly ``_size`` elements), O(1) space
    - Storage complexity:         O(n)
"""
from __future__ import annotations

from collections.abc import Iterator

_REPR_PREVIEW_LIMIT = 10


def _validate_index(index: object, upper_exclusive: int) -> int:
    if isinstance(index, bool) or not isinstance(index, int):
        raise TypeError("index must be an integer.")
    if index < 0 or index >= upper_exclusive:
        raise IndexError(f"index {index} out of range.")
    return index


class _CircularNode[T]:
    """Private singly linked ring node storing a value and next-node link."""

    __slots__ = ("value", "next")

    def __init__(self, value: T, next_node: _CircularNode[T] | None = None) -> None:
        self.value: T = value
        self.next: _CircularNode[T] | None = next_node


class CircularLinkedList[T]:
    """Generic circular singly linked list maintaining ``_head``, ``_tail``, and ``_size``.

    The tail node always points back to ``_head`` while the list is non-empty.
    Supports duplicate values and ``None`` as legitimate stored elements.
    """

    __slots__ = ("_head", "_tail", "_size")

    def __init__(self) -> None:
        self._head: _CircularNode[T] | None = None
        self._tail: _CircularNode[T] | None = None
        self._size: int = 0

    def append(self, value: T) -> None:
        """Insert ``value`` at the tail, preserving ``_tail.next is _head``. Complexity: O(1)."""
        if self._tail is None:
            node = _CircularNode(value)
            node.next = node
            self._head = node
            self._tail = node
        else:
            node = _CircularNode(value, self._head)
            self._tail.next = node
            self._tail = node
        self._size += 1

    def prepend(self, value: T) -> None:
        """Insert ``value`` at the head, preserving ``_tail.next is _head``. Complexity: O(1)."""
        if self._head is None:
            node = _CircularNode(value)
            node.next = node
            self._head = node
            self._tail = node
        else:
            node = _CircularNode(value, self._head)
            self._head = node
            assert self._tail is not None
            self._tail.next = node
        self._size += 1

    def insert(self, index: int, value: T) -> None:
        """Insert ``value`` at ``index`` (``0 <= index <= size``). Complexity: O(n), O(1) at ends.

        Raises:
            TypeError: If ``index`` is a bool or not an integer.
            IndexError: If ``index`` is negative or greater than ``size``.
        """
        valid_index = _validate_index(index, self._size + 1)
        if valid_index == 0:
            self.prepend(value)
            return
        if valid_index == self._size:
            self.append(value)
            return
        prev = self._node_at(valid_index - 1)
        prev.next = _CircularNode(value, prev.next)
        self._size += 1

    def delete(self, value: T) -> None:
        """Delete the first node equal to ``value`` and unlink it. Complexity: O(n).

        Raises:
            ValueError: If ``value`` is not present in the list.
        """
        if self._head is None:
            raise ValueError(f"{value!r} is not in circular linked list.")
        assert self._tail is not None
        prev = self._tail
        curr = self._head
        for _ in range(self._size):
            if curr.value == value:
                if self._size == 1:
                    self._head = None
                    self._tail = None
                    self._size = 0
                else:
                    prev.next = curr.next
                    if curr is self._head:
                        self._head = curr.next
                    elif curr is self._tail:
                        self._tail = prev
                    self._size -= 1
                curr.next = None
                curr.value = None  # type: ignore[assignment]
                return
            prev = curr
            assert curr.next is not None
            curr = curr.next
        raise ValueError(f"{value!r} is not in circular linked list.")

    def delete_at(self, index: int) -> T:
        """Remove, unlink, and return the value at ``index``. Complexity: O(n), O(1) at head.

        Raises:
            TypeError: If ``index`` is a bool or not an integer.
            IndexError: If ``index`` is out of bounds.
        """
        valid_index = _validate_index(index, self._size)
        if valid_index == 0:
            return self.pop_front()
        if valid_index == self._size - 1:
            return self.pop_back()
        prev = self._node_at(valid_index - 1)
        target = prev.next
        assert target is not None
        prev.next = target.next
        value = target.value
        target.next = None
        target.value = None  # type: ignore[assignment]
        self._size -= 1
        return value

    def pop_front(self) -> T:
        """Remove and return the head element. Complexity: O(1).

        Raises:
            IndexError: If the list is empty.
        """
        if self._head is None:
            raise IndexError("Cannot pop from an empty circular linked list.")
        target = self._head
        value = target.value
        if self._size == 1:
            self._head = None
            self._tail = None
            self._size = 0
        else:
            assert self._tail is not None
            self._head = target.next
            self._tail.next = self._head
            self._size -= 1
        target.next = None
        target.value = None  # type: ignore[assignment]
        return value

    def pop_back(self) -> T:
        """Remove and return the tail element. Complexity: O(n).

        Raises:
            IndexError: If the list is empty.
        """
        if self._head is None:
            raise IndexError("Cannot pop from an empty circular linked list.")
        assert self._tail is not None
        if self._size == 1:
            target = self._head
            value = target.value
            self._head = None
            self._tail = None
            target.next = None
            target.value = None  # type: ignore[assignment]
            self._size = 0
            return value
        prev = self._head
        while prev.next is not self._tail:
            assert prev.next is not None
            prev = prev.next
        target = self._tail
        value = target.value
        prev.next = self._head
        self._tail = prev
        target.next = None
        target.value = None  # type: ignore[assignment]
        self._size -= 1
        return value

    def search(self, value: T) -> bool:
        """Return ``True`` if ``value`` exists in the list. Complexity: O(n)."""
        curr = self._head
        for _ in range(self._size):
            assert curr is not None
            if curr.value == value:
                return True
            curr = curr.next
        return False

    def index(self, value: T) -> int:
        """Return the zero-based index of the first node equal to ``value``. Complexity: O(n).

        Raises:
            ValueError: If ``value`` is not present in the list.
        """
        curr = self._head
        for pos in range(self._size):
            assert curr is not None
            if curr.value == value:
                return pos
            curr = curr.next
        raise ValueError(f"{value!r} is not in circular linked list.")

    def get(self, index: int) -> T:
        """Return the value at ``index``. Complexity: O(n).

        Raises:
            TypeError: If ``index`` is a bool or not an integer.
            IndexError: If ``index`` is out of bounds.
        """
        valid_index = _validate_index(index, self._size)
        return self._node_at(valid_index).value

    def set(self, index: int, value: T) -> None:
        """Replace the value stored at ``index``. Complexity: O(n).

        Raises:
            TypeError: If ``index`` is a bool or not an integer.
            IndexError: If ``index`` is out of bounds.
        """
        valid_index = _validate_index(index, self._size)
        self._node_at(valid_index).value = value

    def reverse(self) -> None:
        """Reverse the circular ring in place. Complexity: O(n) time, O(1) auxiliary space."""
        if self._size <= 1:
            return
        assert self._head is not None and self._tail is not None
        prev = self._tail
        curr = self._head
        old_head = self._head
        for _ in range(self._size):
            nxt = curr.next
            curr.next = prev
            prev = curr
            assert nxt is not None
            curr = nxt
        self._head = prev
        self._tail = old_head

    def clear(self) -> None:
        """Break circular links, release stored references, and reset state. Complexity: O(n)."""
        curr = self._head
        for _ in range(self._size):
            assert curr is not None
            nxt = curr.next
            curr.next = None
            curr.value = None  # type: ignore[assignment]
            curr = nxt
        self._head = None
        self._tail = None
        self._size = 0

    def is_empty(self) -> bool:
        """Return ``True`` when the list contains zero elements. Complexity: O(1)."""
        return self._size == 0

    def size(self) -> int:
        """Return the number of stored elements. Complexity: O(1)."""
        return self._size

    def __len__(self) -> int:
        """Return the number of stored elements. Complexity: O(1)."""
        return self._size

    def __iter__(self) -> Iterator[T]:
        """Yield exactly ``_size`` values starting at head without mutation. Complexity: O(n)."""
        curr = self._head
        count = self._size
        for _ in range(count):
            assert curr is not None
            yield curr.value
            curr = curr.next

    def __repr__(self) -> str:
        """Return a concise representation, capped at 10 previewed elements."""
        if self._size == 0:
            return "CircularLinkedList([])"
        preview: list[str] = []
        curr = self._head
        limit = self._size if self._size < _REPR_PREVIEW_LIMIT else _REPR_PREVIEW_LIMIT
        for _ in range(limit):
            assert curr is not None
            preview.append(repr(curr.value))
            curr = curr.next
        items = ", ".join(preview)
        if self._size > _REPR_PREVIEW_LIMIT:
            return f"CircularLinkedList([{items}, ...], size={self._size})"
        return f"CircularLinkedList([{items}])"

    def _node_at(self, valid_index: int) -> _CircularNode[T]:
        curr = self._head
        for _ in range(valid_index):
            assert curr is not None
            curr = curr.next
        assert curr is not None
        return curr


__all__ = ["CircularLinkedList"]
