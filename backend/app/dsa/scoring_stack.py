"""
Stack (LIFO) — powers Ball-by-Ball Match Scoring Undo.
Push each delivery snapshot; pop to restore previous state.
Time: O(1) push/pop | Space: O(n)
"""

from typing import Generic, List, Optional, TypeVar

T = TypeVar("T")


class Stack(Generic[T]):
    """
    Simple array-backed LIFO stack.

    Sample:
        s = Stack()
        s.push({"runs": 4, "over": 1, "ball": 3})
        s.push({"runs": 1, "over": 1, "ball": 4})
        s.pop()  → {"runs": 1, "over": 1, "ball": 4}
        s.peek() → {"runs": 4, "over": 1, "ball": 3}
    """

    def __init__(self) -> None:
        self._data: List[T] = []

    def push(self, item: T) -> None:
        self._data.append(item)

    def pop(self) -> T:
        if self.is_empty():
            raise IndexError("pop from empty stack")
        return self._data.pop()

    def peek(self) -> T:
        if self.is_empty():
            raise IndexError("peek from empty stack")
        return self._data[-1]

    def is_empty(self) -> bool:
        return len(self._data) == 0

    def size(self) -> int:
        return len(self._data)

    def clear(self) -> None:
        self._data.clear()

    def to_list(self) -> List[T]:
        """Bottom → top order."""
        return list(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __repr__(self) -> str:
        return f"Stack({self._data!r})"


class ScoringUndoStack(Stack[dict]):
    """
    Specialised stack for live scoring undo.
    Each entry is a full delivery snapshot + innings aggregate delta.
    """

    def push_delivery(self, delivery_snapshot: dict) -> None:
        self.push(delivery_snapshot)

    def undo_last(self) -> Optional[dict]:
        """Pop and return last delivery snapshot, or None if empty."""
        if self.is_empty():
            return None
        return self.pop()
