"""Generic unbalanced BinarySearchTree implemented manually — Category B educational structure.

Demonstrates:
    - Manual node-linked binary search tree insertion, lookup, and 3-case deletion.
    - In-order, pre-order, and post-order traversals (iterative, recursion-safe).
    - Minimum/maximum key lookup and tree height computation.
    - Deliberately unbalanced structure for educational comparison against ``AVLTree``.

Kept standalone and educational; not integrated into the Routify journey engine.
Zero dictionaries, lists, sets, or third-party tree libraries used as backing storage.

Height Convention (matches ``AVLTree``):
    - Empty tree height: ``-1``
    - Leaf node height:  ``0``

Key Comparison Policy (matches ``AVLTree``):
    Keys must be mutually orderable using Python's ``<``, ``>``, and ``==`` operators.
    When neither ``<`` nor ``>`` holds, equality is checked explicitly; incomparable keys
    (including ``float("nan")`` and partially ordered objects) raise ``TypeError`` rather
    than being silently treated as equal. Duplicate keys update the existing node's value
    without increasing tree size. Failed comparisons leave the tree unmodified.

Time & Space Complexity (deliberately unbalanced — no guaranteed O(log n)):
    - ``search(key)``:            O(log n) average, O(n) worst case
    - ``contains(key)``:          O(log n) average, O(n) worst case
    - ``insert(key, value)``:     O(log n) average, O(n) worst case
    - ``delete(key)``:            O(log n) average, O(n) worst case
    - ``get_min()`` / ``get_max()``: O(log n) average, O(n) worst case
    - ``in_order_traversal()``:   O(n) average, O(n) worst case
    - ``pre_order_traversal()``:  O(n) average, O(n) worst case
    - ``post_order_traversal()``: O(n) average, O(n) worst case
    - ``__iter__()``:             O(n) average, O(n) worst case (ascending in-order)
    - ``height()``:               O(n) average, O(n) worst case
    - ``clear()``:                O(n) average, O(n) worst case
    - ``size()`` / ``__len__()`` / ``is_empty()``: O(1)
    - Storage space:              O(n)
"""
from __future__ import annotations

from collections.abc import Iterator

_REPR_PREVIEW_LIMIT = 10


def _compare_keys[K](left: K, right: K) -> int:
    """Return ``-1``, ``1``, or ``0``; raise ``TypeError`` for incomparable keys."""
    if left < right:  # type: ignore[operator]
        return -1
    if left > right:  # type: ignore[operator]
        return 1
    if left == right:
        return 0
    raise TypeError(f"Keys {left!r} and {right!r} are not mutually orderable.")


class _BSTNode[K, V]:
    """Private unbalanced BST node storing key, value, and child links."""

    __slots__ = ("key", "value", "left", "right")

    def __init__(self, key: K, value: V) -> None:
        self.key: K = key
        self.value: V = value
        self.left: _BSTNode[K, V] | None = None
        self.right: _BSTNode[K, V] | None = None


class BinarySearchTree[K, V]:
    """Generic unbalanced Binary Search Tree for educational comparison with ``AVLTree``.

    Uses iterative algorithms across all operations so deliberately skewed trees
    never hit Python's recursion limit.
    """

    __slots__ = ("_root", "_size")

    def __init__(self) -> None:
        self._root: _BSTNode[K, V] | None = None
        self._size: int = 0

    def insert(self, key: K, value: V) -> None:
        """Insert ``(key, value)`` or update ``value`` if ``key`` exists.

        Complexity: O(log n) average, O(n) worst case. O(1) auxiliary space.
        Raises ``TypeError`` if ``key`` is incomparable with an existing key;
        tree state is preserved on failure.
        """
        if self._root is None:
            self._root = _BSTNode(key, value)
            self._size = 1
            return

        current = self._root
        while True:
            direction = _compare_keys(key, current.key)
            if direction == -1:
                if current.left is None:
                    current.left = _BSTNode(key, value)
                    self._size += 1
                    return
                current = current.left
            elif direction == 1:
                if current.right is None:
                    current.right = _BSTNode(key, value)
                    self._size += 1
                    return
                current = current.right
            else:
                current.value = value
                return

    def search(self, key: K) -> V | None:
        """Return the value for ``key``, or ``None`` if absent.

        Complexity: O(log n) average, O(n) worst case.
        Raises ``TypeError`` if ``key`` is incomparable with an encountered key.
        """
        node = self._find_node(key)
        return None if node is None else node.value

    def contains(self, key: K) -> bool:
        """Return ``True`` if ``key`` exists (even if its value is ``None``).

        Complexity: O(log n) average, O(n) worst case.
        Raises ``TypeError`` if ``key`` is incomparable with an encountered key.
        """
        return self._find_node(key) is not None

    def delete(self, key: K) -> None:
        """Delete ``key`` using in-order successor replacement for two-child nodes.

        Complexity: O(log n) average, O(n) worst case. O(1) auxiliary space.
        Raises:
            KeyError: If the tree is empty or ``key`` is not present.
            TypeError: If ``key`` is incomparable with an encountered key.
        """
        if self._root is None:
            raise KeyError(key)

        parent: _BSTNode[K, V] | None = None
        current: _BSTNode[K, V] | None = self._root
        went_left = False

        while current is not None:
            direction = _compare_keys(key, current.key)
            if direction == -1:
                parent = current
                current = current.left
                went_left = True
            elif direction == 1:
                parent = current
                current = current.right
                went_left = False
            else:
                break

        if current is None:
            raise KeyError(key)

        # Case 1 (leaf) and Case 2 (one child)
        if current.left is None or current.right is None:
            replacement = current.right if current.left is None else current.left
            if parent is None:
                self._root = replacement
            elif went_left:
                parent.left = replacement
            else:
                parent.right = replacement
            current.left = None
            current.right = None
            current.key = None  # type: ignore[assignment]
            current.value = None  # type: ignore[assignment]
            self._size -= 1
            return

        # Case 3 (two children): replace with in-order successor from right subtree
        succ_parent = current
        successor = current.right
        while successor.left is not None:
            succ_parent = successor
            successor = successor.left

        current.key = successor.key
        current.value = successor.value
        if succ_parent is current:
            succ_parent.right = successor.right
        else:
            succ_parent.left = successor.right
        successor.left = None
        successor.right = None
        successor.key = None  # type: ignore[assignment]
        successor.value = None  # type: ignore[assignment]
        self._size -= 1

    def get_min(self) -> tuple[K, V]:
        """Return ``(key, value)`` with the smallest key.

        Complexity: O(log n) average, O(n) worst case.
        Raises ``IndexError`` if the tree is empty.
        """
        if self._root is None:
            raise IndexError("Cannot get minimum from an empty binary search tree.")
        current = self._root
        while current.left is not None:
            current = current.left
        return (current.key, current.value)

    def get_max(self) -> tuple[K, V]:
        """Return ``(key, value)`` with the largest key.

        Complexity: O(log n) average, O(n) worst case.
        Raises ``IndexError`` if the tree is empty.
        """
        if self._root is None:
            raise IndexError("Cannot get maximum from an empty binary search tree.")
        current = self._root
        while current.right is not None:
            current = current.right
        return (current.key, current.value)

    def in_order_traversal(self) -> list[tuple[K, V]]:
        """Return ``[(key, value), ...]`` in left-root-right (ascending) order. O(n)."""
        return list(self)

    def pre_order_traversal(self) -> list[tuple[K, V]]:
        """Return ``[(key, value), ...]`` in root-left-right order. O(n)."""
        if self._root is None:
            return []
        result: list[tuple[K, V]] = []
        pending: list[_BSTNode[K, V]] = [self._root]
        while pending:
            node = pending.pop()
            result.append((node.key, node.value))
            if node.right is not None:
                pending.append(node.right)
            if node.left is not None:
                pending.append(node.left)
        return result

    def post_order_traversal(self) -> list[tuple[K, V]]:
        """Return ``[(key, value), ...]`` in left-right-root order. O(n)."""
        result: list[tuple[K, V]] = []
        pending: list[_BSTNode[K, V]] = []
        current = self._root
        last_visited: _BSTNode[K, V] | None = None
        while current is not None or pending:
            while current is not None:
                pending.append(current)
                current = current.left
            peek = pending[-1]
            if peek.right is not None and last_visited is not peek.right:
                current = peek.right
            else:
                result.append((peek.key, peek.value))
                last_visited = pending.pop()
        return result

    def height(self) -> int:
        """Return tree height (``-1`` if empty, ``0`` for single leaf). Complexity: O(n)."""
        if self._root is None:
            return -1
        max_depth = 0
        pending: list[tuple[_BSTNode[K, V], int]] = [(self._root, 0)]
        while pending:
            node, depth = pending.pop()
            if depth > max_depth:
                max_depth = depth
            if node.left is not None:
                pending.append((node.left, depth + 1))
            if node.right is not None:
                pending.append((node.right, depth + 1))
        return max_depth

    def size(self) -> int:
        """Return the number of stored key-value entries. Complexity: O(1)."""
        return self._size

    def is_empty(self) -> bool:
        """Return ``True`` when the tree contains zero entries. Complexity: O(1)."""
        return self._root is None

    def clear(self) -> None:
        """Unlink all nodes, release stored key/value references, and reset state. O(n)."""
        if self._root is not None:
            pending: list[_BSTNode[K, V]] = [self._root]
            while pending:
                node = pending.pop()
                if node.left is not None:
                    pending.append(node.left)
                    node.left = None
                if node.right is not None:
                    pending.append(node.right)
                    node.right = None
                node.key = None  # type: ignore[assignment]
                node.value = None  # type: ignore[assignment]
        self._root = None
        self._size = 0

    def __len__(self) -> int:
        """Return the number of stored key-value entries. Complexity: O(1)."""
        return self._size

    def __iter__(self) -> Iterator[tuple[K, V]]:
        """Yield ``(key, value)`` pairs in ascending key order without mutation. O(n)."""
        pending: list[_BSTNode[K, V]] = []
        current = self._root
        while current is not None or pending:
            while current is not None:
                pending.append(current)
                current = current.left
            node = pending.pop()
            yield (node.key, node.value)
            current = node.right

    def __repr__(self) -> str:
        """Return a concise ascending-order representation capped for large trees."""
        if self._size == 0:
            return "BinarySearchTree([], height=-1, size=0)"
        preview: list[str] = []
        for idx, pair in enumerate(self):
            if idx >= _REPR_PREVIEW_LIMIT:
                break
            preview.append(repr(pair))
        items = ", ".join(preview)
        if self._size > _REPR_PREVIEW_LIMIT:
            return f"BinarySearchTree([{items}, ...], height={self.height()}, size={self._size})"
        return f"BinarySearchTree([{items}], height={self.height()}, size={self._size})"

    def _find_node(self, key: K) -> _BSTNode[K, V] | None:
        current = self._root
        while current is not None:
            direction = _compare_keys(key, current.key)
            if direction == -1:
                current = current.left
            elif direction == 1:
                current = current.right
            else:
                return current
        return None


__all__ = ["BinarySearchTree"]
