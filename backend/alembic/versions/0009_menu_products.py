"""Agrega el catálogo mínimo para capturar comandas.

Revision ID: 0009
Revises: 0008
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "menu_products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("category", sa.String(60), nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.CheckConstraint("price_cents BETWEEN 0 AND 99999999", name="ck_menu_products_price"),
    )
    op.create_index("uq_menu_products_category_name_ci", "menu_products",
                    [sa.text("lower(category)"), sa.text("lower(name)")], unique=True)


def downgrade() -> None:
    op.drop_table("menu_products")
