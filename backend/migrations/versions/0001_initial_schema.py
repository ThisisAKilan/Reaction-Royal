"""Initial Reaction Royale schema.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-26 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "matches",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("room_id", sa.String(length=16), nullable=False),
        sa.Column("host_session_id", sa.String(length=36), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("max_rounds", sa.Integer(), nullable=False),
        sa.Column("current_round", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("max_rounds >= 1 AND max_rounds <= 20", name="ck_matches_max_rounds"),
        sa.CheckConstraint("current_round >= 0 AND current_round <= 20", name="ck_matches_current_round"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_matches_room_id", "matches", ["room_id"], unique=True)
    op.create_index("ix_matches_status", "matches", ["status"], unique=False)

    op.create_table(
        "players",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("display_name", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "host_sessions",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("match_id", sa.String(length=36), nullable=False),
        sa.Column("token_hash", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_host_sessions_match_id", "host_sessions", ["match_id"], unique=False)
    op.create_index("ix_host_sessions_token_hash", "host_sessions", ["token_hash"], unique=True)

    op.create_table(
        "match_players",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("match_id", sa.String(length=36), nullable=False),
        sa.Column("player_id", sa.String(length=36), nullable=False),
        sa.Column("display_name", sa.String(length=32), nullable=False),
        sa.Column("normalized_name", sa.String(length=32), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("cumulative_score", sa.Integer(), nullable=False),
        sa.Column("connection_status", sa.String(length=16), nullable=False),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("cumulative_score >= 0", name="ck_match_players_non_negative_score"),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["player_id"], ["players.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("match_id", "normalized_name", name="uq_match_player_username"),
    )
    op.create_index("ix_match_players_match_id", "match_players", ["match_id"], unique=False)
    op.create_index("ix_match_players_player_id", "match_players", ["player_id"], unique=False)
    op.create_index("ix_match_players_session_id", "match_players", ["session_id"], unique=True)
    op.create_index("ix_match_players_match_score", "match_players", ["match_id", "cumulative_score"], unique=False)

    op.create_table(
        "rounds",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("match_id", sa.String(length=36), nullable=False),
        sa.Column("round_number", sa.Integer(), nullable=False),
        sa.Column("target_button_id", sa.String(length=32), nullable=False),
        sa.Column("target_number", sa.Integer(), nullable=False),
        sa.Column("target_colour", sa.String(length=16), nullable=False),
        sa.Column("grid_data", sa.JSON(), nullable=False),
        sa.Column("eligible_player_ids", sa.JSON(), nullable=False),
        sa.Column("scheduled_start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reaction_deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("round_number >= 1 AND round_number <= 20", name="ck_rounds_round_number"),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("match_id", "round_number", name="uq_match_round_number"),
    )
    op.create_index("ix_rounds_match_id", "rounds", ["match_id"], unique=False)
    op.create_index("ix_rounds_status", "rounds", ["status"], unique=False)

    op.create_table(
        "round_buttons",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("round_id", sa.String(length=36), nullable=False),
        sa.Column("button_id", sa.String(length=32), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("colour", sa.String(length=16), nullable=False),
        sa.Column("grid_position", sa.Integer(), nullable=False),
        sa.Column("row_number", sa.Integer(), nullable=False),
        sa.Column("column_number", sa.Integer(), nullable=False),
        sa.CheckConstraint("grid_position >= 0 AND grid_position < 30", name="ck_round_buttons_pos"),
        sa.ForeignKeyConstraint(["round_id"], ["rounds.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("round_id", "button_id", name="uq_round_button_id"),
        sa.UniqueConstraint("round_id", "grid_position", name="uq_round_grid_position"),
        sa.UniqueConstraint("round_id", "number", "colour", name="uq_round_number_colour"),
    )
    op.create_index("ix_round_buttons_round_id", "round_buttons", ["round_id"], unique=False)

    op.create_table(
        "player_round_results",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("round_id", sa.String(length=36), nullable=False),
        sa.Column("match_player_id", sa.String(length=36), nullable=False),
        sa.Column("selected_button_id", sa.String(length=32), nullable=True),
        sa.Column("selected_number", sa.Integer(), nullable=True),
        sa.Column("selected_colour", sa.String(length=16), nullable=True),
        sa.Column("reaction_time_ms", sa.Float(), nullable=True),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("result_status", sa.String(length=24), nullable=False),
        sa.Column("client_event_timestamp", sa.Float(), nullable=True),
        sa.Column("server_received_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("clock_offset_ms", sa.Float(), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["match_player_id"], ["match_players.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["round_id"], ["rounds.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("round_id", "match_player_id", name="uq_player_one_attempt_per_round"),
    )
    op.create_index("ix_player_round_results_round_id", "player_round_results", ["round_id"], unique=False)
    op.create_index("ix_player_round_results_match_player_id", "player_round_results", ["match_player_id"], unique=False)

    op.create_table(
        "match_events",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("match_id", sa.String(length=36), nullable=False),
        sa.Column("round_id", sa.String(length=36), nullable=True),
        sa.Column("player_id", sa.String(length=36), nullable=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("event_payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["match_id"], ["matches.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["round_id"], ["rounds.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_match_events_match_id", "match_events", ["match_id"], unique=False)
    op.create_index("ix_match_events_round_id", "match_events", ["round_id"], unique=False)
    op.create_index("ix_match_events_event_type", "match_events", ["event_type"], unique=False)


def downgrade() -> None:
    op.drop_table("match_events")
    op.drop_table("player_round_results")
    op.drop_table("round_buttons")
    op.drop_table("rounds")
    op.drop_table("match_players")
    op.drop_table("host_sessions")
    op.drop_table("players")
    op.drop_table("matches")
