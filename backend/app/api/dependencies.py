import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.employee import Employee

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_employee(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Employee:
    """Valida el Bearer token y comprueba que el empleado siga activo en la base."""
    error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Sesión inválida o vencida",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise error

    try:
        payload = decode_access_token(credentials.credentials)
        employee_id = uuid.UUID(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError, TypeError):
        raise error from None

    employee = db.get(Employee, employee_id)
    version = payload.get("token_version")
    if (employee is None or employee.status != "activo"
            or type(version) is not int or version != employee.token_version):
        raise error
    return employee


def require_permission(permission: str, *alternatives: str) -> Callable[..., Employee]:
    """Crea una dependencia reutilizable para proteger endpoints por ventana."""
    def permission_dependency(
        employee: Employee = Depends(get_current_employee),
    ) -> Employee:
        """Autoriza administradores o empleados que posean el permiso solicitado."""
        if employee.role != "administrador" and not any(
            name in employee.permissions for name in (permission, *alternatives)
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permiso para realizar esta acción",
            )
        return employee

    return permission_dependency
