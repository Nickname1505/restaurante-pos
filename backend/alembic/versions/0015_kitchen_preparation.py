"""Registra el inicio y fin de la preparación en cocina.

Revision ID: 0015
Revises: 0014
"""
import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("order_tickets", sa.Column("preparation_started_at", sa.DateTime(timezone=True)))
    op.add_column("order_tickets", sa.Column("preparation_started_by", sa.String(120)))
    op.add_column("order_tickets", sa.Column("ready_at", sa.DateTime(timezone=True)))
    op.add_column("order_tickets", sa.Column("ready_by", sa.String(120)))
    op.create_check_constraint(
        "ck_order_tickets_preparation", "order_tickets",
        "(preparation_started_at IS NULL) = (preparation_started_by IS NULL) AND (preparation_started_at IS NULL OR sent_at IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_order_tickets_ready", "order_tickets",
        "(ready_at IS NULL) = (ready_by IS NULL) AND (ready_at IS NULL OR preparation_started_at IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_order_tickets_ready", "order_tickets", type_="check")
    op.drop_constraint("ck_order_tickets_preparation", "order_tickets", type_="check")
    op.drop_column("order_tickets", "ready_by")
    op.drop_column("order_tickets", "ready_at")
    op.drop_column("order_tickets", "preparation_started_by")
    op.drop_column("order_tickets", "preparation_started_at")
