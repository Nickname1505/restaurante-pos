"""Permite eliminar mesas sin perder su historial.

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("dining_tables", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.drop_index("uq_dining_tables_zone_name_ci", table_name="dining_tables")
    op.create_index(
        "uq_dining_tables_zone_name_ci", "dining_tables", ["zone_id", sa.text("lower(trim(name))")],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM dining_tables WHERE deleted_at IS NOT NULL) THEN
            RAISE EXCEPTION 'Esta revisión no puede revertirse mientras existan mesas eliminadas';
        END IF;
    END $$""")
    op.drop_index("uq_dining_tables_zone_name_ci", table_name="dining_tables")
    op.create_index(
        "uq_dining_tables_zone_name_ci", "dining_tables", ["zone_id", sa.text("lower(trim(name))")], unique=True,
    )
    op.drop_column("dining_tables", "deleted_at")
