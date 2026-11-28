"""Registra la entrega de comandas listas en Salón.

Revision ID: 0016
Revises: 0015
"""
import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("order_tickets", sa.Column("delivered_at", sa.DateTime(timezone=True)))
    op.add_column("order_tickets", sa.Column("delivered_by", sa.String(120)))
    op.create_check_constraint(
        "ck_order_tickets_delivery", "order_tickets",
        "(delivered_at IS NULL) = (delivered_by IS NULL) AND (delivered_at IS NULL OR ready_at IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint("ck_order_tickets_delivery", "order_tickets", type_="check")
    op.drop_column("order_tickets", "delivered_by")
    op.drop_column("order_tickets", "delivered_at")
