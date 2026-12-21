"""
FIFO Queue — processes public Trial Applications in submission order.
Time: O(1) enqueue/dequeue (amortized with collections.deque conceptually,
but implemented with list + head pointer for pure-Python teaching clarity).
Space: O(n)
"""

from typing import Generic, List, Optional, TypeVar

T = TypeVar("T")


class Queue(Generic[T]):
    """
    FIFO queue.

    Sample:
        q = Queue()
        q.enqueue({"name": "Arham", "id": 1})
        q.enqueue({"name": "Sufiyan", "id": 2})
        q.dequeue()  → {"name": "Arham", "id": 1}
    """

    def __init__(self) -> None:
        self._data: List[T] = []
        self._head: int = 0

    def enqueue(self, item: T) -> None:
        self._data.append(item)

    def dequeue(self) -> T:
        if self.is_empty():
            raise IndexError("dequeue from empty queue")
        item = self._data[self._head]
        self._head += 1
        # Compact when head advances far
        if self._head > 50 and self._head * 2 > len(self._data):
            self._data = self._data[self._head:]
            self._head = 0
        return item

    def peek(self) -> T:
        if self.is_empty():
            raise IndexError("peek from empty queue")
        return self._data[self._head]

    def is_empty(self) -> bool:
        return self._head >= len(self._data)

    def size(self) -> int:
        return len(self._data) - self._head

    def to_list(self) -> List[T]:
        return list(self._data[self._head:])

    def __len__(self) -> int:
        return self.size()

    def __repr__(self) -> str:
        return f"Queue({self.to_list()!r})"


class TrialQueue(Queue[dict]):
    """
    Trial application FIFO.
    Enqueue on public submit; dequeue when staff starts evaluation.
    """

    def add_application(self, application: dict) -> None:
        self.enqueue(application)

    def next_for_evaluation(self) -> Optional[dict]:
        if self.is_empty():
            return None
        return self.dequeue()
