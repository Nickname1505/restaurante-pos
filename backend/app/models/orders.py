import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.dining import DiningVisit

KitchenStatus = Literal["recibida", "en_preparacion", "lista", "entregada", "cancelada"]


class OrderTicket(Base):
    __tablename__ = "order_tickets"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    visit_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("dining_visits.id"), nullable=False)
    visit: Mapped[DiningVisit] = relationship()
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_by: Mapped[str | None] = mapped_column(String(120))
    sent_table_name: Mapped[str | None] = mapped_column(String(80))
    sent_zone_name: Mapped[str | None] = mapped_column(String(80))
    preparation_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    preparation_started_by: Mapped[str | None] = mapped_column(String(120))
    ready_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ready_by: Mapped[str | None] = mapped_column(String(120))
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    delivered_by: Mapped[str | None] = mapped_column(String(120))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    lines: Mapped[list["OrderLine"]] = relationship(order_by="OrderLine.position", cascade="all, delete-orphan")

    __table_args__ = (
        CheckConstraint("(sent_at IS NULL) = (sent_by IS NULL)", name="ck_order_tickets_dispatch"),
        CheckConstraint("(sent_at IS NULL) = (sent_table_name IS NULL) AND (sent_at IS NULL) = (sent_zone_name IS NULL)",
                        name="ck_order_tickets_dispatch_location"),
        CheckConstraint("(preparation_started_at IS NULL) = (preparation_started_by IS NULL) "
                        "AND (preparation_started_at IS NULL OR sent_at IS NOT NULL)",
                        name="ck_order_tickets_preparation"),
        CheckConstraint("(ready_at IS NULL) = (ready_by IS NULL) AND (ready_at IS NULL OR preparation_started_at IS NOT NULL)",
                        name="ck_order_tickets_ready"),
        CheckConstraint("(delivered_at IS NULL) = (delivered_by IS NULL) AND (delivered_at IS NULL OR ready_at IS NOT NULL)",
                        name="ck_order_tickets_delivery"),
        CheckConstraint("cancelled_at IS NULL OR sent_at IS NOT NULL", name="ck_order_tickets_cancellation"),
        Index("ix_order_tickets_visit", visit_id, created_at),
        Index("ix_order_tickets_sent_at", sent_at, postgresql_where=sent_at.is_not(None)),
        Index("uq_order_tickets_draft_visit", visit_id, unique=True, postgresql_where=sent_at.is_(None)),
    )

    @property
    def total_cents(self) -> int:
        return sum(line.price_cents * line.quantity for line in self.lines if not line.cancelled)

    @property
    def kitchen_status(self) -> KitchenStatus:
        if self.cancelled_at is not None:
            return "cancelada"
        if self.delivered_at is not None:
            return "entregada"
        if self.ready_at is not None:
            return "lista"
        if self.preparation_started_at is not None:
            return "en_preparacion"
        return "recibida"

    @property
    def status_at(self) -> datetime | None:
        return self.cancelled_at or self.delivered_at or self.ready_at or self.preparation_started_at or self.sent_at

    @property
    def visit_closed(self) -> bool:
        return self.visit.closed_at is not None


class OrderCancellation(Base):
    __tablename__ = "order_cancellations"

    ticket_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("order_tickets.id"), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    line_id: Mapped[uuid.UUID | None] = mapped_column()
    reason: Mapped[str] = mapped_column(String(240), nullable=False)
    waste: Mapped[bool] = mapped_column(Boolean, nullable=False)
    amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    requested_by: Mapped[str] = mapped_column(String(120), nullable=False)
    requested_by_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    authorized_by: Mapped[str] = mapped_column(String(120), nullable=False)
    authorized_by_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    ticket: Mapped[OrderTicket] = relationship()
    items: Mapped[list["OrderLine"]] = relationship(viewonly=True, order_by="OrderLine.position")

    __table_args__ = (
        CheckConstraint("amount_cents >= 0", name="ck_order_cancellations_amount"),
        Index("ix_order_cancellations_created", created_at, ticket_id, id),
    )

    @property
    def table_name(self) -> str:
        return self.ticket.sent_table_name or ""

    @property
    def zone_name(self) -> str:
        return self.ticket.sent_zone_name or ""


class OrderLine(Base):
    __tablename__ = "order_lines"

    ticket_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("order_tickets.id"), primary_key=True)
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    product_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("menu_products.id"), nullable=False)
    product_name: Mapped[str] = mapped_column(String(80), nullable=False)
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str] = mapped_column(String(240), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    cancellation_id: Mapped[uuid.UUID | None] = mapped_column()

    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 99", name="ck_order_lines_quantity"),
        CheckConstraint("price_cents BETWEEN 0 AND 99999999", name="ck_order_lines_price"),
        ForeignKeyConstraint(
            ["ticket_id", "cancellation_id"], ["order_cancellations.ticket_id", "order_cancellations.id"],
            name="fk_order_lines_cancellation",
        ),
        Index("ix_order_lines_product", product_id),
    )

    @property
    def cancelled(self) -> bool:
        return self.cancellation_id is not None
