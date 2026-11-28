import uuid
from datetime import datetime
from typing import Literal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.dining import DiningVisit

KitchenStatus = Literal["recibida", "en_preparacion", "lista", "entregada"]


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
        Index("ix_order_tickets_visit", visit_id, created_at),
        Index("ix_order_tickets_sent_at", sent_at, postgresql_where=sent_at.is_not(None)),
        Index("uq_order_tickets_draft_visit", visit_id, unique=True, postgresql_where=sent_at.is_(None)),
    )

    @property
    def total_cents(self) -> int:
        return sum(line.price_cents * line.quantity for line in self.lines)

    @property
    def kitchen_status(self) -> KitchenStatus:
        if self.delivered_at is not None:
            return "entregada"
        if self.ready_at is not None:
            return "lista"
        if self.preparation_started_at is not None:
            return "en_preparacion"
        return "recibida"

    @property
    def status_at(self) -> datetime | None:
        return self.delivered_at or self.ready_at or self.preparation_started_at or self.sent_at

    @property
    def visit_closed(self) -> bool:
        return self.visit.closed_at is not None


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

    __table_args__ = (
        CheckConstraint("quantity BETWEEN 1 AND 99", name="ck_order_lines_quantity"),
        CheckConstraint("price_cents BETWEEN 0 AND 99999999", name="ck_order_lines_price"),
        Index("ix_order_lines_product", product_id),
    )
