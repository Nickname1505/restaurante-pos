from fastapi import HTTPException
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.models.employee import Employee

ADMIN_ROLE = "administrador"


def lock_employee_writes(db: Session, actor: Employee | None = None) -> None:
    """Serializa altas y mutaciones hasta commit/rollback, incluso con tabla vacía.

    Debe tomarse antes de leer o bloquear cuentas a modificar. READ COMMITTED
    permite ver el commit del escritor anterior después de obtener el bloqueo.
    """
    db.execute(text("LOCK TABLE employees IN EXCLUSIVE MODE"))
    if actor is not None:
        version = actor.token_version
        refreshed = db.scalar(select(Employee).where(Employee.id == actor.id).execution_options(populate_existing=True))
        if refreshed is None or refreshed.status != "activo" or refreshed.token_version != version:
            raise HTTPException(401, "Sesión inválida o vencida", headers={"WWW-Authenticate": "Bearer"})


def protect_last_admin(db: Session, employee: Employee, *, role: str, status: str) -> None:
    """Requiere lock_employee_writes en la transacción actual."""
    if employee.role != ADMIN_ROLE or employee.status != "activo":
        return
    if role == ADMIN_ROLE and status == "activo":
        return
    count = db.scalar(select(func.count()).select_from(Employee).where(
        Employee.role == ADMIN_ROLE, Employee.status == "activo",
    ))
    if count <= 1:
        raise HTTPException(400, "No puedes desactivar, degradar o eliminar al último administrador activo")
