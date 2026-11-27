"""Pydantic request and response schemas for REST and WebSocket APIs."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ButtonSchema(BaseModel):
    button_id: str
    number: int
    colour: str
    position: int
    row: int
    column: int


class CreateRoomRequest(BaseModel):
    duration_minutes: int = Field(default=3, ge=1, le=120)


class CreateRoomResponse(BaseModel):
    match_id: str
    room_id: str
    host_session_id: str
    host_token: str
    joining_url: str
    qr_url: str
    duration_minutes: int
    status: str
    created_at: datetime


class JoinRoomRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=32)


class JoinRoomResponse(BaseModel):
    match_id: str
    room_id: str
    match_player_id: str
    player_id: str
    username: str
    session_token: str
    cumulative_score: int
    match_status: str
    current_round: int
    eligible_for_current_round: bool
    waiting_for_next_round: bool


class ReconnectRequest(BaseModel):
    role: str = Field(..., pattern="^(host|player)$")
    token: str = Field(..., min_length=8)


class SubmitAnswerRequest(BaseModel):
    round_id: str
    button_id: str
    client_reaction_ms: Optional[float] = None
    client_event_timestamp: Optional[float] = None
    clock_offset_ms: Optional[float] = None


class LeaderboardEntrySchema(BaseModel):
    rank: int
    match_player_id: str
    username: str
    cumulative_score: int
    latest_reaction_ms: Optional[float] = None
    best_reaction_ms: Optional[float] = None
    average_reaction_ms: Optional[float] = None
    correct_count: int
    wrong_count: int
    false_start_count: int
    no_response_count: int
    completed_rounds: int
    connection_status: str
    rank_change: int = 0
    latest_points_delta: int = 0


class RoundSummarySchema(BaseModel):
    round_id: str
    round_number: int
    status: str
    target_button_id: Optional[str] = None
    target_number: Optional[int] = None
    target_colour: Optional[str] = None
    scheduled_start_at: datetime
    reaction_deadline: datetime
    eligible_count: int
    submitted_count: int
    correct_count: int
    wrong_count: int
    false_start_count: int
    no_response_count: int
    fastest_reaction_ms: Optional[float] = None
    average_reaction_ms: Optional[float] = None
    highest_round_points: Optional[int] = None


class RoomDetailResponse(BaseModel):
    match_id: str
    room_id: str
    status: str
    duration_minutes: int
    current_round: int
    completed_rounds: int
    joining_url: str
    qr_url: str
    total_participants: int
    connected_participants: int
    disconnected_participants: int
    created_at: datetime
    started_at: Optional[datetime] = None
    deadline_at: Optional[datetime] = None
    deadline_epoch_ms: Optional[float] = None
    finished_at: Optional[datetime] = None
    active_round: Optional[Dict[str, Any]] = None
    leaderboard: List[LeaderboardEntrySchema] = Field(default_factory=list)


class LeaderboardResponse(BaseModel):
    room_id: str
    match_status: str
    current_round: int
    total_players: int
    page: int
    page_size: int
    entries: List[LeaderboardEntrySchema]


class MatchResultsResponse(BaseModel):
    match_id: str
    room_id: str
    status: str
    total_rounds_completed: int
    duration_minutes: int
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    duration_seconds: Optional[float]
    fastest_reaction_ms: Optional[float]
    fastest_player: Optional[str]
    champion: Optional[LeaderboardEntrySchema]
    podium: List[LeaderboardEntrySchema]
    leaderboard: List[LeaderboardEntrySchema]
    rounds: List[RoundSummarySchema]
