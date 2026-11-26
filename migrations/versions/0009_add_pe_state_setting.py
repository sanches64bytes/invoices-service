"""seed the persisted Pernambuco state setting

Revision ID: 0009_add_pe_state_setting
Revises: 0008_add_pa_state_setting
Create Date: 2026-11-26
"""

from datetime import datetime

import sqlalchemy as sa
from alembic import op

revision = "0009_add_pe_state_setting"
down_revision = "0008_add_pa_state_setting"
branch_labels = None
depends_on = None


def upgrade() -> None:
    settings = sa.table(
        "settings",
        sa.column("key", sa.String()),
        sa.column("value", sa.Text()),
        sa.column("created_at", sa.DateTime()),
        sa.column("updated_at", sa.DateTime()),
    )
    bind = op.get_bind()
    exists = bind.execute(
        sa.select(settings.c.key).where(settings.c.key == "nfce.pe.enabled")
    ).first()
    if exists is None:
        now = datetime.utcnow()
        bind.execute(
            settings.insert().values(
                key="nfce.pe.enabled",
                value="true",
                created_at=now,
                updated_at=now,
            )
        )


def downgrade() -> None:
    op.execute(sa.text("DELETE FROM settings WHERE key = 'nfce.pe.enabled'"))
