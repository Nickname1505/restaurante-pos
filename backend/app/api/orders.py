from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session, contains_eager, joinedload, selectinload

from app.api.dependencies import require_permission
from app.core.audit import record_audit
from app.core.rate_limit import begin_pin_attempt, raise_lockout, register_pin_failure, reset_pin_attempts
from app.core.security import DUMMY_PIN_HASH, create_pin_lookup, verify_pin
from app.db.session import get_db
from app.models.dining import DiningTable, DiningVisit, DiningZone, select_open_visits
from app.models.employee import Employee
from app.models.orders import OrderCancellation, OrderLine, OrderTicket
from app.models.payment import TablePayment
from app.models.product import MenuProduct, select_catalog_products
from app.schemas.orders import (
    CancellationRequest, CancellationResponse, DraftUpdate, KitchenQueuePage, KitchenStatusUpdate, KitchenTicket,
    LineSettings, OrderVisitResponse, TicketResponse, TicketVersion,
)
from app.schemas.product import ProductResponse

router = APIRouter(prefix="/orders", tags=["pedidos y comandas"])
manage_orders = require_permission("pedidos_comandas")
operate_kitchen = require_permission("kds_cocina_barra")
serve_tables = require_permission("salon_mesas")
read_cancellations = require_permission("cancelaciones_mermas")
REVISION_CONFLICT = "Otra terminal cambió la comanda. Recarga para ver la versión más reciente."
KITCHEN_PAGE_SIZE = 24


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


def _require_unpaid_visit(db: Session, visit_id: UUID) -> None:
    if db.get(TablePayment, visit_id) is not None:
        raise HTTPException(409, "La cuenta de esta mesa ya está liquidada")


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


def _kitchen_ordering():
    pending = and_(DiningVisit.closed_at.is_(None), OrderTicket.ready_at.is_(None), OrderTicket.cancelled_at.is_(None))
    finished = or_(DiningVisit.closed_at.is_not(None), OrderTicket.delivered_at.is_not(None),
                   OrderTicket.cancelled_at.is_not(None))
    recent_cancellation = select(OrderCancellation.id).where(
        OrderCancellation.ticket_id == OrderTicket.id,
        OrderCancellation.created_at >= datetime.now(UTC) - timedelta(minutes=5),
    ).exists()
    priority = case((recent_cancellation, 0), (finished, 3), (OrderTicket.ready_at.is_not(None), 2), else_=1)
    return priority, case((pending, OrderTicket.sent_at)), OrderTicket.sent_at.desc(), OrderTicket.id


@router.get("/kitchen", response_model=list[KitchenTicket])
def kitchen_tickets(db: Session = Depends(get_db), _: Employee = Depends(operate_kitchen)) -> list[OrderTicket]:
    statement = (
        select(OrderTicket).join(OrderTicket.visit)
        .options(contains_eager(OrderTicket.visit), selectinload(OrderTicket.lines))
        .where(OrderTicket.sent_at.is_not(None))
        .order_by(*_kitchen_ordering())
        .limit(100)
    )
    return list(db.scalars(statement))


@router.get("/kitchen/queue", response_model=KitchenQueuePage)
def kitchen_queue(
    page: int = Query(1, ge=1, le=2_147_483_647),
    db: Session = Depends(get_db), _: Employee = Depends(operate_kitchen),
) -> KitchenQueuePage:
    cancelled_lines = select(OrderLine.id).where(
        OrderLine.ticket_id == OrderTicket.id, OrderLine.cancellation_id.is_not(None),
    ).exists()
    visible = (
        select(OrderTicket.id, func.row_number().over(order_by=_kitchen_ordering()).label("position"))
        .join(OrderTicket.visit)
        .where(OrderTicket.sent_at.is_not(None),
               or_(OrderTicket.delivered_at.is_(None), OrderTicket.cancelled_at.is_not(None), cancelled_lines))
        .cte("kitchen_visible")
    )
    totals = select(func.count().label("total")).select_from(visible).cte("kitchen_totals")
    last_page = func.greatest(1, func.ceil(totals.c.total / KITCHEN_PAGE_SIZE))
    start = (func.least(page, last_page) - 1) * KITCHEN_PAGE_SIZE
    # Una sola lectura mantiene el total y la página en la misma vista de la cola.
    statement = (
        select(totals.c.total, OrderTicket)
        .select_from(totals)
        .outerjoin(visible, and_(visible.c.position > start, visible.c.position <= start + KITCHEN_PAGE_SIZE))
        .outerjoin(OrderTicket, OrderTicket.id == visible.c.id)
        .outerjoin(OrderTicket.visit)
        .options(contains_eager(OrderTicket.visit), joinedload(OrderTicket.lines))
        .order_by(visible.c.position)
    )
    rows = db.execute(statement).unique().all()
    total = rows[0][0]
    page_count = max(1, (total + KITCHEN_PAGE_SIZE - 1) // KITCHEN_PAGE_SIZE)
    return KitchenQueuePage(
        tickets=[KitchenTicket.model_validate(ticket) for _, ticket in rows if ticket is not None],
        total=total, page=min(page, page_count), page_size=KITCHEN_PAGE_SIZE, page_count=page_count,
    )


@router.patch("/kitchen/{ticket_id}/status", response_model=KitchenTicket)
def update_kitchen_status(
    ticket_id: UUID, payload: KitchenStatusUpdate, request: Request,
    db: Session = Depends(get_db), actor: Employee = Depends(operate_kitchen),
) -> OrderTicket:
    ticket, visit = _lock_ticket(db, ticket_id)
    if ticket.sent_at is None:
        raise HTTPException(409, "La comanda todavía no se ha enviado a cocina")
    current = ticket.kitchen_status
    if current == "cancelada":
        raise HTTPException(409, "Esta comanda se canceló")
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
        if ticket.cancelled_at is not None:
            raise HTTPException(409, "Esta comanda se canceló")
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


@router.get("/cancellations", response_model=list[CancellationResponse])
def list_cancellations(
    db: Session = Depends(get_db), _: Employee = Depends(read_cancellations),
) -> list[OrderCancellation]:
    statement = (select(OrderCancellation)
                 .options(joinedload(OrderCancellation.ticket), selectinload(OrderCancellation.items))
                 .order_by(OrderCancellation.created_at.desc(), OrderCancellation.ticket_id, OrderCancellation.id)
                 .limit(50))
    return list(db.scalars(statement))


@router.post("/tickets/{ticket_id}/cancel", response_model=TicketResponse)
def cancel_ticket_items(
    ticket_id: UUID, payload: CancellationRequest, request: Request,
    db: Session = Depends(get_db), actor: Employee = Depends(manage_orders),
) -> OrderTicket:
    ticket, visit = _lock_ticket(db, ticket_id)
    previous = db.get(OrderCancellation, (ticket_id, payload.request_id))
    if previous is not None:
        if (previous.requested_by_id == actor.id and previous.line_id == payload.line_id
                and previous.reason == payload.reason and previous.waste == payload.waste):
            return ticket
        raise HTTPException(409, "El identificador de cancelación ya está en uso")
    if visit.closed_at is not None:
        raise HTTPException(409, "La atención de esta mesa ya se cerró")
    if ticket.sent_at is None:
        raise HTTPException(409, "Quita la partida desde el borrador antes de enviar la comanda")
    _require_unpaid_visit(db, visit.id)
    if ticket.revision != payload.revision:
        raise HTTPException(409, REVISION_CONFLICT)

    active_lines = [line for line in ticket.lines if not line.cancelled]
    targets = [line for line in active_lines if payload.line_id is None or line.id == payload.line_id]
    if not targets:
        raise HTTPException(409, "Las partidas solicitadas ya no están activas")

    host = request.client.host if request.client else "unknown"
    state = begin_pin_attempt(db, f"cancellation:{host}")
    authorizer = db.scalar(select(Employee).where(Employee.pin_lookup == create_pin_lookup(payload.pin))
                           .with_for_update(read=True).execution_options(populate_existing=True))
    eligible = authorizer is not None and authorizer.status == "activo" and (
        authorizer.role == "administrador" or (authorizer.role == "cajero" and "caja_cobro" in authorizer.permissions)
    )
    verified = verify_pin(payload.pin, authorizer.pin_hash if eligible else DUMMY_PIN_HASH)
    if not eligible or not verified:
        remaining, duration = register_pin_failure(state)
        record_audit(db, "orders.cancellation_denied", f"orders/tickets/{ticket_id}",
                     employee_id=actor.id, request=request)
        db.commit()
        if duration:
            raise_lockout(duration)
        raise HTTPException(403, f"PIN de autorización inválido. Quedan {remaining} intentos")

    now = datetime.now(UTC)
    cancellation = OrderCancellation(
        ticket_id=ticket.id, id=payload.request_id, line_id=payload.line_id, reason=payload.reason,
        waste=payload.waste, amount_cents=sum(line.price_cents * line.quantity for line in targets),
        created_at=now, requested_by=actor.name, requested_by_id=actor.id,
        authorized_by=authorizer.name, authorized_by_id=authorizer.id,
    )
    db.add(cancellation)
    db.flush()
    for line in targets:
        line.cancellation_id = cancellation.id
    if len(targets) == len(active_lines):
        ticket.cancelled_at = now
    ticket.revision += 1
    reset_pin_attempts(state)
    record_audit(db, "orders.cancellation_confirmed", f"orders/tickets/{ticket_id}",
                 employee_id=actor.id, request=request,
                 details={"cancellation_id": str(cancellation.id), "approved_by_id": str(authorizer.id)})
    db.commit()
    return ticket


@router.get("/visits", response_model=list[OrderVisitResponse])
def list_order_visits(db: Session = Depends(get_db), _: Employee = Depends(manage_orders)) -> list[OrderVisitResponse]:
    statement = (select_open_visits().outerjoin(TablePayment, TablePayment.visit_id == DiningVisit.id)
                 .add_columns(TablePayment.visit_id.is_not(None).label("is_paid")))
    return [OrderVisitResponse(**row) for row in db.execute(statement).mappings()]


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
    _require_unpaid_visit(db, visit_id)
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
    _require_unpaid_visit(db, visit.id)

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
    _require_unpaid_visit(db, visit.id)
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
