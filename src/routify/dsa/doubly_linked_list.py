"""Generic manually linked DoublyLinkedList — Category B educational structure.

Demonstrates:
    - Node-based bidirectional linear storage with ``_head``, ``_tail``, and ``_size``.
    - Forward (head-to-tail) and backward (tail-to-head) traversal.
    - O(1) insertion and removal at both ends (``append``, ``prepend``, ``pop_front``, ``pop_back``).
    - Nearer-endpoint indexed traversal in ``get``, ``set``, ``insert``, and ``delete_at``.
    - In-place link reversal by swapping each node's ``prev`` and ``next`` pointers.

Kept standalone and educational; not integrated into the Routify journey engine.
Zero Python ``list``, ``deque``, ``dict``, or third-party linked-list storage used.

Invariants (maintained after every operation):
    - Empty list: ``_head is None and _tail is None and _size == 0``
    - Non-empty list: ``_head is not None and _tail is not None and _head.prev is None and _tail.next is None``
    - Single-node list: ``_head is _tail and _head.prev is None and _head.next is None and _size == 1``
    - Forward/backward symmetry: every ``node.next.prev is node`` and ``node.prev.next is node``
    - Reachable node count equals ``_size`` in both forward and backward directions (acyclic).

Time & Space Complexity:
    - ``append(value)``:          O(1) time, O(1) auxiliary space
    - ``prepend(value)``:         O(1) time, O(1) auxiliary space
    - ``insert(index, value)``:   O(n) time (O(1) at either end), O(1) auxiliary space
    - ``delete(value)``:          O(n) time, O(1) auxiliary space
    - ``delete_at(index)``:       O(n) time (O(1) at either end), O(1) auxiliary space
    - ``pop_front()``:            O(1) time, O(1) auxiliary space
    - ``pop_back()``:             O(1) time, O(1) auxiliary space
    - ``search(value)``:          O(n) time, O(1) auxiliary space
    - ``index(value)``:           O(n) time, O(1) auxiliary space
    - ``get(index)``:             O(n) time (traverses from nearer end), O(1) auxiliary space
    - ``set(index, value)``:      O(n) time (traverses from nearer end), O(1) auxiliary space
    - ``reverse()``:              O(n) time, O(1) auxiliary space
    - ``clear()``:                O(n) time, O(1) auxiliary space
    - ``is_empty()``:             O(1) time
    - ``size()`` / ``__len__()``: O(1) time
    - ``__iter__()`` (forward):   O(n) time, O(1) auxiliary space (non-destructive)
    - ``__reversed__()`` (back):  O(n) time, O(1) auxiliary space (non-destructive)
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


class _DoublyNode[T]:
    """Private doubly linked node storing a value plus ``prev`` and ``next`` links."""

    __slots__ = ("value", "prev", "next")

    def __init__(
        self,
        value: T,
        prev_node: _DoublyNode[T] | None = None,
        next_node: _DoublyNode[T] | None = None,
    ) -> None:
        self.value: T = value
        self.prev: _DoublyNode[T] | None = prev_node
        self.next: _DoublyNode[T] | None = next_node


class DoublyLinkedList[T]:
    """Generic doubly linked list maintaining ``_head``, ``_tail``, and ``_size``.

    Supports duplicate values and ``None`` as legitimate stored elements. Uses
    standard Python equality (``==``) for search and value-based deletion.
    """

    __slots__ = ("_head", "_tail", "_size")

    def __init__(self) -> None:
        self._head: _DoublyNode[T] | None = None
        self._tail: _DoublyNode[T] | None = None
        self._size: int = 0

    def append(self, value: T) -> None:
        """Insert ``value`` at the tail. Complexity: O(1)."""
        node = _DoublyNode(value, prev_node=self._tail)
        if self._tail is None:
            self._head = node
            self._tail = node
        else:
            self._tail.next = node
            self._tail = node
        self._size += 1

    def prepend(self, value: T) -> None:
        """Insert ``value`` at the head. Complexity: O(1)."""
        node = _DoublyNode(value, next_node=self._head)
        if self._head is None:
            self._head = node
            self._tail = node
        else:
            self._head.prev = node
            self._head = node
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
        successor = self._node_at(valid_index)
        predecessor = successor.prev
        assert predecessor is not None  # guaranteed because valid_index > 0
        node = _DoublyNode(value, prev_node=predecessor, next_node=successor)
        predecessor.next = node
        successor.prev = node
        self._size += 1

    def delete(self, value: T) -> None:
        """Delete the first node equal to ``value`` and unlink it. Complexity: O(n).

        Raises:
            ValueError: If ``value`` is not present in the list.
        """
        curr = self._head
        while curr is not None:
            if curr.value == value:
                self._unlink_node(curr)
                return
            curr = curr.next
        raise ValueError(f"{value!r} is not in doubly linked list.")

    def delete_at(self, index: int) -> T:
        """Remove, unlink, and return the value at ``index``. Complexity: O(n), O(1) at ends.

        Raises:
            TypeError: If ``index`` is a bool or not an integer.
            IndexError: If ``index`` is out of bounds.
        """
        valid_index = _validate_index(index, self._size)
        if valid_index == 0:
            return self.pop_front()
        if valid_index == self._size - 1:
            return self.pop_back()
        return self._unlink_node(self._node_at(valid_index))

    def pop_front(self) -> T:
        """Remove and return the first element. Complexity: O(1).

        Raises:
            IndexError: If the list is empty.
        """
        if self._head is None:
            raise IndexError("Cannot pop from an empty doubly linked list.")
        return self._unlink_node(self._head)

    def pop_back(self) -> T:
        """Remove and return the last element. Complexity: O(1).

        Raises:
            IndexError: If the list is empty.
        """
        if self._tail is None:
            raise IndexError("Cannot pop from an empty doubly linked list.")
        return self._unlink_node(self._tail)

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
        raise ValueError(f"{value!r} is not in doubly linked list.")

    def get(self, index: int) -> T:
        """Return the value at ``index``, traversing from the nearer end. Complexity: O(n).

        Raises:
            TypeError: If ``index`` is a bool or not an integer.
            IndexError: If ``index`` is out of bounds.
        """
        valid_index = _validate_index(index, self._size)
        return self._node_at(valid_index).value

    def set(self, index: int, value: T) -> None:
        """Replace the value stored at ``index``, traversing from the nearer end. Complexity: O(n).

        Raises:
            TypeError: If ``index`` is a bool or not an integer.
            IndexError: If ``index`` is out of bounds.
        """
        valid_index = _validate_index(index, self._size)
        self._node_at(valid_index).value = value

    def reverse(self) -> None:
        """Reverse all node links in place by swapping ``prev`` and ``next``. Complexity: O(n)."""
        if self._size <= 1:
            return
        curr = self._head
        while curr is not None:
            curr.prev, curr.next = curr.next, curr.prev
            curr = curr.prev  # formerly curr.next
        self._head, self._tail = self._tail, self._head

    def clear(self) -> None:
        """Unlink every node, release stored references, and reset state. Complexity: O(n)."""
        curr = self._head
        while curr is not None:
            nxt = curr.next
            curr.prev = None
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

    def __reversed__(self) -> Iterator[T]:
        """Yield values from tail to head without modifying the list. Complexity: O(n)."""
        curr = self._tail
        while curr is not None:
            yield curr.value
            curr = curr.prev

    def __repr__(self) -> str:
        """Return a concise representation, capped at 10 previewed elements."""
        if self._size == 0:
            return "DoublyLinkedList([])"
        preview: list[str] = []
        curr = self._head
        count = 0
        while curr is not None and count < _REPR_PREVIEW_LIMIT:
            preview.append(repr(curr.value))
            curr = curr.next
            count += 1
        items = ", ".join(preview)
        if self._size > _REPR_PREVIEW_LIMIT:
            return f"DoublyLinkedList([{items}, ...], size={self._size})"
        return f"DoublyLinkedList([{items}])"

    def _node_at(self, valid_index: int) -> _DoublyNode[T]:
        if valid_index < self._size // 2:
            curr = self._head
            for _ in range(valid_index):
                assert curr is not None
                curr = curr.next
        else:
            curr = self._tail
            for _ in range(self._size - 1 - valid_index):
                assert curr is not None
                curr = curr.prev
        assert curr is not None
        return curr

    def _unlink_node(self, node: _DoublyNode[T]) -> T:
        prev_node = node.prev
        next_node = node.next
        if prev_node is None:
            self._head = next_node
        else:
            prev_node.next = next_node
        if next_node is None:
            self._tail = prev_node
        else:
            next_node.prev = prev_node
        value = node.value
        node.prev = None
        node.next = None
        node.value = None  # type: ignore[assignment]
        self._size -= 1
        return value


__all__ = ["DoublyLinkedList"]
