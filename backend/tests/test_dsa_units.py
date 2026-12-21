"""Pure unit tests (no database) for every DSA module."""
import pytest

from app.dsa.binary_search import binary_search, binary_search_range
from app.dsa.linear_search import linear_search, linear_search_all
from app.dsa.sorting import bubble_sort, selection_sort, merge_sort, quick_sort
from app.dsa.trial_queue import Queue, TrialQueue
from app.dsa.practice_circular_queue import CircularQueue
from app.dsa.scoring_stack import Stack, ScoringUndoStack
from app.dsa.stats_hashmap import HashMap
from app.dsa.tournament_tree import KnockoutBracket
from app.dsa.notification_pq import PriorityQueue

DATA = [42, 7, 19, 3, 25, 12, 7]


@pytest.mark.parametrize("fn", [bubble_sort, selection_sort, merge_sort, quick_sort])
def test_sorting_matches_python_sorted(fn):
    assert fn(DATA) == sorted(DATA)
    assert fn(DATA, reverse=True) == sorted(DATA, reverse=True)
    assert fn([]) == []
    assert fn([5]) == [5]
    people = [{"n": 9}, {"n": 2}, {"n": 5}]
    assert [p["n"] for p in fn(people, key_fn=lambda p: p["n"])] == [2, 5, 9]
    assert DATA == [42, 7, 19, 3, 25, 12, 7]  # input not mutated


def test_binary_search_found_and_missing():
    arr = merge_sort(DATA)
    assert arr[binary_search(arr, 19)] == 19
    assert binary_search(arr, 100) == -1
    assert binary_search([], 1) == -1
    rows = [{"j": 3}, {"j": 8}, {"j": 11}]
    assert binary_search(rows, 8, key_fn=lambda r: r["j"]) == 1


def test_binary_search_range():
    arr = [1, 3, 5, 7, 9, 11]
    assert binary_search_range(arr, 3, 9) == [3, 5, 7, 9]
    assert binary_search_range(arr, 20, 30) == []


def test_linear_search():
    assert linear_search(DATA, 19) == 2
    assert linear_search(DATA, 99) == -1
    assert linear_search_all(DATA, 7) == [1, 6]
    assert linear_search_all([{"n": "Ali"}, {"n": "Bob"}], "Bob", key_fn=lambda r: r["n"]) == [1]


def test_fifo_queue_and_trial_queue():
    q = Queue()
    for i in (1, 2, 3):
        q.enqueue(i)
    assert q.peek() == 1 and q.size() == 3
    assert q.dequeue() == 1 and q.to_list() == [2, 3]
    q.dequeue(); q.dequeue()
    assert q.is_empty()
    with pytest.raises(Exception):
        q.dequeue()
    tq = TrialQueue()
    assert tq.next_for_evaluation() is None
    tq.add_application({"id": 1}); tq.add_application({"id": 2})
    assert tq.next_for_evaluation() == {"id": 1}
    assert len(tq) == 1


def test_circular_queue_rotation_and_capacity():
    cq = CircularQueue(3)
    for x in "abc":
        cq.enqueue(x)
    assert cq.is_full()
    with pytest.raises(Exception):
        cq.enqueue("d")
    cq.rotate()
    assert cq.to_list() == ["b", "c", "a"]
    assert cq.dequeue() == "b"
    cq.enqueue("z")                      # wraps around the buffer
    assert cq.to_list() == ["c", "a", "z"]
    assert cq.size() == 3


def test_stack_and_undo_stack():
    s = Stack()
    s.push(1); s.push(2)
    assert s.peek() == 2 and s.pop() == 2 and s.size() == 1
    s.clear()
    assert s.is_empty()
    with pytest.raises(Exception):
        s.pop()
    u = ScoringUndoStack()
    assert u.undo_last() is None
    u.push_delivery({"ball": 1}); u.push_delivery({"ball": 2})
    assert u.undo_last() == {"ball": 2}


def test_hashmap():
    h = HashMap()
    h.put("a", 1); h.put("b", {"runs": 0})
    assert h.get("a") == 1 and h.contains("b") and h.get("zzz", "d") == "d"
    h.increment("b", "runs", 4); h.increment("b", "runs")
    assert h.get("b")["runs"] == 5
    h.delete("a")
    assert not h.contains("a") and h.size() == 1
    assert h.to_dict() == {"b": {"runs": 5}}


def test_priority_queue_order():
    pq = PriorityQueue()
    pq.insert("low", "LOW"); pq.insert("urgent", "URGENT"); pq.insert("med", "MEDIUM")
    assert pq.extract() == "urgent"
    assert pq.extract() == "med"
    assert pq.extract() == "low"
    assert pq.is_empty()


def test_knockout_bracket():
    b = KnockoutBracket.build_from_teams(["A", "B", "C", "D"])
    assert len(b.all_matches()) == 3
    assert b.champion() is None
    leaves = [m for m in b.all_matches() if m.is_leaf()]
    assert len(leaves) == 2
