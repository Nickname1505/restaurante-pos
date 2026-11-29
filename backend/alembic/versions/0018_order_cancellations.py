"""Registra la cancelación autorizada de partidas enviadas.

Revision ID: 0018
Revises: 0017
"""
import sqlalchemy as sa
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("order_tickets", sa.Column("cancelled_at", sa.DateTime(timezone=True)))
    op.create_check_constraint(
        "ck_order_tickets_cancellation", "order_tickets", "cancelled_at IS NULL OR sent_at IS NOT NULL",
    )
    op.create_table(
        "order_cancellations",
        sa.Column("ticket_id", sa.Uuid(), sa.ForeignKey("order_tickets.id"), primary_key=True),
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("line_id", sa.Uuid()),
        sa.Column("reason", sa.String(240), nullable=False),
        sa.Column("waste", sa.Boolean(), nullable=False),
        sa.Column("amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_by", sa.String(120), nullable=False),
        sa.Column("requested_by_id", sa.Uuid(), nullable=False),
        sa.Column("authorized_by", sa.String(120), nullable=False),
        sa.Column("authorized_by_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("amount_cents >= 0", name="ck_order_cancellations_amount"),
    )
    op.create_index("ix_order_cancellations_created", "order_cancellations", ["created_at", "ticket_id", "id"])
    op.add_column("order_lines", sa.Column("cancellation_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_order_lines_cancellation", "order_lines", "order_cancellations",
        ["ticket_id", "cancellation_id"], ["ticket_id", "id"],
    )


def downgrade() -> None:
    op.execute("LOCK TABLE order_tickets, order_cancellations, order_lines IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM order_cancellations) THEN
                RAISE EXCEPTION 'La reversión se detuvo para conservar las cancelaciones registradas';
            END IF;
        END $$;
    """)
    op.drop_constraint("fk_order_lines_cancellation", "order_lines", type_="foreignkey")
    op.drop_column("order_lines", "cancellation_id")
    op.drop_table("order_cancellations")
    op.drop_constraint("ck_order_tickets_cancellation", "order_tickets", type_="check")
    op.drop_column("order_tickets", "cancelled_at")
