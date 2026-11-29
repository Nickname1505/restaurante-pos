import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import require_permission
from app.core.audit import record_audit
from app.core.employee_security import ADMIN_ROLE, lock_employee_writes, protect_last_admin
from app.core.security import create_pin_lookup, hash_pin
from app.db.session import get_db
from app.models.employee import Employee
from app.schemas.employee import EmployeeCreate, EmployeeDirectoryEntry, EmployeeEditSnapshot, EmployeeUpdate

router = APIRouter(prefix="/employees", tags=["empleados"])
EDIT_FIELD_LABELS = {"name": "nombre", "role": "rol", "permissions": "permisos", "status": "estado", "pin_revision": "PIN"}


def _ensure_unique_name(db: Session, name: str, excluded_id: uuid.UUID | None = None) -> None:
    statement = select(Employee.id).where(func.lower(func.trim(Employee.name)) == name.lower())
    if excluded_id is not None:
        statement = statement.where(Employee.id != excluded_id)
    if db.scalar(statement) is not None:
        raise HTTPException(400, "El nombre de empleado ya existe")


def _commit_employee(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        if constraint in {"uq_employees_name", "uq_employees_name_ci"}:
            raise HTTPException(400, "El nombre de empleado ya existe") from None
        if constraint == "employees_pin_lookup_key":
            raise HTTPException(400, "Ese PIN ya está asignado a otro empleado") from None
        raise HTTPException(400, "Los datos del empleado no cumplen las restricciones de integridad") from None


def _check_edit_snapshot(employee: Employee, expected: EmployeeEditSnapshot) -> None:
    conflicts = []
    for field, previous in expected.model_dump(exclude_unset=True).items():
        current = getattr(employee, field)
        if field == "permissions":
            current, previous = set(current), set(previous)
        if current != previous:
            conflicts.append(EDIT_FIELD_LABELS[field])
    if conflicts:
        fields = ", ".join(conflicts)
        raise HTTPException(409, f"Otra sesión cambió estos datos: {fields}. Recarga el directorio y revisa los valores antes de volver a editar.")


@router.get("", response_model=list[EmployeeDirectoryEntry])
def list_employees(
    db: Session = Depends(get_db),
    _: Employee = Depends(require_permission("empleados")),
) -> list[Employee]:
    return list(db.scalars(select(Employee).order_by(Employee.name)).all())


@router.post("", response_model=EmployeeDirectoryEntry, status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreate, request: Request,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(require_permission("empleados")),
) -> Employee:
    lock_employee_writes(db, current_employee)
    if current_employee.role != ADMIN_ROLE and (
        payload.role == ADMIN_ROLE or "admin_bypass" in payload.permissions
        or not set(payload.permissions).issubset(current_employee.permissions)
    ):
        raise HTTPException(403, "Solo un administrador puede conceder esos privilegios")
    _ensure_unique_name(db, payload.name)
    lookup = create_pin_lookup(payload.pin)
    if db.scalar(select(Employee.id).where(Employee.pin_lookup == lookup)) is not None:
        raise HTTPException(400, "Ese PIN ya está asignado a otro empleado")
    employee = Employee(
        id=uuid.uuid4(), name=payload.name, role=payload.role,
        pin_hash=hash_pin(payload.pin), pin_lookup=lookup,
        status="activo", permissions=payload.permissions,
    )
    db.add(employee)
    record_audit(db, "employee.created", f"employees/{employee.id}",
                 employee_id=current_employee.id, request=request,
                 details={"role": employee.role, "permissions": employee.permissions})
    _commit_employee(db)
    db.refresh(employee)
    return employee


@router.patch("/{employee_id}", response_model=EmployeeDirectoryEntry)
def update_employee(
    employee_id: uuid.UUID, payload: EmployeeUpdate, request: Request,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(require_permission("empleados")),
) -> Employee:
    lock_employee_writes(db, current_employee)
    employee = db.get(Employee, employee_id, populate_existing=True)
    if employee is None:
        raise HTTPException(404, "Empleado no encontrado")
    changes = payload.model_dump(exclude_unset=True, exclude={"expected"})
    # Se aceptan rol/permisos idénticos reenviados por formularios existentes.
    privilege_change = (
        changes.get("role", employee.role) != employee.role
        or set(changes.get("permissions", employee.permissions)) != set(employee.permissions)
    )
    if current_employee.role != ADMIN_ROLE and (employee.role == ADMIN_ROLE or privilege_change):
        raise HTTPException(403, "Solo un administrador puede editar cuentas administrativas, roles o permisos")
    if payload.expected is not None:
        _check_edit_snapshot(employee, payload.expected)
    protect_last_admin(db, employee, role=changes.get("role", employee.role),
                       status=changes.get("status", employee.status))
    if employee.id == current_employee.id and changes.get("status") in {"suspendido", "baja"}:
        raise HTTPException(400, "No puedes desactivar tu propia sesión")
    if "name" in changes:
        _ensure_unique_name(db, changes["name"], employee.id)
    new_pin = changes.pop("pin", None)
    security_changed = privilege_change or changes.get("status", employee.status) != employee.status
    if new_pin is not None:
        lookup = create_pin_lookup(new_pin)
        if db.scalar(select(Employee.id).where(Employee.pin_lookup == lookup, Employee.id != employee.id)):
            raise HTTPException(400, "Ese PIN ya está asignado a otro empleado")
        employee.pin_lookup = lookup
        employee.pin_hash = hash_pin(new_pin)
        employee.pin_revision += 1
        security_changed = True
        record_audit(db, "employee.pin_changed", f"employees/{employee.id}",
                     employee_id=current_employee.id, request=request)
    if privilege_change:
        record_audit(db, "employee.permissions_changed", f"employees/{employee.id}",
                     employee_id=current_employee.id, request=request,
                     details={"old_role": employee.role, "new_role": changes.get("role", employee.role),
                              "old_permissions": employee.permissions,
                              "new_permissions": changes.get("permissions", employee.permissions)})
    if changes.get("status", employee.status) != employee.status:
        record_audit(db, "employee.status_changed", f"employees/{employee.id}",
                     employee_id=current_employee.id, request=request,
                     details={"old_status": employee.status, "new_status": changes["status"]})
    for field, value in changes.items():
        setattr(employee, field, value)
    if security_changed:
        employee.token_version += 1
    record_audit(db, "employee.updated", f"employees/{employee.id}",
                 employee_id=current_employee.id, request=request,
                 details={"fields": sorted(changes)})
    _commit_employee(db)
    db.refresh(employee)
    return employee


@router.delete("/{employee_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_employee(
    employee_id: uuid.UUID, request: Request,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(require_permission("empleados")),
) -> Response:
    lock_employee_writes(db, current_employee)
    employee = db.get(Employee, employee_id, populate_existing=True)
    if employee is None:
        raise HTTPException(404, "Empleado no encontrado")
    protect_last_admin(db, employee, role=employee.role, status="baja")
    if current_employee.role != ADMIN_ROLE and employee.role == ADMIN_ROLE:
        raise HTTPException(403, "Solo un administrador puede eliminar cuentas administrativas")
    if employee.id == current_employee.id:
        raise HTTPException(400, "No puedes eliminar tu propia cuenta")
    record_audit(db, "employee.deleted", f"employees/{employee.id}",
                 employee_id=current_employee.id, request=request)
    db.delete(employee)
    _commit_employee(db)
    return Response(status_code=204)
