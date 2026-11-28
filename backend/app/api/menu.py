from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import require_permission
from app.core.audit import record_audit
from app.db.session import get_db
from app.models.dining import DiningVisit
from app.models.employee import Employee
from app.models.orders import OrderLine, OrderTicket
from app.models.product import MenuCategory, MenuProduct, select_catalog_products
from app.schemas.product import CategoryResponse, CategorySettings, ProductResponse, ProductSettings

router = APIRouter(prefix="/menu", tags=["categorías y productos"])
manage_products = require_permission("categorias_productos")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as cause:
        db.rollback()
        constraint = getattr(getattr(cause.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_menu_categories_name_ci":
            raise HTTPException(409, "Ya existe una categoría con ese nombre") from None
        if constraint == "uq_menu_products_category_name_ci":
            raise HTTPException(409, "Ya existe un producto con ese nombre en la categoría") from None
        raise


def _lock_category(db: Session, category_id: UUID, *, shared: bool = False, include_deleted: bool = False) -> MenuCategory:
    # Las asignaciones de productos mantienen un bloqueo compartido hasta guardar.
    statement = select(MenuCategory).where(MenuCategory.id == category_id).with_for_update(read=shared)
    category = db.scalar(statement)
    if category is None or (category.deleted_at is not None and not include_deleted):
        raise HTTPException(404, "Categoría no encontrada")
    return category


@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(db: Session = Depends(get_db), _: Employee = Depends(manage_products)) -> list[MenuCategory]:
    statement = select(MenuCategory).where(MenuCategory.deleted_at.is_(None)).order_by(MenuCategory.name)
    return list(db.scalars(statement))


@router.post("/categories", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategorySettings, request: Request, db: Session = Depends(get_db), actor: Employee = Depends(manage_products),
) -> MenuCategory:
    category = MenuCategory(id=uuid4(), name=payload.name)
    db.add(category)
    record_audit(db, "menu.category_created", f"menu/categories/{category.id}", employee_id=actor.id, request=request)
    _commit(db)
    return category


@router.patch("/categories/{category_id}", response_model=CategoryResponse)
def rename_category(
    category_id: UUID, payload: CategorySettings, request: Request,
    db: Session = Depends(get_db), actor: Employee = Depends(manage_products),
) -> MenuCategory:
    category = _lock_category(db, category_id)
    if category.name != payload.name:
        category.name = payload.name
        record_audit(db, "menu.category_renamed", f"menu/categories/{category.id}", employee_id=actor.id, request=request)
        _commit(db)
    return category


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(
    category_id: UUID, request: Request, db: Session = Depends(get_db), actor: Employee = Depends(manage_products),
) -> Response:
    category = _lock_category(db, category_id, include_deleted=True)
    if category.deleted_at is None:
        product_id = db.scalar(select(MenuProduct.id).where(
            MenuProduct.category_id == category.id, MenuProduct.deleted_at.is_(None),
        ).limit(1))
        if product_id is not None:
            raise HTTPException(409, "Mueve sus productos a otra categoría o elimínalos antes de borrar esta categoría.")
        category.deleted_at = datetime.now(UTC)
        record_audit(db, "menu.category_deleted", f"menu/categories/{category.id}", employee_id=actor.id, request=request)
        _commit(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/products", response_model=list[ProductResponse])
def list_products(db: Session = Depends(get_db), _: Employee = Depends(manage_products)) -> list[MenuProduct]:
    return list(db.scalars(select_catalog_products()))


@router.post("/products", response_model=ProductResponse, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductSettings, request: Request, db: Session = Depends(get_db), actor: Employee = Depends(manage_products),
) -> MenuProduct:
    category = _lock_category(db, payload.category_id, shared=True)
    product = MenuProduct(id=uuid4(), **payload.model_dump(), menu_category=category)
    db.add(product)
    record_audit(db, "menu.product_created", f"menu/products/{product.id}", employee_id=actor.id, request=request)
    _commit(db)
    return product


@router.patch("/products/{product_id}", response_model=ProductResponse)
def update_product(
    product_id: UUID, payload: ProductSettings, request: Request,
    db: Session = Depends(get_db), actor: Employee = Depends(manage_products),
) -> MenuProduct:
    product = db.get(MenuProduct, product_id, with_for_update=True)
    if product is None or product.deleted_at is not None:
        raise HTTPException(404, "Producto no encontrado")
    changes = {field: value for field, value in payload.model_dump(exclude_unset=True).items()
               if getattr(product, field) != value}
    if changes:
        if "category_id" in changes:
            product.menu_category = _lock_category(db, payload.category_id, shared=True)
        for field, value in changes.items():
            setattr(product, field, value)
        record_audit(db, "menu.product_updated", f"menu/products/{product.id}", employee_id=actor.id,
                     request=request, details={"fields": sorted(changes)})
        _commit(db)
    return product


@router.delete("/products/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_product(
    product_id: UUID, request: Request, db: Session = Depends(get_db), actor: Employee = Depends(manage_products),
) -> Response:
    # La captura y el envío leen estos productos con un bloqueo compartido.
    product = db.get(MenuProduct, product_id, with_for_update=True)
    if product is None:
        raise HTTPException(404, "Producto no encontrado")
    if product.deleted_at is None:
        pending = db.scalar(
            select(OrderLine.id)
            .join(OrderTicket, OrderTicket.id == OrderLine.ticket_id)
            .join(DiningVisit, DiningVisit.id == OrderTicket.visit_id)
            .where(OrderLine.product_id == product_id, OrderTicket.sent_at.is_(None), DiningVisit.closed_at.is_(None))
            .limit(1)
        )
        if pending is not None:
            raise HTTPException(409, "Quita el producto de las comandas pendientes o envíalas a cocina antes de eliminarlo.")
        product.deleted_at = datetime.now(UTC)
        record_audit(db, "menu.product_deleted", f"menu/products/{product.id}", employee_id=actor.id, request=request)
        _commit(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
