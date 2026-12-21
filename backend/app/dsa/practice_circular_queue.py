"""
Circular Queue — rotate players across practice net stations.
Stations example: Batting Net 1, Bowling Machine, Fielding Drill, Fitness.
Time: O(1) enqueue/dequeue | Space: O(capacity)
"""

from typing import Generic, List, Optional, TypeVar

T = TypeVar("T")


class CircularQueue(Generic[T]):
    """
    Fixed-capacity circular queue.

    Sample:
        cq = CircularQueue(4)
        for name in ["Ahmed", "Ali", "Omar", "Faizan"]:
            cq.enqueue(name)
        cq.dequeue()   → "Ahmed"
        cq.enqueue("Rayan")
        cq.rotate()    → advances front (next station assignment)
    """

    def __init__(self, capacity: int) -> None:
        if capacity < 1:
            raise ValueError("capacity must be ≥ 1")
        self._capacity = capacity
        self._data: List[Optional[T]] = [None] * capacity
        self._front = 0
        self._rear = -1
        self._size = 0

    def enqueue(self, item: T) -> None:
        if self.is_full():
            raise OverflowError("circular queue is full")
        self._rear = (self._rear + 1) % self._capacity
        self._data[self._rear] = item
        self._size += 1

    def dequeue(self) -> T:
        if self.is_empty():
            raise IndexError("dequeue from empty circular queue")
        item = self._data[self._front]
        self._data[self._front] = None
        self._front = (self._front + 1) % self._capacity
        self._size -= 1
        return item  # type: ignore

    def peek(self) -> T:
        if self.is_empty():
            raise IndexError("peek from empty circular queue")
        return self._data[self._front]  # type: ignore

    def rotate(self) -> Optional[T]:
        """
        Move front element to rear (player finishes station → joins back of rotation).
        Returns the rotated player, or None if empty.
        """
        if self.is_empty():
            return None
        item = self.dequeue()
        self.enqueue(item)
        return item

    def is_empty(self) -> bool:
        return self._size == 0

    def is_full(self) -> bool:
        return self._size == self._capacity

    def size(self) -> int:
        return self._size

    def to_list(self) -> List[T]:
        result = []
        idx = self._front
        for _ in range(self._size):
            result.append(self._data[idx])  # type: ignore
            idx = (idx + 1) % self._capacity
        return result

    def __len__(self) -> int:
        return self._size

    def __repr__(self) -> str:
        return f"CircularQueue({self.to_list()!r}, capacity={self._capacity})"


# Station labels for CAMS net practice
DEFAULT_STATIONS = [
    "Batting Net 1",
    "Bowling Machine",
    "Fielding Drill",
    "Fitness Circuit",
]
