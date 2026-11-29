from datetime import datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

PaymentMethod = Literal["efectivo", "tarjeta", "transferencia"]


class TablePayment(Base):
    __tablename__ = "table_payments"

    visit_id: Mapped[UUID] = mapped_column(ForeignKey("dining_visits.id"), primary_key=True)
    request_id: Mapped[UUID] = mapped_column(nullable=False)
    table_name: Mapped[str] = mapped_column(String(80), nullable=False)
    zone_name: Mapped[str] = mapped_column(String(80), nullable=False)
    method: Mapped[PaymentMethod] = mapped_column(String(16), nullable=False)
    total_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    received_cents: Mapped[int | None] = mapped_column(BigInteger)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paid_by: Mapped[str] = mapped_column(String(120), nullable=False)
    paid_by_id: Mapped[UUID] = mapped_column(nullable=False)

    __table_args__ = (
        CheckConstraint("total_cents >= 0", name="ck_table_payments_total"),
        CheckConstraint(
            "(method = 'efectivo' AND received_cents IS NOT NULL AND received_cents >= total_cents) OR "
            "(method IN ('tarjeta', 'transferencia') AND received_cents IS NULL)",
            name="ck_table_payments_method_amount",
        ),
        Index("ix_table_payments_history", paid_at, visit_id),
    )

    @property
    def change_cents(self) -> int | None:
        if self.received_cents is None:
            return None
        return self.received_cents - self.total_cents
