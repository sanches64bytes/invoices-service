"""create consultation control table

Revision ID: 0001_create_consultations
Revises:
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_create_consultations"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "consultations",
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("access_key", sa.String(length=44), nullable=False),
        sa.Column("qr_code", sa.Text(), nullable=True),
        sa.Column("state", sa.String(length=2), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("response_status", sa.String(length=20), nullable=False),
        sa.Column("response_type", sa.String(length=20), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("submitted_at", sa.String(length=40), nullable=True),
        sa.Column("started_at", sa.String(length=40), nullable=True),
        sa.Column("finished_at", sa.String(length=40), nullable=True),
        sa.Column("result_json", sa.Text(), nullable=True),
        sa.Column("error_type", sa.String(length=255), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("task_id"),
    )
    op.create_index("ix_consultations_access_key", "consultations", ["access_key"])
    op.create_index("ix_consultations_state", "consultations", ["state"])


def downgrade() -> None:
    op.drop_index("ix_consultations_state", table_name="consultations")
    op.drop_index("ix_consultations_access_key", table_name="consultations")
    op.drop_table("consultations")
