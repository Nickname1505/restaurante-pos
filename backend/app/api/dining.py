import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import and_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.dependencies import require_permission
from app.core.audit import record_audit
from app.db.session import get_db
from app.models.dining import DiningTable, DiningVisit, DiningZone
from app.models.employee import Employee
from app.models.orders import OrderLine, OrderTicket
from app.models.payment import TablePayment
from app.schemas.dining import (
    SalonTable, SalonZone, TableCreate, TableResponse, TableUpdate, VisitOpen, VisitResponse,
    ZoneName, ZoneResponse, ZoneSummary,
)
from app.schemas.orders import ReadyTicket, SalonTicket

router = APIRouter(prefix="/dining", tags=["zonas y mesas"])
configure_dining = require_permission("zonas_mesas")
operate_salon = require_permission("salon_mesas")
release_salon_table = require_permission("salon_mesas", "caja_cobro")


def _commit(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint == "uq_dining_zones_name_ci":
            raise HTTPException(409, "Ya existe una zona con ese nombre") from None
        if constraint == "uq_dining_tables_zone_name_ci":
            raise HTTPException(409, "Ya existe una mesa con ese número o nombre en la zona") from None
        if constraint == "fk_dining_tables_zone_id":
            raise HTTPException(404, "Zona no encontrada") from None
        if constraint == "uq_dining_visits_open_table":
            raise HTTPException(409, "La mesa ya está ocupada") from None
        if constraint == "dining_visits_pkey":
            raise HTTPException(409, "El identificador de apertura ya está en uso") from None
        raise


def _lock_table(db: Session, table_id: uuid.UUID) -> DiningTable:
    table = db.scalar(select(DiningTable).where(DiningTable.id == table_id).with_for_update())
    if table is None:
        raise HTTPException(404, "Mesa no encontrada")
    return table


def _lock_zone(db: Session, zone_id: uuid.UUID, *, include_deleted: bool = False) -> DiningZone:
    # Eliminar una zona, crear mesas y moverlas a esa zona comparten este bloqueo.
    zone = db.scalar(select(DiningZone).where(DiningZone.id == zone_id).with_for_update())
    if zone is None or (zone.deleted_at is not None and not include_deleted):
        raise HTTPException(404, "Zona no encontrada")
    return zone


def _active_visit(db: Session, table_id: uuid.UUID) -> DiningVisit | None:
    return db.scalar(select(DiningVisit).where(DiningVisit.table_id == table_id, DiningVisit.closed_at.is_(None)))


@router.get("/zones", response_model=list[ZoneResponse])
def list_zones(
    db: Session = Depends(get_db), _: Employee = Depends(configure_dining),
) -> list[DiningZone]:
    statement = (
        select(DiningZone)
        .options(joinedload(DiningZone.tables.and_(DiningTable.deleted_at.is_(None))))
        .where(DiningZone.deleted_at.is_(None))
        .order_by(DiningZone.name)
    )
    return list(db.scalars(statement).unique())


@router.get("/salon", response_model=list[SalonZone])
def read_salon(
    db: Session = Depends(get_db), _: Employee = Depends(operate_salon),
) -> list[SalonZone]:
    statement = (
        select(DiningZone, DiningTable, DiningVisit, TablePayment.visit_id.is_not(None).label("has_payment"))
        .join(DiningZone.tables)
        .outerjoin(DiningVisit, and_(DiningVisit.table_id == DiningTable.id, DiningVisit.closed_at.is_(None)))
        .outerjoin(TablePayment, TablePayment.visit_id == DiningVisit.id)
        .where(DiningZone.deleted_at.is_(None), DiningTable.is_active.is_(True), DiningTable.deleted_at.is_(None))
        .order_by(DiningZone.name, DiningTable.name)
    )
    rows = db.execute(statement).all()
    active_visits = {visit.id for _, _, visit, _ in rows if visit is not None}
    sent_by_visit: dict[uuid.UUID, list[SalonTicket]] = {}
    if active_visits:
        sent_orders = (
            select(OrderTicket).options(selectinload(OrderTicket.lines))
            .where(OrderTicket.visit_id.in_(active_visits), OrderTicket.sent_at.is_not(None))
            .order_by(OrderTicket.sent_at, OrderTicket.id)
        )
        for ticket in db.scalars(sent_orders):
            sent_by_visit.setdefault(ticket.visit_id, []).append(SalonTicket.model_validate(ticket))

    zones: dict[uuid.UUID, SalonZone] = {}
    for zone, table, visit, has_payment in rows:
        if zone.id not in zones:
            zones[zone.id] = SalonZone(id=zone.id, name=zone.name, tables=[])
        sent = sent_by_visit.get(visit.id, []) if visit else []
        ready = sorted(
            (ReadyTicket(id=ticket.id, ready_at=ticket.status_at, lines=[line for line in ticket.lines if not line.cancelled])
             for ticket in sent if ticket.kitchen_status == "lista"),
            key=lambda ticket: (ticket.ready_at, ticket.id),
        )
        zones[zone.id].tables.append(SalonTable(
            id=table.id, name=table.name, capacity=table.capacity, visit=visit, has_payment=has_payment,
            ready_tickets=ready, sent_tickets=sent,
        ))
    return list(zones.values())


@router.post("/zones", response_model=ZoneResponse, status_code=status.HTTP_201_CREATED)
def create_zone(
    payload: ZoneName, request: Request, db: Session = Depends(get_db),
    actor: Employee = Depends(configure_dining),
) -> DiningZone:
    zone = DiningZone(id=uuid.uuid4(), name=payload.name)
    db.add(zone)
    record_audit(db, "dining.zone_created", f"dining/zones/{zone.id}", employee_id=actor.id, request=request)
    _commit(db)
    return zone


@router.patch("/zones/{zone_id}", response_model=ZoneSummary)
def rename_zone(
    zone_id: uuid.UUID, payload: ZoneName, request: Request, db: Session = Depends(get_db),
    actor: Employee = Depends(configure_dining),
) -> DiningZone:
    zone = _lock_zone(db, zone_id)
    if zone.name != payload.name:
        zone.name = payload.name
        record_audit(db, "dining.zone_renamed", f"dining/zones/{zone.id}", employee_id=actor.id, request=request)
        _commit(db)
    return zone


@router.delete("/zones/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(
    zone_id: uuid.UUID, request: Request, db: Session = Depends(get_db),
    actor: Employee = Depends(configure_dining),
) -> Response:
    zone = _lock_zone(db, zone_id, include_deleted=True)
    if zone.deleted_at is None:
        table_id = db.scalar(select(DiningTable.id).where(
            DiningTable.zone_id == zone_id, DiningTable.deleted_at.is_(None),
        ).limit(1))
        if table_id is not None:
            raise HTTPException(409, "Mueve o elimina las mesas de esta zona antes de eliminarla.")
        zone.deleted_at = datetime.now(UTC)
        record_audit(db, "dining.zone_deleted", f"dining/zones/{zone.id}", employee_id=actor.id, request=request)
        _commit(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/tables", response_model=TableResponse, status_code=status.HTTP_201_CREATED)
def create_table(
    payload: TableCreate, request: Request, db: Session = Depends(get_db),
    actor: Employee = Depends(configure_dining),
) -> DiningTable:
    _lock_zone(db, payload.zone_id)
    table = DiningTable(id=uuid.uuid4(), **payload.model_dump())
    db.add(table)
    record_audit(db, "dining.table_created", f"dining/tables/{table.id}", employee_id=actor.id, request=request)
    _commit(db)
    return table


@router.patch("/tables/{table_id}", response_model=TableResponse)
def update_table(
    table_id: uuid.UUID, payload: TableUpdate, request: Request, db: Session = Depends(get_db),
    actor: Employee = Depends(configure_dining),
) -> DiningTable:
    table = _lock_table(db, table_id)
    if table.deleted_at is not None:
        raise HTTPException(404, "Mesa no encontrada")
    changes = {field: value for field, value in payload.model_dump(exclude_unset=True).items()
               if getattr(table, field) != value}
    if changes and _active_visit(db, table_id) is not None:
        raise HTTPException(409, "Libera la mesa antes de cambiar su configuración")
    if "zone_id" in changes:
        _lock_zone(db, changes["zone_id"])
    for field, value in changes.items():
        setattr(table, field, value)
    if changes:
        record_audit(
            db, "dining.table_updated", f"dining/tables/{table.id}", employee_id=actor.id,
            request=request, details={"fields": sorted(changes)},
        )
        _commit(db)
    return table


@router.delete("/tables/{table_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_table(
    table_id: uuid.UUID, request: Request, db: Session = Depends(get_db),
    actor: Employee = Depends(configure_dining),
) -> Response:
    table = _lock_table(db, table_id)
    if table.deleted_at is None:
        if _active_visit(db, table_id) is not None:
            raise HTTPException(409, "Libera la mesa en Salón antes de eliminarla")
        table.deleted_at = datetime.now(UTC)
        record_audit(db, "dining.table_deleted", f"dining/tables/{table.id}", employee_id=actor.id, request=request)
        _commit(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/tables/{table_id}/visits", response_model=VisitResponse, status_code=status.HTTP_201_CREATED)
def open_table(
    table_id: uuid.UUID, payload: VisitOpen, request: Request, db: Session = Depends(get_db),
    actor: Employee = Depends(operate_salon),
) -> DiningVisit:
    table = _lock_table(db, table_id)
    previous = db.get(DiningVisit, payload.visit_id)
    if previous is not None:
        if previous.table_id != table_id or previous.people != payload.people:
            raise HTTPException(409, "El identificador de apertura ya está en uso")
        return previous
    if table.deleted_at is not None:
        raise HTTPException(404, "Mesa no encontrada")
    if not table.is_active:
        raise HTTPException(409, "La mesa está desactivada")
    if _active_visit(db, table_id) is not None:
        raise HTTPException(409, "La mesa ya está ocupada")
    if payload.people > table.capacity:
        raise HTTPException(422, f"La capacidad de la mesa es de {table.capacity} personas")

    visit = DiningVisit(
        id=payload.visit_id, table_id=table_id, people=payload.people,
        opened_at=datetime.now(UTC), opened_by=actor.name,
    )
    db.add(visit)
    record_audit(db, "dining.table_opened", f"dining/visits/{visit.id}",
                 employee_id=actor.id, request=request, details={"table_id": str(table_id), "people": visit.people})
    _commit(db)
    return visit


@router.post("/tables/{table_id}/visits/{visit_id}/release", response_model=VisitResponse)
def release_table(
    table_id: uuid.UUID, visit_id: uuid.UUID, request: Request, db: Session = Depends(get_db),
    actor: Employee = Depends(release_salon_table),
) -> DiningVisit:
    _lock_table(db, table_id)
    visit = db.get(DiningVisit, visit_id, with_for_update=True)
    if visit is None or visit.table_id != table_id:
        raise HTTPException(404, "Atención no encontrada")
    if visit.closed_at is None:
        pending_line = db.scalar(select(OrderLine.id).join(OrderTicket, OrderTicket.id == OrderLine.ticket_id)
                                 .where(OrderTicket.visit_id == visit.id, OrderTicket.sent_at.is_(None)).limit(1))
        if pending_line is not None:
            raise HTTPException(409, "Envía la comanda pendiente a cocina o quita sus partidas antes de liberar la mesa")
        undelivered_ticket = db.scalar(
            select(OrderTicket.id).where(
                OrderTicket.visit_id == visit.id,
                OrderTicket.sent_at.is_not(None),
                OrderTicket.delivered_at.is_(None),
                OrderTicket.cancelled_at.is_(None),
            ).limit(1)
        )
        if undelivered_ticket is not None:
            raise HTTPException(409, "Confirma todas las entregas antes de liberar la mesa")
        if db.get(TablePayment, visit.id) is None:
            sent_ticket = db.scalar(select(OrderTicket.id).where(
                OrderTicket.visit_id == visit.id, OrderTicket.sent_at.is_not(None), OrderTicket.cancelled_at.is_(None),
            ).limit(1))
            if sent_ticket is not None:
                raise HTTPException(409, "Liquida la cuenta en Caja antes de liberar la mesa")
        visit.closed_at = datetime.now(UTC)
        visit.closed_by = actor.name
        record_audit(db, "dining.table_released", f"dining/visits/{visit.id}",
                     employee_id=actor.id, request=request, details={"table_id": str(table_id)})
        _commit(db)
    return visit
