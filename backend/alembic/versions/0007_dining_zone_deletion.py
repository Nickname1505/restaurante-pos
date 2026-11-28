"""Permite eliminar zonas vacías sin perder sus referencias históricas.

Revision ID: 0007
Revises: 0006
"""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dining_zones", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.drop_index("uq_dining_zones_name_ci", table_name="dining_zones")
    op.create_index(
        "uq_dining_zones_name_ci", "dining_zones", [sa.text("lower(trim(name))")],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM dining_zones WHERE deleted_at IS NOT NULL) THEN
            RAISE EXCEPTION 'Esta revisión no puede revertirse mientras existan zonas eliminadas';
        END IF;
    END $$""")
    op.drop_index("uq_dining_zones_name_ci", table_name="dining_zones")
    op.create_index("uq_dining_zones_name_ci", "dining_zones", [sa.text("lower(trim(name))")], unique=True)
    op.drop_column("dining_zones", "deleted_at")
