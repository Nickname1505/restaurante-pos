from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import require_permission
from app.core.audit import record_audit
from app.db.session import get_db
from app.models.dining import DiningVisit, select_open_visits, select_visit_locations
from app.models.employee import Employee
from app.models.orders import OrderTicket
from app.models.payment import TablePayment
from app.schemas.checkout import BillTicket, CheckoutVisit, PaymentRequest, PaymentResponse, SaleDetail, SalePage, TableBill

router = APIRouter(prefix="/checkout", tags=["caja y cobro"])
operate_checkout = require_permission("caja_cobro")
read_history = require_permission("historial_ventas")
SALES_PAGE_SIZE = 25


def _read_bill(db: Session, visit_id: UUID) -> TableBill:
    statement = (select(OrderTicket).options(selectinload(OrderTicket.lines))
                 .where(OrderTicket.visit_id == visit_id)
                 .order_by(OrderTicket.sent_at, OrderTicket.id))
    sent = []
    version_parts = []
    has_draft_lines = False
    for ticket in db.scalars(statement):
        if ticket.sent_at is not None:
            sent.append(BillTicket.model_validate(ticket))
            version_parts.append(f"{ticket.id}:{ticket.revision}")
        else:
            has_draft_lines = bool(ticket.lines)
    # Una cancelación cambia la revisión aunque el importe descontado sea cero.
    version = sha256("|".join(version_parts).encode()).hexdigest()
    payment = db.get(TablePayment, visit_id)
    return TableBill(
        tickets=sent, total_cents=sum(ticket.total_cents for ticket in sent), has_draft_lines=has_draft_lines,
        version=version, payment=PaymentResponse.model_validate(payment) if payment else None,
    )


@router.get("/visits", response_model=list[CheckoutVisit])
def list_checkout_visits(
    db: Session = Depends(get_db), _: Employee = Depends(operate_checkout),
) -> list[CheckoutVisit]:
    return [CheckoutVisit(**row) for row in db.execute(select_open_visits().add_columns(DiningVisit.table_id)).mappings()]


@router.get("/visits/{visit_id}/bill", response_model=TableBill)
def read_bill(
    visit_id: UUID, db: Session = Depends(get_db), _: Employee = Depends(operate_checkout),
) -> TableBill:
    visit = db.get(DiningVisit, visit_id, with_for_update={"read": True})
    if visit is None:
        raise HTTPException(404, "Atención no encontrada")
    if visit.closed_at is not None:
        raise HTTPException(409, "La atención de esta mesa ya se cerró")
    return _read_bill(db, visit_id)


@router.post("/visits/{visit_id}/payment", response_model=PaymentResponse)
def register_payment(
    visit_id: UUID, payload: PaymentRequest, request: Request,
    db: Session = Depends(get_db), actor: Employee = Depends(operate_checkout),
) -> TablePayment:
    visit = db.get(DiningVisit, visit_id, with_for_update=True)
    if visit is None:
        raise HTTPException(404, "Atención no encontrada")
    payment = db.get(TablePayment, visit_id)
    if payment is not None:
        if (payment.request_id == payload.request_id and payment.paid_by_id == actor.id
                and payment.method == payload.method and payment.received_cents == payload.received_cents):
            return payment
        raise HTTPException(409, "La cuenta de esta mesa ya está liquidada")
    if visit.closed_at is not None:
        raise HTTPException(409, "La atención de esta mesa ya se cerró")

    bill = _read_bill(db, visit_id)
    if bill.has_draft_lines:
        raise HTTPException(409, "Resuelve la comanda pendiente antes de cobrar la cuenta")
    if bill.version != payload.bill_version:
        raise HTTPException(409, "La cuenta cambió. Actualiza la precuenta y revisa el total antes de cobrar")
    if not any(ticket.kitchen_status != "cancelada" for ticket in bill.tickets):
        raise HTTPException(409, "La mesa no tiene comandas activas para cobrar")
    if payload.received_cents is not None and payload.received_cents < bill.total_cents:
        raise HTTPException(422, "El efectivo recibido debe cubrir el total de la cuenta")

    location = db.execute(select_visit_locations().where(DiningVisit.id == visit_id)).one()
    payment = TablePayment(
        visit_id=visit_id, request_id=payload.request_id, table_name=location.table_name, zone_name=location.zone_name,
        method=payload.method, total_cents=bill.total_cents, received_cents=payload.received_cents,
        paid_at=datetime.now(UTC), paid_by=actor.name, paid_by_id=actor.id,
    )
    db.add(payment)
    record_audit(db, "checkout.payment_registered", f"checkout/visits/{visit_id}", employee_id=actor.id,
                 request=request, details={"method": payment.method, "total_cents": payment.total_cents})
    db.commit()
    return payment


@router.get("/sales", response_model=SalePage)
def list_sales(
    page: int = Query(0, ge=0, le=85_899_345),
    db: Session = Depends(get_db), _: Employee = Depends(read_history),
) -> SalePage:
    statement = (select(TablePayment).order_by(TablePayment.paid_at.desc(), TablePayment.visit_id.desc())
                 .offset(page * SALES_PAGE_SIZE).limit(SALES_PAGE_SIZE + 1))
    payments = list(db.scalars(statement))
    return SalePage(
        sales=[PaymentResponse.model_validate(payment) for payment in payments[:SALES_PAGE_SIZE]],
        has_more=len(payments) > SALES_PAGE_SIZE,
    )


@router.get("/sales/{visit_id}", response_model=SaleDetail)
def read_sale(
    visit_id: UUID, db: Session = Depends(get_db), _: Employee = Depends(read_history),
) -> SaleDetail:
    payment = db.get(TablePayment, visit_id)
    if payment is None:
        raise HTTPException(404, "Venta no encontrada")
    return SaleDetail(payment=PaymentResponse.model_validate(payment), tickets=_read_bill(db, visit_id).tickets)
