"""SQLAlchemy 2.0 ORM models for Reaction Royale."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    room_id: Mapped[str] = mapped_column(String(16), unique=True, index=True, nullable=False)
    host_session_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="LOBBY", nullable=False, index=True)
    max_rounds: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    current_round: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    match_players: Mapped[List["MatchPlayer"]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    rounds: Mapped[List["Round"]] = relationship(
        back_populates="match", cascade="all, delete-orphan", order_by="Round.round_number"
    )
    host_sessions: Mapped[List["HostSession"]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )
    events: Mapped[List["MatchEvent"]] = relationship(
        back_populates="match", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("max_rounds >= 1 AND max_rounds <= 20", name="ck_matches_max_rounds"),
        CheckConstraint("current_round >= 0 AND current_round <= 20", name="ck_matches_current_round"),
    )


class Player(Base):
    __tablename__ = "players"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    display_name: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    match_players: Mapped[List["MatchPlayer"]] = relationship(back_populates="player")


class MatchPlayer(Base):
    __tablename__ = "match_players"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    match_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    player_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    display_name: Mapped[str] = mapped_column(String(32), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(32), nullable=False)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    cumulative_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    connection_status: Mapped[str] = mapped_column(String(16), default="CONNECTED", nullable=False)
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    match: Mapped["Match"] = relationship(back_populates="match_players")
    player: Mapped["Player"] = relationship(back_populates="match_players")
    round_results: Mapped[List["PlayerRoundResult"]] = relationship(
        back_populates="match_player", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("match_id", "normalized_name", name="uq_match_player_username"),
        CheckConstraint("cumulative_score >= 0", name="ck_match_players_non_negative_score"),
        Index("ix_match_players_match_score", "match_id", "cumulative_score"),
    )


class Round(Base):
    __tablename__ = "rounds"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    match_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    round_number: Mapped[int] = mapped_column(Integer, nullable=False)
    target_button_id: Mapped[str] = mapped_column(String(32), nullable=False)
    target_number: Mapped[int] = mapped_column(Integer, nullable=False)
    target_colour: Mapped[str] = mapped_column(String(16), nullable=False)
    grid_data: Mapped[list] = mapped_column(JSON, nullable=False)
    eligible_player_ids: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    scheduled_start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reaction_deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="PREPARING", nullable=False, index=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    match: Mapped["Match"] = relationship(back_populates="rounds")
    buttons: Mapped[List["RoundButton"]] = relationship(
        back_populates="round", cascade="all, delete-orphan", order_by="RoundButton.grid_position"
    )
    results: Mapped[List["PlayerRoundResult"]] = relationship(
        back_populates="round", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("match_id", "round_number", name="uq_match_round_number"),
        CheckConstraint("round_number >= 1 AND round_number <= 20", name="ck_rounds_round_number"),
    )


class RoundButton(Base):
    __tablename__ = "round_buttons"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    round_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rounds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    button_id: Mapped[str] = mapped_column(String(32), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    colour: Mapped[str] = mapped_column(String(16), nullable=False)
    grid_position: Mapped[int] = mapped_column(Integer, nullable=False)
    row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    column_number: Mapped[int] = mapped_column(Integer, nullable=False)

    round: Mapped["Round"] = relationship(back_populates="buttons")

    __table_args__ = (
        UniqueConstraint("round_id", "button_id", name="uq_round_button_id"),
        UniqueConstraint("round_id", "grid_position", name="uq_round_grid_position"),
        UniqueConstraint("round_id", "number", "colour", name="uq_round_number_colour"),
        CheckConstraint("grid_position >= 0 AND grid_position < 30", name="ck_round_buttons_pos"),
    )


class PlayerRoundResult(Base):
    __tablename__ = "player_round_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    round_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("rounds.id", ondelete="CASCADE"), nullable=False, index=True
    )
    match_player_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("match_players.id", ondelete="CASCADE"), nullable=False, index=True
    )
    selected_button_id: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    selected_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    selected_colour: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    reaction_time_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    points: Mapped[int] = mapped_column(Integer, nullable=False)
    result_status: Mapped[str] = mapped_column(String(24), nullable=False)
    client_event_timestamp: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    server_received_timestamp: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    clock_offset_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    round: Mapped["Round"] = relationship(back_populates="results")
    match_player: Mapped["MatchPlayer"] = relationship(back_populates="round_results")

    __table_args__ = (
        UniqueConstraint("round_id", "match_player_id", name="uq_player_one_attempt_per_round"),
    )


class HostSession(Base):
    __tablename__ = "host_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    match_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    match: Mapped["Match"] = relationship(back_populates="host_sessions")


class MatchEvent(Base):
    __tablename__ = "match_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    match_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("matches.id", ondelete="CASCADE"), nullable=False, index=True
    )
    round_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("rounds.id", ondelete="SET NULL"), nullable=True, index=True
    )
    player_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_payload: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    match: Mapped["Match"] = relationship(back_populates="events")
