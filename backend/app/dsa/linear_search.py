"""
Linear Search — O(n) time, O(1) space
Use when data is unsorted / unindexed (e.g. trial applicants by name/phone).
"""

from typing import Any, Callable, List, Optional, TypeVar

T = TypeVar("T")


def linear_search(items: List[T], key: Any, key_fn: Optional[Callable[[T], Any]] = None) -> int:
    """
    Return index of first match, or -1 if not found.

    Sample:
        players = [{"id": 1, "name": "Ahmed"}, {"id": 2, "name": "Ali"}]
        linear_search(players, "Ali", key_fn=lambda p: p["name"])  → 1
    """
    for i, item in enumerate(items):
        val = key_fn(item) if key_fn else item
        if val == key:
            return i
    return -1


def linear_search_all(items: List[T], key: Any, key_fn: Optional[Callable[[T], Any]] = None) -> List[int]:
    """Return all matching indices."""
    result = []
    for i, item in enumerate(items):
        val = key_fn(item) if key_fn else item
        if val == key:
            result.append(i)
    return result


# Complexity: Time O(n) | Space O(1) for search, O(k) for search_all
