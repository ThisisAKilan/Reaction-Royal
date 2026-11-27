"""Use time-based matches and expand each round to 40 buttons.

Revision ID: 0002_time_based_matches_and_40_buttons
Revises: 0001_initial_schema
Create Date: 2026-11-27 00:00:00.000000
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_time_based_matches_and_40_buttons"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("matches") as batch_op:
        batch_op.drop_constraint("ck_matches_max_rounds", type_="check")
        batch_op.drop_constraint("ck_matches_current_round", type_="check")
        batch_op.drop_column("max_rounds")
        batch_op.add_column(
            sa.Column("duration_minutes", sa.Integer(), nullable=False, server_default="3")
        )
        batch_op.add_column(sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.create_check_constraint("ck_matches_duration_minutes", "duration_minutes >= 1")

    with op.batch_alter_table("rounds") as batch_op:
        batch_op.drop_constraint("ck_rounds_round_number", type_="check")
        batch_op.create_check_constraint("ck_rounds_round_number", "round_number >= 1")

    with op.batch_alter_table("round_buttons") as batch_op:
        batch_op.drop_constraint("ck_round_buttons_pos", type_="check")
        batch_op.create_check_constraint(
            "ck_round_buttons_pos", "grid_position >= 0 AND grid_position < 40"
        )


def downgrade() -> None:
    with op.batch_alter_table("round_buttons") as batch_op:
        batch_op.drop_constraint("ck_round_buttons_pos", type_="check")
        batch_op.create_check_constraint(
            "ck_round_buttons_pos", "grid_position >= 0 AND grid_position < 30"
        )

    with op.batch_alter_table("rounds") as batch_op:
        batch_op.drop_constraint("ck_rounds_round_number", type_="check")
        batch_op.create_check_constraint(
            "ck_rounds_round_number", "round_number >= 1 AND round_number <= 20"
        )

    with op.batch_alter_table("matches") as batch_op:
        batch_op.drop_constraint("ck_matches_duration_minutes", type_="check")
        batch_op.drop_column("deadline_at")
        batch_op.drop_column("duration_minutes")
        batch_op.add_column(sa.Column("max_rounds", sa.Integer(), nullable=False, server_default="20"))
        batch_op.create_check_constraint("ck_matches_current_round", "current_round >= 0 AND current_round <= 20")
        batch_op.create_check_constraint("ck_matches_max_rounds", "max_rounds >= 1 AND max_rounds <= 20")
