"""Focused unit, collision, resizing, exception-safety, and stress tests for P05-T06 HashTable."""
from __future__ import annotations

import random
import sys
import unittest
import weakref
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from routify.dsa import (
    AVLTree,
    HashTable,
    MaxHeap,
    MinHeap,
    PriorityQueue,
    Queue,
    Stack,
)
from routify.dsa.hash_table import (
    DEFAULT_INITIAL_CAPACITY,
    DEFAULT_MAX_LOAD_FACTOR,
    HashTable as DirectHashTable,
)


class _CollidingKey:
    """Custom hashable key with controlled hash value (supports negative hashes)."""

    def __init__(self, name: str, forced_hash: int) -> None:
        self.name = name
        self._hash = forced_hash

    def __hash__(self) -> int:
        return self._hash

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _CollidingKey):
            return NotImplemented
        return self.name == other.name


class _FaultyKey:
    """Custom key whose __hash__ or __eq__ can raise deterministically."""

    def __init__(self, key_id: str, forced_hash: int, state: dict[str, bool]) -> None:
        self.key_id = key_id
        self._hash = forced_hash
        self._state = state

    def __hash__(self) -> int:
        if self._state["fail_hash"]:
            raise RuntimeError("deliberate hash failure")
        return self._hash

    def __eq__(self, other: object) -> bool:
        if self._state["fail_eq"]:
            raise RuntimeError("deliberate eq failure")
        if not isinstance(other, _FaultyKey):
            return NotImplemented
        return self.key_id == other.key_id


class _TrackedValue:
    """Weakref-capable object to confirm clear() releases references."""


def _assert_table_invariants(tc: unittest.TestCase, ht: HashTable) -> None:
    """Verify bucket-chain count matches size() and every key hashes into its bucket."""
    capacity = len(ht._buckets)
    count = 0
    for idx, head in enumerate(ht._buckets):
        current = head
        while current is not None:
            tc.assertEqual(hash(current.key) % capacity, idx, "Key in wrong bucket!")
            count += 1
            current = current.next
    tc.assertEqual(count, ht.size())
    tc.assertEqual(count, len(ht))
    tc.assertAlmostEqual(ht.load_factor(), count / capacity)


class TestHashTableBasic(unittest.TestCase):
    def test_imports_defaults_and_empty_table(self):
        self.assertIs(HashTable, DirectHashTable)
        self.assertTrue(all(x is not None for x in (Stack, Queue, PriorityQueue, AVLTree, MinHeap, MaxHeap)))

        ht: HashTable[str, int] = HashTable()
        self.assertTrue(ht.is_empty())
        self.assertEqual(ht.size(), 0)
        self.assertEqual(len(ht), 0)
        self.assertEqual(len(ht._buckets), DEFAULT_INITIAL_CAPACITY)
        self.assertEqual(ht.load_factor(), 0.0)
        self.assertIsNone(ht.get("missing"))
        self.assertEqual(ht.get("missing", -1), -1)
        self.assertFalse(ht.search("missing"))
        self.assertFalse(ht.contains("missing"))
        self.assertNotIn("missing", ht)
        self.assertEqual(ht.keys(), [])
        self.assertEqual(ht.values(), [])
        self.assertEqual(ht.items(), [])
        self.assertEqual(list(ht), [])
        self.assertEqual(repr(ht), "HashTable({}, capacity=8)")
        with self.assertRaises(KeyError):
            ht.delete("missing")
        _assert_table_invariants(self, ht)

    def test_invalid_constructor_parameters(self):
        for bad_cap in (0, -4):
            with self.assertRaises(ValueError):
                HashTable(initial_capacity=bad_cap)
        for bad_cap_t in (True, False, 8.0, "8"):
            with self.assertRaises(TypeError):
                HashTable(initial_capacity=bad_cap_t)  # type: ignore[arg-type]
        for bad_lf in (0.0, -0.5, float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(ValueError):
                HashTable(max_load_factor=bad_lf)
        for bad_lf_t in (True, False, "0.75"):
            with self.assertRaises(TypeError):
                HashTable(max_load_factor=bad_lf_t)  # type: ignore[arg-type]

    def test_insert_get_update_delete_and_none_values_keys(self):
        ht: HashTable[object, object] = HashTable()
        ht.insert("stop_1", "Lal Darwaja")
        ht.insert(None, "null_key_value")
        ht.insert("explicit_none", None)
        ht.insert((1, 2), "tuple_value")
        ht.insert(42, "int_value")

        self.assertEqual(ht.size(), 5)
        self.assertFalse(ht.is_empty())
        self.assertEqual(ht.get("stop_1"), "Lal Darwaja")
        self.assertEqual(ht.get(None), "null_key_value")
        self.assertIsNone(ht.get("explicit_none", "fallback"))
        self.assertTrue(ht.contains("explicit_none"))
        self.assertIn((1, 2), ht)
        self.assertEqual(ht.get(42), "int_value")

        # Update existing key does not change size
        ht.insert("stop_1", "Lal Darwaja Terminal")
        self.assertEqual(ht.size(), 5)
        self.assertEqual(ht.get("stop_1"), "Lal Darwaja Terminal")

        # Delete existing & verify missing raises KeyError
        ht.delete("stop_1")
        self.assertEqual(ht.size(), 4)
        self.assertFalse(ht.contains("stop_1"))
        with self.assertRaises(KeyError):
            ht.delete("stop_1")
        _assert_table_invariants(self, ht)

    def test_clear_resets_capacity_and_releases_references(self):
        ht: HashTable[str, _TrackedValue] = HashTable(initial_capacity=4, max_load_factor=0.75)
        obj = _TrackedValue()
        ref = weakref.ref(obj)
        ht.insert("tracked", obj)
        del obj
        for i in range(6):
            ht.insert(f"k{i}", _TrackedValue())
        self.assertGreater(len(ht._buckets), 4)

        ht.clear()
        self.assertTrue(ht.is_empty())
        self.assertEqual(ht.size(), 0)
        self.assertEqual(len(ht._buckets), 4)
        self.assertIsNone(ref())
        ht.insert("reused", _TrackedValue())
        self.assertEqual(ht.size(), 1)
        _assert_table_invariants(self, ht)

    def test_unhashable_keys_rejected(self):
        ht: HashTable[object, int] = HashTable()
        for bad_key in ([1, 2], {"a": 1}, {1, 2}):
            with self.assertRaises(TypeError):
                ht.insert(bad_key, 1)
            with self.assertRaises(TypeError):
                ht.get(bad_key)
            with self.assertRaises(TypeError):
                ht.search(bad_key)
            with self.assertRaises(TypeError):
                ht.delete(bad_key)
        self.assertTrue(ht.is_empty())


class TestHashTableCollisionsAndResizing(unittest.TestCase):
    def test_separate_chaining_head_middle_tail_and_negative_hashes(self):
        ht: HashTable[_CollidingKey, int] = HashTable(initial_capacity=8, max_load_factor=2.0)
        # All 4 keys share the exact same negative hash -> same bucket chain
        k1 = _CollidingKey("k1", -13)
        k2 = _CollidingKey("k2", -13)
        k3 = _CollidingKey("k3", -13)
        k4 = _CollidingKey("k4", -13)
        other = _CollidingKey("other", -7)

        for k, v in ((k1, 1), (k2, 2), (k3, 3), (k4, 4), (other, 99)):
            ht.insert(k, v)
        # Separate chaining inserts at head, so chain order is k4 -> k3 -> k2 -> k1
        _assert_table_invariants(self, ht)

        # Lookup & update inside chain using distinct equal key object
        k2_dup = _CollidingKey("k2", -13)
        self.assertEqual(ht.get(k2_dup), 2)
        ht.insert(k2_dup, 200)
        self.assertEqual(ht.get(k2), 200)
        self.assertEqual(ht.size(), 5)

        # Delete head (k4)
        ht.delete(k4)
        self.assertFalse(ht.contains(k4))
        self.assertEqual(ht.get(k3), 3)
        # Delete middle (k2)
        ht.delete(k2)
        self.assertFalse(ht.contains(k2))
        self.assertEqual(ht.get(k1), 1)
        self.assertEqual(ht.get(k3), 3)
        # Delete tail (k1)
        ht.delete(k1)
        self.assertFalse(ht.contains(k1))
        self.assertEqual(ht.get(k3), 3)
        self.assertEqual(ht.get(other), 99)
        self.assertEqual(ht.size(), 2)
        _assert_table_invariants(self, ht)

    def test_dynamic_resizing_threshold_and_no_resize_on_update(self):
        ht: HashTable[str, int] = HashTable(initial_capacity=8, max_load_factor=DEFAULT_MAX_LOAD_FACTOR)
        # 6 / 8 == 0.75 <= 0.75 -> no resize yet
        for i in range(6):
            ht.insert(f"key_{i}", i)
        self.assertEqual(len(ht._buckets), 8)
        self.assertAlmostEqual(ht.load_factor(), 0.75)

        # Updating existing key MUST NOT trigger resize
        ht.insert("key_0", 999)
        self.assertEqual(len(ht._buckets), 8)
        self.assertEqual(ht.size(), 6)
        self.assertEqual(ht.get("key_0"), 999)

        # 7th unique key -> 7 / 8 = 0.875 > 0.75 -> doubles to 16
        ht.insert("key_6", 6)
        self.assertEqual(len(ht._buckets), 16)
        self.assertEqual(ht.size(), 7)
        for i in range(1, 7):
            self.assertEqual(ht.get(f"key_{i}"), i)
        self.assertEqual(ht.get("key_0"), 999)
        _assert_table_invariants(self, ht)

    def test_small_max_load_factor_doubles_until_satisfied(self):
        # Case 1: initial_capacity=1, max_load_factor=0.1 -> capacity must jump to 16
        ht1: HashTable[str, int] = HashTable(initial_capacity=1, max_load_factor=0.1)
        ht1.insert("A", 1)
        self.assertEqual(len(ht1._buckets), 16)
        self.assertEqual(ht1.size(), 1)
        self.assertLessEqual(ht1.load_factor(), 0.1)
        self.assertEqual(ht1.get("A"), 1)
        _assert_table_invariants(self, ht1)

        # Updating existing key with small max_load_factor must not resize
        ht1.insert("A", 42)
        self.assertEqual(len(ht1._buckets), 16)
        self.assertEqual(ht1.size(), 1)
        self.assertEqual(ht1.get("A"), 42)

        # Case 2: initial_capacity=2, max_load_factor=0.2 across multiple distinct keys
        ht2: HashTable[str, int] = HashTable(initial_capacity=2, max_load_factor=0.2)
        for i in range(10):
            ht2.insert(f"k_{i}", i * 10)
            self.assertLessEqual(ht2.load_factor(), 0.2)
            _assert_table_invariants(self, ht2)

        cap_before_update = len(ht2._buckets)
        ht2.insert("k_0", -1)
        self.assertEqual(len(ht2._buckets), cap_before_update)
        self.assertEqual(ht2.size(), 10)
        self.assertEqual(ht2.get("k_0"), -1)
        for i in range(1, 10):
            self.assertEqual(ht2.get(f"k_{i}"), i * 10)
        _assert_table_invariants(self, ht2)


class TestHashTableExceptionSafetyAndStress(unittest.TestCase):
    def test_hash_and_eq_failures_preserve_table_state(self):
        state = {"fail_hash": False, "fail_eq": False}
        ht: HashTable[_FaultyKey, str] = HashTable(initial_capacity=8, max_load_factor=0.75)
        k1 = _FaultyKey("a", 1, state)
        k2 = _FaultyKey("b", 1, state)  # same bucket as k1
        ht.insert(k1, "alpha")

        # __hash__ fails during insert/get/delete
        state["fail_hash"] = True
        for op in (lambda: ht.insert(k2, "beta"), lambda: ht.get(k2), lambda: ht.delete(k2)):
            with self.assertRaises(RuntimeError):
                op()
        state["fail_hash"] = False
        self.assertEqual(ht.size(), 1)
        self.assertEqual(ht.get(k1), "alpha")
        _assert_table_invariants(self, ht)

        # __eq__ fails during collision lookup/update/delete
        state["fail_eq"] = True
        for op in (lambda: ht.insert(k2, "beta"), lambda: ht.get(k2), lambda: ht.delete(k2)):
            with self.assertRaises(RuntimeError):
                op()
        state["fail_eq"] = False
        self.assertEqual(ht.size(), 1)
        self.assertEqual(ht.get(k1), "alpha")
        _assert_table_invariants(self, ht)

    def test_resize_hash_failure_leaves_original_table_intact(self):
        state = {"fail_hash": False, "fail_eq": False}
        ht: HashTable[_FaultyKey | str, str] = HashTable(initial_capacity=4, max_load_factor=0.5)
        # Capacity 4, max_lf 0.5 -> holds 2 entries without resizing
        stored = _FaultyKey("stored", 2, state)
        ht.insert(stored, "keep_me")
        ht.insert("second", "also_keep")
        self.assertEqual(len(ht._buckets), 4)
        self.assertEqual(ht.size(), 2)

        # Insert "third" (valid hash) triggers resize; fail __hash__ on rehashing "stored"
        state["fail_hash"] = True
        with self.assertRaises(RuntimeError):
            ht.insert("third", "should_not_appear")

        state["fail_hash"] = False
        self.assertEqual(len(ht._buckets), 4)
        self.assertEqual(ht.size(), 2)
        self.assertEqual(ht.get(stored), "keep_me")
        self.assertEqual(ht.get("second"), "also_keep")
        self.assertFalse(ht.contains("third"))
        _assert_table_invariants(self, ht)

    def test_deterministic_stress_against_dict_reference(self):
        rng = random.Random(20261219)
        ht: HashTable[str, int] = HashTable()
        ref: dict[str, int] = {}

        for step in range(1, 1501):
            key = f"k_{rng.randint(0, 180)}"
            op = rng.random()
            if op < 0.55:
                val = step
                ht.insert(key, val)
                ref[key] = val
            elif op < 0.80:
                self.assertEqual(ht.get(key, -1), ref.get(key, -1))
                self.assertEqual(key in ht, key in ref)
            else:
                if key in ref:
                    ht.delete(key)
                    del ref[key]
                else:
                    with self.assertRaises(KeyError):
                        ht.delete(key)

            self.assertEqual(len(ht), len(ref))
            if step % 150 == 0:
                _assert_table_invariants(self, ht)

        self.assertEqual(set(ht.keys()), set(ref.keys()))
        self.assertEqual(set(ht.items()), set(ref.items()))
        self.assertEqual(sorted(ht.values()), sorted(ref.values()))
        self.assertEqual(set(iter(ht)), set(ref.keys()))
        if len(ht) > 10:
            self.assertIn("...", repr(ht))
            self.assertIn(f"size={len(ref)}", repr(ht))
        _assert_table_invariants(self, ht)


if __name__ == "__main__":
    unittest.main()
