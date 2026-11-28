"""Conserva la ubicación de cada envío a cocina.

Revision ID: 0011
Revises: 0010
"""
import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("order_tickets", sa.Column("sent_table_name", sa.String(80)))
    op.add_column("order_tickets", sa.Column("sent_zone_name", sa.String(80)))
    op.execute("""UPDATE order_tickets AS ticket
        SET sent_table_name = dining_table.name, sent_zone_name = zone.name
        FROM dining_visits AS visit
        JOIN dining_tables AS dining_table ON dining_table.id = visit.table_id
        JOIN dining_zones AS zone ON zone.id = dining_table.zone_id
        WHERE ticket.visit_id = visit.id AND ticket.sent_at IS NOT NULL""")
    op.create_check_constraint(
        "ck_order_tickets_dispatch_location", "order_tickets",
        "(sent_at IS NULL) = (sent_table_name IS NULL) AND (sent_at IS NULL) = (sent_zone_name IS NULL)",
    )
    op.create_index("ix_order_tickets_sent_at", "order_tickets", ["sent_at"],
                    postgresql_where=sa.text("sent_at IS NOT NULL"))


def downgrade() -> None:
    op.drop_index("ix_order_tickets_sent_at", table_name="order_tickets")
    op.drop_constraint("ck_order_tickets_dispatch_location", "order_tickets", type_="check")
    op.drop_column("order_tickets", "sent_zone_name")
    op.drop_column("order_tickets", "sent_table_name")
