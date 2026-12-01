"""disable Acre NFC-e integration until an alternative portal flow exists

Revision ID: 0016_disable_ac_state_setting
Revises: 0015_add_system_proxies
Create Date: 2026-12-01
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0016_disable_ac_state_setting"
down_revision = "0015_add_system_proxies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    settings = sa.table(
        "settings",
        sa.column("key", sa.String()),
        sa.column("value", sa.Text()),
        sa.column("updated_at", sa.DateTime()),
    )
    op.execute(
        settings.update()
        .where(settings.c.key == "nfce.ac.enabled")
        .values(value="false", updated_at=datetime.utcnow())
    )


def downgrade() -> None:
    settings = sa.table(
        "settings",
        sa.column("key", sa.String()),
        sa.column("value", sa.Text()),
        sa.column("updated_at", sa.DateTime()),
    )
    op.execute(
        settings.update()
        .where(settings.c.key == "nfce.ac.enabled")
        .values(value="true", updated_at=datetime.utcnow())
    )
