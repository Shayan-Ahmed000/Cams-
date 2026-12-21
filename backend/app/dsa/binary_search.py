"""
Binary Search — O(log n) time, O(1) space
Requires the list to be SORTED ascending by the search key.
Pre-sorting is mandatory; use merge_sort / quick_sort from sorting.py first.
"""

from typing import Any, Callable, List, Optional, TypeVar

T = TypeVar("T")


def binary_search(items: List[T], key: Any, key_fn: Optional[Callable[[T], Any]] = None) -> int:
    """
    Return index of key in sorted items, or -1.

    Why pre-sort? Binary search assumes mid-point comparison can discard half
    the search space. Without sorted order the invariant breaks.

    Sample:
        ids = [3, 7, 12, 19, 25, 42]
        binary_search(ids, 19)  → 3
    """
    lo, hi = 0, len(items) - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        val = key_fn(items[mid]) if key_fn else items[mid]
        if val == key:
            return mid
        if val < key:
            lo = mid + 1
        else:
            hi = mid - 1
    return -1


def binary_search_range(
    items: List[T],
    low_key: Any,
    high_key: Any,
    key_fn: Optional[Callable[[T], Any]] = None,
) -> List[T]:
    """Return all items whose key is in [low_key, high_key] (sorted input)."""
    result = []
    for item in items:
        val = key_fn(item) if key_fn else item
        if low_key <= val <= high_key:
            result.append(item)
        elif val > high_key:
            break
    return result


# Complexity: Time O(log n) | Space O(1)
