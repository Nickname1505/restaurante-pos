"""Registra la versión del PIN para detectar ediciones simultáneas.

Revision ID: 0019
Revises: 0018
"""
import sqlalchemy as sa
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("employees", sa.Column("pin_revision", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    op.drop_column("employees", "pin_revision")
