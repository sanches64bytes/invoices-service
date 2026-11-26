"""add persisted service settings

Revision ID: 0004_add_service_settings
Revises: 0003_convert_client_ids_to_integer
Create Date: 2026-11-26
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0004_add_service_settings"
down_revision = "0003_convert_client_ids_to_integer"
branch_labels = None
depends_on = None

DEFAULT_STATE_SETTINGS = (
    ("nfce.ba.enabled", "true"),
    ("nfce.ac.enabled", "true"),
    ("nfce.al.enabled", "true"),
    ("nfce.am.enabled", "true"),
    ("nfce.ap.enabled", "false"),
    ("nfce.rj.enabled", "true"),
    ("nfce.sp.enabled", "true"),
)


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("settings"):
        op.create_table(
            "settings",
            sa.Column("key", sa.String(length=100), primary_key=True),
            sa.Column("value", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
        )
    settings = sa.table(
        "settings",
        sa.column("key", sa.String()),
        sa.column("value", sa.Text()),
        sa.column("created_at", sa.DateTime()),
        sa.column("updated_at", sa.DateTime()),
    )
    now = datetime.utcnow()
    existing = {row[0] for row in bind.execute(sa.select(settings.c.key)).all()}
    rows = [
        {
            "key": key,
            "value": value,
            "created_at": now,
            "updated_at": now,
        }
        for key, value in DEFAULT_STATE_SETTINGS
        if key not in existing
    ]
    if rows:
        bind.execute(settings.insert(), rows)


def downgrade() -> None:
    op.drop_table("settings")
