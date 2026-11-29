"""Guarda el cobro de cada atención de mesa.

Revision ID: 0017
Revises: 0016
"""
import sqlalchemy as sa
from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "table_payments",
        sa.Column("visit_id", sa.Uuid(), sa.ForeignKey("dining_visits.id"), primary_key=True),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("table_name", sa.String(80), nullable=False),
        sa.Column("zone_name", sa.String(80), nullable=False),
        sa.Column("method", sa.String(16), nullable=False),
        sa.Column("total_cents", sa.BigInteger(), nullable=False),
        sa.Column("received_cents", sa.BigInteger()),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_by", sa.String(120), nullable=False),
        sa.Column("paid_by_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("total_cents >= 0", name="ck_table_payments_total"),
        sa.CheckConstraint(
            "(method = 'efectivo' AND received_cents IS NOT NULL AND received_cents >= total_cents) OR "
            "(method IN ('tarjeta', 'transferencia') AND received_cents IS NULL)",
            name="ck_table_payments_method_amount",
        ),
    )
    op.create_index("ix_table_payments_history", "table_payments", ["paid_at", "visit_id"])


def downgrade() -> None:
    op.drop_table("table_payments")
