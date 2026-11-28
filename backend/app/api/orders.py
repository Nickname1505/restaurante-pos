from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import and_, case, or_, select
from sqlalchemy.orm import Session, contains_eager, selectinload

from app.api.dependencies import require_permission
from app.core.audit import record_audit
from app.db.session import get_db
from app.models.dining import DiningTable, DiningVisit, DiningZone
from app.models.employee import Employee
from app.models.orders import OrderLine, OrderTicket
from app.models.product import MenuProduct, select_catalog_products
from app.schemas.orders import DraftUpdate, KitchenStatusUpdate, KitchenTicket, LineSettings, OrderVisit, TicketResponse, TicketVersion
from app.schemas.product import ProductResponse

router = APIRouter(prefix="/orders", tags=["pedidos y comandas"])
manage_orders = require_permission("pedidos_comandas")
operate_kitchen = require_permission("kds_cocina_barra")
serve_tables = require_permission("salon_mesas")
REVISION_CONFLICT = "Otra terminal cambió la comanda. Recarga para ver la versión más reciente."


def _active_visit(db: Session, visit_id: UUID, *, lock: bool = False) -> DiningVisit:
    visit = db.get(DiningVisit, visit_id, with_for_update=lock)
    if visit is None:
        raise HTTPException(404, "Atención no encontrada")
    if visit.closed_at is not None:
        raise HTTPException(409, "La atención de esta mesa ya se cerró")
    return visit


def _lock_ticket(db: Session, ticket_id: UUID) -> tuple[OrderTicket, DiningVisit]:
    # La atención serializa los cambios de comandas y la liberación de la mesa.
    visit_id = db.scalar(select(OrderTicket.visit_id).where(OrderTicket.id == ticket_id))
    if visit_id is None:
        raise HTTPException(404, "Comanda no encontrada")
    visit = db.get_one(DiningVisit, visit_id, with_for_update=True)
    return db.get_one(OrderTicket, ticket_id), visit


def _products_for_lines(db: Session, product_ids: set[UUID]) -> dict[UUID, MenuProduct]:
    if not product_ids:
        return {}
    products = db.scalars(select(MenuProduct).where(MenuProduct.id.in_(product_ids))
                          .order_by(MenuProduct.id).with_for_update(read=True))
    return {product.id: product for product in products}


@router.get("/products", response_model=list[ProductResponse])
def order_products(db: Session = Depends(get_db), _: Employee = Depends(manage_orders)) -> list[MenuProduct]:
    statement = select_catalog_products().where(MenuProduct.is_available.is_(True))
    return list(db.scalars(statement))


@router.get("/kitchen", response_model=list[KitchenTicket])
def kitchen_tickets(db: Session = Depends(get_db), _: Employee = Depends(operate_kitchen)) -> list[OrderTicket]:
    pending = and_(DiningVisit.closed_at.is_(None), OrderTicket.ready_at.is_(None))
    finished = or_(DiningVisit.closed_at.is_not(None), OrderTicket.delivered_at.is_not(None))
    priority = case((finished, 2), (OrderTicket.ready_at.is_not(None), 1), else_=0)
    statement = (
        select(OrderTicket).join(OrderTicket.visit)
        .options(contains_eager(OrderTicket.visit), selectinload(OrderTicket.lines))
        .where(OrderTicket.sent_at.is_not(None))
        .order_by(priority, case((pending, OrderTicket.sent_at)), OrderTicket.sent_at.desc(), OrderTicket.id)
        .limit(100)
    )
    return list(db.scalars(statement))


@router.patch("/kitchen/{ticket_id}/status", response_model=KitchenTicket)
def update_kitchen_status(
    ticket_id: UUID, payload: KitchenStatusUpdate, request: Request,
    db: Session = Depends(get_db), actor: Employee = Depends(operate_kitchen),
) -> OrderTicket:
    ticket, visit = _lock_ticket(db, ticket_id)
    if ticket.sent_at is None:
        raise HTTPException(409, "La comanda todavía no se ha enviado a cocina")
    current = ticket.kitchen_status
    if current == payload.status:
        return ticket
    if visit.closed_at is not None:
        raise HTTPException(409, "La atención de esta mesa ya se cerró")
    if payload.status == "en_preparacion" and current == "recibida":
        ticket.preparation_started_at = datetime.now(UTC)
        ticket.preparation_started_by = actor.name
        action = "orders.kitchen_preparation_started"
    elif payload.status == "lista" and current == "en_preparacion":
        ticket.ready_at = datetime.now(UTC)
        ticket.ready_by = actor.name
        action = "orders.kitchen_ready"
    else:
        raise HTTPException(409, "La comanda ya cambió de estado. Revisa su estado actual.")

    record_audit(db, action, f"orders/tickets/{ticket.id}", employee_id=actor.id,
                 request=request, details={"visit_id": str(visit.id)})
    db.commit()
    return ticket


@router.post("/tickets/{ticket_id}/deliver", status_code=status.HTTP_204_NO_CONTENT)
def deliver_ticket(
    ticket_id: UUID, request: Request, db: Session = Depends(get_db), actor: Employee = Depends(serve_tables),
) -> Response:
    ticket, visit = _lock_ticket(db, ticket_id)
    if ticket.delivered_at is None:
        if visit.closed_at is not None:
            raise HTTPException(409, "La atención de esta mesa ya se cerró")
        if ticket.ready_at is None:
            raise HTTPException(409, "Cocina debe marcar la comanda como lista antes de confirmar la entrega")
        ticket.delivered_at = datetime.now(UTC)
        ticket.delivered_by = actor.name
        record_audit(db, "orders.ticket_delivered", f"orders/tickets/{ticket.id}", employee_id=actor.id,
                     request=request, details={"visit_id": str(visit.id)})
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/visits", response_model=list[OrderVisit])
def list_order_visits(db: Session = Depends(get_db), _: Employee = Depends(manage_orders)) -> list[OrderVisit]:
    statement = (
        select(DiningVisit.id, DiningTable.name.label("table_name"), DiningZone.name.label("zone_name"), DiningVisit.people)
        .join(DiningTable, DiningTable.id == DiningVisit.table_id)
        .join(DiningZone, DiningZone.id == DiningTable.zone_id)
        .where(DiningVisit.closed_at.is_(None))
        .order_by(DiningZone.name, DiningTable.name)
    )
    return [OrderVisit(**row) for row in db.execute(statement).mappings()]


@router.get("/visits/{visit_id}/tickets", response_model=list[TicketResponse])
def list_tickets(
    visit_id: UUID, db: Session = Depends(get_db), _: Employee = Depends(manage_orders),
) -> list[OrderTicket]:
    _active_visit(db, visit_id)
    statement = (select(OrderTicket).options(selectinload(OrderTicket.lines))
                 .where(OrderTicket.visit_id == visit_id).order_by(OrderTicket.created_at))
    return list(db.scalars(statement))


@router.post("/visits/{visit_id}/draft", response_model=TicketResponse)
def open_draft(
    visit_id: UUID, request: Request, db: Session = Depends(get_db), actor: Employee = Depends(manage_orders),
) -> OrderTicket:
    _active_visit(db, visit_id, lock=True)
    ticket = db.scalar(select(OrderTicket).where(OrderTicket.visit_id == visit_id, OrderTicket.sent_at.is_(None)))
    if ticket is not None:
        return ticket

    ticket = OrderTicket(id=uuid4(), visit_id=visit_id, created_at=datetime.now(UTC), created_by=actor.name)
    db.add(ticket)
    record_audit(db, "orders.ticket_created", f"orders/tickets/{ticket.id}", employee_id=actor.id,
                 request=request, details={"visit_id": str(visit_id)})
    db.commit()
    return ticket


@router.patch("/tickets/{ticket_id}/lines", response_model=TicketResponse)
def save_draft(
    ticket_id: UUID, payload: DraftUpdate, request: Request,
    db: Session = Depends(get_db), actor: Employee = Depends(manage_orders),
) -> OrderTicket:
    ticket, visit = _lock_ticket(db, ticket_id)
    if visit.closed_at is not None or ticket.sent_at is not None:
        raise HTTPException(409, "Esta comanda ya no admite cambios")

    current_lines = [LineSettings(id=line.id, product_id=line.product_id, quantity=line.quantity, note=line.note)
                     for line in ticket.lines]
    if current_lines == payload.lines:
        return ticket
    if ticket.revision != payload.revision:
        raise HTTPException(409, REVISION_CONFLICT)

    existing = {line.id: line for line in ticket.lines}
    products = _products_for_lines(db, {line.product_id for line in payload.lines})
    updated: list[OrderLine] = []
    for index, requested in enumerate(payload.lines):
        line = existing.get(requested.id)
        if line is not None and line.product_id != requested.product_id:
            raise HTTPException(422, "Quita la partida y agrega el producto correcto")
        product = products.get(requested.product_id)
        if product is None or product.deleted_at is not None:
            raise HTTPException(404, "El producto ya no está en el catálogo")
        if not product.is_available and (line is None or requested.quantity > line.quantity):
            raise HTTPException(409, f"«{product.name}» está agotado")
        if line is None:
            line = OrderLine(id=requested.id, product_id=product.id, product_name=product.name, price_cents=product.price_cents)
        line.quantity = requested.quantity
        line.note = requested.note
        line.position = index
        updated.append(line)

    ticket.lines = updated
    ticket.revision += 1
    record_audit(db, "orders.ticket_saved", f"orders/tickets/{ticket.id}", employee_id=actor.id,
                 request=request, details={"line_count": len(updated), "revision": ticket.revision})
    db.commit()
    return ticket


@router.post("/tickets/{ticket_id}/send", response_model=TicketResponse)
def send_ticket(
    ticket_id: UUID, payload: TicketVersion, request: Request,
    db: Session = Depends(get_db), actor: Employee = Depends(manage_orders),
) -> OrderTicket:
    ticket, visit = _lock_ticket(db, ticket_id)
    if ticket.revision != payload.revision:
        raise HTTPException(409, REVISION_CONFLICT)
    if ticket.sent_at is not None:
        return ticket
    if visit.closed_at is not None:
        raise HTTPException(409, "La atención de esta mesa ya se cerró")
    if not ticket.lines:
        raise HTTPException(409, "Agrega al menos un producto antes de enviar a cocina")

    products = _products_for_lines(db, {line.product_id for line in ticket.lines})
    for line in ticket.lines:
        product = products[line.product_id]
        if product.deleted_at is not None or not product.is_available:
            raise HTTPException(409, f"«{line.product_name}» ya no está disponible. Quita la partida antes de enviar.")

    table_name, zone_name = db.execute(select(DiningTable.name, DiningZone.name)
                                      .join(DiningZone, DiningZone.id == DiningTable.zone_id)
                                      .where(DiningTable.id == visit.table_id)).one()
    ticket.sent_at = datetime.now(UTC)
    ticket.sent_by = actor.name
    ticket.sent_table_name = table_name
    ticket.sent_zone_name = zone_name
    record_audit(db, "orders.ticket_sent", f"orders/tickets/{ticket.id}", employee_id=actor.id,
                 request=request, details={"visit_id": str(visit.id), "line_count": len(ticket.lines)})
    db.commit()
    return ticket
