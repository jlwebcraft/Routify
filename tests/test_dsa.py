"""Comprehensive Phase 5 test suite covering all 12 data structures and 3 algorithms (P05-T13).

Validates every exported symbol in ``routify.dsa`` using deterministic standard-library
reference models and per-operation invariant checks (zero external test libraries):
    - Category A: Stack, Queue, PriorityQueue, AVLTree, MinHeap, MaxHeap, HashTable
    - Category B: CircularQueue, SinglyLinkedList, DoublyLinkedList, CircularLinkedList, BinarySearchTree
    - Algorithms: binary_search, merge_sort, quick_sort
"""
from __future__ import annotations

import collections
import random
import sys
import unittest
import weakref
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

import routify.dsa as dsa
from routify.dsa import (
    AVLTree,
    BinarySearchTree,
    CircularLinkedList,
    CircularQueue,
    DoublyLinkedList,
    HashTable,
    MaxHeap,
    MinHeap,
    PriorityQueue,
    Queue,
    SinglyLinkedList,
    Stack,
    binary_search,
    merge_sort,
    quick_sort,
)
from routify.dsa.algorithms import (
    binary_search as direct_binary_search,
    merge_sort as direct_merge_sort,
    quick_sort as direct_quick_sort,
)
from routify.dsa.avl_tree import AVLTree as DirectAVLTree
from routify.dsa.bst import BinarySearchTree as DirectBinarySearchTree
from routify.dsa.circular_linked_list import CircularLinkedList as DirectCircularLinkedList
from routify.dsa.circular_queue import CircularQueue as DirectCircularQueue
from routify.dsa.doubly_linked_list import DoublyLinkedList as DirectDoublyLinkedList
from routify.dsa.hash_table import HashTable as DirectHashTable
from routify.dsa.heaps import MaxHeap as DirectMaxHeap, MinHeap as DirectMinHeap
from routify.dsa.priority_queue import PriorityQueue as DirectPriorityQueue
from routify.dsa.queue import Queue as DirectQueue
from routify.dsa.singly_linked_list import SinglyLinkedList as DirectSinglyLinkedList
from routify.dsa.stack import Stack as DirectStack


class _TaggedKey:
    """Custom comparable object whose equality compares only ``key`` (for stability tests)."""

    def __init__(self, key: int, tag: int) -> None:
        self.key = key
        self.tag = tag

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, _TaggedKey):
            return NotImplemented
        return self.key < other.key

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, _TaggedKey):
            return NotImplemented
        return self.key > other.key

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _TaggedKey):
            return NotImplemented
        return self.key == other.key

    def __repr__(self) -> str:
        return f"_TaggedKey({self.key}, {self.tag})"


class _PartialOrderKey:
    """Custom object where distinct instances are incomparable (<, >, == all False)."""

    def __init__(self, label: str) -> None:
        self.label = label

    def __lt__(self, other: object) -> bool:
        return False

    def __gt__(self, other: object) -> bool:
        return False

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _PartialOrderKey):
            return NotImplemented
        return self.label == other.label


class _CollidingKey:
    """Hashable key forcing deliberate collisions via a shared bucket hash."""

    def __init__(self, name: str, forced_hash: int = 7) -> None:
        self.name = name
        self._forced_hash = forced_hash

    def __hash__(self) -> int:
        return self._forced_hash

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _CollidingKey) and self.name == other.name

    def __repr__(self) -> str:
        return f"_CollidingKey({self.name!r})"


class _FaultyCompareItem:
    """Comparable wrapper that can raise deterministically during heap comparisons."""

    def __init__(self, value: int, should_fail: bool = False) -> None:
        self.value = value
        self.should_fail = should_fail

    def _check(self, other: object) -> int:
        if not isinstance(other, _FaultyCompareItem):
            return NotImplemented  # type: ignore[return-value]
        if self.should_fail or other.should_fail:
            raise RuntimeError("injected comparison failure")
        return other.value

    def __lt__(self, other: object) -> bool:
        other_val = self._check(other)
        if other_val is NotImplemented:
            return NotImplemented
        return self.value < other_val

    def __gt__(self, other: object) -> bool:
        other_val = self._check(other)
        if other_val is NotImplemented:
            return NotImplemented
        return self.value > other_val

    def __le__(self, other: object) -> bool:
        other_val = self._check(other)
        if other_val is NotImplemented:
            return NotImplemented
        return self.value <= other_val

    def __ge__(self, other: object) -> bool:
        other_val = self._check(other)
        if other_val is NotImplemented:
            return NotImplemented
        return self.value >= other_val

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _FaultyCompareItem):
            return NotImplemented
        return self.value == other.value


class _TrackedObj:
    """Weakref-capable object to verify node cleanup releases values."""

    def __init__(self, label: str) -> None:
        self.label = label


def _check_avl_invariants(tc: unittest.TestCase, tree: AVLTree) -> None:
    tc.assertEqual(tree.size(), tree._size)
    tc.assertEqual(len(tree), tree._size)
    tc.assertEqual(tree.is_empty(), tree._size == 0)
    if tree._root is None:
        tc.assertEqual(tree.height(), -1)
        tc.assertEqual(tree._size, 0)
        return

    seen: set[int] = set()
    computed_heights: dict[int, int] = {}
    stack: list[tuple[object, bool, object, object]] = [(tree._root, False, None, None)]
    while stack:
        node, visited, low, high = stack.pop()
        nid = id(node)
        if visited:
            lh = -1 if node.left is None else computed_heights[id(node.left)]
            rh = -1 if node.right is None else computed_heights[id(node.right)]
            tc.assertEqual(node.height, max(lh, rh) + 1)
            tc.assertLessEqual(abs(lh - rh), 1)
            computed_heights[nid] = node.height
            continue
        tc.assertNotIn(nid, seen)
        seen.add(nid)
        if low is not None:
            tc.assertGreater(node.key, low)
        if high is not None:
            tc.assertLess(node.key, high)
        stack.append((node, True, low, high))
        if node.right is not None:
            stack.append((node.right, False, node.key, high))
        if node.left is not None:
            stack.append((node.left, False, low, node.key))
    tc.assertEqual(len(seen), tree._size)
    tc.assertEqual(tree.height(), computed_heights[id(tree._root)])


def _check_bst_invariants(tc: unittest.TestCase, tree: BinarySearchTree) -> None:
    tc.assertEqual(tree.size(), tree._size)
    tc.assertEqual(len(tree), tree._size)
    tc.assertEqual(tree.is_empty(), tree._size == 0)
    if tree._root is None:
        tc.assertEqual(tree.height(), -1)
        tc.assertEqual(tree._size, 0)
        return

    seen: set[int] = set()
    max_depth = 0
    stack: list[tuple[object, object, object, int]] = [(tree._root, None, None, 0)]
    while stack:
        node, low, high, depth = stack.pop()
        nid = id(node)
        tc.assertNotIn(nid, seen)
        seen.add(nid)
        if depth > max_depth:
            max_depth = depth
        if low is not None:
            tc.assertGreater(node.key, low)
        if high is not None:
            tc.assertLess(node.key, high)
        if node.left is not None:
            stack.append((node.left, low, node.key, depth + 1))
        if node.right is not None:
            stack.append((node.right, node.key, high, depth + 1))
    tc.assertEqual(len(seen), tree._size)
    tc.assertEqual(tree.height(), max_depth)


def _check_hash_table_invariants(tc: unittest.TestCase, ht: HashTable) -> None:
    total = 0
    seen: set[int] = set()
    for head in ht._buckets:
        curr = head
        while curr is not None:
            nid = id(curr)
            tc.assertNotIn(nid, seen)
            seen.add(nid)
            total += 1
            curr = curr.next
    tc.assertEqual(total, ht._size)
    tc.assertEqual(ht.size(), ht._size)
    tc.assertEqual(len(ht), ht._size)
    tc.assertAlmostEqual(ht.load_factor(), ht._size / len(ht._buckets))
    tc.assertLessEqual(ht.load_factor(), ht._max_load_factor)


def _check_ring_invariants(tc: unittest.TestCase, cq: CircularQueue) -> None:
    cap = cq._capacity
    tc.assertEqual(len(cq._buffer), cap)
    tc.assertEqual(cq._rear, (cq._front + cq._size) % cap)
    occupied = {(cq._front + offset) % cap for offset in range(cq._size)}
    for i in range(cap):
        if i not in occupied:
            tc.assertIsNone(cq._buffer[i])


def _check_sll_invariants(tc: unittest.TestCase, sll: SinglyLinkedList) -> None:
    if sll._size == 0:
        tc.assertIsNone(sll._head)
        tc.assertIsNone(sll._tail)
        return
    tc.assertIsNone(sll._tail.next)
    seen: set[int] = set()
    curr = sll._head
    last = None
    while curr is not None:
        tc.assertNotIn(id(curr), seen)
        seen.add(id(curr))
        last = curr
        curr = curr.next
    tc.assertEqual(len(seen), sll._size)
    tc.assertIs(last, sll._tail)


def _check_dll_invariants(tc: unittest.TestCase, dll: DoublyLinkedList) -> None:
    if dll._size == 0:
        tc.assertIsNone(dll._head)
        tc.assertIsNone(dll._tail)
        return
    tc.assertIsNone(dll._head.prev)
    tc.assertIsNone(dll._tail.next)
    fwd: list[int] = []
    seen_f: set[int] = set()
    curr = dll._head
    while curr is not None:
        tc.assertNotIn(id(curr), seen_f)
        seen_f.add(id(curr))
        fwd.append(id(curr))
        if curr.next is not None:
            tc.assertIs(curr.next.prev, curr)
        curr = curr.next
    bwd: list[int] = []
    seen_b: set[int] = set()
    curr = dll._tail
    while curr is not None:
        tc.assertNotIn(id(curr), seen_b)
        seen_b.add(id(curr))
        bwd.append(id(curr))
        if curr.prev is not None:
            tc.assertIs(curr.prev.next, curr)
        curr = curr.prev
    tc.assertEqual(len(fwd), dll._size)
    tc.assertEqual(fwd, list(reversed(bwd)))


def _check_cll_invariants(tc: unittest.TestCase, cll: CircularLinkedList) -> None:
    if cll._size == 0:
        tc.assertIsNone(cll._head)
        tc.assertIsNone(cll._tail)
        return
    tc.assertIs(cll._tail.next, cll._head)
    seen: set[int] = set()
    curr = cll._head
    last = None
    for step in range(cll._size + 1):
        tc.assertIsNotNone(curr)
        nid = id(curr)
        if nid in seen:
            tc.assertIs(curr, cll._head)
            tc.assertEqual(step, cll._size)
            break
        seen.add(nid)
        last = curr
        curr = curr.next
    else:
        tc.fail("Circular list exceeded bounded traversal limit")
    tc.assertEqual(len(seen), cll._size)
    tc.assertIs(last, cll._tail)


class TestDSAPackageExports(unittest.TestCase):
    def test_all_15_exports_present_and_identical(self):
        expected = {
            "Stack": DirectStack,
            "Queue": DirectQueue,
            "PriorityQueue": DirectPriorityQueue,
            "AVLTree": DirectAVLTree,
            "MinHeap": DirectMinHeap,
            "MaxHeap": DirectMaxHeap,
            "HashTable": DirectHashTable,
            "CircularQueue": DirectCircularQueue,
            "SinglyLinkedList": DirectSinglyLinkedList,
            "DoublyLinkedList": DirectDoublyLinkedList,
            "CircularLinkedList": DirectCircularLinkedList,
            "BinarySearchTree": DirectBinarySearchTree,
            "binary_search": direct_binary_search,
            "merge_sort": direct_merge_sort,
            "quick_sort": direct_quick_sort,
        }
        self.assertEqual(set(dsa.__all__), set(expected.keys()))
        self.assertEqual(len(dsa.__all__), 15)
        for name, target in expected.items():
            self.assertIs(getattr(dsa, name), target)


class TestStackSuite(unittest.TestCase):
    def test_lifo_none_duplicates_empty_errors_and_repr(self):
        st: Stack[object] = Stack()
        self.assertTrue(st.is_empty())
        self.assertEqual(repr(st), "Stack([])")
        with self.assertRaises(IndexError):
            st.pop()
        with self.assertRaises(IndexError):
            st.peek()

        for val in (None, "a", "a", 42, None):
            st.push(val)
        self.assertEqual(st.size(), 5)
        self.assertEqual(len(st), 5)
        self.assertIsNone(st.peek())
        self.assertEqual(list(st), [None, 42, "a", "a", None])
        self.assertEqual(list(st), [None, 42, "a", "a", None])
        self.assertEqual([st.pop() for _ in range(5)], [None, 42, "a", "a", None])
        self.assertTrue(st.is_empty())

        st.clear()
        for i in range(15):
            st.push(i)
        self.assertIn("...", repr(st))
        self.assertIn("size=15", repr(st))
        st.clear()
        self.assertTrue(st.is_empty())

    def test_deterministic_stress_against_list(self):
        rng = random.Random(501)
        st: Stack[int | None] = Stack()
        ref: list[int | None] = []
        for step in range(2000):
            if rng.random() < 0.55:
                v = None if step % 19 == 0 else step
                st.push(v)
                ref.append(v)
            elif ref:
                self.assertEqual(st.peek(), ref[-1])
                self.assertEqual(st.pop(), ref.pop())
            else:
                with self.assertRaises(IndexError):
                    st.pop()
            self.assertEqual(st.size(), len(ref))
            self.assertEqual(len(st), len(ref))
            if step % 100 == 0:
                self.assertEqual(list(st), list(reversed(ref)))


class TestQueueSuite(unittest.TestCase):
    def test_fifo_depletion_reuse_none_duplicates_and_iteration(self):
        q: Queue[object] = Queue()
        self.assertTrue(q.is_empty())
        with self.assertRaises(IndexError):
            q.dequeue()
        with self.assertRaises(IndexError):
            q.peek()

        for v in (None, "x", "x", 9):
            q.enqueue(v)
        self.assertIsNone(q.peek())
        self.assertEqual(list(q), [None, "x", "x", 9])
        self.assertEqual([q.dequeue() for _ in range(4)], [None, "x", "x", 9])
        self.assertIsNone(q._front)
        self.assertIsNone(q._rear)

        # Reuse after full depletion
        q.enqueue("fresh")
        self.assertEqual(q.peek(), "fresh")
        self.assertIs(q._front, q._rear)
        q.clear()
        self.assertTrue(q.is_empty())

    def test_deterministic_stress_against_deque(self):
        rng = random.Random(502)
        q: Queue[int | None] = Queue()
        ref: collections.deque[int | None] = collections.deque()
        for step in range(2000):
            if rng.random() < 0.55:
                v = None if step % 17 == 0 else step
                q.enqueue(v)
                ref.append(v)
            elif ref:
                self.assertEqual(q.peek(), ref[0])
                self.assertEqual(q.dequeue(), ref.popleft())
            else:
                with self.assertRaises(IndexError):
                    q.dequeue()
            self.assertEqual(q.size(), len(ref))
            if not ref:
                self.assertIsNone(q._front)
                self.assertIsNone(q._rear)
            if step % 100 == 0:
                self.assertEqual(list(q), list(ref))


class TestPriorityQueueSuite(unittest.TestCase):
    def test_priority_fifo_ties_validation_and_mixed_types(self):
        pq: PriorityQueue[object] = PriorityQueue()
        with self.assertRaises(IndexError):
            pq.dequeue()
        with self.assertRaises(IndexError):
            pq.peek()
        with self.assertRaises(IndexError):
            pq.peek_priority()

        # Unorderable payloads and None with FIFO tie-breaking
        p1, p2, p3 = object(), None, object()
        pq.enqueue(p1, 5)
        pq.enqueue(p2, 1)
        pq.enqueue(p3, 5)
        self.assertEqual(pq.peek_priority(), 1)
        self.assertIsNone(pq.dequeue())
        self.assertIs(pq.dequeue(), p1)
        self.assertIs(pq.dequeue(), p3)

        # Validation rejects bool, non-numeric, NaN, Infinity, mixed float/Decimal
        for bad_type in (True, False, "1", None):
            with self.assertRaises(TypeError):
                pq.enqueue("bad", bad_type)  # type: ignore[arg-type]
        for bad_val in (float("nan"), float("inf"), float("-inf"), Decimal("NaN"), Decimal("Infinity")):
            with self.assertRaises(ValueError):
                pq.enqueue("bad", bad_val)

        pq.enqueue("dec", Decimal("2.5"))
        pq.enqueue("int_ok", 1)
        with self.assertRaises(TypeError):
            pq.enqueue("flt_bad", 1.5)
        self.assertEqual(pq.size(), 2)
        pq.clear()
        pq.enqueue("flt_ok", 1.5)
        self.assertEqual(pq.dequeue(), "flt_ok")

    def test_deterministic_stress_and_heap_invariant(self):
        rng = random.Random(503)
        pq: PriorityQueue[int] = PriorityQueue()
        ref: list[tuple[int, int, int]] = []
        seq = 0
        for step in range(2000):
            if rng.random() < 0.55:
                prio = rng.randint(-20, 20)
                pq.enqueue(step, prio)
                ref.append((prio, seq, step))
                seq += 1
            elif ref:
                ref.sort()
                expected_prio, _, expected_item = ref.pop(0)
                self.assertEqual(pq.peek_priority(), expected_prio)
                self.assertEqual(pq.dequeue(), expected_item)
            else:
                with self.assertRaises(IndexError):
                    pq.dequeue()
            self.assertEqual(pq.size(), len(ref))
            # Heap invariant check
            for idx in range(1, len(pq._heap)):
                parent = pq._heap[(idx - 1) // 2]
                child = pq._heap[idx]
                self.assertLessEqual((parent.priority, parent.sequence), (child.priority, child.sequence))


class TestAVLTreeSuite(unittest.TestCase):
    def test_rotations_traversals_validation_and_stress(self):
        # LL, RR, LR, RL rotations
        for seq in ((30, 20, 10), (10, 20, 30), (30, 10, 20), (10, 30, 20)):
            t: AVLTree[int, int] = AVLTree()
            for k in seq:
                t.insert(k, k)
            self.assertEqual(t.height(), 1)
            _check_avl_invariants(self, t)

        # Incomparable / NaN / partial-order rejection
        t_obj: AVLTree[object, str] = AVLTree()
        t_obj.insert(10, "ten")
        for bad in (float("nan"), "ten"):
            with self.assertRaises(TypeError):
                t_obj.insert(bad, "x")
            with self.assertRaises(TypeError):
                t_obj.search(bad)
        pk: AVLTree[_PartialOrderKey, str] = AVLTree()
        pk.insert(_PartialOrderKey("a"), "a")
        with self.assertRaises(TypeError):
            pk.insert(_PartialOrderKey("b"), "b")

        # 2,000-op stress vs dict
        rng = random.Random(504)
        avl: AVLTree[int, int | None] = AVLTree()
        ref: dict[int, int | None] = {}
        for step in range(2000):
            op = rng.random()
            k = rng.randint(0, 150)
            v = None if step % 17 == 0 else step
            if op < 0.50:
                avl.insert(k, v)
                ref[k] = v
            elif op < 0.72:
                self.assertEqual(avl.contains(k), k in ref)
                self.assertEqual(avl.search(k), ref.get(k))
            else:
                deleted = avl.delete(k)
                self.assertEqual(deleted, k in ref)
                ref.pop(k, None)
            self.assertEqual(avl.size(), len(ref))
            if ref:
                self.assertEqual(avl.get_min(), (min(ref), ref[min(ref)]))
                self.assertEqual(avl.get_max(), (max(ref), ref[max(ref)]))
            if step % 20 == 0 or step == 1999:
                self.assertEqual(avl.in_order_traversal(), sorted(ref.items()))
                _check_avl_invariants(self, avl)
        avl.clear()
        self.assertEqual(avl.height(), -1)
        _check_avl_invariants(self, avl)


class TestHeapsSuite(unittest.TestCase):
    def test_validation_and_exception_safety(self):
        for cls in (MinHeap, MaxHeap):
            h = cls()
            with self.assertRaises(TypeError):
                h.insert(None)
            with self.assertRaises(ValueError):
                h.insert(float("nan"))
            with self.assertRaises(ValueError):
                h.insert(Decimal("NaN"))
            h.insert(_PartialOrderKey("a"))
            with self.assertRaises(TypeError):
                h.insert(_PartialOrderKey("b"))
            self.assertEqual(h.size(), 1)

        # Failed comparison during extraction leaves exact storage snapshot untouched
        min_h: MinHeap[_FaultyCompareItem] = MinHeap()
        max_h: MaxHeap[_FaultyCompareItem] = MaxHeap()
        items_min = [_FaultyCompareItem(v) for v in (10, 20, 30, 40, 50)]
        items_max = [_FaultyCompareItem(v) for v in (50, 40, 30, 20, 10)]
        for x in items_min:
            min_h.insert(x)
        for x in items_max:
            max_h.insert(x)
        snap_min = list(min_h._data)
        snap_max = list(max_h._data)
        items_min[1].should_fail = True
        items_max[1].should_fail = True
        with self.assertRaises(RuntimeError):
            min_h.extract_min()
        with self.assertRaises(RuntimeError):
            max_h.extract_max()
        self.assertEqual(min_h._data, snap_min)
        self.assertEqual(max_h._data, snap_max)

    def test_deterministic_stress_min_and_max_heaps(self):
        rng = random.Random(505)
        for is_min in (True, False):
            h = MinHeap() if is_min else MaxHeap()
            r: list[int] = []
            for _ in range(2000):
                if rng.random() < 0.55:
                    v = rng.randint(-100, 100)
                    h.insert(v)
                    r.append(v)
                elif r:
                    r.sort()
                    if is_min:
                        self.assertEqual(h.peek(), r[0])
                        self.assertEqual(h.extract_min(), r.pop(0))
                    else:
                        self.assertEqual(h.peek(), r[-1])
                        self.assertEqual(h.extract_max(), r.pop())
                for i in range(1, len(h._data)):
                    p = h._data[(i - 1) // 2]
                    c = h._data[i]
                    if is_min:
                        self.assertLessEqual(p, c)
                    else:
                        self.assertGreaterEqual(p, c)


class TestHashTableSuite(unittest.TestCase):
    def test_collisions_resizing_unhashable_and_stress(self):
        ht: HashTable[object, object] = HashTable(initial_capacity=2, max_load_factor=0.25)
        with self.assertRaises(TypeError):
            ht.insert(["unhashable"], 1)  # type: ignore[arg-type]
        k1, k2, k3 = _CollidingKey("a"), _CollidingKey("b"), _CollidingKey("c")
        ht.insert(k1, 1)
        ht.insert(k2, 2)
        ht.insert(k3, 3)
        _check_hash_table_invariants(self, ht)
        self.assertEqual(ht.get(k1), 1)
        self.assertEqual(ht.get(k2), 2)
        self.assertEqual(ht.get(k3), 3)
        self.assertIsNone(ht.get(_CollidingKey("missing")))
        ht.delete(k2)
        self.assertFalse(k2 in ht)
        self.assertEqual(ht.get(k3), 3)
        _check_hash_table_invariants(self, ht)

        ht.clear()
        self.assertEqual(len(ht._buckets), 2)
        _check_hash_table_invariants(self, ht)

        rng = random.Random(506)
        ht2: HashTable[int, int | None] = HashTable()
        ref: dict[int, int | None] = {}
        for step in range(2000):
            op = rng.random()
            k = rng.randint(0, 200)
            v = None if step % 23 == 0 else step
            if op < 0.50:
                ht2.insert(k, v)
                ref[k] = v
            elif op < 0.78:
                self.assertEqual(ht2.contains(k), k in ref)
                self.assertEqual(ht2.get(k), ref.get(k))
            else:
                if k in ref:
                    ht2.delete(k)
                    del ref[k]
                else:
                    with self.assertRaises(KeyError):
                        ht2.delete(k)
            if step % 25 == 0 or step == 1999:
                self.assertEqual(dict(ht2.items()), ref)
                self.assertEqual(set(ht2.keys()), set(ref.keys()))
                _check_hash_table_invariants(self, ht2)


class TestCircularQueueSuite(unittest.TestCase):
    def test_wrap_around_overflow_and_stress(self):
        for bad in (True, False, 3.0, "3", None):
            with self.assertRaises(TypeError):
                CircularQueue(bad)  # type: ignore[arg-type]
        for bad in (0, -2):
            with self.assertRaises(ValueError):
                CircularQueue(bad)

        cq: CircularQueue[int | None] = CircularQueue(4)
        for v in (1, 2, 3, 4):
            cq.enqueue(v)
        with self.assertRaises(OverflowError):
            cq.enqueue(5)
        self.assertEqual(cq.dequeue(), 1)
        cq.enqueue(None)
        self.assertEqual(list(cq), [2, 3, 4, None])
        _check_ring_invariants(self, cq)
        cq.clear()
        self.assertTrue(cq.is_empty())

        rng = random.Random(507)
        cap = 13
        cq2: CircularQueue[int | None] = CircularQueue(cap)
        ref: collections.deque[int | None] = collections.deque(maxlen=cap)
        for step in range(2000):
            if rng.random() < 0.55:
                v = None if step % 11 == 0 else step
                if len(ref) == cap:
                    with self.assertRaises(OverflowError):
                        cq2.enqueue(v)
                else:
                    cq2.enqueue(v)
                    ref.append(v)
            elif ref:
                self.assertEqual(cq2.dequeue(), ref.popleft())
            else:
                with self.assertRaises(IndexError):
                    cq2.dequeue()
            self.assertEqual(list(cq2), list(ref))
            _check_ring_invariants(self, cq2)


class TestSinglyLinkedListSuite(unittest.TestCase):
    def test_operations_and_stress(self):
        rng = random.Random(508)
        sll: SinglyLinkedList[int | None] = SinglyLinkedList()
        ref: list[int | None] = []
        for step in range(2000):
            op = rng.random()
            val = None if step % 17 == 0 else rng.randint(0, 35)
            if op < 0.25:
                sll.append(val)
                ref.append(val)
            elif op < 0.45:
                sll.prepend(val)
                ref.insert(0, val)
            elif op < 0.60:
                idx = rng.randint(0, len(ref))
                sll.insert(idx, val)
                ref.insert(idx, val)
            elif op < 0.72 and ref:
                self.assertEqual(sll.pop_front(), ref.pop(0))
            elif op < 0.82 and ref:
                self.assertEqual(sll.pop_back(), ref.pop())
            elif op < 0.90 and ref:
                idx = rng.randrange(len(ref))
                self.assertEqual(sll.delete_at(idx), ref.pop(idx))
            elif op < 0.95:
                if val in ref:
                    sll.delete(val)
                    ref.remove(val)
                else:
                    with self.assertRaises(ValueError):
                        sll.delete(val)
            else:
                sll.reverse()
                ref.reverse()
            self.assertEqual(list(sll), ref)
            _check_sll_invariants(self, sll)
        sll.clear()
        _check_sll_invariants(self, sll)


class TestDoublyLinkedListSuite(unittest.TestCase):
    def test_operations_and_stress(self):
        rng = random.Random(509)
        dll: DoublyLinkedList[int | None] = DoublyLinkedList()
        ref: list[int | None] = []
        for step in range(2000):
            op = rng.random()
            val = None if step % 17 == 0 else rng.randint(0, 35)
            if op < 0.25:
                dll.append(val)
                ref.append(val)
            elif op < 0.45:
                dll.prepend(val)
                ref.insert(0, val)
            elif op < 0.60:
                idx = rng.randint(0, len(ref))
                dll.insert(idx, val)
                ref.insert(idx, val)
            elif op < 0.72 and ref:
                self.assertEqual(dll.pop_front(), ref.pop(0))
            elif op < 0.82 and ref:
                self.assertEqual(dll.pop_back(), ref.pop())
            elif op < 0.90 and ref:
                idx = rng.randrange(len(ref))
                self.assertEqual(dll.get(idx), ref[idx])
                self.assertEqual(dll.delete_at(idx), ref.pop(idx))
            elif op < 0.95:
                if val in ref:
                    dll.delete(val)
                    ref.remove(val)
                else:
                    with self.assertRaises(ValueError):
                        dll.delete(val)
            else:
                dll.reverse()
                ref.reverse()
            self.assertEqual(list(dll), ref)
            self.assertEqual(list(reversed(dll)), list(reversed(ref)))
            _check_dll_invariants(self, dll)
        dll.clear()
        _check_dll_invariants(self, dll)


class TestCircularLinkedListSuite(unittest.TestCase):
    def test_cycle_break_weakref_and_stress(self):
        cll_w: CircularLinkedList[_TrackedObj] = CircularLinkedList()
        objs = [_TrackedObj(str(i)) for i in range(4)]
        refs = [weakref.ref(o) for o in objs]
        for o in objs:
            cll_w.append(o)
        del o, objs
        _check_cll_invariants(self, cll_w)
        cll_w.clear()
        self.assertTrue(all(r() is None for r in refs))
        _check_cll_invariants(self, cll_w)

        rng = random.Random(510)
        cll: CircularLinkedList[int | None] = CircularLinkedList()
        ref: list[int | None] = []
        for step in range(2000):
            op = rng.random()
            val = None if step % 17 == 0 else rng.randint(0, 35)
            if op < 0.25:
                cll.append(val)
                ref.append(val)
            elif op < 0.45:
                cll.prepend(val)
                ref.insert(0, val)
            elif op < 0.60:
                idx = rng.randint(0, len(ref))
                cll.insert(idx, val)
                ref.insert(idx, val)
            elif op < 0.72 and ref:
                self.assertEqual(cll.pop_front(), ref.pop(0))
            elif op < 0.82 and ref:
                self.assertEqual(cll.pop_back(), ref.pop())
            elif op < 0.90 and ref:
                idx = rng.randrange(len(ref))
                self.assertEqual(cll.delete_at(idx), ref.pop(idx))
            elif op < 0.95:
                if val in ref:
                    cll.delete(val)
                    ref.remove(val)
                else:
                    with self.assertRaises(ValueError):
                        cll.delete(val)
            else:
                cll.reverse()
                ref.reverse()
            self.assertEqual(list(cll), ref)
            _check_cll_invariants(self, cll)


class TestBinarySearchTreeSuite(unittest.TestCase):
    def test_deep_skewed_iterative_safety_and_stress(self):
        # 1,200 ascending nodes (> default recursion limit) prove iterative traversal safety
        deep_bst: BinarySearchTree[int, int] = BinarySearchTree()
        for i in range(1200):
            deep_bst.insert(i, i)
        self.assertEqual(deep_bst.height(), 1199)
        self.assertEqual(len(deep_bst.in_order_traversal()), 1200)
        self.assertEqual(len(deep_bst.pre_order_traversal()), 1200)
        self.assertEqual(len(deep_bst.post_order_traversal()), 1200)
        deep_bst.clear()
        self.assertEqual(deep_bst.height(), -1)

        # 2,000-op deterministic stress vs dict
        rng = random.Random(511)
        bst: BinarySearchTree[int, int | None] = BinarySearchTree()
        ref: dict[int, int | None] = {}
        for step in range(2000):
            op = rng.random()
            k = rng.randint(0, 120)
            v = None if step % 17 == 0 else step
            if op < 0.50:
                bst.insert(k, v)
                ref[k] = v
            elif op < 0.72:
                self.assertEqual(bst.contains(k), k in ref)
                self.assertEqual(bst.search(k), ref.get(k))
            else:
                if k in ref:
                    bst.delete(k)
                    del ref[k]
                else:
                    with self.assertRaises(KeyError):
                        bst.delete(k)
            if step % 20 == 0 or step == 1999:
                self.assertEqual(bst.in_order_traversal(), sorted(ref.items()))
                _check_bst_invariants(self, bst)


class TestBinarySearchSuite(unittest.TestCase):
    def test_positions_duplicates_types_and_errors(self):
        self.assertEqual(binary_search([], 1), -1)
        self.assertEqual(binary_search([5], 5), 0)
        self.assertEqual(binary_search([5], 2), -1)
        nums = [-20, -5, 0, 3, 7, 14, 28, 99]
        snapshot = list(nums)
        self.assertEqual(binary_search(nums, -20), 0)
        self.assertEqual(binary_search(nums, 7), 4)
        self.assertEqual(binary_search(nums, 99), 7)
        self.assertEqual(binary_search(nums, -999), -1)
        self.assertEqual(binary_search(nums, 4), -1)
        self.assertEqual(binary_search(nums, 999), -1)
        self.assertEqual(nums, snapshot)

        dups = [1, 2, 2, 2, 2, 9]
        idx = binary_search(dups, 2)
        self.assertEqual(dups[idx], 2)
        self.assertEqual(binary_search(["alpha", "beta", "gamma"], "beta"), 1)
        tagged = [_TaggedKey(k, i) for i, k in enumerate((1, 4, 7, 10))]
        self.assertEqual(binary_search(tagged, _TaggedKey(7, 99)), 2)

        with self.assertRaises(TypeError):
            binary_search([1, 2, 3], "2")
        with self.assertRaises(TypeError):
            binary_search([1.0, 2.0, 3.0], float("nan"))
        with self.assertRaises(TypeError):
            binary_search([_PartialOrderKey("a")], _PartialOrderKey("b"))


class TestMergeSortSuite(unittest.TestCase):
    def test_stability_edge_cases_errors_and_large_inputs(self):
        for case in (
            [],
            [1],
            [2, 1],
            [-9, 4, -9, 0, 12, -1],
            [5, 5, 5, 5],
            ["delta", "alpha", "charlie", "alpha"],
        ):
            orig = list(case)
            self.assertEqual(merge_sort(case), sorted(case))
            self.assertEqual(case, orig)

        self.assertEqual(merge_sort(x for x in (4, 1, 3, 2)), [1, 2, 3, 4])

        # Stability check against Timsort
        rng = random.Random(512)
        items = [_TaggedKey(rng.randint(0, 8), i) for i in range(300)]
        m_res = merge_sort(items)
        expected = sorted(items)
        self.assertEqual([(x.key, x.tag) for x in m_res], [(x.key, x.tag) for x in expected])

        # Incomparable / NaN / partial-order rejection
        for bad in ([1, "a"], [1.0, float("nan")], [float("nan"), float("nan")], [_PartialOrderKey("a"), _PartialOrderKey("b")]):
            with self.assertRaises(TypeError):
                merge_sort(bad)

        # Large deterministic sorted, reverse-sorted, and random (> recursion limit)
        asc = list(range(2500))
        desc = list(range(2499, -1, -1))
        rand = [rng.randint(-500, 500) for _ in range(2500)]
        self.assertEqual(merge_sort(asc), asc)
        self.assertEqual(merge_sort(desc), asc)
        self.assertEqual(merge_sort(rand), sorted(rand))


class TestQuickSortSuite(unittest.TestCase):
    def test_edge_cases_duplicates_adversarial_and_large_inputs(self):
        for case in (
            [],
            [1],
            [2, 1],
            [-9, 4, -9, 0, 12, -1],
            [7] * 50,
            ["delta", "alpha", "charlie", "alpha"],
        ):
            orig = list(case)
            self.assertEqual(quick_sort(case), sorted(case))
            self.assertEqual(case, orig)

        self.assertEqual(quick_sort(x for x in (4, 1, 3, 2)), [1, 2, 3, 4])

        # Custom comparable (keys match sorted order; stability NOT asserted)
        rng = random.Random(513)
        items = [_TaggedKey(rng.randint(0, 8), i) for i in range(300)]
        self.assertEqual([x.key for x in quick_sort(items)], [x.key for x in sorted(items)])

        # Incomparable / NaN / partial-order rejection
        for bad in ([1, "a"], [1.0, float("nan")], [float("nan"), float("nan")], [_PartialOrderKey("a"), _PartialOrderKey("b")]):
            with self.assertRaises(TypeError):
                quick_sort(bad)

        # Large sorted, reverse-sorted, duplicate-heavy, random, and median-of-three killer pattern
        asc = list(range(2500))
        desc = list(range(2499, -1, -1))
        dups = [rng.randint(0, 5) for _ in range(2500)]
        rand = [rng.randint(-500, 500) for _ in range(2500)]
        # Organ-pipe pattern (common pivot stressor)
        organ = list(range(1250)) + list(range(1249, -1, -1))
        self.assertEqual(quick_sort(asc), asc)
        self.assertEqual(quick_sort(desc), asc)
        self.assertEqual(quick_sort(dups), sorted(dups))
        self.assertEqual(quick_sort(rand), sorted(rand))
        self.assertEqual(quick_sort(organ), sorted(organ))


if __name__ == "__main__":
    unittest.main()
