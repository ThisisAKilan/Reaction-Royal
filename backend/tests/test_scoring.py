"""Unit tests for every scoring boundary, floor clamping, timing, and leaderboard tie-breakers."""

from datetime import datetime, timedelta, timezone
import pytest

from app.game.leaderboard import LeaderboardPlayerStats, rank_leaderboard
from app.game.scoring import (
    FALSE_START_PENALTY,
    NO_RESPONSE_POINTS,
    WRONG_ANSWER_PENALTY,
    apply_score_floor,
    calculate_correct_points,
    validate_submission_timing,
)


@pytest.mark.parametrize(
    "reaction_ms,expected_points",
    [
        (0, 100),
        (149, 100),
        (149.99, 100),
        (150, 90),
        (199, 90),
        (199.99, 90),
        (200, 80),
        (249, 80),
        (250, 70),
        (299, 70),
        (300, 50),
        (399, 50),
        (400, 30),
        (499, 30),
        (500, 10),
        (2500, 10),
    ],
)
def test_scoring_boundaries(reaction_ms, expected_points):
    assert calculate_correct_points(reaction_ms) == expected_points


def test_penalties_and_zero_floor():
    assert WRONG_ANSWER_PENALTY == -25
    assert FALSE_START_PENALTY == -25
    assert NO_RESPONSE_POINTS == 0
    assert apply_score_floor(0, -25) == 0
    assert apply_score_floor(10, -25) == 0
    assert apply_score_floor(50, -25) == 25
    assert apply_score_floor(100, 90) == 190


def test_timing_validation_false_start_and_expiry():
    fs = validate_submission_timing(server_elapsed_ms=-250, round_duration_ms=20000, client_reaction_ms=-200)
    assert fs.is_false_start is True

    expired = validate_submission_timing(server_elapsed_ms=22500, round_duration_ms=20000, client_reaction_ms=21000)
    assert expired.is_expired is True

    valid = validate_submission_timing(server_elapsed_ms=420, round_duration_ms=20000, client_reaction_ms=340)
    assert not valid.is_false_start and not valid.is_expired
    assert valid.effective_reaction_ms == 340.0


def test_leaderboard_deterministic_tie_breaking():
    t0 = datetime(2026, 1, 1, tzinfo=timezone.utc)
    p1 = LeaderboardPlayerStats(
        match_player_id="p1",
        username="Alpha",
        cumulative_score=200,
        latest_reaction_ms=300,
        best_reaction_ms=190,
        average_reaction_ms=240,
        correct_count=2,
        wrong_count=0,
        false_start_count=0,
        no_response_count=0,
        completed_rounds=2,
        connection_status="CONNECTED",
        joined_at=t0,
    )
    p2 = LeaderboardPlayerStats(
        match_player_id="p2",
        username="Beta",
        cumulative_score=200,
        latest_reaction_ms=210,
        best_reaction_ms=170,  # faster best wins tie!
        average_reaction_ms=250,
        correct_count=2,
        wrong_count=0,
        false_start_count=0,
        no_response_count=0,
        completed_rounds=2,
        connection_status="CONNECTED",
        joined_at=t0 + timedelta(seconds=5),
    )
    p3 = LeaderboardPlayerStats(
        match_player_id="p3",
        username="Gamma",
        cumulative_score=200,
        latest_reaction_ms=200,
        best_reaction_ms=170,
        average_reaction_ms=205,  # same best as p2, faster avg wins!
        correct_count=2,
        wrong_count=0,
        false_start_count=0,
        no_response_count=0,
        completed_rounds=2,
        connection_status="CONNECTED",
        joined_at=t0 + timedelta(seconds=10),
    )
    ranked = rank_leaderboard([p1, p2, p3])
    assert [r.username for r in ranked] == ["Gamma", "Beta", "Alpha"]
    assert [r.rank for r in ranked] == [1, 2, 3]
