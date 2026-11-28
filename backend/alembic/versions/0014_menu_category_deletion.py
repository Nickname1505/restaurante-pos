"""Retira categorías vacías conservando las referencias de productos eliminados.

Revision ID: 0014
Revises: 0013
"""
import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("menu_categories", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.drop_index("uq_menu_categories_name_ci", table_name="menu_categories")
    op.create_index("uq_menu_categories_name_ci", "menu_categories", [sa.text("lower(name)")],
                    unique=True, postgresql_where=sa.text("deleted_at IS NULL"))


def downgrade() -> None:
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM menu_categories WHERE deleted_at IS NOT NULL) THEN
            RAISE EXCEPTION 'Esta revisión no puede revertirse mientras existan categorías eliminadas';
        END IF;
    END $$""")
    op.drop_index("uq_menu_categories_name_ci", table_name="menu_categories")
    op.create_index("uq_menu_categories_name_ci", "menu_categories", [sa.text("lower(name)")], unique=True)
    op.drop_column("menu_categories", "deleted_at")
