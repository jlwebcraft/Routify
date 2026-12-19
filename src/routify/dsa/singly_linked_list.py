"""Generic manually linked SinglyLinkedList — Category B educational structure.

Demonstrates:
    - Node-based linear storage with explicit ``_head``, ``_tail``, and ``_size`` tracking.
    - Forward-only traversal and pointer manipulation.
    - Head, middle, tail, and single-node insertion and deletion with node unlinking.
    - In-place link reversal using O(1) auxiliary space.
    - Linear search, indexed access, and dynamic size management.

Kept standalone and educational; not integrated into the Routify journey engine.
Zero Python ``list``, ``deque``, ``dict``, or third-party linked-list storage used.

Invariants (maintained after every operation):
    - Empty list: ``_head is None and _tail is None and _size == 0``
    - Non-empty list: ``_head is not None and _tail is not None and _tail.next is None``
    - Single-node list: ``_head is _tail and _size == 1``
    - ``_size`` equals the exact number of reachable nodes from ``_head`` (acyclic chain).

Time & Space Complexity:
    - ``append(value)``:          O(1) time, O(1) auxiliary space
    - ``prepend(value)``:         O(1) time, O(1) auxiliary space
    - ``insert(index, value)``:   O(n) time, O(1) auxiliary space (O(1) at ends)
    - ``delete(value)``:          O(n) time, O(1) auxiliary space
    - ``delete_at(index)``:       O(n) time, O(1) auxiliary space (O(1) at head)
    - ``pop_front()``:            O(1) time, O(1) auxiliary space
    - ``pop_back()``:             O(n) time, O(1) auxiliary space
    - ``search(value)`` / ``index(value)``: O(n) time, O(1) auxiliary space
    - ``get(index)`` / ``set(index, value)``: O(n) time, O(1) auxiliary space
    - ``reverse()``:              O(n) time, O(1) auxiliary space
    - ``clear()``:                O(n) time, O(1) auxiliary space
    - ``is_empty()`` / ``size()`` / ``__len__()``: O(1) time
    - ``__iter__()`` (traversal): O(n) time, O(1) auxiliary space (non-destructive)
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


class _SinglyNode[T]:
    """Private singly linked node storing a value and next-node link."""

    __slots__ = ("value", "next")

    def __init__(self, value: T, next_node: _SinglyNode[T] | None = None) -> None:
        self.value: T = value
        self.next: _SinglyNode[T] | None = next_node


class SinglyLinkedList[T]:
    """Generic singly linked list maintaining ``_head``, ``_tail``, and ``_size``.

    Supports duplicate values and ``None`` as legitimate stored elements. Uses
    standard Python equality (``==``) for search and value-based deletion.
    """

    __slots__ = ("_head", "_tail", "_size")

    def __init__(self) -> None:
        self._head: _SinglyNode[T] | None = None
        self._tail: _SinglyNode[T] | None = None
        self._size: int = 0

    def append(self, value: T) -> None:
        """Insert ``value`` at the tail. Complexity: O(1)."""
        node = _SinglyNode(value)
        if self._tail is None:
            self._head = node
            self._tail = node
        else:
            self._tail.next = node
            self._tail = node
        self._size += 1

    def prepend(self, value: T) -> None:
        """Insert ``value`` at the head. Complexity: O(1)."""
        node = _SinglyNode(value, self._head)
        self._head = node
        if self._tail is None:
            self._tail = node
        self._size += 1

    def insert(self, index: int, value: T) -> None:
        """Insert ``value`` at ``index`` (``0 <= index <= size``). Complexity: O(n).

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
        prev.next = _SinglyNode(value, prev.next)
        self._size += 1

    def delete(self, value: T) -> None:
        """Delete the first node equal to ``value`` and unlink it. Complexity: O(n).

        Raises:
            ValueError: If ``value`` is not present in the list.
        """
        prev: _SinglyNode[T] | None = None
        curr = self._head
        while curr is not None:
            if curr.value == value:
                if prev is None:
                    self._head = curr.next
                    if self._head is None:
                        self._tail = None
                else:
                    prev.next = curr.next
                    if curr is self._tail:
                        self._tail = prev
                curr.next = None
                curr.value = None  # type: ignore[assignment]
                self._size -= 1
                return
            prev = curr
            curr = curr.next
        raise ValueError(f"{value!r} is not in singly linked list.")

    def delete_at(self, index: int) -> T:
        """Remove, unlink, and return the value at ``index``. Complexity: O(n).

        Raises:
            TypeError: If ``index`` is a bool or not an integer.
            IndexError: If ``index`` is out of bounds.
        """
        valid_index = _validate_index(index, self._size)
        if valid_index == 0:
            return self.pop_front()
        prev = self._node_at(valid_index - 1)
        target = prev.next
        assert target is not None  # guaranteed by validated index < self._size
        prev.next = target.next
        if target is self._tail:
            self._tail = prev
        value = target.value
        target.next = None
        target.value = None  # type: ignore[assignment]
        self._size -= 1
        return value

    def pop_front(self) -> T:
        """Remove and return the first element. Complexity: O(1).

        Raises:
            IndexError: If the list is empty.
        """
        if self._head is None:
            raise IndexError("Cannot pop from an empty singly linked list.")
        target = self._head
        value = target.value
        self._head = target.next
        if self._head is None:
            self._tail = None
        target.next = None
        target.value = None  # type: ignore[assignment]
        self._size -= 1
        return value

    def pop_back(self) -> T:
        """Remove and return the last element. Complexity: O(n).

        Raises:
            IndexError: If the list is empty.
        """
        if self._head is None:
            raise IndexError("Cannot pop from an empty singly linked list.")
        if self._head is self._tail:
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
            assert prev.next is not None  # guaranteed because head is not tail
            prev = prev.next
        target = self._tail
        assert target is not None
        value = target.value
        prev.next = None
        self._tail = prev
        target.next = None
        target.value = None  # type: ignore[assignment]
        self._size -= 1
        return value

    def search(self, value: T) -> bool:
        """Return ``True`` if ``value`` exists in the list. Complexity: O(n)."""
        curr = self._head
        while curr is not None:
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
        pos = 0
        while curr is not None:
            if curr.value == value:
                return pos
            curr = curr.next
            pos += 1
        raise ValueError(f"{value!r} is not in singly linked list.")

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
        """Reverse all node links in place. Complexity: O(n) time, O(1) auxiliary space."""
        if self._size <= 1:
            return
        prev: _SinglyNode[T] | None = None
        curr = self._head
        self._tail = self._head
        while curr is not None:
            nxt = curr.next
            curr.next = prev
            prev = curr
            curr = nxt
        self._head = prev

    def clear(self) -> None:
        """Unlink every node, release stored references, and reset state. Complexity: O(n)."""
        curr = self._head
        while curr is not None:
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
        """Yield values from head to tail without modifying the list. Complexity: O(n)."""
        curr = self._head
        while curr is not None:
            yield curr.value
            curr = curr.next

    def __repr__(self) -> str:
        """Return a concise representation, capped at 10 previewed elements."""
        if self._size == 0:
            return "SinglyLinkedList([])"
        preview: list[str] = []
        curr = self._head
        count = 0
        while curr is not None and count < _REPR_PREVIEW_LIMIT:
            preview.append(repr(curr.value))
            curr = curr.next
            count += 1
        items = ", ".join(preview)
        if self._size > _REPR_PREVIEW_LIMIT:
            return f"SinglyLinkedList([{items}, ...], size={self._size})"
        return f"SinglyLinkedList([{items}])"

    def _node_at(self, valid_index: int) -> _SinglyNode[T]:
        curr = self._head
        for _ in range(valid_index):
            assert curr is not None  # guaranteed by caller validating index < _size
            curr = curr.next
        assert curr is not None
        return curr


__all__ = ["SinglyLinkedList"]
