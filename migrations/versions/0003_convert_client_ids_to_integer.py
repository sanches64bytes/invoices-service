"""convert legacy UUID client identifiers to integers

Revision ID: 0003_convert_client_ids_to_integer
Revises: 0002_add_clients_and_ownership
Create Date: 2026-11-26
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_convert_client_ids_to_integer"
down_revision = "0002_add_clients_and_ownership"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    client_id_type = next(
        column["type"]
        for column in sa.inspect(bind).get_columns("clients")
        if column["name"] == "client_id"
    )
    if isinstance(client_id_type, sa.Integer):
        return

    clients = sa.table(
        "clients",
        sa.column("client_id", sa.String()),
        sa.column("auth_token_hash", sa.String()),
        sa.column("webhook_url", sa.Text()),
        sa.column("webhook_token", sa.Text()),
        sa.column("enabled", sa.Boolean()),
        sa.column("created_at", sa.DateTime()),
        sa.column("updated_at", sa.DateTime()),
    )
    rows = bind.execute(sa.select(clients)).mappings().all()

    op.create_table(
        "clients_new",
        sa.Column("client_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("auth_token_hash", sa.String(length=64), nullable=False),
        sa.Column("webhook_url", sa.Text(), nullable=True),
        sa.Column("webhook_token", sa.Text(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("auth_token_hash"),
    )
    for new_id, row in enumerate(rows, start=1):
        bind.execute(
            sa.text(
                """INSERT INTO clients_new
                (client_id, auth_token_hash, webhook_url, webhook_token,
                 enabled, created_at, updated_at)
                VALUES (:id, :auth, :url, :webhook, :enabled, :created, :updated)"""
            ),
            {
                "id": new_id,
                "auth": row["auth_token_hash"],
                "url": row["webhook_url"],
                "webhook": row["webhook_token"],
                "enabled": row["enabled"],
                "created": row["created_at"],
                "updated": row["updated_at"],
            },
        )

    consultations = sa.table(
        "consultations",
        sa.column("task_id", sa.String()),
        sa.column("client_id", sa.String()),
    )
    for new_id, row in enumerate(rows, start=1):
        bind.execute(
            consultations.update()
            .where(consultations.c.client_id == row["client_id"])
            .values(client_id=new_id)
        )

    op.drop_table("clients")
    op.rename_table("clients_new", "clients")
    op.create_index("ix_clients_auth_token_hash", "clients", ["auth_token_hash"])
    with op.batch_alter_table("consultations") as batch:
        batch.alter_column(
            "client_id",
            existing_type=sa.String(length=36),
            type_=sa.Integer(),
        )


def downgrade() -> None:
    raise NotImplementedError("Downgrade da conversão de IDs não é suportado.")
