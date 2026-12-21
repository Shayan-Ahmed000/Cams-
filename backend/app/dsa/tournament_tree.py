"""
Binary Tournament Bracket Tree — Knockout progression
(Quarter-Finals → Semi-Finals → Final).
Each node holds a match slot; winners propagate upward.
"""

from typing import Any, List, Optional


class BracketNode:
    """
    Single match slot in the knockout tree.

    Attributes:
        match_label: e.g. "QF-1", "SF-1", "Final"
        team_a / team_b: team ids or names (None if TBD)
        winner: winning team id/name after match
        left / right: child nodes (earlier rounds feed into this)
    """

    def __init__(self, match_label: str) -> None:
        self.match_label = match_label
        self.team_a: Optional[Any] = None
        self.team_b: Optional[Any] = None
        self.winner: Optional[Any] = None
        self.left: Optional["BracketNode"] = None
        self.right: Optional["BracketNode"] = None
        self.match_id: Optional[int] = None  # DB match_id when linked

    def is_leaf(self) -> bool:
        return self.left is None and self.right is None

    def set_winner(self, winner: Any) -> None:
        self.winner = winner

    def to_dict(self) -> dict:
        return {
            "match_label": self.match_label,
            "team_a": self.team_a,
            "team_b": self.team_b,
            "winner": self.winner,
            "match_id": self.match_id,
            "left": self.left.to_dict() if self.left else None,
            "right": self.right.to_dict() if self.right else None,
        }

    def __repr__(self) -> str:
        return f"BracketNode({self.match_label}, {self.team_a} vs {self.team_b}, winner={self.winner})"


class KnockoutBracket:
    """
    Build and advance a binary knockout bracket.

    Sample (4 teams → SF + Final):
        bracket = KnockoutBracket.build_from_teams(
            ["Gulshan U16", "DHA U16", "NNZ U16", "Gulshan U13"]
        )
        bracket.advance("SF-1", "Gulshan U16")
        bracket.advance("SF-2", "DHA U16")
        bracket.advance("Final", "Gulshan U16")
        bracket.champion()  → "Gulshan U16"
    """

    def __init__(self, root: BracketNode) -> None:
        self.root = root

    @staticmethod
    def build_from_teams(teams: List[Any]) -> "KnockoutBracket":
        """
        Build a balanced bracket from a list of teams.
        Team count should ideally be a power of 2; otherwise byes are inserted (None).
        """
        n = len(teams)
        # Pad to next power of 2
        size = 1
        while size < n:
            size *= 2
        padded = list(teams) + [None] * (size - n)

        # Build leaf nodes (first round)
        leaves: List[BracketNode] = []
        round_size = size // 2
        for i in range(round_size):
            node = BracketNode(f"R1-{i + 1}")
            node.team_a = padded[i * 2]
            node.team_b = padded[i * 2 + 1]
            # Auto-advance byes
            if node.team_a and not node.team_b:
                node.winner = node.team_a
            elif node.team_b and not node.team_a:
                node.winner = node.team_b
            leaves.append(node)

        # Build upward
        current = leaves
        round_num = 2
        while len(current) > 1:
            parents: List[BracketNode] = []
            for i in range(0, len(current), 2):
                label = f"R{round_num}-{i // 2 + 1}"
                if len(current) == 2:
                    label = "Final"
                elif len(current) == 4:
                    label = f"SF-{i // 2 + 1}"
                elif len(current) == 8:
                    label = f"QF-{i // 2 + 1}"
                parent = BracketNode(label)
                parent.left = current[i]
                parent.right = current[i + 1] if i + 1 < len(current) else None
                # Propagate known winners as team slots
                if parent.left and parent.left.winner:
                    parent.team_a = parent.left.winner
                if parent.right and parent.right.winner:
                    parent.team_b = parent.right.winner
                parents.append(parent)
            current = parents
            round_num += 1

        return KnockoutBracket(current[0])

    def find_node(self, match_label: str) -> Optional[BracketNode]:
        return self._find(self.root, match_label)

    def _find(self, node: Optional[BracketNode], label: str) -> Optional[BracketNode]:
        if node is None:
            return None
        if node.match_label == label:
            return node
        return self._find(node.left, label) or self._find(node.right, label)

    def advance(self, match_label: str, winner: Any) -> None:
        """Set winner of a match and propagate to parent slot."""
        node = self.find_node(match_label)
        if node is None:
            raise ValueError(f"Match '{match_label}' not found in bracket")
        node.set_winner(winner)
        self._propagate(self.root)

    def _propagate(self, node: Optional[BracketNode]) -> None:
        if node is None:
            return
        self._propagate(node.left)
        self._propagate(node.right)
        if node.left and node.left.winner:
            node.team_a = node.left.winner
        if node.right and node.right.winner:
            node.team_b = node.right.winner

    def champion(self) -> Optional[Any]:
        return self.root.winner

    def to_dict(self) -> dict:
        return self.root.to_dict()

    def all_matches(self) -> List[BracketNode]:
        result = []
        self._collect(self.root, result)
        return result

    def _collect(self, node: Optional[BracketNode], result: List) -> None:
        if node is None:
            return
        self._collect(node.left, result)
        self._collect(node.right, result)
        result.append(node)
