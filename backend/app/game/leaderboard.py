"""Deterministic global leaderboard ranking and statistics calculator."""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, Iterable, List, Optional


@dataclass
class LeaderboardPlayerStats:
    match_player_id: str
    username: str
    cumulative_score: int
    latest_reaction_ms: Optional[float]
    best_reaction_ms: Optional[float]
    average_reaction_ms: Optional[float]
    correct_count: int
    wrong_count: int
    false_start_count: int
    no_response_count: int
    completed_rounds: int
    connection_status: str
    joined_at: datetime
    rank: int = 0
    rank_change: int = 0
    latest_points_delta: int = 0

    def to_dict(self) -> dict:
        return {
            "rank": self.rank,
            "match_player_id": self.match_player_id,
            "username": self.username,
            "cumulative_score": self.cumulative_score,
            "latest_reaction_ms": self.latest_reaction_ms,
            "best_reaction_ms": self.best_reaction_ms,
            "average_reaction_ms": self.average_reaction_ms,
            "correct_count": self.correct_count,
            "wrong_count": self.wrong_count,
            "false_start_count": self.false_start_count,
            "no_response_count": self.no_response_count,
            "completed_rounds": self.completed_rounds,
            "connection_status": self.connection_status,
            "rank_change": self.rank_change,
            "latest_points_delta": self.latest_points_delta,
        }


def rank_leaderboard(
    entries: Iterable[LeaderboardPlayerStats],
    previous_ranks: Optional[Dict[str, int]] = None,
) -> List[LeaderboardPlayerStats]:
    """
    Sort players deterministically by:
    1. Highest cumulative score
    2. Fastest best valid reaction time
    3. Lowest average valid reaction time
    4. Earliest join time, then match_player_id
    """
    sorted_entries = sorted(
        entries,
        key=lambda e: (
            -e.cumulative_score,
            e.best_reaction_ms if e.best_reaction_ms is not None else float("inf"),
            e.average_reaction_ms if e.average_reaction_ms is not None else float("inf"),
            e.joined_at,
            e.match_player_id,
        ),
    )
    prev = previous_ranks or {}
    for idx, entry in enumerate(sorted_entries, start=1):
        entry.rank = idx
        if entry.match_player_id in prev:
            entry.rank_change = prev[entry.match_player_id] - idx
        else:
            entry.rank_change = 0
    return sorted_entries
