"""Agrega partidas, precios históricos y revisión de comandas.

Revision ID: 0010
Revises: 0009
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("order_tickets", sa.Column("revision", sa.Integer(), nullable=False, server_default=sa.text("1")))
    op.create_table(
        "order_lines",
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("order_tickets.id"), primary_key=True),
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("product_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("menu_products.id"), nullable=False),
        sa.Column("product_name", sa.String(80), nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(240), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity BETWEEN 1 AND 99", name="ck_order_lines_quantity"),
        sa.CheckConstraint("price_cents BETWEEN 0 AND 99999999", name="ck_order_lines_price"),
    )


def downgrade() -> None:
    op.drop_table("order_lines")
    op.drop_column("order_tickets", "revision")
