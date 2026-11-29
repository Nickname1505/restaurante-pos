import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Employee(Base):
    """Entidad persistente de acceso, estado y permisos del personal."""
    __tablename__ = "employees"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    pin_hash: Mapped[str] = mapped_column(Text, nullable=False)
    pin_lookup: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="activo", index=True)
    permissions: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    pin_revision: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (
        UniqueConstraint("name", name="uq_employees_name"),
        Index("uq_employees_name_ci", func.lower(func.trim(name)), unique=True),
        CheckConstraint("token_version >= 0", name="ck_employees_token_version"),
    )
