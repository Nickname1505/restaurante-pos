"""Remedia H01-H14: revocación, nombres únicos, auditoría y bloqueo persistente.

Revision ID: 0003
Revises: 0002
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE employees IN EXCLUSIVE MODE"))
    duplicates = connection.execute(sa.text(
        "SELECT 1 FROM employees GROUP BY lower(trim(name)) HAVING count(*) > 1 LIMIT 1"
    )).first()
    if duplicates:
        # No borrar ni renombrar personas silenciosamente durante una migración.
        raise RuntimeError("Hay nombres de empleado duplicados; resolverlos antes de aplicar 0003")
    op.add_column("employees", sa.Column("token_version", sa.Integer(), server_default="0", nullable=False))
    op.create_check_constraint("ck_employees_token_version", "employees", "token_version >= 0")
    op.create_unique_constraint("uq_employees_name", "employees", ["name"])
    op.create_index("uq_employees_name_ci", "employees", [sa.text("lower(trim(name))")], unique=True)
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("resource", sa.String(160), nullable=False),
        sa.Column("details_json", postgresql.JSONB(), nullable=False),
        sa.Column("ip_address", sa.String(255), nullable=True),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for field in ("timestamp", "employee_id", "action"):
        op.create_index(f"ix_audit_logs_{field}", "audit_logs", [field])
    op.create_table(
        "login_attempts",
        sa.Column("client_key", sa.String(255), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("lockout_level", sa.Integer(), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("failures >= 0 AND lockout_level >= 0", name="ck_login_attempts_counters"),
        sa.PrimaryKeyConstraint("client_key"),
    )


def downgrade() -> None:
    op.drop_table("login_attempts")
    op.drop_table("audit_logs")
    op.drop_index("uq_employees_name_ci", table_name="employees")
    op.drop_constraint("uq_employees_name", "employees", type_="unique")
    op.drop_constraint("ck_employees_token_version", "employees", type_="check")
    op.drop_column("employees", "token_version")
