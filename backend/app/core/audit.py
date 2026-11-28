import uuid
from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog

SENSITIVE_FIELDS = {"pin", "password", "secret", "pin_hash", "pin_lookup", "access_token", "authorization"}


def redact(value: Any) -> Any:
    """Defensa adicional: nunca persistir credenciales ni sus derivados en auditoría."""
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if any(part in str(key).lower() for part in SENSITIVE_FIELDS) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [redact(item) for item in value]
    return value


def record_audit(
    db: Session, action: str, resource: str, *, employee_id: uuid.UUID | None = None,
    request: Request | None = None, details: dict[str, Any] | None = None,
) -> None:
    """Se confirma en la misma transacción que el evento, nunca en un commit aparte."""
    db.add(AuditLog(
        employee_id=employee_id, action=action, resource=resource,
        details_json=redact(details or {}),
        ip_address=request.client.host if request and request.client else None,
    ))
