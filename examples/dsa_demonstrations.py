"""Standalone deterministic educational demonstrations of all 12 DSA structures and 3 algorithms.

Run from repository root:
    python examples/dsa_demonstrations.py

Uses only Python's standard library and ``routify.dsa``. No PostgreSQL connection,
no transport datasets, and no fabricated Ahmedabad stops, routes, or fares.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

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


class _TaggedValue:
    """Small comparable item carrying a tag to illustrate sort stability."""

    def __init__(self, key: int, tag: str) -> None:
        self.key = key
        self.tag = tag

    def __lt__(self, other: object) -> bool:
        if not isinstance(other, _TaggedValue):
            return NotImplemented
        return self.key < other.key

    def __gt__(self, other: object) -> bool:
        if not isinstance(other, _TaggedValue):
            return NotImplemented
        return self.key > other.key

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, _TaggedValue):
            return NotImplemented
        return self.key == other.key

    def __repr__(self) -> str:
        return f"({self.key}, {self.tag!r})"


def _section(title: str, note: str) -> None:
    print(f"\n=== {title} ===")
    print(note)


def main() -> None:
    _section("1. Stack (Category A — Planned Engine: backtracking/undo)", "LIFO node chain.")
    st: Stack[str] = Stack()
    for step in ("A", "B", "C"):
        st.push(step)
    print(f"After pushing A, B, C: {st} | pop -> {st.pop()} | peek -> {st.peek()}")

    _section("2. Queue (Category A — Planned Engine: BFS reachability)", "FIFO node chain.")
    q: Queue[str] = Queue()
    for item in ("first", "second", "third"):
        q.enqueue(item)
    print(f"After enqueuing 3 items: {q} | dequeue -> {q.dequeue()} | peek -> {q.peek()}")

    _section(
        "3. PriorityQueue (Category A — Planned Engine: weighted search)",
        "Min-priority binary heap with deterministic FIFO tie-breaking.",
    )
    pq: PriorityQueue[str] = PriorityQueue()
    pq.enqueue("task-A (prio 5)", 5)
    pq.enqueue("task-B (prio 1)", 1)
    pq.enqueue("task-C (prio 5)", 5)
    print("Dequeue order:", [pq.dequeue() for _ in range(pq.size())])

    _section(
        "4. AVLTree vs 12. BinarySearchTree (Height Comparison)",
        "Same ascending keys 1..31 inserted into both trees.",
    )
    keys = list(range(1, 32))
    avl: AVLTree[int, int] = AVLTree()
    bst: BinarySearchTree[int, int] = BinarySearchTree()
    for k in keys:
        avl.insert(k, k)
        bst.insert(k, k)
    print(f"AVLTree height={avl.height()} (balanced O(log n))")
    print(f"BinarySearchTree height={bst.height()} (unbalanced degenerate chain O(n))")
    print(f"In-order sequences match: {avl.in_order_traversal() == bst.in_order_traversal()}")

    _section("5. MinHeap & 6. MaxHeap (Category A — Planned Engine: top-k)", "Zero-based binary heaps.")
    min_h: MinHeap[int] = MinHeap()
    max_h: MaxHeap[int] = MaxHeap()
    for val in (40, 10, 30, 20, 50):
        min_h.insert(val)
        max_h.insert(val)
    print(f"MinHeap top 3: {[min_h.extract_min() for _ in range(3)]}")
    print(f"MaxHeap top 3: {[max_h.extract_max() for _ in range(3)]}")

    _section("7. HashTable (Category A — Planned Engine: O(1) lookup cache)", "Separate chaining + dynamic resize.")
    ht: HashTable[str, int] = HashTable(initial_capacity=4, max_load_factor=0.75)
    for k, v in (("alpha", 1), ("beta", 2), ("gamma", 3), ("delta", 4)):
        ht.insert(k, v)
    print(
        f"Items (sorted for display): {sorted(ht.items())} | size={ht.size()} | "
        f"load_factor={ht.load_factor():.2f} | get('gamma')={ht.get('gamma')}"
    )

    _section("8. CircularQueue (Category B — Educational Ring Buffer)", "Fixed-capacity modulo wrap-around.")
    cq: CircularQueue[int] = CircularQueue(4)
    for v in (1, 2, 3, 4):
        cq.enqueue(v)
    removed = [cq.dequeue(), cq.dequeue()]
    cq.enqueue(5)
    cq.enqueue(6)
    print(f"Dequeued {removed}, then enqueued 5, 6 (wrap-around): {cq}")

    _section("9. SinglyLinkedList (Category B — Educational)", "Forward-only node chain.")
    sll: SinglyLinkedList[int] = SinglyLinkedList()
    for v in (10, 20, 30):
        sll.append(v)
    sll.insert(1, 15)
    sll.reverse()
    print(f"After append/insert/reverse: {sll} | index(20)={sll.index(20)}")

    _section("10. DoublyLinkedList (Category B — Educational)", "Bidirectional traversal.")
    dll: DoublyLinkedList[str] = DoublyLinkedList()
    for v in ("one", "two", "three"):
        dll.append(v)
    print(f"Forward: {list(dll)} | Backward: {list(reversed(dll))}")

    _section(
        "11. CircularLinkedList (Category B — Educational)",
        "Cyclic singly linked node ring (standalone; not modeling any transit route).",
    )
    cll: CircularLinkedList[str] = CircularLinkedList()
    for v in ("n1", "n2", "n3"):
        cll.append(v)
    print(f"Ring contents (bounded): {list(cll)} | tail wraps to head: {cll._tail.next is cll._head}")

    _section(
        "13. binary_search (Custom Algorithm)",
        "Iterative O(log n) search on an already sorted sequence.",
    )
    sorted_nums = [-12, -3, 0, 5, 9, 14, 22, 31]
    print(f"Sequence: {sorted_nums}")
    print(f"binary_search(14) -> {binary_search(sorted_nums, 14)} | binary_search(7) -> {binary_search(sorted_nums, 7)}")

    _section(
        "14. merge_sort (Stable) vs 15. quick_sort (Non-Stable)",
        "Keyed items illustrating stability difference on equal keys.",
    )
    sample = [
        _TaggedValue(3, "a"),
        _TaggedValue(1, "b"),
        _TaggedValue(3, "c"),
        _TaggedValue(2, "d"),
        _TaggedValue(3, "e"),
        _TaggedValue(2, "f"),
        _TaggedValue(1, "g"),
    ]
    print(f"Input:      {sample}")
    print(f"merge_sort: {merge_sort(sample)}  (preserves equal-key order)")
    print(f"quick_sort: {quick_sort(sample)}  (valid sort; reorders equal keys)")
    print("\nAll 12 data structures and 3 algorithms demonstrated successfully.")


if __name__ == "__main__":
    main()
