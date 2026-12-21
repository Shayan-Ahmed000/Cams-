"""
Hash Map / Dictionary — O(1) average aggregation of live batting/bowling figures.
Wraps Python dict for explicit DSA documentation; used by scoring engine.
"""

from typing import Any, Dict, Hashable, Iterable, List, Tuple


class HashMap:
    """
    Explicit hash map with get / put / increment helpers for scorecard aggregation.

    Sample:
        hm = HashMap()
        hm.increment(("batting", 7), "runs", 4)
        hm.increment(("batting", 7), "balls", 1)
        hm.get(("batting", 7))  → {"runs": 4, "balls": 1}
    """

    def __init__(self) -> None:
        self._data: Dict[Hashable, Any] = {}

    def put(self, key: Hashable, value: Any) -> None:
        self._data[key] = value

    def get(self, key: Hashable, default: Any = None) -> Any:
        return self._data.get(key, default)

    def contains(self, key: Hashable) -> bool:
        return key in self._data

    def delete(self, key: Hashable) -> None:
        self._data.pop(key, None)

    def increment(self, key: Hashable, field: str, amount: int | float = 1) -> None:
        """Atomic-style field increment inside a nested dict value."""
        if key not in self._data:
            self._data[key] = {}
        entry = self._data[key]
        entry[field] = entry.get(field, 0) + amount

    def keys(self) -> List[Hashable]:
        return list(self._data.keys())

    def values(self) -> List[Any]:
        return list(self._data.values())

    def items(self) -> List[Tuple[Hashable, Any]]:
        return list(self._data.items())

    def size(self) -> int:
        return len(self._data)

    def clear(self) -> None:
        self._data.clear()

    def to_dict(self) -> Dict:
        return dict(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __repr__(self) -> str:
        return f"HashMap({self._data!r})"


def aggregate_batting_from_deliveries(deliveries: Iterable[dict]) -> HashMap:
    """
    Build live batting scorecard from delivery logs.
    Key = player_id → {runs, balls, fours, sixes, out}
    """
    hm = HashMap()
    for d in deliveries:
        striker = d.get("striker_id")
        if striker is None:
            continue
        runs = d.get("runs_off_bat") or 0
        is_legal = d.get("is_legal_ball", True)
        hm.increment(striker, "runs", runs)
        if is_legal:
            hm.increment(striker, "balls", 1)
        if runs == 4:
            hm.increment(striker, "fours", 1)
        elif runs == 6:
            hm.increment(striker, "sixes", 1)
        if d.get("is_wicket") and d.get("dismissed_player_id") == striker:
            entry = hm.get(striker) or {}
            entry["out"] = True
            hm.put(striker, entry)
        # Ensure dict exists even for 0
        if not hm.contains(striker):
            hm.put(striker, {"runs": 0, "balls": 0})
    return hm


def aggregate_bowling_from_deliveries(deliveries: Iterable[dict]) -> HashMap:
    """
    Build bowling figures.
    Key = player_id → {balls, runs_conceded, wickets, wides, no_balls}
    """
    hm = HashMap()
    for d in deliveries:
        bowler = d.get("bowler_id")
        if bowler is None:
            continue
        extras_type = d.get("extras_type") or "NONE"
        extras_runs = d.get("extras_runs") or 0
        runs_bat = d.get("runs_off_bat") or 0
        conceded = runs_bat
        if extras_type in ("WIDE", "NO_BALL"):
            conceded += extras_runs
            hm.increment(bowler, "wides" if extras_type == "WIDE" else "no_balls", 1)
        elif extras_type in ("BYE", "LEG_BYE"):
            pass  # not charged to bowler
        else:
            conceded += extras_runs
        hm.increment(bowler, "runs_conceded", conceded)
        if d.get("is_legal_ball", True):
            hm.increment(bowler, "balls", 1)
        if d.get("is_wicket") and d.get("wicket_type") not in ("RUN_OUT", "RETIRED_OUT", "TIMED_OUT"):
            hm.increment(bowler, "wickets", 1)
        if not hm.contains(bowler):
            hm.put(bowler, {"balls": 0, "runs_conceded": 0, "wickets": 0})
    return hm
