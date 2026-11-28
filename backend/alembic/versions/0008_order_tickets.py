"""Agrega comandas ligadas a las atenciones de Salón.

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "order_tickets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("visit_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("dining_visits.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(120), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("sent_by", sa.String(120)),
        sa.CheckConstraint("(sent_at IS NULL) = (sent_by IS NULL)", name="ck_order_tickets_dispatch"),
    )
    op.create_index("ix_order_tickets_visit", "order_tickets", ["visit_id", "created_at"])
    op.create_index(
        "uq_order_tickets_draft_visit", "order_tickets", ["visit_id"],
        unique=True, postgresql_where=sa.text("sent_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("order_tickets")
