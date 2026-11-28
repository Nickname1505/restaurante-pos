"""Convierte las categorías de productos en registros reutilizables.

Revision ID: 0013
Revises: 0012
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "menu_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(60), nullable=False),
    )
    op.create_index("uq_menu_categories_name_ci", "menu_categories", [sa.text("lower(name)")], unique=True)
    op.add_column("menu_products", sa.Column("category_id", postgresql.UUID(as_uuid=True)))
    op.execute("""INSERT INTO menu_categories (id, name)
        SELECT gen_random_uuid(), min(category) FROM menu_products GROUP BY lower(category)""")
    op.execute("""UPDATE menu_products AS product SET category_id = category.id
        FROM menu_categories AS category WHERE lower(product.category) = lower(category.name)""")
    op.alter_column("menu_products", "category_id", nullable=False)
    op.create_foreign_key("fk_menu_products_category_id", "menu_products", "menu_categories", ["category_id"], ["id"])
    op.drop_index("uq_menu_products_category_name_ci", table_name="menu_products")
    op.create_index(
        "uq_menu_products_category_name_ci", "menu_products", ["category_id", sa.text("lower(name)")],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_column("menu_products", "category")


def downgrade() -> None:
    op.add_column("menu_products", sa.Column("category", sa.String(60)))
    op.execute("""UPDATE menu_products AS product SET category = category.name
        FROM menu_categories AS category WHERE product.category_id = category.id""")
    op.alter_column("menu_products", "category", nullable=False)
    op.drop_index("uq_menu_products_category_name_ci", table_name="menu_products")
    op.create_index(
        "uq_menu_products_category_name_ci", "menu_products", [sa.text("lower(category)"), sa.text("lower(name)")],
        unique=True, postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_constraint("fk_menu_products_category_id", "menu_products", type_="foreignkey")
    op.drop_column("menu_products", "category_id")
    op.drop_table("menu_categories")
