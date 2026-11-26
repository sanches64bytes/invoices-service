"""add clients and consultation ownership

Revision ID: 0002_add_clients_and_ownership
Revises: 0001_create_consultations
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_add_clients_and_ownership"
down_revision = "0001_create_consultations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "clients",
        sa.Column("client_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("auth_token_hash", sa.String(length=64), nullable=False),
        sa.Column("webhook_url", sa.Text(), nullable=True),
        sa.Column("webhook_token", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("client_id"),
        sa.UniqueConstraint("auth_token_hash"),
    )
    op.create_index("ix_clients_auth_token_hash", "clients", ["auth_token_hash"])
    op.add_column(
        "consultations",
        sa.Column("client_id", sa.Integer(), nullable=True),
    )
    op.create_index("ix_consultations_client_id", "consultations", ["client_id"])


def downgrade() -> None:
    op.drop_index("ix_consultations_client_id", table_name="consultations")
    op.drop_column("consultations", "client_id")
    op.drop_index("ix_clients_auth_token_hash", table_name="clients")
    op.drop_table("clients")
