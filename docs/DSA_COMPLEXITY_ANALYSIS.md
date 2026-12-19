# Routify — Data Structures & Algorithms Complexity Analysis

This document is the authoritative technical reference for the **12 manually implemented Python data structures** and **3 custom algorithms** in `src/routify/dsa/` (Phase 5, `P05-T01` through `P05-T12`). Every method signature, edge case, invariant, and complexity figure is derived directly from the actual source implementations on branch `main`.

> **Implementation status note:** All 12 data structures and 3 algorithms are implemented as standalone, generic, zero-shortcut Python 3.13 (PEP 695) modules. None use `collections.deque`, `heapq`, `queue.PriorityQueue`, `bisect`, `sorted()`, `.sort()`, or `dict`-backed storage wrappers. **Phase 6 journey-engine integration has NOT started.** Category A structures are *planned* for integration in Phase 6; Category B structures are strictly standalone educational demonstrations and do **not** model real Ahmedabad AMTS, BRTS, or Metro route topologies.

---

## 1. Master Summary Table

| # | Structure | Module | Category | Backing Storage | Core Access / Update | Storage | Unit Test File (Tests) |
|---:|---|---|---|---|---|---|---|
| 1 | `Stack[T]` | `stack.py` | A (Planned Engine) | Singly linked `_StackNode` | `push`/`pop`/`peek`: O(1) | O(n) | `tests/test_stack.py` (9) |
| 2 | `Queue[T]` | `queue.py` | A (Planned Engine) | Singly linked `_QueueNode` | `enqueue`/`dequeue`/`peek`: O(1) | O(n) | `tests/test_queue.py` (10) |
| 3 | `PriorityQueue[T]` | `priority_queue.py` | A (Planned Engine) | Zero-based binary min-heap (`list[_PriorityEntry]`) | `enqueue`/`dequeue`: O(log n); `peek`/`peek_priority`: O(1) | O(n) | `tests/test_priority_queue.py` (10) |
| 4 | `AVLTree[K, V]` | `avl_tree.py` | A (Planned Engine) | Height-balanced binary `_AVLNode` | `insert`/`search`/`contains`/`delete`/`min`/`max`: O(log n); `height`: O(1) | O(n) | `tests/test_avl_tree.py` (11) |
| 5 | `MinHeap[T]` | `heaps.py` | A (Planned Engine) | Zero-based binary min-heap (`list[T]`) | `insert`/`extract_min`: O(log n); `peek`: O(1) | O(n) | `tests/test_heaps.py` (12 shared) |
| 6 | `MaxHeap[T]` | `heaps.py` | A (Planned Engine) | Zero-based binary max-heap (`list[T]`) | `insert`/`extract_max`: O(log n); `peek`: O(1) | O(n) | `tests/test_heaps.py` (12 shared) |
| 7 | `HashTable[K, V]` | `hash_table.py` | A (Planned Engine) | Bucket array + separate-chaining `_HashNode` | `insert`/`get`/`search`/`contains`/`delete`: O(1) avg, O(n) worst | O(n + capacity) | `tests/test_hash_table.py` (11) |
| 8 | `CircularQueue[T]` | `circular_queue.py` | B (Educational) | Fixed-size ring-buffer `list[T \| None]` | `enqueue`/`dequeue`/`peek`: O(1) | O(capacity) | `tests/test_circular_queue.py` (7) |
| 9 | `SinglyLinkedList[T]` | `singly_linked_list.py` | B (Educational) | Singly linked `_SinglyNode` | `append`/`prepend`/`pop_front`: O(1); `pop_back`/`get`/`set`: O(n) | O(n) | `tests/test_singly_linked_list.py` (9) |
| 10 | `DoublyLinkedList[T]` | `doubly_linked_list.py` | B (Educational) | Doubly linked `_DoublyNode` | `append`/`prepend`/`pop_front`/`pop_back`: O(1); `get`/`set`: O(n) nearer end | O(n) | `tests/test_doubly_linked_list.py` (8) |
| 11 | `CircularLinkedList[T]` | `circular_linked_list.py` | B (Educational) | Cyclic singly linked `_CircularNode` | `append`/`prepend`/`pop_front`: O(1); `pop_back`/`get`/`set`: O(n) | O(n) | `tests/test_circular_linked_list.py` (8) |
| 12 | `BinarySearchTree[K, V]` | `bst.py` | B (Educational) | Unbalanced binary `_BSTNode` | `insert`/`search`/`delete`/`min`/`max`: O(log n) avg, O(n) worst; `height`: O(n) | O(n) | `tests/test_bst.py` (7) |

---

## 2. Category A — Journey-Engine Structures (Planned Integration in Phase 6)

### 2.1 `Stack[T]` (`src/routify/dsa/stack.py`)

1. **Purpose:** Last-In, First-Out (LIFO) linear container where only the most recently pushed element is accessible at the top.
2. **Implementation architecture:** Generic class `Stack[T]` using `__slots__ = ("_top", "_size")`. Zero `list`/`deque` backing storage.
3. **Node organization:** Private singly linked `_StackNode[T]` with `__slots__ = ("value", "next")`; `_top` points to the most recently inserted node.
4. **Public API & behavior:** `push(item)`, `pop()`, `peek()`, `is_empty()`, `size()`, `clear()`, `__len__()`, `__iter__()` (non-destructive top-to-bottom), `__repr__()` (preview capped at 10 items). Duplicates and `None` are supported.
5. **Time & auxiliary-space complexity:**
   | Operation | Time | Auxiliary Space |
   |---|---|---|
   | `push(item)` | O(1) | O(1) |
   | `pop()` | O(1) | O(1) |
   | `peek()` | O(1) | O(1) |
   | `is_empty()` / `size()` / `__len__()` | O(1) | O(1) |
   | `clear()` | O(n) | O(1) |
   | `__iter__()` | O(n) | O(1) |
6. **Storage complexity:** O(n).
7. **Empty-state & edge cases:** `pop()` and `peek()` raise `IndexError` when empty. `pop()` clears `node.next = None` (does not explicitly overwrite `node.value`). `clear()` traverses and unlinks every `next` link before resetting `_top = None` and `_size = 0`.
8. **Invariants:** Empty ⇒ `_top is None and _size == 0`; non-empty ⇒ `_size` equals reachable nodes from `_top` terminating at `None`.
9. **Unit tests:** `tests/test_stack.py` (9 tests) — empty initialization, single push/peek, multi-push LIFO ordering, empty `IndexError`, duplicates and `None`, `clear()` reference release, non-destructive top-to-bottom iteration, large-volume stress + capped `repr`, interleaved generic usage.
10. **Classification:** Category A (implemented standalone; planned Phase 6 integration).
11. **Intended engine application:** Shortest-path parent-pointer backtracking (reconstructing stop sequences from destination back to origin) and comparison-history undo stack.
12. **Limitations & tradeoffs:** Pointer-per-node memory overhead compared to contiguous Python `list` stack; no random index access.

---

### 2.2 `Queue[T]` (`src/routify/dsa/queue.py`)

1. **Purpose:** First-In, First-Out (FIFO) linear container supporting O(1) insertion at the rear and O(1) removal at the front.
2. **Implementation architecture:** Generic class `Queue[T]` using `__slots__ = ("_front", "_rear", "_size")`. Zero shortcut wrappers.
3. **Node organization:** Private singly linked `_QueueNode[T]` with `__slots__ = ("value", "next")`; `_front` points to the oldest node, `_rear` to the newest.
4. **Public API & behavior:** `enqueue(item)`, `dequeue()`, `peek()`, `is_empty()`, `size()`, `clear()`, `__len__()`, `__iter__()` (non-destructive front-to-rear), `__repr__()` (capped at 10 items). Duplicates and `None` are supported.
5. **Time & auxiliary-space complexity:**
   | Operation | Time | Auxiliary Space |
   |---|---|---|
   | `enqueue(item)` | O(1) | O(1) |
   | `dequeue()` | O(1) | O(1) |
   | `peek()` | O(1) | O(1) |
   | `is_empty()` / `size()` / `__len__()` | O(1) | O(1) |
   | `clear()` | O(n) | O(1) |
   | `__iter__()` | O(n) | O(1) |
6. **Storage complexity:** O(n).
7. **Empty-state & edge cases:** `dequeue()` and `peek()` raise `IndexError` when empty. Dequeuing the last node sets both `_front = None` and `_rear = None` so subsequent enqueues never leave a stale `_rear`. `dequeue()` unlinks `node.next = None` (does not overwrite `node.value`).
8. **Invariants:** Empty ⇒ `_front is None and _rear is None and _size == 0`; non-empty ⇒ `_rear.next is None` and `_size` equals nodes reachable from `_front`.
9. **Unit tests:** `tests/test_queue.py` (10 tests) — imports/empty state, single enqueue/peek, FIFO ordering, empty `IndexError`, duplicates and `None`, `clear()` reference release, enqueue after complete depletion (no stale `_rear`), non-destructive iteration, large-volume + capped `repr`, interleaved generic usage.
10. **Classification:** Category A (implemented standalone; planned Phase 6 integration).
11. **Intended engine application:** Breadth-First Search (BFS) for unweighted hop-minimal stop reachability exploration (distinct from weighted Dijkstra routing).
12. **Limitations & tradeoffs:** Per-node pointer overhead; unbounded growth compared to fixed-capacity `CircularQueue`.

---

### 2.3 `PriorityQueue[T]` (`src/routify/dsa/priority_queue.py`)

1. **Purpose:** Generic min-priority queue returning the item with the smallest numeric priority first, breaking ties strictly in FIFO insertion order.
2. **Implementation architecture:** Generic class `PriorityQueue[T]` with `__slots__ = ("_heap", "_seq", "_float_count", "_decimal_count")`. Zero `heapq` or `queue.PriorityQueue` usage.
3. **Array organization:** Zero-based dynamic Python `list[_PriorityEntry[T]]`. Private `_PriorityEntry[T]` stores `__slots__ = ("priority", "sequence", "item")`. Parent `(i - 1) // 2`, left child `2*i + 1`, right child `2*i + 2`.
4. **Public API & behavior:** `enqueue(item, priority)`, `dequeue()`, `peek()`, `peek_priority()`, `is_empty()`, `size()`, `clear()`, `__len__()`, `__iter__()` (**heap storage order, NOT sorted order**), `__repr__()` (capped at 10 entries). Also exports type alias `type Priority = int | float | Decimal`.
5. **Time & auxiliary-space complexity:**
   | Operation | Time | Auxiliary Space |
   |---|---|---|
   | `enqueue(item, priority)` | O(log n) (amortized list append) | O(1) |
   | `dequeue()` | O(log n) | O(1) |
   | `peek()` / `peek_priority()` | O(1) | O(1) |
   | `is_empty()` / `size()` / `__len__()` | O(1) | O(1) |
   | `clear()` | O(n) | O(1) |
   | `__iter__()` | O(n) (heap order) | O(1) |
6. **Storage complexity:** O(n).
7. **Empty-state & edge cases:** `dequeue()`, `peek()`, and `peek_priority()` raise `IndexError` when empty. Priority validation rejects `bool` (`TypeError`), non-numeric priorities (`TypeError`), and non-finite `float`/`Decimal` values (`NaN`, `±Infinity`, `ValueError`). `int` interoperates with either `float` or `Decimal`, while mixing `float` and `Decimal` simultaneously raises `TypeError` before mutating heap state. Stored `item` values are never compared against each other (supports `None` and unorderable payloads).
8. **Invariants:** For every non-root index `i`, `(priority, sequence)` of parent `<= (priority, sequence)` of `i`. `_float_count` and `_decimal_count` are never both positive simultaneously.
9. **Unit tests:** `tests/test_priority_queue.py` (10 tests) — imports/empty state, single insert/peek/dequeue, negative/zero/float priorities, FIFO tie-breaking with unorderable items, `Decimal` and mixed `float`/`Decimal` guard, empty exceptions, `clear()` & reuse, invalid priority rejection without corruption, non-destructive iteration & `None` items, deterministic large-volume heap-invariant stress test.
10. **Classification:** Category A (implemented standalone; planned Phase 6 integration).
11. **Intended engine application:** Dijkstra / weighted multimodal journey search frontier ordered by cumulative travel duration, generalized cost, or composite weight.
12. **Limitations & tradeoffs:** Does not support decrease-key in O(log n) directly (lazy duplicate-push with stale-entry skipping is expected in Dijkstra); `__iter__()` does not yield sorted order.

---

### 2.4 `AVLTree[K, V]` (`src/routify/dsa/avl_tree.py`)

1. **Purpose:** Self-balancing Binary Search Tree guaranteeing O(log n) height, search, insert, delete, and ordered traversal regardless of insertion order.
2. **Implementation architecture:** Generic class `AVLTree[K, V]` with `__slots__ = ("_root", "_size")`. Performs manual `LL`, `RR`, `LR`, and `RL` rotations after insertions and deletions.
3. **Node organization:** Private `_AVLNode[K, V]` with `__slots__ = ("key", "value", "height", "left", "right")`. Empty subtree height is `-1`; leaf height is `0`. Balance factor is `height(left) - height(right) ∈ {-1, 0, +1}`.
4. **Public API & behavior:** `insert(key, value)`, `search(key) -> V | None`, `contains(key) -> bool`, `delete(key) -> bool`, `get_min()`, `get_max()`, `in_order_traversal()`, `pre_order_traversal()`, `post_order_traversal()`, `height()`, `size()`, `is_empty()`, `clear()`, `__len__()`, `__iter__()` (iterative non-destructive ascending in-order), `__repr__()` (capped at 10 items).
5. **Time & auxiliary-space complexity:**
   | Operation | Time | Auxiliary Space |
   |---|---|---|
   | `insert(key, value)` | O(log n) | O(log n) recursion |
   | `search(key)` / `contains(key)` | O(log n) | O(1) iterative |
   | `delete(key)` | O(log n) | O(log n) recursion |
   | `get_min()` / `get_max()` | O(log n) | O(1) iterative |
   | `in_order_traversal()` / `pre_order_traversal()` / `post_order_traversal()` | O(n) | O(log n) recursion + O(n) output list |
   | `__iter__()` | O(n) | O(log n) explicit stack |
   | `height()` | **O(1)** (cached at root) | O(1) |
   | `size()` / `__len__()` / `is_empty()` | O(1) | O(1) |
   | `clear()` | O(n) | O(n) explicit stack |
6. **Storage complexity:** O(n).
7. **Empty-state & edge cases:** `search()` returns `None`; `contains()` returns `False`; `delete()` returns `False` (note: differs from `BinarySearchTree.delete()`, which returns `None` and raises `KeyError`); `get_min()`/`get_max()` raise `IndexError`; `height()` returns `-1`. Duplicate keys update `value` without increasing `_size`. Key comparisons explicitly check `<`, `>`, then `==`; incomparable keys (e.g., `float("nan")`, partially ordered custom keys, incompatible types) raise `TypeError` without overwriting nodes. Two-child deletion replaces with in-order successor from the right subtree and rebalances upward.
8. **Invariants:** Strict BST ordering (`left < node < right`), `node.height == 1 + max(h(left), h(right))`, `|h(left) - h(right)| <= 1` for every node, and reachable node count equals `_size`.
9. **Unit tests:** `tests/test_avl_tree.py` (11 tests) — imports/empty state, single insert/search/contains/`None` value, incompatible key `TypeError`, incomparable `NaN` & partial-order rejection, explicit `LL`/`RR`/`LR`/`RL` rotation tests, all deletion cases + rebalancing, all traversals + non-destructive iteration, large deterministic stress + `clear()`/reuse.
10. **Classification:** Category A (implemented standalone; planned Phase 6 integration).
11. **Intended engine application:** Self-balancing O(log n) sorted stop-name prefix/range indexing and ordered lookup.
12. **Limitations & tradeoffs:** Slightly higher insert/delete constant factor and one extra integer field (`height`) per node compared to unbalanced BST; recursive `_insert_node`/`_delete_node` are safe because AVL height is bounded by `O(log n)`.

---

### 2.5 `MinHeap[T]` and 2.6 `MaxHeap[T]` (`src/routify/dsa/heaps.py`)

1. **Purpose:** Independent generic binary heaps maintaining the minimum element (`MinHeap`) or maximum element (`MaxHeap`) at index `0`.
2. **Implementation architecture:** Separate classes `MinHeap[T]` and `MaxHeap[T]`, each with `__slots__ = ("_data",)`. Zero `heapq`, `sorted()`, or `PriorityQueue` delegation.
3. **Array organization:** Zero-based Python `list[T]` with parent `(i - 1) // 2`, left child `2*i + 1`, right child `2*i + 2`.
4. **Public API & behavior:**
   - `MinHeap`: `insert(item)`, `extract_min()`, `peek()`, `is_empty()`, `size()`, `clear()`, `__len__()`, `__iter__()` (**heap storage order, NOT sorted**), `__repr__()`.
   - `MaxHeap`: `insert(item)`, `extract_max()`, `peek()`, `is_empty()`, `size()`, `clear()`, `__len__()`, `__iter__()` (**heap storage order, NOT sorted**), `__repr__()`.
5. **Time & auxiliary-space complexity (actual implementation):**
   | Operation | Time | Auxiliary Space |
   |---|---|---|
   | `insert(item)` | O(log n) | O(log n) rollback swap log in `_sift_up()` |
   | `extract_min()` / `extract_max()` | O(log n) | **O(log n)** read-only `_plan_sift_down()` path |
   | `peek()` | O(1) | O(1) |
   | `is_empty()` / `size()` / `__len__()` | O(1) | O(1) |
   | `clear()` | O(n) | O(1) |
   | `__iter__()` | O(n) (heap order) | O(1) |
   *(Unlike textbook in-place O(1)-space sift-up/sift-down, Routify deliberately allocates an O(log n) path/rollback buffer so that if a user comparison raises mid-operation, `_data` remains **bit-for-bit identical** to its pre-operation snapshot.)*
6. **Storage complexity:** O(n).
7. **Empty-state & edge cases:** `extract_min()`/`extract_max()`/`peek()` raise `IndexError` when empty. `_validate_item()` rejects `None` (`TypeError`), `float("nan")` (`ValueError`), and `Decimal("NaN")` (`ValueError`). `_validate_orderable_pair()` checks strict trichotomy (`<`, `>`, or `==`) and raises `TypeError` for incompatible/partially ordered objects. `bool` values remain valid Python comparable objects. Nested tuple comparison errors trigger full rollback in `_sift_up()`.
8. **Invariants:** For every non-root index `i`, `MinHeap`: `_data[parent(i)] <= _data[i]`; `MaxHeap`: `_data[parent(i)] >= _data[i]`.
9. **Unit tests:** `tests/test_heaps.py` (12 tests) — imports/empty state, negative/zero/float/duplicate ordering, `clear()`/reuse, large deterministic stress for both `MinHeap` and `MaxHeap`, `None`/`NaN`/incompatible/partial-order rejection without corruption, custom comparable objects, nested incompatible tuple rollback on `_sift_up()`, and exact storage-snapshot preservation when comparisons raise during `_plan_sift_down()`.
10. **Classification:** Category A (implemented standalone; planned Phase 6 integration).
11. **Intended engine application:** `MinHeap` for top-*k* lowest-duration / lowest-cost journey candidates; `MaxHeap` for top-*k* highest composite-score recommendations.
12. **Limitations & tradeoffs:** O(log n) auxiliary space on insert/extract in exchange for strict exception safety; `__iter__()` yields internal heap order rather than sorted order; `None` items are rejected.

---

### 2.7 `HashTable[K, V]` (`src/routify/dsa/hash_table.py`)

1. **Purpose:** Generic associative key-value map supporting O(1) average-case lookup, insertion, update, and deletion with explicit collision handling and dynamic resizing.
2. **Implementation architecture:** Generic class `HashTable[K, V]` with `__slots__ = ("_initial_capacity", "_max_load_factor", "_buckets", "_size")`. Defaults: `DEFAULT_INITIAL_CAPACITY = 8`, `DEFAULT_MAX_LOAD_FACTOR = 0.75`. Uses built-in `hash(key)` solely to obtain an integer hash; indexing (`key_hash % capacity`), chaining, equality matching, and resizing are manual. Zero `dict` storage wrappers.
3. **Bucket organization:** `list[_HashNode[K, V] | None]` bucket array where each bucket stores the head of a singly linked chain of private `_HashNode[K, V]` nodes (`__slots__ = ("key", "value", "next")`).
4. **Public API & behavior:** `insert(key, value)`, `get(key, default=None)`, `search(key) -> bool`, `contains(key) -> bool`, `delete(key) -> None`, `keys()`, `values()`, `items()`, `load_factor()`, `size()`, `is_empty()`, `clear()`, `__len__()`, `__contains__(key)`, `__iter__()` (keys), `__repr__()` (capped at 10 pairs).
5. **Time & auxiliary-space complexity:**
   | Operation | Average Time | Worst-Case Time (all keys collide) | Auxiliary Space |
   |---|---|---|---|
   | `insert(key, value)` | O(1) amortized | O(n) (or O(n + new_capacity) on resize) | O(1) / O(n + new_capacity) on resize |
   | `get(key, default)` | O(1) | O(n) | O(1) |
   | `search(key)` / `contains(key)` / `__contains__` | O(1) | O(n) | O(1) |
   | `delete(key)` | O(1) | O(n) | O(1) |
   | `keys()` / `values()` / `items()` | O(n + capacity) | O(n + capacity) | O(n) output list |
   | `__iter__()` | O(n + capacity) | O(n + capacity) | O(1) |
   | `load_factor()` / `size()` / `__len__()` / `is_empty()` | O(1) | O(1) | O(1) |
   | `clear()` | O(n + capacity) | O(n + capacity) | O(initial_capacity) |
6. **Storage complexity:** O(n + capacity).
7. **Empty-state & edge cases:** `delete()` raises `KeyError` when absent. `get()` returns `default` (`None` by default) when absent. Unhashable keys (`list`, `dict`, `set`) raise `TypeError`. Constructor rejects `bool`/non-`int`/non-positive `initial_capacity` and `bool`/non-numeric/`NaN`/`Inf`/`<= 0` `max_load_factor`. On new-key insertion, `new_capacity` doubles repeatedly in a `while` loop until `(size + 1) / new_capacity <= max_load_factor`. Existing-key updates never trigger resizing. `_resize()` builds the entire new bucket array before atomically swapping `self._buckets`, preserving the original table if any hash raises. `clear()` unlinks all chain nodes and resets capacity back to `_initial_capacity`.
8. **Invariants:** `_size` equals total nodes across all chains; after any new insertion, `_size / len(_buckets) <= _max_load_factor` (assuming stable hashes). Keys must remain hash-stable while stored.
9. **Unit tests:** `tests/test_hash_table.py` (11 tests) — defaults/empty state, invalid constructor parameters, insert/get/update/delete/`None` keys & values, `clear()` capacity reset & reference release, unhashable key rejection, separate chaining head/middle/tail + negative hashes, resize threshold & no-resize on update, repeated doubling for small `max_load_factor`, hash/`__eq__` failure safety, resize hash-failure atomicity, deterministic stress test vs `dict`.
10. **Classification:** Category A (implemented standalone; planned Phase 6 integration).
11. **Intended engine application:** O(1) average lookup caches mapping `stop_id → TransportStop`, `route_id → TransportRoute`, and fare-area metadata during routing.
12. **Limitations & tradeoffs:** Degrades to O(n) under pathological hash collisions; iteration is unordered and scans empty buckets (`O(n + capacity)`); keys must be hash-stable.

---

## 3. Category B — Standalone Educational Demonstrations (Not Integrated into Engine)

### 3.1 `CircularQueue[T]` (`src/routify/dsa/circular_queue.py`)

1. **Purpose:** Educational fixed-capacity FIFO ring buffer demonstrating modulo wrap-around indexing and slot reuse.
2. **Implementation architecture:** Generic class `CircularQueue[T]` with `__slots__ = ("_buffer", "_capacity", "_front", "_rear", "_size")`.
3. **Array organization:** Fixed-length Python list `self._buffer: list[T | None] = [None] * capacity` allocated once in `__init__`. `_front` indexes the oldest element; `_rear` indexes the next write slot; occupancy is tracked strictly via `_size` (so `None` is a legitimate stored value).
4. **Public API & behavior:** `__init__(capacity)`, `enqueue(item)`, `dequeue()`, `peek()`, `is_empty()`, `is_full()`, `size()`, `capacity()`, `clear()`, `__len__()`, `__iter__()` (non-destructive FIFO traversal across wrap-around), `__repr__()` (capped at 10 items).
5. **Time & auxiliary-space complexity:**
   | Operation | Time | Auxiliary Space |
   |---|---|---|
   | `enqueue(item)` | O(1) | O(1) |
   | `dequeue()` | O(1) | O(1) |
   | `peek()` | O(1) | O(1) |
   | `is_empty()` / `is_full()` / `size()` / `capacity()` / `__len__()` | O(1) | O(1) |
   | `clear()` | O(capacity) (clears every slot to `None`) | O(1) |
   | `__iter__()` | O(n) | O(1) |
6. **Storage complexity:** O(capacity).
7. **Empty-state & edge cases:** Constructor rejects `bool`/non-`int` (`TypeError`) and `<= 0` (`ValueError`). `enqueue()` raises `OverflowError` when full without mutating state. `dequeue()` and `peek()` raise `IndexError` when empty. `dequeue()` clears the vacated slot to `None` to release references immediately.
8. **Invariants:** `0 <= _size <= _capacity`, `0 <= _front < _capacity`, `0 <= _rear < _capacity`, `_rear == (_front + _size) % _capacity`, and all unoccupied slots are `None`.
9. **Unit tests:** `tests/test_circular_queue.py` (7 tests) — constructor validation, FIFO full/empty behavior, explicit wrap-around & repeated cycles, `None`/duplicates, `clear()` & weakref release, non-destructive iteration & capped `repr`, 3,000-step deterministic stress test vs bounded `collections.deque`.
10. **Classification:** Category B (educational demonstration only).
11. **Educational demonstration:** Visualizing fixed-capacity ring-buffer wrap-around and bounded slot reuse (not integrated into the journey engine).
12. **Limitations & tradeoffs:** Fixed capacity cannot grow dynamically; `clear()` scans the full buffer even when nearly empty.

---

### 3.2 `SinglyLinkedList[T]` (`src/routify/dsa/singly_linked_list.py`)

1. **Purpose:** Educational linear node-chain demonstrating forward-only pointer manipulation, indexed insertion/deletion, searching, and in-place reversal.
2. **Implementation architecture:** Generic class `SinglyLinkedList[T]` with `__slots__ = ("_head", "_tail", "_size")`. Zero `list`/`deque`/`dict` backing storage.
3. **Node organization:** Private `_SinglyNode[T]` with `__slots__ = ("value", "next")`.
4. **Public API & behavior:** `append(value)`, `prepend(value)`, `insert(index, value)`, `delete(value)`, `delete_at(index)`, `pop_front()`, `pop_back()`, `search(value) -> bool`, `index(value) -> int`, `get(index)`, `set(index, value)`, `reverse()`, `clear()`, `is_empty()`, `size()`, `__len__()`, `__iter__()` (forward), `__repr__()` (capped at 10 items). Duplicates and `None` supported; equality uses `==`.
5. **Time & auxiliary-space complexity:**
   | Operation | Time | Auxiliary Space |
   |---|---|---|
   | `append` / `prepend` / `pop_front` | O(1) | O(1) |
   | `insert` | O(n) (O(1) at `0` and `size`) | O(1) |
   | `delete_at` | O(n) (O(1) at `0`) | O(1) |
   | `delete` / `pop_back` | O(n) | O(1) |
   | `search` / `index` / `get` / `set` | O(n) | O(1) |
   | `reverse` / `clear` / `__iter__` | O(n) | O(1) |
   | `is_empty` / `size` / `__len__` | O(1) | O(1) |
6. **Storage complexity:** O(n).
7. **Empty-state & edge cases:** Invalid index types (`bool`, non-`int`) raise `TypeError`; negative/out-of-range indices raise `IndexError` without mutating state (`insert` allows `0 <= index <= size`; others allow `0 <= index < size`). Missing values in `delete()`/`index()` raise `ValueError`. Empty `pop_front()`/`pop_back()` raise `IndexError`. Removed and cleared nodes explicitly clear both `next` and `value` to `None`.
8. **Invariants:** Empty ⇒ `_head is None and _tail is None and _size == 0`; single-node ⇒ `_head is _tail and _size == 1`; non-empty ⇒ `_tail.next is None`; acyclic chain of exactly `_size` nodes.
9. **Unit tests:** `tests/test_singly_linked_list.py` (9 tests) — imports/empty, append/prepend/insert, head/middle/tail/single/duplicate/missing deletion, search/index/get/set & invalid indices, reverse variants & post-reverse updates, `None`/duplicates, `clear()`/reuse/weakref release, non-destructive iteration & capped `repr`, 2,500-step deterministic stress test vs `list`.
10. **Classification:** Category B (educational demonstration only).
11. **Educational demonstration:** Linear singly linked node traversal and in-place pointer reversal (not integrated into the journey engine).
12. **Limitations & tradeoffs:** O(n) `pop_back()` (no `prev` pointer); O(n) random access; no backward iteration.

---

### 3.3 `DoublyLinkedList[T]` (`src/routify/dsa/doubly_linked_list.py`)

1. **Purpose:** Educational bidirectional node chain supporting O(1) operations at both ends, nearer-endpoint indexed lookup, and backward iteration.
2. **Implementation architecture:** Generic class `DoublyLinkedList[T]` with `__slots__ = ("_head", "_tail", "_size")`. Zero shortcut backing storage.
3. **Node organization:** Private `_DoublyNode[T]` with `__slots__ = ("value", "prev", "next")`.
4. **Public API & behavior:** Same 18 methods as `SinglyLinkedList` plus `__reversed__()` (tail-to-head non-destructive traversal).
5. **Time & auxiliary-space complexity:**
   | Operation | Time | Auxiliary Space |
   |---|---|---|
   | `append` / `prepend` / `pop_front` / `pop_back` | O(1) | O(1) |
   | `insert` / `delete_at` | O(n) (O(1) at either end) | O(1) |
   | `delete` / `search` / `index` | O(n) | O(1) |
   | `get` / `set` | O(n) (walks from nearer end via `_node_at`) | O(1) |
   | `reverse` / `clear` / `__iter__` / `__reversed__` | O(n) | O(1) |
   | `is_empty` / `size` / `__len__` | O(1) | O(1) |
6. **Storage complexity:** O(n) (one extra `prev` pointer per node vs singly linked list).
7. **Empty-state & edge cases:** Identical index/empty/missing exception rules as `SinglyLinkedList`. Shared `_unlink_node()` handles head, tail, middle, and single-node removal and clears `prev`, `next`, and `value` on removed nodes. `reverse()` swaps `prev` and `next` on every node and swaps `_head` and `_tail`.
8. **Invariants:** Empty ⇒ `_head is None and _tail is None and _size == 0`; single-node ⇒ `_head is _tail`, both links `None`; non-empty ⇒ `_head.prev is None`, `_tail.next is None`, every `node.next.prev is node`, every `node.prev.next is node`; forward and backward reachable counts both equal `_size`.
9. **Unit tests:** `tests/test_doubly_linked_list.py` (8 tests) — imports/empty, append/prepend/insert (both split halves), deletion cases, search/index/get/set & invalid indices, reverse & bidirectional non-destructive traversal, `None`/duplicates/capped `repr`, `clear()`/reuse/weakref release, 2,500-step deterministic stress test verifying full forward/backward symmetry after every operation.
10. **Classification:** Category B (educational demonstration only).
11. **Educational demonstration:** Bidirectional pointer maintenance and symmetric traversal (not integrated into the journey engine).
12. **Limitations & tradeoffs:** Extra `prev` reference per node and slightly more complex link updates compared to `SinglyLinkedList`, in exchange for O(1) `pop_back()`, nearer-end indexing, and `__reversed__()`.

---

### 3.4 `CircularLinkedList[T]` (`src/routify/dsa/circular_linked_list.py`)

1. **Purpose:** Educational cyclic singly linked node ring where the tail always connects back to the head.
2. **Implementation architecture:** Generic class `CircularLinkedList[T]` with `__slots__ = ("_head", "_tail", "_size")`. Zero shortcut backing storage.
3. **Node organization:** Private `_CircularNode[T]` with `__slots__ = ("value", "next")`.
4. **Public API & behavior:** `append`, `prepend`, `insert`, `delete`, `delete_at`, `pop_front`, `pop_back`, `search`, `index`, `get`, `set`, `reverse`, `clear`, `is_empty`, `size`, `__len__`, `__iter__` (bounded to exactly `_size` elements), `__repr__` (capped at 10 items).
5. **Time & auxiliary-space complexity:**
   | Operation | Time | Auxiliary Space |
   |---|---|---|
   | `append` / `prepend` / `pop_front` | O(1) | O(1) |
   | `insert` | O(n) (O(1) at either end) | O(1) |
   | `delete_at` | O(n) (O(1) at head) | O(1) |
   | `delete` / `pop_back` | O(n) (singly linked; must locate tail predecessor) | O(1) |
   | `search` / `index` / `get` / `set` | O(n) | O(1) |
   | `reverse` / `clear` / `__iter__` | O(n) (bounded to `_size` steps) | O(1) |
   | `is_empty` / `size` / `__len__` | O(1) | O(1) |
6. **Storage complexity:** O(n).
7. **Empty-state & edge cases:** Identical index/empty/missing exception rules as `SinglyLinkedList`. All loops are bounded by `_size` so traversal never loops infinitely. `clear()` breaks every cyclic `next` link and clears `value` so garbage collection happens immediately without relying on Python's cyclic GC.
8. **Invariants:** Empty ⇒ `_head is None and _tail is None and _size == 0`; single-node ⇒ `_head is _tail and _head.next is _head and _size == 1`; non-empty ⇒ `_tail.next is _head`; exactly `_size` distinct nodes reachable before returning to `_head` (no premature cycles).
9. **Unit tests:** `tests/test_circular_linked_list.py` (8 tests) — imports/empty, append/prepend/insert with ring-closure assertions, head/middle/tail/single/two-node/duplicate/missing deletion, search/index/get/set & invalid indices, reverse & bounded non-destructive iteration, `None`/duplicates/capped `repr`, `clear()` cycle-breaking weakref release, 2,500-step deterministic stress test with bounded cycle-closure checks.
10. **Classification:** Category B (educational demonstration only).
11. **Educational demonstration:** Cyclic node-ring traversal and explicit cycle closure/teardown. **Explicitly does NOT assume Ahmedabad BRTS or any real transit route is circular.**
12. **Limitations & tradeoffs:** Requires careful cycle-breaking cleanup and bounded iteration; `pop_back()` remains O(n) because nodes lack a `prev` link.

---

### 3.5 `BinarySearchTree[K, V]` (`src/routify/dsa/bst.py`)

1. **Purpose:** Deliberately unbalanced Binary Search Tree for side-by-side educational comparison against `AVLTree`.
2. **Implementation architecture:** Generic class `BinarySearchTree[K, V]` with `__slots__ = ("_root", "_size")`. Every operation (including all traversals, `height()`, `insert()`, `delete()`, and `clear()`) is **iterative** so degenerate skewed chains never trigger Python's recursion limit.
3. **Node organization:** Private `_BSTNode[K, V]` with `__slots__ = ("key", "value", "left", "right")`. Height convention matches `AVLTree`: empty `-1`, leaf `0`.
4. **Public API & behavior:** `insert(key, value)`, `search(key) -> V | None`, `contains(key) -> bool`, `delete(key) -> None` (raises `KeyError` when missing/empty), `get_min()`, `get_max()`, `in_order_traversal()`, `pre_order_traversal()`, `post_order_traversal()`, `height()`, `size()`, `is_empty()`, `clear()`, `__len__()`, `__iter__()` (ascending in-order), `__repr__()` (capped at 10 items).
5. **Time & auxiliary-space complexity (deliberately unbalanced):**
   | Operation | Average Time | Worst-Case Time | Auxiliary Space |
   |---|---|---|---|
   | `insert(key, value)` | O(log n) | **O(n)** | O(1) iterative |
   | `search(key)` / `contains(key)` | O(log n) | **O(n)** | O(1) iterative |
   | `delete(key)` | O(log n) | **O(n)** | O(1) iterative |
   | `get_min()` / `get_max()` | O(log n) | **O(n)** | O(1) iterative |
   | `in_order_traversal()` / `pre_order_traversal()` / `post_order_traversal()` | O(n) | O(n) | O(h) stack + O(n) output |
   | `__iter__()` | O(n) | O(n) | O(h) explicit stack |
   | `height()` | O(n) | O(n) | O(h) explicit stack |
   | `clear()` | O(n) | O(n) | O(h) explicit stack |
   | `size()` / `__len__()` / `is_empty()` | O(1) | O(1) | O(1) |
6. **Storage complexity:** O(n).
7. **Empty-state & edge cases:** `search()` returns `None`; `contains()` returns `False`; `delete()` raises `KeyError`; `get_min()`/`get_max()` raise `IndexError`; `height()` returns `-1`. `_compare_keys()` enforces strict trichotomy (`<`, `>`, `==`) and raises `TypeError` for incomparable keys (`float("nan")`, partially ordered objects, mixed types) without mutating tree state. Two-child deletion uses the in-order successor from the right subtree and clears removed node `left`, `right`, `key`, and `value` references.
8. **Invariants:** Every left-subtree key `< node.key <` every right-subtree key; no duplicate keys; acyclic; reachable node count equals `_size`.
9. **Unit tests:** `tests/test_bst.py` (7 tests) — imports/empty/basic CRUD & duplicate updates, all three traversals & non-destructive iteration, all deletion cases (leaf, one left child, one right child, two-child root, immediate-successor two-child, min/max, single-node, missing `KeyError`), incomparable/`NaN`/partially-ordered key rejection without corruption, `clear()`/reuse/weakref release & capped `repr`, direct BST vs `AVLTree` height comparison (`n=31` ascending/descending → BST height `30` vs AVL height `4`; `n=15` balanced → both height `3`), and 2,200-step deterministic stress test verifying full strict BST invariants after every operation.
10. **Classification:** Category B (educational demonstration only).
11. **Educational demonstration:** Showing why unbalanced trees degrade to O(n) height on sorted insertion orders compared to `AVLTree`'s O(log n) balancing.
12. **Limitations & tradeoffs:** No balance guarantee; `height()` costs O(n) (not cached); `delete()` contract differs from `AVLTree.delete()` (`KeyError` vs returning `bool`).

---

## 4. Custom Searching and Sorting Algorithms (`src/routify/dsa/algorithms.py`)

All three algorithms enforce strict trichotomy via `_compare(left, right)` (`<`, `>`, `==`, else `TypeError`) and use zero `bisect`, `sorted()`, `.sort()`, or third-party packages.

| Algorithm | Signature | Approach | Stable? | Best Time | Average Time | Worst Time | Auxiliary Space |
|---|---|---|---|---|---|---|---|
| `binary_search` | `binary_search[T](items: Sequence[T], target: T) -> int` | Iterative midpoint halving | N/A | O(1) | O(log n) | O(log n) | O(1) |
| `merge_sort` | `merge_sort[T](items: Iterable[T]) -> list[T]` | Iterative bottom-up 2-way merge with single reusable buffer | **Yes** | O(n log n) | O(n log n) | O(n log n) | O(n) |
| `quick_sort` | `quick_sort[T](items: Iterable[T]) -> list[T]` | Iterative Dutch National Flag 3-way partition + median-of-three pivot | **No** | O(n log n) *(O(n) all-equal)* | O(n log n) | O(n²) | O(n) output copy + O(log n) stack |

- **`binary_search` details:** Requires `items` to already be sorted in ascending order. Does not mutate `items`. Returns matching index or `-1` if absent. Empty sequences return `-1` immediately. On duplicate values, returns whichever matching midpoint index is reached first (not guaranteed leftmost/rightmost). Raises `TypeError` if `target` is incomparable with an inspected element.
- **`merge_sort` details:** Accepts any `Iterable[T]`, creates a fresh working copy (never mutates input), and ping-pongs with a single auxiliary buffer `dst`. Equal elements preserve relative order (`_compare(src[i], src[j]) <= 0` takes left run). Fully iterative — zero recursion-limit risk. Raises `TypeError` on incomparable elements when `n >= 2`.
- **`quick_sort` details:** Accepts any `Iterable[T]` and copies into a new list (never mutates input). Deterministic median-of-three pivot selection (`low`, `mid`, `high`) prevents quadratic degeneration on sorted and reverse-sorted inputs; 3-way partitioning handles duplicate-heavy inputs efficiently. Adversarial median-of-three permutations can still induce O(n²) worst-case time. Fully iterative; pushing the larger partition before the smaller guarantees explicit stack depth `<= O(log n)`. Raises `TypeError` on incomparable elements when `n >= 2`.
- **Validation methodology (`P05-T12`):** Verified with an out-of-repo temporary script covering empty/single/multi/duplicate/negative/string/custom-comparable/incompatible/NaN/partially-ordered inputs, stability (keyed tuples preserving insertion order), immutability of inputs, and recursion safety on large sorted/reverse-sorted sequences. Formal committed tests in `tests/test_dsa.py` belong to `P05-T13`.

---

## 5. Comparative Tradeoff Analysis

| Comparison | Key Differences & Guidance |
|---|---|
| **Array/List vs Linked List** | Contiguous arrays (`list`, `CircularQueue`, heaps) offer O(1) indexing and better CPU cache locality, while linked lists (`Stack`, `Queue`, `Singly`/`Doubly`/`CircularLinkedList`) offer O(1) end pointer insertion/deletion without array resizing copies, at the cost of per-node pointer memory and O(n) indexing. |
| **`Stack` vs `Queue`** | `Stack` is LIFO (depth-first backtracking, undo history). `Queue` is FIFO (breadth-first hop-minimal reachability). Both achieve O(1) push/pop or enqueue/dequeue via manual linked nodes. |
| **`Queue` vs `CircularQueue`** | `Queue` is dynamically sized via linked nodes (unbounded growth, per-node allocation overhead). `CircularQueue` uses a fixed contiguous buffer with modulo wrap-around (predictable memory cap, raises `OverflowError` when full, zero node allocations). |
| **`Singly` vs `Doubly` vs `Circular` Linked Lists** | `Singly` is smallest (1 pointer/node) with O(n) `pop_back()`. `Doubly` adds `prev` for O(1) `pop_back()`, nearer-end indexing, and `__reversed__()`. `Circular` closes `_tail.next` back to `_head` for ring traversal (requiring bounded loops and cycle-breaking `clear()`), still O(n) `pop_back()` because it is singly linked. |
| **`BinarySearchTree` vs `AVLTree`** | Both maintain strict BST ordering and share the `-1` empty / `0` leaf height convention. `BinarySearchTree` is unbalanced (height degenerates to `n - 1` on sorted input; `height()` is O(n); `delete()` raises `KeyError`). `AVLTree` enforces `|bf| <= 1` via `LL`/`RR`/`LR`/`RL` rotations (guaranteed O(log n) height; `height()` is O(1); `delete()` returns `bool`). |
| **`MinHeap` vs `MaxHeap` vs `PriorityQueue`** | `MinHeap` and `MaxHeap` store directly comparable items (rejecting `None`/`NaN`) with O(log n) exception-safe extraction. `PriorityQueue` pairs arbitrary (even unorderable or `None`) payloads with validated numeric priorities (`int`/`float`/`Decimal`) and monotonic FIFO tie-breaking sequence numbers. |
| **`HashTable` collisions & resizing** | Separate chaining via linked nodes handles arbitrary collisions gracefully without probing clusters. Dynamic doubling (`while (size + 1) / cap > max_load_factor`) keeps average chain length bounded; atomic swap inside `_resize()` preserves table integrity on hash failures. |
| **`merge_sort` vs `quick_sort`** | `merge_sort` guarantees O(n log n) worst-case time and stability using O(n) auxiliary merge buffer. `quick_sort` sorts the output copy in place with O(log n) extra stack and handles duplicates quickly via 3-way partitioning, but is unstable and retains theoretical O(n²) worst-case time on adversarial inputs. |
| **When to use `binary_search`** | Appropriate when a random-access sequence is **already sorted in ascending order** and searched repeatedly (O(log n) lookup, O(1) space). Unsuitable for unsorted data (linear scan is cheaper than sorting once) or linked lists (no O(1) midpoint indexing). |

---

## 6. Routify Application Mapping (Implemented vs. Planned)

| Component | Classification | Current Status | Planned / Actual Role |
|---|---|---|---|
| `Stack` | Category A | Implemented (`P05-T01`), standalone | **Planned Phase 6:** parent-pointer backtracking during journey reconstruction and comparison undo stack. |
| `Queue` | Category A | Implemented (`P05-T02`), standalone | **Planned Phase 6:** BFS unweighted hop-minimal stop reachability exploration. |
| `PriorityQueue` | Category A | Implemented (`P05-T03`), standalone | **Planned Phase 6:** Dijkstra / weighted multimodal journey search queue. |
| `AVLTree` | Category A | Implemented (`P05-T04`), standalone | **Planned Phase 6:** self-balancing O(log n) sorted stop-name prefix/range index. |
| `MinHeap` | Category A | Implemented (`P05-T05`), standalone | **Planned Phase 6:** top-*k* lowest-duration / lowest-cost route ranking. |
| `MaxHeap` | Category A | Implemented (`P05-T05`), standalone | **Planned Phase 6:** top-*k* highest composite-score journey recommendations. |
| `HashTable` | Category A | Implemented (`P05-T06`), standalone | **Planned Phase 6:** O(1) average lookup cache for stops, routes, and fare-area records. |
| `CircularQueue` | Category B | Implemented (`P05-T07`), standalone | Educational fixed-capacity ring-buffer wrap-around demo only. |
| `SinglyLinkedList` | Category B | Implemented (`P05-T08`), standalone | Educational linear node-chain demo only. |
| `DoublyLinkedList` | Category B | Implemented (`P05-T09`), standalone | Educational bidirectional traversal demo only. |
| `CircularLinkedList` | Category B | Implemented (`P05-T10`), standalone | Educational cyclic ring traversal demo only (does **not** model BRTS routes). |
| `BinarySearchTree` | Category B | Implemented (`P05-T11`), standalone | Educational unbalanced BST vs `AVLTree` height/traversal demo only. |
| `binary_search`, `merge_sort`, `quick_sort` | Algorithms | Implemented (`P05-T12`), standalone | Custom standard-library-only searching & sorting reference implementations; formal integration test suite scheduled in `P05-T13`. |
