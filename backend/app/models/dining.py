import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, select, true
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class DiningZone(Base):
    __tablename__ = "dining_zones"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tables: Mapped[list["DiningTable"]] = relationship(order_by="DiningTable.name")

    __table_args__ = (
        Index(
            "uq_dining_zones_name_ci", func.lower(func.trim(name)),
            unique=True, postgresql_where=deleted_at.is_(None),
        ),
    )


class DiningTable(Base):
    __tablename__ = "dining_tables"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    zone_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("dining_zones.id", name="fk_dining_tables_zone_id"), nullable=False,
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("capacity BETWEEN 1 AND 99", name="ck_dining_tables_capacity"),
        Index(
            "uq_dining_tables_zone_name_ci", zone_id, func.lower(func.trim(name)),
            unique=True, postgresql_where=deleted_at.is_(None),
        ),
    )


class DiningVisit(Base):
    __tablename__ = "dining_visits"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    table_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("dining_tables.id"), nullable=False)
    people: Mapped[int] = mapped_column(Integer, nullable=False)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    opened_by: Mapped[str] = mapped_column(String(120), nullable=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_by: Mapped[str | None] = mapped_column(String(120))

    __table_args__ = (
        CheckConstraint("people BETWEEN 1 AND 99", name="ck_dining_visits_people"),
        CheckConstraint("(closed_at IS NULL) = (closed_by IS NULL)", name="ck_dining_visits_closure"),
        Index("uq_dining_visits_open_table", table_id, unique=True, postgresql_where=closed_at.is_(None)),
    )


def select_visit_locations():
    return (
        select(DiningVisit.id, DiningTable.name.label("table_name"), DiningZone.name.label("zone_name"), DiningVisit.people)
        .join(DiningTable, DiningTable.id == DiningVisit.table_id)
        .join(DiningZone, DiningZone.id == DiningTable.zone_id)
    )


def select_open_visits():
    return (select_visit_locations().where(DiningVisit.closed_at.is_(None))
            .order_by(DiningZone.name, DiningTable.name, DiningVisit.id))
