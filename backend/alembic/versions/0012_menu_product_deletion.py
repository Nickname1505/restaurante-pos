"""Retira productos del catálogo conservando las partidas históricas.

Revision ID: 0012
Revises: 0011
"""
import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("menu_products", sa.Column("deleted_at", sa.DateTime(timezone=True)))
    op.drop_index("uq_menu_products_category_name_ci", table_name="menu_products")
    op.create_index(
        "uq_menu_products_category_name_ci", "menu_products", [sa.text("lower(category)"), sa.text("lower(name)")],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index("ix_order_lines_product", "order_lines", ["product_id"])


def downgrade() -> None:
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM menu_products WHERE deleted_at IS NOT NULL) THEN
            RAISE EXCEPTION 'Esta revisión no puede revertirse mientras existan productos eliminados';
        END IF;
    END $$""")
    op.drop_index("ix_order_lines_product", table_name="order_lines")
    op.drop_index("uq_menu_products_category_name_ci", table_name="menu_products")
    op.create_index("uq_menu_products_category_name_ci", "menu_products",
                    [sa.text("lower(category)"), sa.text("lower(name)")], unique=True)
    op.drop_column("menu_products", "deleted_at")
