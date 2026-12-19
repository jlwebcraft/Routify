"""Generic self-balancing AVL Tree implemented manually (zero prebuilt tree libraries).

Intended for future self-balancing stop-name prefix/range indexing. Implemented
purely standalone with zero transport-specific fields or database dependencies.

Height Convention:
    - Empty subtree height: ``-1``
    - Leaf node height:     ``0``
    - Balance factor:       ``height(left) - height(right)`` (always in ``{-1, 0, +1}``)

Key Comparison Policy:
    Keys must be mutually orderable using Python's ``<`` and ``>`` operators.
    Keys are never coerced implicitly; comparing incompatible key types raises
    ``TypeError`` directly from Python's comparison operator. Duplicate keys
    update the existing node's value without increasing tree size.

Time & Space Complexity:
    - ``insert(key, value)``:     O(log n) time
    - ``search(key)``:            O(log n) time
    - ``contains(key)``:          O(log n) time
    - ``delete(key)``:            O(log n) time
    - ``get_min()`` / ``get_max()``: O(log n) time
    - ``in_order_traversal()``:   O(n) time
    - ``pre_order_traversal()``:  O(n) time
    - ``post_order_traversal()``: O(n) time
    - ``__iter__()``:             O(n) time (non-destructive ascending in-order)
    - ``height()``:               O(1) time
    - ``size()`` / ``__len__()``: O(1) time
    - ``is_empty()``:             O(1) time
    - ``clear()``:                O(n) time (explicitly unlinks child pointers)
    - Overall storage space:      O(n)
"""
from __future__ import annotations

from collections.abc import Iterator

_REPR_PREVIEW_LIMIT = 10


class _AVLNode[K, V]:
    """Private AVL tree node storing key, value, height, and child links."""

    __slots__ = ("key", "value", "height", "left", "right")

    def __init__(self, key: K, value: V) -> None:
        self.key: K = key
        self.value: V = value
        self.height: int = 0
        self.left: _AVLNode[K, V] | None = None
        self.right: _AVLNode[K, V] | None = None


class AVLTree[K, V]:
    """Generic self-balancing Binary Search Tree maintaining AVL balance ``[-1, +1]``."""

    __slots__ = ("_root", "_size")

    def __init__(self) -> None:
        self._root: _AVLNode[K, V] | None = None
        self._size: int = 0

    @staticmethod
    def _node_height(node: _AVLNode[K, V] | None) -> int:
        return -1 if node is None else node.height

    @classmethod
    def _update_height(cls, node: _AVLNode[K, V]) -> None:
        left_h = cls._node_height(node.left)
        right_h = cls._node_height(node.right)
        node.height = (left_h if left_h >= right_h else right_h) + 1

    @classmethod
    def _balance_factor(cls, node: _AVLNode[K, V] | None) -> int:
        if node is None:
            return 0
        return cls._node_height(node.left) - cls._node_height(node.right)

    @classmethod
    def _rotate_right(cls, y: _AVLNode[K, V]) -> _AVLNode[K, V]:
        """Single right rotation (LL case)."""
        x = y.left
        assert x is not None
        t2 = x.right
        x.right = y
        y.left = t2
        cls._update_height(y)
        cls._update_height(x)
        return x

    @classmethod
    def _rotate_left(cls, x: _AVLNode[K, V]) -> _AVLNode[K, V]:
        """Single left rotation (RR case)."""
        y = x.right
        assert y is not None
        t2 = y.left
        y.left = x
        x.right = t2
        cls._update_height(x)
        cls._update_height(y)
        return y

    @classmethod
    def _rebalance(cls, node: _AVLNode[K, V]) -> _AVLNode[K, V]:
        cls._update_height(node)
        bf = cls._balance_factor(node)

        # Left-heavy (LL or LR)
        if bf > 1:
            if cls._balance_factor(node.left) < 0:
                assert node.left is not None
                node.left = cls._rotate_left(node.left)
            return cls._rotate_right(node)

        # Right-heavy (RR or RL)
        if bf < -1:
            if cls._balance_factor(node.right) > 0:
                assert node.right is not None
                node.right = cls._rotate_right(node.right)
            return cls._rotate_left(node)

        return node

    @classmethod
    def _min_node(cls, node: _AVLNode[K, V]) -> _AVLNode[K, V]:
        current = node
        while current.left is not None:
            current = current.left
        return current

    @classmethod
    def _max_node(cls, node: _AVLNode[K, V]) -> _AVLNode[K, V]:
        current = node
        while current.right is not None:
            current = current.right
        return current

    def _insert_node(
        self,
        node: _AVLNode[K, V] | None,
        key: K,
        value: V,
    ) -> tuple[_AVLNode[K, V], bool]:
        if node is None:
            return _AVLNode(key, value), True

        if key < node.key:  # type: ignore[operator]
            child, inserted = self._insert_node(node.left, key, value)
            node.left = child
        elif key > node.key:  # type: ignore[operator]
            child, inserted = self._insert_node(node.right, key, value)
            node.right = child
        elif key == node.key:
            node.value = value
            return node, False
        else:
            raise TypeError(f"Keys {key!r} and {node.key!r} are not mutually orderable.")

        return self._rebalance(node), inserted

    def _delete_node(
        self,
        node: _AVLNode[K, V] | None,
        key: K,
    ) -> tuple[_AVLNode[K, V] | None, bool]:
        if node is None:
            return None, False

        if key < node.key:  # type: ignore[operator]
            node.left, deleted = self._delete_node(node.left, key)
        elif key > node.key:  # type: ignore[operator]
            node.right, deleted = self._delete_node(node.right, key)
        elif key == node.key:
            deleted = True
            if node.left is None:
                return node.right, True
            if node.right is None:
                return node.left, True
            # Two children: replace with in-order successor from right subtree
            successor = self._min_node(node.right)
            node.key = successor.key
            node.value = successor.value
            node.right, _ = self._delete_node(node.right, successor.key)
        else:
            raise TypeError(f"Keys {key!r} and {node.key!r} are not mutually orderable.")

        if not deleted:
            return node, False
        return self._rebalance(node), True

    def _find_node(self, key: K) -> _AVLNode[K, V] | None:
        current = self._root
        while current is not None:
            if key < current.key:  # type: ignore[operator]
                current = current.left
            elif key > current.key:  # type: ignore[operator]
                current = current.right
            elif key == current.key:
                return current
            else:
                raise TypeError(f"Keys {key!r} and {current.key!r} are not mutually orderable.")
        return None

    def insert(self, key: K, value: V) -> None:
        """Insert ``(key, value)`` or update ``value`` if ``key`` exists. Complexity: O(log n)."""
        self._root, inserted = self._insert_node(self._root, key, value)
        if inserted:
            self._size += 1

    def search(self, key: K) -> V | None:
        """Return the value associated with ``key``, or ``None`` if absent. Complexity: O(log n)."""
        node = self._find_node(key)
        return None if node is None else node.value

    def contains(self, key: K) -> bool:
        """Return ``True`` if ``key`` exists (even if its value is ``None``). Complexity: O(log n)."""
        return self._find_node(key) is not None

    def delete(self, key: K) -> bool:
        """Delete ``key`` if present and rebalance. Complexity: O(log n)."""
        self._root, deleted = self._delete_node(self._root, key)
        if deleted:
            self._size -= 1
        return deleted

    def get_min(self) -> tuple[K, V]:
        """Return ``(key, value)`` with the smallest key. Complexity: O(log n).

        Raises:
            IndexError: If the tree is empty.
        """
        if self._root is None:
            raise IndexError("Cannot get minimum from an empty AVL tree.")
        node = self._min_node(self._root)
        return (node.key, node.value)

    def get_max(self) -> tuple[K, V]:
        """Return ``(key, value)`` with the largest key. Complexity: O(log n).

        Raises:
            IndexError: If the tree is empty.
        """
        if self._root is None:
            raise IndexError("Cannot get maximum from an empty AVL tree.")
        node = self._max_node(self._root)
        return (node.key, node.value)

    def in_order_traversal(self) -> list[tuple[K, V]]:
        """Return ``[(key, value), ...]`` in ascending key order. Complexity: O(n)."""
        result: list[tuple[K, V]] = []

        def _walk(node: _AVLNode[K, V] | None) -> None:
            if node is None:
                return
            _walk(node.left)
            result.append((node.key, node.value))
            _walk(node.right)

        _walk(self._root)
        return result

    def pre_order_traversal(self) -> list[tuple[K, V]]:
        """Return ``[(key, value), ...]`` in root-left-right order. Complexity: O(n)."""
        result: list[tuple[K, V]] = []

        def _walk(node: _AVLNode[K, V] | None) -> None:
            if node is None:
                return
            result.append((node.key, node.value))
            _walk(node.left)
            _walk(node.right)

        _walk(self._root)
        return result

    def post_order_traversal(self) -> list[tuple[K, V]]:
        """Return ``[(key, value), ...]`` in left-right-root order. Complexity: O(n)."""
        result: list[tuple[K, V]] = []

        def _walk(node: _AVLNode[K, V] | None) -> None:
            if node is None:
                return
            _walk(node.left)
            _walk(node.right)
            result.append((node.key, node.value))

        _walk(self._root)
        return result

    def height(self) -> int:
        """Return tree height (``-1`` if empty, ``0`` for single leaf). Complexity: O(1)."""
        return self._node_height(self._root)

    def size(self) -> int:
        """Return the number of stored key-value entries. Complexity: O(1)."""
        return self._size

    def is_empty(self) -> bool:
        """Return ``True`` when the tree contains zero entries. Complexity: O(1)."""
        return self._root is None

    def clear(self) -> None:
        """Remove all nodes and explicitly unlink child pointers. Complexity: O(n)."""
        if self._root is not None:
            pending: list[_AVLNode[K, V]] = [self._root]
            while pending:
                node = pending.pop()
                if node.left is not None:
                    pending.append(node.left)
                    node.left = None
                if node.right is not None:
                    pending.append(node.right)
                    node.right = None
        self._root = None
        self._size = 0

    def __len__(self) -> int:
        """Return the number of stored key-value entries. Complexity: O(1)."""
        return self._size

    def __iter__(self) -> Iterator[tuple[K, V]]:
        """Yield ``(key, value)`` pairs in ascending key order without mutating tree. Complexity: O(n)."""
        pending: list[_AVLNode[K, V]] = []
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
            return "AVLTree([], height=-1, size=0)"
        preview: list[str] = []
        for idx, pair in enumerate(self):
            if idx >= _REPR_PREVIEW_LIMIT:
                break
            preview.append(repr(pair))
        items = ", ".join(preview)
        if self._size > _REPR_PREVIEW_LIMIT:
            return f"AVLTree([{items}, ...], height={self.height()}, size={self._size})"
        return f"AVLTree([{items}], height={self.height()}, size={self._size})"


__all__ = ["AVLTree"]
