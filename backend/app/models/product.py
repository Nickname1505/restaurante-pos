import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Select, String, func, select, true
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, contains_eager, mapped_column, relationship

from app.db.base import Base


class MenuCategory(Base):
    __tablename__ = "menu_categories"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("uq_menu_categories_name_ci", func.lower(name), unique=True, postgresql_where=deleted_at.is_(None)),
    )


class MenuProduct(Base):
    __tablename__ = "menu_products"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("menu_categories.id", name="fk_menu_products_category_id"), nullable=False,
    )
    menu_category: Mapped[MenuCategory] = relationship()
    price_cents: Mapped[int] = mapped_column(Integer, nullable=False)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=true())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        CheckConstraint("price_cents BETWEEN 0 AND 99999999", name="ck_menu_products_price"),
        Index(
            "uq_menu_products_category_name_ci", category_id, func.lower(name),
            unique=True, postgresql_where=deleted_at.is_(None),
        ),
    )

    @property
    def category(self) -> str:
        return self.menu_category.name


def select_catalog_products() -> Select[tuple[MenuProduct]]:
    return (
        select(MenuProduct)
        .join(MenuProduct.menu_category)
        .options(contains_eager(MenuProduct.menu_category))
        .where(MenuCategory.deleted_at.is_(None), MenuProduct.deleted_at.is_(None))
        .order_by(MenuCategory.name, MenuProduct.name)
    )
