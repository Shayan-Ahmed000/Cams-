"""
CAMS DSA Package — Pure Python, no built-in sort()/sorted().
Integrated into real scoring, trials, notifications, and tournament endpoints.
"""

from app.dsa.linear_search import linear_search, linear_search_all
from app.dsa.binary_search import binary_search, binary_search_range
from app.dsa.sorting import bubble_sort, selection_sort, merge_sort, quick_sort
from app.dsa.scoring_stack import Stack, ScoringUndoStack
from app.dsa.trial_queue import Queue, TrialQueue
from app.dsa.practice_circular_queue import CircularQueue, DEFAULT_STATIONS
from app.dsa.notification_pq import PriorityQueue, PRIORITY_MAP
from app.dsa.stats_hashmap import HashMap, aggregate_batting_from_deliveries, aggregate_bowling_from_deliveries
from app.dsa.tournament_tree import BracketNode, KnockoutBracket

__all__ = [
    "linear_search", "linear_search_all",
    "binary_search", "binary_search_range",
    "bubble_sort", "selection_sort", "merge_sort", "quick_sort",
    "Stack", "ScoringUndoStack",
    "Queue", "TrialQueue",
    "CircularQueue", "DEFAULT_STATIONS",
    "PriorityQueue", "PRIORITY_MAP",
    "HashMap", "aggregate_batting_from_deliveries", "aggregate_bowling_from_deliveries",
    "BracketNode", "KnockoutBracket",
]
