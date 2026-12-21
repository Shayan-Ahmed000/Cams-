"""
Priority Queue (Binary Min-Heap) — dispatch notifications by priority.
HIGH (match/rain cancel) < MEDIUM (fee due) < LOW (general news)
Lower numeric priority value = higher urgency (min-heap).
Time: O(log n) insert/extract | Space: O(n)
"""

from typing import Generic, List, Tuple, TypeVar

T = TypeVar("T")

PRIORITY_MAP = {"HIGH": 1, "MEDIUM": 2, "LOW": 3}


class PriorityQueue(Generic[T]):
    """
    Min-heap priority queue.
    Items stored as (priority: int, sequence: int, item: T) for stable ordering.

    Sample:
        pq = PriorityQueue()
        pq.insert("Fee reminder", "MEDIUM")
        pq.insert("Match cancelled", "HIGH")
        pq.insert("Newsletter", "LOW")
        pq.extract()  → "Match cancelled"
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[int, int, T]] = []
        self._seq = 0

    def insert(self, item: T, priority: str = "MEDIUM") -> None:
        prio = PRIORITY_MAP.get(priority.upper(), 2)
        self._seq += 1
        entry = (prio, self._seq, item)
        self._heap.append(entry)
        self._sift_up(len(self._heap) - 1)

    def extract(self) -> T:
        if self.is_empty():
            raise IndexError("extract from empty priority queue")
        self._swap(0, len(self._heap) - 1)
        _, _, item = self._heap.pop()
        if self._heap:
            self._sift_down(0)
        return item

    def peek(self) -> T:
        if self.is_empty():
            raise IndexError("peek from empty priority queue")
        return self._heap[0][2]

    def is_empty(self) -> bool:
        return len(self._heap) == 0

    def size(self) -> int:
        return len(self._heap)

    # ── Heap helpers ──────────────────────────────────────────────────────

    def _parent(self, i: int) -> int:
        return (i - 1) // 2

    def _left(self, i: int) -> int:
        return 2 * i + 1

    def _right(self, i: int) -> int:
        return 2 * i + 2

    def _swap(self, i: int, j: int) -> None:
        self._heap[i], self._heap[j] = self._heap[j], self._heap[i]

    def _sift_up(self, i: int) -> None:
        while i > 0:
            p = self._parent(i)
            # Compare (priority, sequence) — lower is better
            if self._heap[i][:2] < self._heap[p][:2]:
                self._swap(i, p)
                i = p
            else:
                break

    def _sift_down(self, i: int) -> None:
        n = len(self._heap)
        while True:
            smallest = i
            l, r = self._left(i), self._right(i)
            if l < n and self._heap[l][:2] < self._heap[smallest][:2]:
                smallest = l
            if r < n and self._heap[r][:2] < self._heap[smallest][:2]:
                smallest = r
            if smallest == i:
                break
            self._swap(i, smallest)
            i = smallest

    def to_list(self) -> List[T]:
        """Unsorted snapshot of items."""
        return [entry[2] for entry in self._heap]

    def __len__(self) -> int:
        return self.size()

    def __repr__(self) -> str:
        return f"PriorityQueue(size={self.size()})"
