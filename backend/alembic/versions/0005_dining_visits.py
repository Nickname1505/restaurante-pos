"""Registra la atención abierta y el historial de liberaciones por mesa.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dining_visits",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("table_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("dining_tables.id"), nullable=False),
        sa.Column("people", sa.Integer(), nullable=False),
        sa.Column("opened_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("opened_by", sa.String(120), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.Column("closed_by", sa.String(120)),
        sa.CheckConstraint("people BETWEEN 1 AND 99", name="ck_dining_visits_people"),
        sa.CheckConstraint("(closed_at IS NULL) = (closed_by IS NULL)", name="ck_dining_visits_closure"),
    )
    op.create_index(
        "uq_dining_visits_open_table", "dining_visits", ["table_id"],
        unique=True, postgresql_where=sa.text("closed_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("dining_visits")
