"""Agrega zonas y configuración de mesas.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dining_zones",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
    )
    op.create_index("uq_dining_zones_name_ci", "dining_zones", [sa.text("lower(trim(name))")], unique=True)
    op.create_table(
        "dining_tables",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("zone_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.ForeignKeyConstraint(["zone_id"], ["dining_zones.id"], name="fk_dining_tables_zone_id"),
        sa.CheckConstraint("capacity BETWEEN 1 AND 99", name="ck_dining_tables_capacity"),
    )
    op.create_index(
        "uq_dining_tables_zone_name_ci", "dining_tables",
        ["zone_id", sa.text("lower(trim(name))")], unique=True,
    )


def downgrade() -> None:
    op.drop_table("dining_tables")
    op.drop_table("dining_zones")
