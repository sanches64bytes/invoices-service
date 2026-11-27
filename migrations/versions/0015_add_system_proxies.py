"""add system proxy pool and rotation cursor

Revision ID: 0015_add_system_proxies
Revises: 0014_add_to_state_setting
Create Date: 2026-11-27
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0015_add_system_proxies"
down_revision = "0014_add_to_state_setting"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "proxies",
        sa.Column("proxy_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("url", sa.Text(), nullable=False, unique=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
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
    bind = op.get_bind()
    if (
        bind.execute(
            sa.select(settings.c.key).where(settings.c.key == "nfce.proxy.next")
        ).first()
        is None
    ):
        now = datetime.utcnow()
        bind.execute(
            settings.insert().values(
                key="nfce.proxy.next", value="0", created_at=now, updated_at=now
            )
        )


def downgrade() -> None:
    op.drop_table("proxies")
    op.execute(sa.text("DELETE FROM settings WHERE key = 'nfce.proxy.next'"))
