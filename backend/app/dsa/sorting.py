"""
Sorting algorithms — pure Python, NO use of list.sort() or sorted().
- Bubble Sort / Selection Sort: small leaderboards (n ≤ ~50)
- Merge Sort / Quick Sort: academy-wide rankings
"""

from typing import Any, Callable, List, Optional, TypeVar

T = TypeVar("T")


def _key_of(item: T, key_fn: Optional[Callable[[T], Any]]) -> Any:
    return key_fn(item) if key_fn else item


# ---------------------------------------------------------------------------
# Bubble Sort — O(n²) time, O(1) space
# ---------------------------------------------------------------------------

def bubble_sort(items: List[T], key_fn: Optional[Callable[[T], Any]] = None, reverse: bool = False) -> List[T]:
    """
    Stable bubble sort. Returns a NEW list.

    Sample:
        bubble_sort([3, 1, 4, 1, 5])  → [1, 1, 3, 4, 5]
    """
    arr = list(items)
    n = len(arr)
    for i in range(n):
        swapped = False
        for j in range(0, n - i - 1):
            a, b = _key_of(arr[j], key_fn), _key_of(arr[j + 1], key_fn)
            if (a > b and not reverse) or (a < b and reverse):
                arr[j], arr[j + 1] = arr[j + 1], arr[j]
                swapped = True
        if not swapped:
            break
    return arr


# ---------------------------------------------------------------------------
# Selection Sort — O(n²) time, O(1) space
# ---------------------------------------------------------------------------

def selection_sort(items: List[T], key_fn: Optional[Callable[[T], Any]] = None, reverse: bool = False) -> List[T]:
    arr = list(items)
    n = len(arr)
    for i in range(n):
        extreme = i
        for j in range(i + 1, n):
            a, b = _key_of(arr[j], key_fn), _key_of(arr[extreme], key_fn)
            if (a < b and not reverse) or (a > b and reverse):
                extreme = j
        arr[i], arr[extreme] = arr[extreme], arr[i]
    return arr


# ---------------------------------------------------------------------------
# Merge Sort — O(n log n) time, O(n) space
# ---------------------------------------------------------------------------

def merge_sort(items: List[T], key_fn: Optional[Callable[[T], Any]] = None, reverse: bool = False) -> List[T]:
    """
    Stable merge sort. Ideal for academy-wide player rankings by Runs / Avg / SR / Economy.

    Sample:
        merge_sort([38, 27, 43, 3, 9, 82, 10])  → [3, 9, 10, 27, 38, 43, 82]
    """
    if len(items) <= 1:
        return list(items)
    mid = len(items) // 2
    left = merge_sort(items[:mid], key_fn, reverse)
    right = merge_sort(items[mid:], key_fn, reverse)
    return _merge(left, right, key_fn, reverse)


def _merge(left: List[T], right: List[T], key_fn, reverse: bool) -> List[T]:
    result = []
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = _key_of(left[i], key_fn), _key_of(right[j], key_fn)
        if (a <= b and not reverse) or (a >= b and reverse):
            result.append(left[i])
            i += 1
        else:
            result.append(right[j])
            j += 1
    result.extend(left[i:])
    result.extend(right[j:])
    return result


# ---------------------------------------------------------------------------
# Quick Sort — O(n log n) average, O(n²) worst, O(log n) space
# ---------------------------------------------------------------------------

def quick_sort(items: List[T], key_fn: Optional[Callable[[T], Any]] = None, reverse: bool = False) -> List[T]:
    arr = list(items)
    _quick_sort_inplace(arr, 0, len(arr) - 1, key_fn, reverse)
    return arr


def _quick_sort_inplace(arr, lo, hi, key_fn, reverse):
    if lo >= hi:
        return
    pivot_idx = _partition(arr, lo, hi, key_fn, reverse)
    _quick_sort_inplace(arr, lo, pivot_idx - 1, key_fn, reverse)
    _quick_sort_inplace(arr, pivot_idx + 1, hi, key_fn, reverse)


def _partition(arr, lo, hi, key_fn, reverse) -> int:
    pivot = _key_of(arr[hi], key_fn)
    i = lo
    for j in range(lo, hi):
        val = _key_of(arr[j], key_fn)
        if (val <= pivot and not reverse) or (val >= pivot and reverse):
            arr[i], arr[j] = arr[j], arr[i]
            i += 1
    arr[i], arr[hi] = arr[hi], arr[i]
    return i
