"""Generic HashTable implemented manually with separate chaining and dynamic resizing.

Intended for future Routify integrations (kept generic and standalone here):
    - Stop-ID to stop-record lookup.
    - Route-ID to route metadata lookup.
    - Fast deduplication and indexing of transport records.

Collision Resolution & Storage:
    - Manually managed bucket array (``list[_HashNode[K, V] | None]``).
    - Separate chaining via private singly linked ``_HashNode[K, V]`` nodes.
    - Zero ``dict``, ``defaultdict``, ``Counter``, ``OrderedDict``, or third-party
      hash-table wrappers used as storage.
    - Built-in ``hash(key)`` is used solely to obtain hash integers; bucket
      indexing (``key_hash % capacity``), chaining, equality checks, and dynamic
      resizing (doubling capacity when load factor would exceed threshold) are
      implemented manually.

Key Stability Policy:
    Keys must be hashable and remain hash-stable (immutable hash and equality)
    while stored in the table. Mutating a stored key's hash invalidates its
    bucket placement.

Average-Case Time Complexity (Worst-Case O(n) under heavy collisions):
    - ``insert(key, value)``:   O(1) average (amortized across O(n) resize)
    - ``get(key, default)``:    O(1) average
    - ``search(key)``:          O(1) average
    - ``delete(key)``:          O(1) average
    - ``contains(key)``:        O(1) average
    - ``__contains__(key)``:    O(1) average
    - ``keys()``:               O(n + capacity)
    - ``values()``:             O(n + capacity)
    - ``items()``:              O(n + capacity)
    - ``__iter__()``:           O(n + capacity)
    - ``load_factor()``:        O(1)
    - ``size()`` / ``__len__``: O(1)
    - ``is_empty()``:           O(1)
    - ``resize`` (internal):    O(n + new_capacity)
    - ``clear()``:              O(n + capacity)
    - Storage complexity:       O(n + capacity)
"""
from __future__ import annotations

import math
from collections.abc import Iterator

DEFAULT_INITIAL_CAPACITY = 8
DEFAULT_MAX_LOAD_FACTOR = 0.75
_REPR_PREVIEW_LIMIT = 10


def _validate_initial_capacity(initial_capacity: object) -> int:
    if isinstance(initial_capacity, bool) or not isinstance(initial_capacity, int):
        raise TypeError("initial_capacity must be a positive integer.")
    if initial_capacity < 1:
        raise ValueError("initial_capacity must be at least 1.")
    return initial_capacity


def _validate_max_load_factor(max_load_factor: object) -> float:
    if isinstance(max_load_factor, bool) or not isinstance(max_load_factor, (int, float)):
        raise TypeError("max_load_factor must be a positive finite number.")
    value = float(max_load_factor)
    if math.isnan(value) or math.isinf(value) or value <= 0.0:
        raise ValueError("max_load_factor must be a positive finite number.")
    return value


class _HashNode[K, V]:
    """Private singly linked bucket-chain node holding one key-value pair."""

    __slots__ = ("key", "value", "next")

    def __init__(self, key: K, value: V, next_node: _HashNode[K, V] | None = None) -> None:
        self.key: K = key
        self.value: V = value
        self.next: _HashNode[K, V] | None = next_node


class HashTable[K, V]:
    """Generic hash table using manual separate chaining and dynamic doubling resize."""

    __slots__ = ("_initial_capacity", "_max_load_factor", "_buckets", "_size")

    def __init__(
        self,
        initial_capacity: int = DEFAULT_INITIAL_CAPACITY,
        max_load_factor: float = DEFAULT_MAX_LOAD_FACTOR,
    ) -> None:
        self._initial_capacity: int = _validate_initial_capacity(initial_capacity)
        self._max_load_factor: float = _validate_max_load_factor(max_load_factor)
        self._buckets: list[_HashNode[K, V] | None] = [None] * self._initial_capacity
        self._size: int = 0

    @staticmethod
    def _compute_hash(key: object) -> int:
        # Built-in hash() rejects unhashable types (list, dict, set) with TypeError.
        return hash(key)

    @staticmethod
    def _bucket_index(key_hash: int, capacity: int) -> int:
        # Python modulo always yields a non-negative index in [0, capacity - 1].
        return key_hash % capacity

    def _find_node(self, key: K, key_hash: int) -> _HashNode[K, V] | None:
        idx = self._bucket_index(key_hash, len(self._buckets))
        current = self._buckets[idx]
        while current is not None:
            if current.key == key:
                return current
            current = current.next
        return None

    def _resize(self, new_capacity: int) -> None:
        """Build a fresh rehashed bucket array and swap only after full success."""
        entries: list[tuple[K, V]] = []
        for head in self._buckets:
            current = head
            while current is not None:
                entries.append((current.key, current.value))
                current = current.next

        new_buckets: list[_HashNode[K, V] | None] = [None] * new_capacity
        for key, value in entries:
            idx = self._bucket_index(self._compute_hash(key), new_capacity)
            new_buckets[idx] = _HashNode(key, value, new_buckets[idx])

        # Atomic replacement after all hashes/allocations succeed
        self._buckets = new_buckets

    def insert(self, key: K, value: V) -> None:
        """Insert a new pair or update an existing key's value. Average: O(1)."""
        key_hash = self._compute_hash(key)
        existing = self._find_node(key, key_hash)
        if existing is not None:
            existing.value = value
            return

        new_capacity = len(self._buckets)
        while (self._size + 1) / new_capacity > self._max_load_factor:
            new_capacity *= 2
        if new_capacity != len(self._buckets):
            self._resize(new_capacity)

        idx = self._bucket_index(key_hash, len(self._buckets))
        self._buckets[idx] = _HashNode(key, value, self._buckets[idx])
        self._size += 1

    def get(self, key: K, default: V | None = None) -> V | None:
        """Return the value stored for ``key``, or ``default`` if absent. Average: O(1)."""
        key_hash = self._compute_hash(key)
        node = self._find_node(key, key_hash)
        return default if node is None else node.value

    def search(self, key: K) -> bool:
        """Return ``True`` if ``key`` exists in the table. Average: O(1)."""
        key_hash = self._compute_hash(key)
        return self._find_node(key, key_hash) is not None

    def contains(self, key: K) -> bool:
        """Return ``True`` if ``key`` exists in the table. Average: O(1)."""
        return self.search(key)

    def delete(self, key: K) -> None:
        """Remove ``key`` from the table. Average: O(1).

        Raises:
            KeyError: If ``key`` is not present in the table.
        """
        key_hash = self._compute_hash(key)
        idx = self._bucket_index(key_hash, len(self._buckets))
        prev: _HashNode[K, V] | None = None
        current = self._buckets[idx]

        while current is not None:
            if current.key == key:
                if prev is None:
                    self._buckets[idx] = current.next
                else:
                    prev.next = current.next
                current.next = None
                self._size -= 1
                return
            prev = current
            current = current.next

        raise KeyError(key)

    def keys(self) -> list[K]:
        """Return a list of all stored keys. Complexity: O(n + capacity)."""
        result: list[K] = []
        for head in self._buckets:
            current = head
            while current is not None:
                result.append(current.key)
                current = current.next
        return result

    def values(self) -> list[V]:
        """Return a list of all stored values. Complexity: O(n + capacity)."""
        result: list[V] = []
        for head in self._buckets:
            current = head
            while current is not None:
                result.append(current.value)
                current = current.next
        return result

    def items(self) -> list[tuple[K, V]]:
        """Return a list of all stored ``(key, value)`` pairs. Complexity: O(n + capacity)."""
        result: list[tuple[K, V]] = []
        for head in self._buckets:
            current = head
            while current is not None:
                result.append((current.key, current.value))
                current = current.next
        return result

    def load_factor(self) -> float:
        """Return current ``size / bucket_count``. Complexity: O(1)."""
        return self._size / len(self._buckets)

    def size(self) -> int:
        """Return the number of stored entries. Complexity: O(1)."""
        return self._size

    def is_empty(self) -> bool:
        """Return ``True`` when the table contains zero entries. Complexity: O(1)."""
        return self._size == 0

    def clear(self) -> None:
        """Remove all entries, unlink nodes, and reset to initial capacity. O(n + capacity)."""
        for head in self._buckets:
            current = head
            while current is not None:
                nxt = current.next
                current.next = None
                current = nxt
        self._buckets = [None] * self._initial_capacity
        self._size = 0

    def __len__(self) -> int:
        """Return the number of stored entries. Complexity: O(1)."""
        return self._size

    def __contains__(self, key: object) -> bool:
        """Support ``key in table`` syntax. Average: O(1)."""
        return self.search(key)  # type: ignore[arg-type]

    def __iter__(self) -> Iterator[K]:
        """Yield stored keys non-destructively. Complexity: O(n + capacity)."""
        for head in self._buckets:
            current = head
            while current is not None:
                yield current.key
                current = current.next

    def __repr__(self) -> str:
        """Return a concise representation capped for large tables."""
        capacity = len(self._buckets)
        if self._size == 0:
            return f"HashTable({{}}, capacity={capacity})"
        preview: list[str] = []
        count = 0
        for head in self._buckets:
            current = head
            while current is not None and count < _REPR_PREVIEW_LIMIT:
                preview.append(f"{current.key!r}: {current.value!r}")
                current = current.next
                count += 1
            if count >= _REPR_PREVIEW_LIMIT:
                break
        pairs = ", ".join(preview)
        if self._size > _REPR_PREVIEW_LIMIT:
            return f"HashTable({{{pairs}, ...}}, size={self._size}, capacity={capacity})"
        return f"HashTable({{{pairs}}}, size={self._size}, capacity={capacity})"


__all__ = ["DEFAULT_INITIAL_CAPACITY", "DEFAULT_MAX_LOAD_FACTOR", "HashTable"]
