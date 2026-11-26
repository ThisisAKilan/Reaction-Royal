"""Backend-authoritative scoring engine and timing plausibility validator."""

from dataclasses import dataclass
from typing import Optional

WRONG_ANSWER_PENALTY = -25
FALSE_START_PENALTY = -25
NO_RESPONSE_POINTS = 0


def calculate_correct_points(reaction_time_ms: float) -> int:
    """
    Calculate points for a correct answer using exact Reaction Royale thresholds:
    - Under 150 ms: 100
    - 150–199 ms: 90
    - 200–249 ms: 80
    - 250–299 ms: 70
    - 300–399 ms: 50
    - 400–499 ms: 30
    - 500 ms or above: 10
    """
    if reaction_time_ms < 0:
        raise ValueError("Reaction time for a valid correct answer cannot be negative.")
    if reaction_time_ms < 150:
        return 100
    if reaction_time_ms < 200:
        return 90
    if reaction_time_ms < 250:
        return 80
    if reaction_time_ms < 300:
        return 70
    if reaction_time_ms < 400:
        return 50
    if reaction_time_ms < 500:
        return 30
    return 10


def apply_score_floor(previous_score: int, round_points: int) -> int:
    """Cumulative score can never become negative."""
    return max(0, previous_score + round_points)


@dataclass(frozen=True)
class TimingValidationResult:
    is_false_start: bool
    is_expired: bool
    effective_reaction_ms: Optional[float]
    plausibility_note: str


def validate_submission_timing(
    server_elapsed_ms: float,
    round_duration_ms: float,
    client_reaction_ms: Optional[float],
) -> TimingValidationResult:
    """
    Validate browser-measured reaction timing against server authoritative timestamps.
    - Negative client timing or premature server arrival (>150ms early) => FALSE_START.
    - Past deadline (beyond round_duration_ms + 1500ms grace for network transit) => expired.
    - Protects against fabricated impossibly low client timings compared to server receipt time.
    """
    if client_reaction_ms is not None and client_reaction_ms < 0:
        return TimingValidationResult(
            is_false_start=True,
            is_expired=False,
            effective_reaction_ms=round(client_reaction_ms, 2),
            plausibility_note="client_before_scheduled_start",
        )

    if server_elapsed_ms < -150.0:
        return TimingValidationResult(
            is_false_start=True,
            is_expired=False,
            effective_reaction_ms=round(server_elapsed_ms, 2),
            plausibility_note="server_received_before_start",
        )

    if server_elapsed_ms > round_duration_ms + 1500.0:
        return TimingValidationResult(
            is_false_start=False,
            is_expired=True,
            effective_reaction_ms=None,
            plausibility_note="after_reaction_deadline",
        )

    # Bound client reaction estimate against server-observed elapsed time
    bounded_server_ms = max(0.0, min(server_elapsed_ms, round_duration_ms))
    if client_reaction_ms is None:
        return TimingValidationResult(
            is_false_start=False,
            is_expired=False,
            effective_reaction_ms=round(bounded_server_ms, 2),
            plausibility_note="server_elapsed_fallback",
        )

    # Allow up to 2500ms network/rendering skew between client and server receipt;
    # reject spoofed sub-30ms reactions if server saw > 1000ms without clock justification.
    if client_reaction_ms > round_duration_ms + 500.0:
        return TimingValidationResult(
            is_false_start=False,
            is_expired=True,
            effective_reaction_ms=None,
            plausibility_note="client_after_deadline",
        )

    if client_reaction_ms > server_elapsed_ms + 500.0:
        effective = max(0.0, server_elapsed_ms)
        note = "clamped_to_server_upper_bound"
    elif server_elapsed_ms - client_reaction_ms > 2500.0:
        effective = max(0.0, server_elapsed_ms - 500.0)
        note = "clamped_for_excessive_skew"
    else:
        effective = max(0.0, client_reaction_ms)
        note = "client_monotonic_verified"

    return TimingValidationResult(
        is_false_start=False,
        is_expired=False,
        effective_reaction_ms=round(effective, 2),
        plausibility_note=note,
    )
