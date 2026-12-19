"""Custom searching and sorting algorithms implemented from scratch for Routify.

Standard-library-only implementations (zero ``bisect``, ``sorted()``, ``.sort()``,
or third-party sorting/searching packages):
    - ``binary_search(items, target)`` — iterative binary search over an ascending sorted sequence.
    - ``merge_sort(items)``            — stable iterative bottom-up merge sort.
    - ``quick_sort(items)``            — iterative 3-way quick sort with median-of-three pivot.

Comparison Policy:
    All three algorithms use ``_compare(left, right)``, which enforces strict
    trichotomy via Python's ``<``, ``>``, and ``==`` operators. Incompatible types
    (e.g., ``int`` vs ``str`` or ``None``) and incomparable/partially ordered values
    (including ``float("nan")``, ``Decimal("NaN")``, and non-totally-ordered custom
    objects) raise ``TypeError``. Elements are never coerced implicitly.
"""
from __future__ import annotations

from collections.abc import Iterable, Sequence


def _compare[T](left: T, right: T) -> int:
    """Compare two values strictly; return ``-1``, ``1``, or ``0``.

    Raises:
        TypeError: If ``left`` and ``right`` are not mutually orderable.
    """
    if left < right:  # type: ignore[operator]
        return -1
    if left > right:  # type: ignore[operator]
        return 1
    if left == right:
        return 0
    raise TypeError(f"Elements {left!r} and {right!r} are not mutually orderable.")


def _select_median_of_three[T](data: list[T], low: int, high: int) -> T:
    """Deterministically order ``low``, ``mid``, and ``high`` and return the median pivot."""
    mid = low + (high - low) // 2
    if _compare(data[mid], data[low]) < 0:
        data[low], data[mid] = data[mid], data[low]
    if _compare(data[high], data[low]) < 0:
        data[low], data[high] = data[high], data[low]
    if _compare(data[high], data[mid]) < 0:
        data[mid], data[high] = data[high], data[mid]
    return data[mid]


def binary_search[T](items: Sequence[T], target: T) -> int:
    """Search for ``target`` in an ascending sorted sequence using iterative binary search.

    Preconditions:
        - ``items`` must already be sorted in ascending order under ``<``, ``>``, and ``==``.
        - ``target`` must be mutually orderable with elements in ``items``.

    Behavior:
        - Does not mutate ``items``.
        - Returns the index of a matching element if found, or ``-1`` if absent.
        - For duplicate values, returns whichever matching midpoint index is encountered
          first (not guaranteed to be the leftmost or rightmost occurrence).
        - Empty sequences return ``-1`` immediately without performing comparisons.
        - Raises ``TypeError`` if ``target`` cannot be mutually ordered with an element
          inspected during search.

    Complexity:
        - Best:    O(1) time
        - Average: O(log n) time
        - Worst:   O(log n) time
        - Auxiliary space: O(1)
    """
    low = 0
    high = len(items) - 1
    while low <= high:
        mid = low + (high - low) // 2
        cmp = _compare(items[mid], target)
        if cmp == 0:
            return mid
        if cmp < 0:
            low = mid + 1
        else:
            high = mid - 1
    return -1


def merge_sort[T](items: Iterable[T]) -> list[T]:
    """Return a new ascending sorted list using stable iterative bottom-up merge sort.

    Behavior:
        - Does not mutate the original ``items`` iterable/sequence.
        - Stable: equal elements preserve their original relative order
          (left-run elements win ties when ``_compare(left, right) <= 0``).
        - Iterative (bottom-up): never hits Python's recursion limit.
        - Handles empty inputs, single-element inputs, duplicates, and negative numbers.
        - Uses a single reusable auxiliary buffer rather than repeated slice allocations.
        - Raises ``TypeError`` when compared elements cannot be mutually ordered.

    Complexity:
        - Best:    O(n log n) time
        - Average: O(n log n) time
        - Worst:   O(n log n) time
        - Auxiliary space: O(n) (output copy plus one merge buffer)
    """
    src = list(items)
    n = len(src)
    if n <= 1:
        return src

    dst: list[T] = [src[0]] * n
    width = 1
    while width < n:
        step = width * 2
        for left in range(0, n, step):
            mid = left + width
            if mid >= n:
                idx = left
                while idx < n:
                    dst[idx] = src[idx]
                    idx += 1
                continue

            right = left + step
            if right > n:
                right = n

            i = left
            j = mid
            k = left
            while i < mid and j < right:
                if _compare(src[i], src[j]) <= 0:
                    dst[k] = src[i]
                    i += 1
                else:
                    dst[k] = src[j]
                    j += 1
                k += 1

            while i < mid:
                dst[k] = src[i]
                i += 1
                k += 1

            while j < right:
                dst[k] = src[j]
                j += 1
                k += 1

        src, dst = dst, src
        width = step

    return src


def quick_sort[T](items: Iterable[T]) -> list[T]:
    """Return a new ascending sorted list using iterative 3-way quick sort.

    Pivot Strategy & Tradeoffs:
        Uses deterministic median-of-three pivot selection across ``(low, mid, high)``.
        Unlike a fixed first- or last-element pivot, median-of-three avoids quadratic
        degeneration on already-sorted and reverse-sorted inputs. Combined with Dutch
        National Flag 3-way partitioning (``< pivot``, ``== pivot``, ``> pivot``),
        duplicate-heavy inputs run close to O(n). However, adversarial median-of-three
        permutations can still force O(n²) worst-case time.

    Stability & Recursion Safety:
        - Not stable: 3-way swaps can reorder equal elements.
        - Fully iterative with an explicit stack; pushing the larger partition before
          the smaller partition caps stack depth strictly at O(log n), eliminating
          Python recursion-limit failures even on large sorted or skewed inputs.

    Behavior:
        - Does not mutate the original ``items`` iterable/sequence.
        - Handles empty inputs, single-element inputs, duplicates, and negative numbers.
        - Raises ``TypeError`` when compared elements cannot be mutually ordered.

    Complexity:
        - Best:    O(n log n) time (O(n) when all elements are equal via 3-way partition)
        - Average: O(n log n) time
        - Worst:   O(n²) time (adversarial median-of-three inputs)
        - Auxiliary space: O(n) for the returned sorted list copy plus O(log n)
          worst-case explicit partition-stack depth.
    """
    data = list(items)
    if len(data) <= 1:
        return data

    stack: list[tuple[int, int]] = [(0, len(data) - 1)]
    while stack:
        low, high = stack.pop()
        if low >= high:
            continue

        pivot = _select_median_of_three(data, low, high)

        # Dutch National Flag 3-way partition:
        #   [low, lt)  < pivot
        #   [lt, i)   == pivot
        #   (gt, high] > pivot
        lt = low
        i = low
        gt = high
        while i <= gt:
            cmp = _compare(data[i], pivot)
            if cmp < 0:
                data[lt], data[i] = data[i], data[lt]
                lt += 1
                i += 1
            elif cmp > 0:
                data[i], data[gt] = data[gt], data[i]
                gt -= 1
            else:
                i += 1

        left_size = lt - low
        right_size = high - gt
        # Push larger range first so the smaller range is popped next (O(log n) stack bound)
        if left_size > right_size:
            if low < lt - 1:
                stack.append((low, lt - 1))
            if gt + 1 < high:
                stack.append((gt + 1, high))
        else:
            if gt + 1 < high:
                stack.append((gt + 1, high))
            if low < lt - 1:
                stack.append((low, lt - 1))

    return data


__all__ = ["binary_search", "merge_sort", "quick_sort"]
