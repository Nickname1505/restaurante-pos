# Código completo de las remediaciones H01–H14

Auditoría: 18/10/2026. Contenido completo, archivo por archivo. No contiene el archivo .env privado ni credenciales de instalación.

Cobertura y verificación: [matriz H01–H14](AUDIT_REMEDIATIONS.md).

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/api/auth.py

````python
import hmac
import math
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_employee
from app.core.audit import record_audit
from app.core.config import get_settings
from app.core.employee_security import lock_employee_writes
from app.core.rate_limit import LOCKOUT_DURATIONS_SECONDS, MAX_ATTEMPTS, lock_attempt_state
from app.core.security import DUMMY_PIN_HASH, create_access_token, create_pin_lookup, hash_pin, verify_pin
from app.db.session import get_db
from app.models.employee import Employee
from app.schemas.auth import AuthResponse, LoginRequest, SetupStatusResponse
from app.schemas.employee import ALLOWED_PERMISSIONS, EmployeeResponse, InitialAdminCreate

router = APIRouter(tags=["autenticación"])


def _raise_lockout(remaining_seconds: int) -> None:
    remaining = max(1, remaining_seconds)
    raise HTTPException(429, detail={
        "message": "Acceso temporalmente bloqueado por intentos fallidos",
        "retry_after_seconds": remaining,
    }, headers={"Retry-After": str(remaining)})


@router.get("/setup/status", response_model=SetupStatusResponse)
def setup_status(db: Session = Depends(get_db)) -> SetupStatusResponse:
    return SetupStatusResponse(needs_setup=(db.scalar(select(func.count()).select_from(Employee)) == 0))


@router.post("/setup/admin", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def create_initial_admin(
    payload: InitialAdminCreate, request: Request, db: Session = Depends(get_db),
) -> AuthResponse:
    secret = get_settings().setup_secret
    supplied = request.headers.get("X-Setup-Secret", "")
    if not hmac.compare_digest(supplied.encode(), secret.encode()):
        record_audit(db, "setup.denied", "setup", request=request)
        db.commit()
        raise HTTPException(403, "Acreditación de instalación inválida")
    try:
        with db.begin():
            # LOCK, COUNT, INSERT y auditoría en una sola transacción PostgreSQL.
            lock_employee_writes(db)
            if db.scalar(select(func.count()).select_from(Employee)) != 0:
                raise HTTPException(409, "La configuración inicial ya fue completada")
            employee = Employee(
                name=payload.name, role="administrador", pin_hash=hash_pin(payload.pin),
                pin_lookup=create_pin_lookup(payload.pin), status="activo",
                permissions=sorted(ALLOWED_PERMISSIONS),
            )
            db.add(employee)
            db.flush()
            record_audit(db, "setup.completed", f"employees/{employee.id}",
                         employee_id=employee.id, request=request)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "No fue posible crear el administrador") from None
    return AuthResponse(access_token=create_access_token(employee), employee=employee)


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    key = request.client.host if request.client else "unknown"
    state = lock_attempt_state(db, key)
    now = datetime.now(UTC)
    if state.locked_until is not None:
        remaining = math.ceil((state.locked_until - now).total_seconds())
        if remaining > 0:
            db.rollback()
            _raise_lockout(remaining)
        state.locked_until = None
        state.failures = 0
    employee = db.scalar(select(Employee).where(Employee.pin_lookup == create_pin_lookup(payload.pin)))
    eligible = employee is not None and employee.status == "activo"
    # Una verificación Argon2 para inexistentes, inactivos y activos por igual.
    verified = verify_pin(payload.pin, employee.pin_hash if eligible else DUMMY_PIN_HASH)
    if not eligible or not verified:
        state.failures += 1
        remaining_attempts = MAX_ATTEMPTS - state.failures
        lock_duration = 0
        if remaining_attempts <= 0:
            lock_duration = LOCKOUT_DURATIONS_SECONDS[min(state.lockout_level, len(LOCKOUT_DURATIONS_SECONDS) - 1)]
            state.lockout_level += 1
            state.failures = 0
            state.locked_until = datetime.now(UTC) + timedelta(seconds=lock_duration)
        record_audit(db, "auth.login_failed", "auth/login", request=request)
        # El fallo HTTP no debe revertir el contador ni su auditoría.
        db.commit()
        if lock_duration:
            _raise_lockout(lock_duration)
        raise HTTPException(401, f"PIN incorrecto. Quedan {remaining_attempts} intentos")
    state.failures = 0
    state.lockout_level = 0
    state.locked_until = None
    record_audit(db, "auth.login_succeeded", "auth/login", employee_id=employee.id, request=request)
    db.commit()
    return AuthResponse(access_token=create_access_token(employee), employee=employee)


@router.get("/auth/me", response_model=EmployeeResponse)
def get_session(employee: Employee = Depends(get_current_employee)) -> Employee:
    return employee
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/api/dependencies.py

````python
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


def require_permission(permission: str) -> Callable[..., Employee]:
    """Crea una dependencia reutilizable para proteger endpoints por ventana."""
    def permission_dependency(
        employee: Employee = Depends(get_current_employee),
    ) -> Employee:
        """Autoriza administradores o empleados que posean el permiso solicitado."""
        if employee.role != "administrador" and permission not in employee.permissions:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="No tienes permiso para realizar esta acción",
            )
        return employee

    return permission_dependency
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/api/employees.py

````python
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
from app.schemas.employee import EmployeeCreate, EmployeeResponse, EmployeeUpdate

router = APIRouter(prefix="/employees", tags=["empleados"])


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


@router.get("", response_model=list[EmployeeResponse])
def list_employees(
    db: Session = Depends(get_db),
    _: Employee = Depends(require_permission("empleados")),
) -> list[Employee]:
    return list(db.scalars(select(Employee).order_by(Employee.name)).all())


@router.post("", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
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


@router.patch("/{employee_id}", response_model=EmployeeResponse)
def update_employee(
    employee_id: uuid.UUID, payload: EmployeeUpdate, request: Request,
    db: Session = Depends(get_db),
    current_employee: Employee = Depends(require_permission("empleados")),
) -> Employee:
    lock_employee_writes(db, current_employee)
    employee = db.get(Employee, employee_id, populate_existing=True)
    if employee is None:
        raise HTTPException(404, "Empleado no encontrado")
    changes = payload.model_dump(exclude_unset=True)
    # Se aceptan rol/permisos idénticos reenviados por formularios existentes.
    privilege_change = (
        changes.get("role", employee.role) != employee.role
        or set(changes.get("permissions", employee.permissions)) != set(employee.permissions)
    )
    if current_employee.role != ADMIN_ROLE and (employee.role == ADMIN_ROLE or privilege_change):
        raise HTTPException(403, "Solo un administrador puede editar cuentas administrativas, roles o permisos")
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
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/core/audit.py

````python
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
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/core/config.py

````python
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Restaurante POS API"
    database_url: str
    jwt_secret: str = Field(min_length=32)
    pin_lookup_secret: str = Field(min_length=32)
    access_token_minutes: int = Field(default=480, ge=5, le=1440)
    setup_secret: str = Field(min_length=32)
    cors_origins: str = "tauri://localhost,http://tauri.localhost"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        """Convierte la variable separada por comas en orígenes CORS válidos."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Carga y reutiliza la configuración para no leer el entorno en cada petición."""
    return Settings()  # type: ignore[call-arg]
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/core/employee_security.py

````python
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
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/core/rate_limit.py

````python
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.login_attempt import LoginAttempt

MAX_ATTEMPTS = 4
LOCKOUT_DURATIONS_SECONDS = (60, 300, 900, 1800)


def lock_attempt_state(db: Session, key: str) -> LoginAttempt:
    db.execute(insert(LoginAttempt).values(client_key=key, failures=0, lockout_level=0).on_conflict_do_nothing())
    return db.scalars(select(LoginAttempt).where(LoginAttempt.client_key == key).with_for_update()).one()
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/core/security.py

````python
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.models.employee import Employee

settings = get_settings()
password_hasher = PasswordHasher()
JWT_ALGORITHM = "HS256"
# Hash aleatorio por proceso con los mismos parámetros que los PIN reales.
# No corresponde a una credencial ni a una cuenta y nunca permite autenticación.
DUMMY_PIN_HASH = password_hasher.hash(secrets.token_urlsafe(32))


def hash_pin(pin: str) -> str:
    """Crea un hash Argon2 con sal aleatoria; nunca se almacena el PIN original."""
    return password_hasher.hash(pin)


def verify_pin(pin: str, pin_hash: str) -> bool:
    """Compara el PIN recibido contra Argon2 sin revelar el hash almacenado."""
    try:
        return password_hasher.verify(pin_hash, pin)
    except (VerificationError, InvalidHashError):
        return False


def create_pin_lookup(pin: str) -> str:
    """Genera una referencia indexable del PIN usando una clave exclusiva del servidor."""
    return hmac.new(
        settings.pin_lookup_secret.encode(), pin.encode(), hashlib.sha256
    ).hexdigest()


def create_access_token(employee: Employee) -> str:
    """Firma un JWT corto con identidad, rol y permisos mínimos del empleado."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": str(employee.id),
        "name": employee.name,
        "role": employee.role,
        "permissions": employee.permissions,
        "token_version": employee.token_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    """Valida firma y expiración antes de confiar en el contenido del JWT."""
    return jwt.decode(
        token, settings.jwt_secret, algorithms=[JWT_ALGORITHM],
        options={"require": ["exp", "sub", "token_version"]},
    )
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/models/__init__.py

````python
from app.models.employee import Employee
from app.models.audit_log import AuditLog
from app.models.login_attempt import LoginAttempt

__all__ = ["Employee", "AuditLog", "LoginAttempt"]
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/models/employee.py

````python
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Employee(Base):
    """Entidad persistente de acceso, estado y permisos del personal."""
    __tablename__ = "employees"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    pin_hash: Mapped[str] = mapped_column(Text, nullable=False)
    pin_lookup: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="activo", index=True)
    permissions: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    token_version: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )
    __table_args__ = (
        UniqueConstraint("name", name="uq_employees_name"),
        Index("uq_employees_name_ci", func.lower(func.trim(name)), unique=True),
        CheckConstraint("token_version >= 0", name="ck_employees_token_version"),
    )
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/models/audit_log.py

````python
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    employee_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(160), nullable=False)
    details_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(255), nullable=True)
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/models/login_attempt.py

````python
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class LoginAttempt(Base):
    __tablename__ = "login_attempts"
    __table_args__ = (
        CheckConstraint("failures >= 0 AND lockout_level >= 0", name="ck_login_attempts_counters"),
    )

    client_key: Mapped[str] = mapped_column(String(255), primary_key=True)
    failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lockout_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/schemas/employee.py

````python
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Roles y estados válidos para la primera versión del sistema.
Role = Literal["gerente", "cajero", "mesero", "cocina", "administrador"]
EmployeeStatus = Literal["activo", "suspendido", "baja"]

# Cada entrada corresponde exactamente a una ventana del menú lateral.
ALLOWED_PERMISSIONS = {
    "salon_mesas",
    "pedidos_comandas",
    "kds_cocina_barra",
    "caja_cobro",
    "takeout",
    "historial_ventas",
    "cancelaciones_mermas",
    "cierres_caja",
    "monitor_impresoras",
    "categorias_productos",
    "modificadores",
    "agotados",
    "zonas_mesas",
    "empleados",
    "permisos",
    "reportes",
    "configuracion",
}


class PinMixin(BaseModel):
    """Valida el PIN numérico compartido por login y altas de personal."""

    pin: str = Field(min_length=6, max_length=6)

    @field_validator("pin")
    @classmethod
    def validate_pin(cls, value: str) -> str:
        """Rechaza PIN que no contengan exactamente seis números."""
        if not value.isdigit():
            raise ValueError("El PIN debe contener exactamente seis números")
        return value


class EmployeeCreate(PinMixin):
    """Datos necesarios para crear un empleado activo."""

    name: str = Field(min_length=2, max_length=120)
    role: Role
    permissions: list[str] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        """Elimina espacios duplicados para comparar nombres de forma consistente."""
        normalized = " ".join(value.strip().split())
        if len(normalized) < 2:
            raise ValueError("El nombre debe contener al menos dos caracteres")
        return normalized

    @field_validator("permissions")
    @classmethod
    def validate_permissions(cls, values: list[str]) -> list[str]:
        """Impide guardar permisos que no correspondan a una ventana registrada."""
        invalid = set(values) - ALLOWED_PERMISSIONS
        if invalid:
            raise ValueError(f"Permisos desconocidos: {', '.join(sorted(invalid))}")
        return sorted(set(values))


class InitialAdminCreate(PinMixin):
    """Datos mínimos para crear el administrador durante el primer inicio."""

    name: str = Field(min_length=2, max_length=120)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        """Normaliza el nombre antes de almacenarlo."""
        normalized = " ".join(value.strip().split())
        if len(normalized) < 2:
            raise ValueError("El nombre debe contener al menos dos caracteres")
        return normalized


class EmployeeUpdate(BaseModel):
    """Campos editables; los valores omitidos conservan su contenido actual."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: Role | None = None
    pin: str | None = Field(default=None, min_length=6, max_length=6)
    status: EmployeeStatus | None = None
    permissions: list[str] | None = None

    @field_validator("name", "role", "pin", "status", "permissions", mode="before")
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Omite el campo para conservar su valor; null no está permitido")
        return value

    @field_validator("name")
    @classmethod
    def normalize_optional_name(cls, value: str | None) -> str | None:
        """Normaliza el nombre solamente cuando forma parte de la edición."""
        if value is None:
            return None
        normalized = " ".join(value.strip().split())
        if len(normalized) < 2:
            raise ValueError("El nombre debe contener al menos dos caracteres")
        return normalized

    @field_validator("pin")
    @classmethod
    def validate_optional_pin(cls, value: str | None) -> str | None:
        """Permite omitir el PIN, pero valida seis dígitos cuando se reemplaza."""
        if value is not None and not value.isdigit():
            raise ValueError("El PIN debe contener exactamente seis números")
        return value

    @field_validator("permissions")
    @classmethod
    def validate_optional_permissions(cls, values: list[str] | None) -> list[str] | None:
        """Valida los permisos enviados durante la edición."""
        if values is None:
            return None
        invalid = set(values) - ALLOWED_PERMISSIONS
        if invalid:
            raise ValueError(f"Permisos desconocidos: {', '.join(sorted(invalid))}")
        return sorted(set(values))


class EmployeeResponse(BaseModel):
    """Representación pública del empleado sin PIN ni datos de seguridad."""

    id: uuid.UUID
    name: str
    role: str
    status: str
    permissions: list[str]
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/schemas/auth.py

````python
from pydantic import BaseModel

from app.schemas.employee import EmployeeResponse, PinMixin


class LoginRequest(PinMixin):
    """Entrada del login; hereda la validación central del PIN."""
    pass


class AuthResponse(BaseModel):
    """Entrega el JWT y el perfil público que usará la interfaz."""
    access_token: str
    token_type: str = "bearer"
    employee: EmployeeResponse


class SetupStatusResponse(BaseModel):
    """Indica si la base todavía no contiene empleados."""
    needs_setup: bool
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/db/base.py

````python
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/db/session.py

````python
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

settings = get_settings()

engine = create_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Entrega una sesión por solicitud y garantiza su cierre al finalizar."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/main.py

````python
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, employees
from app.core.config import get_settings

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")

# Permite que React/Tauri consuma la API únicamente desde los orígenes configurados.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Setup-Secret"],
    # Permite que React lea la duración enviada cuando el login queda bloqueado.
    expose_headers=["Retry-After"],
)

app.include_router(auth.router, prefix="/api")
app.include_router(employees.router, prefix="/api")


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    # Pydantic incluye input y ctx (incluso el PIN o el cuerpo JSON completo).
    # No registrar exc, exc.body, input ni mensajes que reflejen datos recibidos.
    errors = [{"loc": list(error["loc"]), "type": error["type"], "msg": "Datos inválidos"}
              for error in exc.errors()]
    logging.getLogger("app.validation").warning("Solicitud rechazada: %d errores de validación", len(errors))
    return JSONResponse(status_code=422, content={"detail": errors})


@app.get("/health", tags=["sistema"])
def health_check() -> dict[str, str]:
    """Confirma que el proceso de la API está disponible para las terminales."""
    return {"status": "ok"}
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/app/scripts/reset_employee_pin.py

````python
from getpass import getpass

from sqlalchemy import func, select

from app.core.security import create_pin_lookup, hash_pin
from app.core.audit import record_audit
from app.core.employee_security import lock_employee_writes
from app.db.session import SessionLocal
from app.models.employee import Employee


def main() -> None:
    """Reemplaza un PIN heredado sin mostrarlo ni guardarlo en el historial del shell."""
    name = input("Nombre exacto del empleado: ").strip()
    pin = getpass("Nuevo PIN de 6 dígitos: ")
    confirmation = getpass("Confirma el nuevo PIN: ")

    if len(pin) != 6 or not pin.isdigit():
        raise SystemExit("El PIN debe contener exactamente seis números.")
    if pin != confirmation:
        raise SystemExit("Los PIN no coinciden.")

    with SessionLocal() as db:
        lock_employee_writes(db)
        employee = db.scalar(select(Employee).where(func.lower(Employee.name) == name.lower()))
        if employee is None:
            raise SystemExit("No se encontró un empleado con ese nombre.")

        lookup = create_pin_lookup(pin)
        owner = db.scalar(select(Employee).where(Employee.pin_lookup == lookup, Employee.id != employee.id))
        if owner is not None:
            raise SystemExit("Ese PIN ya está asignado a otro empleado.")

        employee.pin_lookup = lookup
        employee.pin_hash = hash_pin(pin)
        employee.token_version += 1
        record_audit(db, "employee.pin_changed", f"employees/{employee.id}",
                     details={"source": "local_cli"})
        db.commit()
        print(f"PIN actualizado correctamente para {employee.name}.")


if __name__ == "__main__":
    main()
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/alembic/versions/0003_audit_remediations.py

````python
"""Remedia H01-H14: revocación, nombres únicos, auditoría y bloqueo persistente.

Revision ID: 0003
Revises: 0002
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    connection.execute(sa.text("LOCK TABLE employees IN EXCLUSIVE MODE"))
    duplicates = connection.execute(sa.text(
        "SELECT 1 FROM employees GROUP BY lower(trim(name)) HAVING count(*) > 1 LIMIT 1"
    )).first()
    if duplicates:
        # No borrar ni renombrar personas silenciosamente durante una migración.
        raise RuntimeError("Hay nombres de empleado duplicados; resolverlos antes de aplicar 0003")
    op.add_column("employees", sa.Column("token_version", sa.Integer(), server_default="0", nullable=False))
    op.create_check_constraint("ck_employees_token_version", "employees", "token_version >= 0")
    op.create_unique_constraint("uq_employees_name", "employees", ["name"])
    op.create_index("uq_employees_name_ci", "employees", [sa.text("lower(trim(name))")], unique=True)
    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("employee_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("resource", sa.String(160), nullable=False),
        sa.Column("details_json", postgresql.JSONB(), nullable=False),
        sa.Column("ip_address", sa.String(255), nullable=True),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for field in ("timestamp", "employee_id", "action"):
        op.create_index(f"ix_audit_logs_{field}", "audit_logs", [field])
    op.create_table(
        "login_attempts",
        sa.Column("client_key", sa.String(255), nullable=False),
        sa.Column("failures", sa.Integer(), nullable=False),
        sa.Column("lockout_level", sa.Integer(), nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("failures >= 0 AND lockout_level >= 0", name="ck_login_attempts_counters"),
        sa.PrimaryKeyConstraint("client_key"),
    )


def downgrade() -> None:
    op.drop_table("login_attempts")
    op.drop_table("audit_logs")
    op.drop_index("uq_employees_name_ci", table_name="employees")
    op.drop_constraint("uq_employees_name", "employees", type_="unique")
    op.drop_constraint("ck_employees_token_version", "employees", type_="check")
    op.drop_column("employees", "token_version")
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/alembic/env.py

````python
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.core.config import get_settings
from app.db.base import Base
from app.models import Employee  # noqa: F401

config = context.config
config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    external_connection = config.attributes.get("connection")
    if external_connection is not None:
        context.configure(connection=external_connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
        return
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/alembic.ini

````text
[alembic]
script_location = alembic
prepend_sys_path = .
sqlalchemy.url =

[loggers]
keys = root,sqlalchemy,alembic

[handlers]
keys = console

[formatters]
keys = generic

[logger_root]
level = WARN
handlers = console
qualname =

[logger_sqlalchemy]
level = WARN
handlers =
qualname = sqlalchemy.engine

[logger_alembic]
level = INFO
handlers =
qualname = alembic

[handler_console]
class = StreamHandler
args = (sys.stderr,)
level = NOTSET
formatter = generic

[formatter_generic]
format = %(levelname)-5.5s [%(name)s] %(message)s
datefmt = %H:%M:%S
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/pyproject.toml

````toml
[project]
name = "restaurante-pos-backend"
version = "0.1.0"
description = "API local para Restaurante POS"
requires-python = ">=3.11"
dependencies = [
  "alembic>=1.13,<2",
  "argon2-cffi>=23.1,<26",
  "fastapi[standard]>=0.115,<1",
  "psycopg[binary]>=3.2,<4",
  "pydantic-settings>=2.7,<3",
  "PyJWT>=2.10,<3",
  "sqlalchemy>=2.0,<3",
]

[project.optional-dependencies]
dev = [
  "httpx>=0.28,<1",
  "pytest>=8.3,<9",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/requirements.txt

````text
alembic>=1.13,<2
argon2-cffi>=23.1,<26
fastapi[standard]>=0.115,<1
psycopg[binary]>=3.2,<4
pydantic-settings>=2.7,<3
PyJWT>=2.10,<3
sqlalchemy>=2.0,<3
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/Dockerfile

````text
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

RUN useradd --create-home pos

FROM base AS tests
COPY pyproject.toml ./
COPY tests ./tests
RUN pip install --no-cache-dir 'httpx>=0.28,<1' 'pytest>=8.3,<9'
USER pos
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM base AS production
USER pos
EXPOSE 8000
# Bind interno del contenedor. Compose publica exclusivamente en 127.0.0.1.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers"]
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/.dockerignore

````text
__pycache__
*.pyc
.pytest_cache
.venv
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/tests/conftest.py

````python
"""Integración PostgreSQL: cada ejecución usa un esquema aislado y migraciones reales."""
import os
import secrets
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
if not TEST_DATABASE_URL:
    raise RuntimeError("Define TEST_DATABASE_URL; las pruebas no usan la base del POS por defecto")
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
for key in ("JWT_SECRET", "PIN_LOOKUP_SECRET", "SETUP_SECRET"):
    os.environ[key] = secrets.token_urlsafe(48)
os.environ["CORS_ORIGINS"] = "tauri://localhost,http://tauri.localhost"

from app.core.config import get_settings  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def engine():
    schema = "audit_test_" + uuid.uuid4().hex
    admin_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True)
    with admin_engine.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    isolated_engine = create_engine(
        TEST_DATABASE_URL, connect_args={"options": f"-csearch_path={schema},public -cstatement_timeout=15000"},
        pool_size=10, max_overflow=5,
    )
    try:
        config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
        config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
        with isolated_engine.begin() as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
        yield isolated_engine
    finally:
        isolated_engine.dispose()
        # schema procede únicamente de uuid4, nunca de configuración del usuario.
        with admin_engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin_engine.dispose()


@pytest.fixture(autouse=True)
def clean_database(engine):
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE TABLE audit_logs, login_attempts, employees CASCADE"))
    yield


@pytest.fixture
def db(engine):
    with Session(engine, expire_on_commit=False) as session:
        yield session


@pytest.fixture
def client(engine):
    def override_db():
        with Session(engine, expire_on_commit=False, autoflush=False) as session:
            yield session
    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def setup_headers():
    return {"X-Setup-Secret": get_settings().setup_secret}
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/tests/test_audit_remediations.py

````python
"""Regresiones H01-H14 contra PostgreSQL real, incluida concurrencia entre sesiones."""
import json
import secrets
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import jwt
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.employee_security import lock_employee_writes
from app.core.security import (
    DUMMY_PIN_HASH, JWT_ALGORITHM, create_access_token, create_pin_lookup, hash_pin, verify_pin,
)
from app.models import AuditLog, Employee, LoginAttempt


def new_pin():
    return f"{secrets.randbelow(1_000_000):06d}"


def employee(db, *, role="mesero", permissions=None, status="activo"):
    pin = new_pin()
    while db.scalar(select(Employee.id).where(Employee.pin_lookup == create_pin_lookup(pin))):
        pin = new_pin()
    account = Employee(name="Empleado " + uuid.uuid4().hex, role=role, status=status,
                       permissions=permissions or [], pin_hash=hash_pin(pin), pin_lookup=create_pin_lookup(pin))
    db.add(account)
    db.commit()
    return account, pin


def bearer(account):
    return {"Authorization": "Bearer " + create_access_token(account)}


def test_h01_employee_cannot_promote_self_or_others(client, db):
    employee(db, role="administrador")
    manager, _ = employee(db, permissions=["empleados"])
    other, _ = employee(db)
    for target in (manager, other):
        response = client.patch(f"/api/employees/{target.id}", headers=bearer(manager),
                                json={"role": "administrador"})
        assert response.status_code == 403
        db.refresh(target)
        assert target.role == "mesero"


@pytest.mark.parametrize("payload", [{"permissions": ["admin_bypass"]}, {"permissions": ["permisos"]}, {"role": "gerente"}])
def test_h01_privilege_fields_blocked(client, db, payload):
    manager, _ = employee(db, permissions=["empleados"])
    response = client.patch(f"/api/employees/{manager.id}", headers=bearer(manager), json=payload)
    # admin_bypass no forma parte de la lista permitida, ni siquiera para ADMIN.
    assert response.status_code == (422 if "admin_bypass" in payload.get("permissions", []) else 403)


def test_h01_non_admin_cannot_reset_admin_pin_or_create_admin(client, db):
    admin, _ = employee(db, role="administrador")
    manager, _ = employee(db, permissions=["empleados"])
    assert client.patch(f"/api/employees/{admin.id}", headers=bearer(manager), json={"pin": new_pin()}).status_code == 403
    assert client.post("/api/employees", headers=bearer(manager), json={
        "name": "Nuevo admin", "role": "administrador", "pin": new_pin(), "permissions": [],
    }).status_code == 403


def test_h01_personal_fields_keep_delegated_editing(client, db):
    manager, _ = employee(db, permissions=["empleados"])
    other, _ = employee(db)
    response = client.patch(f"/api/employees/{other.id}", headers=bearer(manager), json={
        "name": "Nombre editado", "role": other.role, "permissions": other.permissions,
    })
    assert response.status_code == 200
    assert response.json()["name"] == "Nombre editado"


@pytest.mark.parametrize("payload", [{"role": "mesero"}, {"status": "suspendido"}, {"status": "baja"}])
def test_h08_last_admin_cannot_be_demoted_or_disabled(client, db, payload):
    admin, _ = employee(db, role="administrador")
    employee(db, role="administrador", status="suspendido")
    response = client.patch(f"/api/employees/{admin.id}", headers=bearer(admin), json=payload)
    assert response.status_code == 400
    assert "último administrador" in response.json()["detail"]


def test_h08_last_admin_cannot_be_deleted_by_manager(client, db):
    admin, _ = employee(db, role="administrador")
    manager, _ = employee(db, permissions=["empleados"])
    response = client.delete(f"/api/employees/{admin.id}", headers=bearer(manager))
    assert response.status_code == 400
    assert "último administrador" in response.json()["detail"]


def test_h08_two_concurrent_demotions_preserve_one_admin(client, db):
    first, _ = employee(db, role="administrador")
    second, _ = employee(db, role="administrador")
    headers = [bearer(first), bearer(second)]
    barrier = threading.Barrier(2)
    def demote(index):
        barrier.wait(timeout=5)
        target = (first, second)[index]
        return client.patch(f"/api/employees/{target.id}", headers=headers[index], json={"role": "mesero"}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(demote, range(2)))
    assert sorted(results) == [200, 400]
    assert db.scalar(select(func.count()).select_from(Employee).where(Employee.role == "administrador", Employee.status == "activo")) == 1


def test_h02_h03_concurrent_bootstrap_creates_exactly_one_admin(client, db, setup_headers):
    barrier = threading.Barrier(2)
    def bootstrap(index):
        barrier.wait(timeout=5)
        return client.post("/api/setup/admin", headers=setup_headers,
                           json={"name": f"Instalador {index}", "pin": new_pin()}).status_code
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(bootstrap, range(2)))
    assert sorted(results) == [201, 409]
    assert db.scalar(select(func.count()).select_from(Employee)) == 1
    assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "setup.completed")) == 1


def test_h02_bootstrap_explicit_lock_precedes_count_and_survives_rollback(client, db, engine, setup_headers):
    from sqlalchemy import event
    statements = []
    def capture(_, __, statement, *args):
        statements.append(statement.lower())
    event.listen(engine, "before_cursor_execute", capture)
    try:
        with patch("app.api.auth.hash_pin", side_effect=RuntimeError("simulated failure")):
            with pytest.raises(RuntimeError, match="simulated failure"):
                client.post("/api/setup/admin", headers=setup_headers, json={"name": "Fallido", "pin": new_pin()})
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    lock_index = next(i for i, statement in enumerate(statements) if "lock table employees in exclusive mode" in statement)
    count_index = next(i for i, statement in enumerate(statements) if "count(" in statement)
    assert lock_index < count_index
    assert db.scalar(select(func.count()).select_from(Employee)) == 0
    assert client.post("/api/setup/admin", headers=setup_headers, json={"name": "Instalador", "pin": new_pin()}).status_code == 201


def test_setup_requires_installer_credential(client, db):
    assert client.post("/api/setup/admin", json={"name": "Intruso", "pin": new_pin()}).status_code == 403
    assert db.scalar(select(func.count()).select_from(Employee)) == 0


@pytest.mark.parametrize("claim", ["exp", "token_version"])
def test_h12_missing_required_claim_rejected(client, db, claim):
    account, _ = employee(db)
    claims = {"sub": str(account.id), "exp": datetime.now(UTC) + timedelta(minutes=5), "token_version": 0}
    del claims[claim]
    token = jwt.encode(claims, get_settings().jwt_secret, algorithm=JWT_ALGORITHM)
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer " + token}).status_code == 401


@pytest.mark.parametrize("change", ["pin", "role", "permissions", "status"])
def test_h05_security_changes_revoke_old_tokens(client, db, change):
    admin, _ = employee(db, role="administrador")
    target, _ = employee(db)
    old = bearer(target)
    value = {"pin": new_pin(), "role": "gerente", "permissions": ["takeout"], "status": "suspendido"}[change]
    assert client.patch(f"/api/employees/{target.id}", headers=bearer(admin), json={change: value}).status_code == 200
    assert client.get("/api/auth/me", headers=old).status_code == 401
    db.refresh(target)
    assert target.token_version == 1
    if change != "status":
        assert client.get("/api/auth/me", headers=bearer(target)).status_code == 200


def test_h06_lockout_survives_new_session_and_connection_pool(client, db, engine):
    pin = new_pin()
    responses = [client.post("/api/auth/login", json={"pin": pin}) for _ in range(4)]
    assert [response.status_code for response in responses] == [401, 401, 401, 429]
    db.rollback()
    engine.dispose()
    with Session(engine) as fresh:
        state = fresh.scalars(select(LoginAttempt)).one()
        assert state.lockout_level == 1 and state.locked_until is not None
        assert fresh.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "auth.login_failed")) == 4
    again = client.post("/api/auth/login", json={"pin": pin})
    assert again.status_code == 429
    assert 1 <= int(again.headers["Retry-After"]) <= 60


def test_h06_parallel_failures_do_not_lose_increments(client, db):
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: client.post("/api/auth/login", json={"pin": new_pin()}).status_code, range(4)))
    assert sorted(results) == [401, 401, 401, 429]
    state = db.scalars(select(LoginAttempt)).one()
    assert state.failures == 0 and state.lockout_level == 1


@pytest.mark.parametrize("status", ["inexistente", "suspendido", "baja", "activo"])
def test_h07_exactly_one_argon2_verification_for_every_login(client, db, status):
    pin = new_pin()
    account = None
    if status != "inexistente":
        account, pin = employee(db, status=status)
    with patch("app.api.auth.verify_pin", wraps=verify_pin) as verifier:
        response = client.post("/api/auth/login", json={"pin": pin})
    assert verifier.call_count == 1
    assert verifier.call_args.args[1] == (account.pin_hash if status == "activo" else DUMMY_PIN_HASH)
    assert response.status_code == (200 if status == "activo" else 401)


def test_h09_duplicate_names_return_clean_400_in_post_and_patch(client, db):
    admin, _ = employee(db, role="administrador")
    other, _ = employee(db)
    payload = {"name": admin.name.upper(), "pin": new_pin(), "role": "mesero", "permissions": []}
    response = client.post("/api/employees", headers=bearer(admin), json=payload)
    assert response.status_code == 400
    assert response.json()["detail"] == "El nombre de empleado ya existe"
    response = client.patch(f"/api/employees/{other.id}", headers=bearer(admin), json={"name": admin.name})
    assert response.status_code == 400


def test_h09_database_enforces_unique_name(db):
    account, _ = employee(db)
    clone = Employee(name=account.name.upper(), role="mesero", status="activo", permissions=[],
                     pin_hash=hash_pin(new_pin()), pin_lookup=create_pin_lookup(new_pin()))
    db.add(clone)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


@pytest.mark.parametrize("method", ["post", "patch"])
def test_h09_integrity_error_is_caught_even_without_precheck(client, db, method):
    admin, _ = employee(db, role="administrador")
    other, _ = employee(db)
    with patch("app.api.employees._ensure_unique_name"):
        if method == "post":
            response = client.post("/api/employees", headers=bearer(admin), json={
                "name": admin.name, "pin": new_pin(), "role": "mesero", "permissions": [],
            })
        else:
            response = client.patch(f"/api/employees/{other.id}", headers=bearer(admin), json={"name": admin.name})
    assert response.status_code == 400
    assert response.json()["detail"] == "El nombre de empleado ya existe"
    assert "INSERT" not in response.text and "UPDATE" not in response.text


def test_actor_deleted_after_authentication_is_rejected_cleanly(db, engine):
    from fastapi import HTTPException
    actor, _ = employee(db, role="administrador")
    with Session(engine) as other_transaction:
        other_transaction.execute(text("DELETE FROM employees WHERE id = :id"), {"id": actor.id})
        other_transaction.commit()
    with pytest.raises(HTTPException) as rejected:
        lock_employee_writes(db, actor)
    assert rejected.value.status_code == 401
    db.rollback()


@pytest.mark.parametrize("field", ["name", "pin", "role", "permissions", "status"])
def test_h10_patch_rejects_explicit_null(client, db, field):
    admin, _ = employee(db, role="administrador")
    assert client.patch(f"/api/employees/{admin.id}", headers=bearer(admin), json={field: None}).status_code == 422


@pytest.mark.parametrize("method", ["post", "patch"])
def test_h10_blank_names_rejected(client, db, method):
    admin, _ = employee(db, role="administrador")
    if method == "patch":
        response = client.patch(f"/api/employees/{admin.id}", headers=bearer(admin), json={"name": "    "})
    else:
        response = client.post("/api/employees", headers=bearer(admin), json={"name": "    ", "role": "mesero", "pin": new_pin()})
    assert response.status_code == 422


def test_h13_validation_never_reflects_secrets_in_response_or_logs(client, caplog):
    sensitive = secrets.token_urlsafe(24)
    response = client.post("/api/auth/login", json={"pin": sensitive, "password": sensitive, "secret": sensitive})
    assert response.status_code == 422
    assert sensitive not in response.text
    assert sensitive not in caplog.text
    assert "input" not in response.json()["detail"][0]
    malformed = client.post("/api/auth/login", content='{"pin": "' + sensitive, headers={"Content-Type": "application/json"})
    assert malformed.status_code == 422 and sensitive not in malformed.text


def test_h14_events_persist_without_credentials_and_survive_employee_deletion(client, db, setup_headers):
    pin = new_pin()
    bootstrap = client.post("/api/setup/admin", headers=setup_headers, json={"name": "Administrador", "pin": pin})
    assert bootstrap.status_code == 201
    headers = {"Authorization": "Bearer " + bootstrap.json()["access_token"]}
    assert client.post("/api/auth/login", json={"pin": pin}).status_code == 200
    assert client.post("/api/auth/login", json={"pin": "invalid"}).status_code == 422
    staff_pin = new_pin()
    created = client.post("/api/employees", headers=headers, json={"name": "Colaborador", "pin": staff_pin, "role": "mesero", "permissions": []})
    assert created.status_code == 201
    target = created.json()["id"]
    assert client.patch(f"/api/employees/{target}", headers=headers, json={"pin": new_pin(), "permissions": ["takeout"], "status": "suspendido"}).status_code == 200
    assert client.delete(f"/api/employees/{target}", headers=headers).status_code == 204
    logs = list(db.scalars(select(AuditLog)))
    actions = {log.action for log in logs}
    assert {"setup.completed", "auth.login_succeeded", "employee.created", "employee.pin_changed",
            "employee.permissions_changed", "employee.status_changed", "employee.deleted"} <= actions
    serialized = json.dumps([log.details_json for log in logs])
    assert pin not in serialized and staff_pin not in serialized and "argon2" not in serialized
    assert all(log.timestamp is not None and log.ip_address for log in logs)
    # Conserva la evidencia aun cuando se elimina al actor de un evento anterior.
    with db.begin_nested():
        actor = db.scalar(select(Employee).where(Employee.role == "administrador"))
        db.delete(actor)
        db.flush()
        assert db.scalar(select(func.count()).select_from(AuditLog)) == len(logs)
    db.rollback()


def test_cors_restricted_and_retry_after_exposed(client):
    for origin in ("tauri://localhost", "http://tauri.localhost"):
        response = client.get("/health", headers={"Origin": origin})
        assert response.headers["access-control-allow-origin"] == origin
        assert "Retry-After" in response.headers["access-control-expose-headers"]
    response = client.get("/health", headers={"Origin": "https://untrusted.invalid"})
    assert "access-control-allow-origin" not in response.headers


def test_migration_has_required_constraints_and_tables(db):
    assert db.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0003"
    assert db.execute(text("SELECT 1 FROM pg_indexes WHERE schemaname = current_schema() AND indexname = 'uq_employees_name_ci'")).scalar_one() == 1
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/tests/test_security_migration.py

````python
"""La migración conserva datos heredados y aborta limpiamente ante duplicados."""
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from test_audit_remediations import employee


def config_for(connection):
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).parents[1] / "alembic"))
    config.attributes["connection"] = connection
    return config


def test_upgrade_existing_employees_and_round_trip(db, engine):
    existing, _ = employee(db, role="administrador")
    existing_id = existing.id
    db.close()
    with engine.begin() as connection:
        config = config_for(connection)
        command.downgrade(config, "0002")
        command.upgrade(config, "head")
        row = connection.execute(text("SELECT id, token_version FROM employees WHERE id=:id"), {"id": existing_id}).one()
        assert row.id == existing_id and row.token_version == 0
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0003"


def test_duplicate_legacy_names_abort_migration_without_deleting_accounts(engine):
    ids = [uuid.uuid4(), uuid.uuid4()]
    with engine.begin() as connection:
        command.downgrade(config_for(connection), "0002")
        for index, name in enumerate(("Nombre repetido", "NOMBRE REPETIDO")):
            connection.execute(text(
                "INSERT INTO employees(id,name,role,pin_hash,pin_lookup,status,permissions) "
                "VALUES(:id,:name,'mesero',:hash,:lookup,'activo','[]'::jsonb)"
            ), {"id": ids[index], "name": name, "hash": uuid.uuid4().hex, "lookup": uuid.uuid4().hex})
    try:
        with pytest.raises(RuntimeError, match="duplicados"):
            with engine.begin() as connection:
                command.upgrade(config_for(connection), "head")
        with engine.begin() as connection:
            assert connection.execute(text("SELECT count(*) FROM employees")).scalar_one() == 2
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "0002"
            connection.execute(text("UPDATE employees SET name=:name WHERE id=:id"), {"name": "Nombre corregido", "id": ids[1]})
            command.upgrade(config_for(connection), "head")
            assert connection.execute(text("SELECT count(*) FROM employees")).scalar_one() == 2
    finally:
        # Restaurar head aun si falla una aserción, para no ocultar otras regresiones.
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM employees"))
            command.upgrade(config_for(connection), "head")
````

## C:/Users/raul/Desktop/Restaurante-pos/src/context/AuthContext.tsx

````tsx
import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { authService } from "../services/authService";
import { onUnauthorized } from "../services/api";
import type { Employee, Permission } from "../types/auth";

const TOKEN_KEY = "restaurant_pos_session";

type AuthContextValue = {
  employee: Employee | null;
  token: string | null;
  isLoading: boolean;
  needsSetup: boolean;
  connectionError: string | null;
  login: (pin: string) => Promise<void>;
  createInitialAdmin: (name: string, pin: string, setupSecret: string) => Promise<void>;
  logout: () => void;
  retryConnection: () => Promise<void>;
  canAccess: (permission: Permission) => boolean;
};

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  // Centraliza la sesión para que todas las vistas compartan el mismo empleado y JWT.
  const [employee, setEmployee] = useState<Employee | null>(null);
  const [token, setToken] = useState<string | null>(null);
  const activeToken = useRef<string | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [needsSetup, setNeedsSetup] = useState(false);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  const initialize = async () => {
    // Comprueba el servidor y, si existe, la sesión que permanece en memoria.
    setIsLoading(true);
    setConnectionError(null);
    try {
      const setup = await authService.getSetupStatus();
      setNeedsSetup(setup.needs_setup);
      if (setup.needs_setup) {
        activeToken.current = null;
        setToken(null);
        setEmployee(null);
      } else if (token) {
        try {
          setEmployee(await authService.getSession(token));
        } catch {
          activeToken.current = null;
          setToken(null);
          setEmployee(null);
        }
      }
    } catch (error) {
      setConnectionError(error instanceof Error ? error.message : "Servidor local no disponible");
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    // Borrar restos de versiones antiguas sin leer ni restaurar sus credenciales.
    try { sessionStorage.removeItem(TOKEN_KEY); } catch { /* El almacenamiento puede estar deshabilitado. */ }
    return onUnauthorized((rejectedToken) => {
      // Un 401 tardío de una sesión anterior no cierra un login más reciente.
      if (activeToken.current === rejectedToken) {
        activeToken.current = null;
        setToken(null);
        setEmployee(null);
      }
    });
  }, []);

  useEffect(() => {
    void initialize();
    // La sesión se valida una sola vez al iniciar la aplicación.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveSession = (accessToken: string, authenticatedEmployee: Employee) => {
    // El JWT vive exclusivamente en memoria y se pierde al cerrar/recargar.
    activeToken.current = accessToken;
    setToken(accessToken);
    setEmployee(authenticatedEmployee);
    setNeedsSetup(false);
  };

  const login = async (pin: string) => {
    // Solicita un JWT usando el PIN y guarda el perfil autenticado.
    const response = await authService.login(pin);
    saveSession(response.access_token, response.employee);
  };

  const createInitialAdmin = async (name: string, pin: string, setupSecret: string) => {
    // Completa el primer inicio y entra directamente como administrador.
    const response = await authService.createInitialAdmin(name, pin, setupSecret);
    saveSession(response.access_token, response.employee);
  };

  const logout = () => {
    // Elimina el JWT local para regresar inmediatamente al login.
    activeToken.current = null;
    setToken(null);
    setEmployee(null);
  };

  const value = useMemo<AuthContextValue>(() => ({
    employee,
    token,
    isLoading,
    needsSetup,
    connectionError,
    login,
    createInitialAdmin,
    logout,
    retryConnection: initialize,
    // El administrador tiene acceso global; los demás dependen de su lista exacta.
    canAccess: (permission) => employee?.role === "administrador" || employee?.permissions.includes(permission) || false,
  // Las funciones usan el estado vigente del proveedor.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }), [employee, token, isLoading, needsSetup, connectionError]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  // Evita consumir autenticación fuera del proveedor global.
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth debe utilizarse dentro de AuthProvider");
  return context;
}
````

## C:/Users/raul/Desktop/Restaurante-pos/src/services/api.ts

````typescript
const API_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

type UnauthorizedHandler = (rejectedToken: string) => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

/** Suscribe el contexto sin guardar el token ni acoplar Fetch a React. */
export function onUnauthorized(handler: UnauthorizedHandler): () => void {
  unauthorizedHandler = handler;
  return () => { if (unauthorizedHandler === handler) unauthorizedHandler = null; };
}

export class ApiError extends Error {
  status: number;
  retryAfterSeconds: number;

  /** Conserva código HTTP y tiempo de bloqueo además del mensaje legible. */
  constructor(message: string, status: number, retryAfterSeconds = 0) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

/** Traduce errores de FastAPI a un mensaje breve para la interfaz. */
function getErrorMessage(body: unknown): string {
  if (typeof body === "object" && body !== null && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    // Los bloqueos incluyen un objeto con mensaje y duración para activar el countdown.
    if (typeof detail === "object" && detail !== null && "message" in detail) {
      const message = (detail as { message: unknown }).message;
      if (typeof message === "string") return message;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      const first = detail[0] as { msg?: string };
      return first.msg ?? "Los datos enviados no son válidos";
    }
  }
  return "No fue posible completar la operación";
}

/** Obtiene la duración del bloqueo desde el encabezado o desde el cuerpo de respaldo. */
function getRetryAfterSeconds(response: Response, body: unknown): number {
  const headerSeconds = Number.parseInt(response.headers.get("Retry-After") ?? "0", 10);
  if (Number.isFinite(headerSeconds) && headerSeconds > 0) return headerSeconds;

  if (typeof body === "object" && body !== null && "detail" in body) {
    const detail = (body as { detail: unknown }).detail;
    if (typeof detail === "object" && detail !== null && "retry_after_seconds" in detail) {
      const bodySeconds = Number((detail as { retry_after_seconds: unknown }).retry_after_seconds);
      if (Number.isFinite(bodySeconds) && bodySeconds > 0) return Math.ceil(bodySeconds);
    }
  }
  return 0;
}

/** Ejecuta solicitudes contra la API local y adjunta el JWT cuando es necesario. */
export async function apiRequest<T>(path: string, options: RequestInit = {}, token?: string): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...options.headers,
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });
  } catch {
    throw new ApiError("No se pudo conectar con el servidor local", 0);
  }

  // Limpiar inmediatamente; un cuerpo lento o inválido no retrasa el cierre.
  if (response.status === 401 && token) unauthorizedHandler?.(token);
  const body = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) {
    // Conserva el tiempo del bloqueo para que la pantalla actualice el reloj cada segundo.
    const retryAfterSeconds = getRetryAfterSeconds(response, body);
    throw new ApiError(getErrorMessage(body), response.status, retryAfterSeconds);
  }
  return body as T;
}
````

## C:/Users/raul/Desktop/Restaurante-pos/src/services/authService.ts

````typescript
import type { AuthResponse, Employee } from "../types/auth";
import { apiRequest } from "./api";

export const authService = {
  /** Consulta si la instalación necesita crear al primer administrador. */
  getSetupStatus: () => apiRequest<{ needs_setup: boolean }>("/api/setup/status"),

  /** Registra al administrador inicial y recibe su primera sesión. */
  createInitialAdmin: (name: string, pin: string, setupSecret: string) =>
    apiRequest<AuthResponse>("/api/setup/admin", {
      method: "POST",
      headers: { "X-Setup-Secret": setupSecret },
      body: JSON.stringify({ name, pin }),
    }),

  /** Intercambia un PIN válido por un JWT y el perfil del empleado. */
  login: (pin: string) =>
    apiRequest<AuthResponse>("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({ pin }),
    }),

  /** Revalida la sesión que permanece en memoria. */
  getSession: (token: string) => apiRequest<Employee>("/api/auth/me", {}, token),
};
````

## C:/Users/raul/Desktop/Restaurante-pos/src/pages/InitialSetupPage.tsx

````tsx
import { useState, type FormEvent } from "react";
import { useAuth } from "../context/AuthContext";
import "../styles/Auth.css";

/** Solicita los datos mínimos cuando la instalación todavía no tiene usuarios. */
export function InitialSetupPage() {
  // Los datos permanecen locales hasta que el formulario se valida y se envía.
  const { createInitialAdmin } = useAuth();
  const [name, setName] = useState("");
  const [pin, setPin] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [setupSecret, setSetupSecret] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleSubmit = async (event: FormEvent) => {
    // Crea el único administrador inicial y abre su sesión automáticamente.
    event.preventDefault();
    setError(null);
    if (!/^\d{6}$/.test(pin)) return setError("El PIN debe contener exactamente seis números");
    if (pin !== confirmation) return setError("Los PIN no coinciden");
    setIsSubmitting(true);
    try {
      await createInitialAdmin(name, pin, setupSecret);
      setSetupSecret("");
    } catch (submitError) {
      setError(submitError instanceof Error ? submitError.message : "No fue posible completar la configuración");
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main className="auth-screen setup-screen">
      <section className="auth-brand-panel">
        <div className="auth-brand"><img src="/logo.jpg" alt="" /><span><strong>Restaurante</strong><small>Configuración inicial</small></span></div>
        <div className="auth-welcome"><span className="auth-eyebrow">Primer inicio</span><h1>Preparemos el acceso principal</h1><p>Este usuario podrá crear empleados y configurar sus permisos.</p></div>
        <span className="local-badge"><i /> Base local conectada</span>
      </section>
      <section className="auth-form-panel">
        <form className="setup-card" onSubmit={handleSubmit}>
          <span className="setup-step">Paso único</span>
          <h2>Crear administrador</h2>
          <p>Registra al responsable inicial del sistema.</p>
          <label>Clave de instalación<input value={setupSecret} onChange={(event) => setSetupSecret(event.target.value)} type="password" autoComplete="off" minLength={32} required /><small>Usa la clave SETUP_SECRET configurada en el servidor.</small></label>
          <label>Nombre completo<input value={name} onChange={(event) => setName(event.target.value)} minLength={2} maxLength={120} placeholder="Ej. Mario Ramírez" required /></label>
          <div className="setup-pin-row">
            <label>PIN de 6 dígitos<input value={pin} onChange={(event) => setPin(event.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" minLength={6} maxLength={6} type="password" required /></label>
            <label>Confirmar PIN<input value={confirmation} onChange={(event) => setConfirmation(event.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" minLength={6} maxLength={6} type="password" required /></label>
          </div>
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="primary-auth-button" disabled={isSubmitting} type="submit">{isSubmitting ? "Creando…" : "Crear administrador y continuar"}</button>
          <small className="auth-help">El PIN se almacena protegido con Argon2 y nunca se guarda como texto.</small>
        </form>
      </section>
    </main>
  );
}
````

## C:/Users/raul/Desktop/Restaurante-pos/src/components/employees/EmployeeForm.tsx

````tsx
import { useState, type FormEvent } from "react";
import { navigationGroups } from "../../config/navigation";
import type { Employee, EmployeeRole, Permission } from "../../types/auth";
import { roleLabels } from "../../types/auth";
import { useAuth } from "../../context/AuthContext";

/** Valores compartidos por el alta y la edición; el PIN puede quedar vacío al editar. */
export type EmployeeFormValues = {
  name: string;
  role: EmployeeRole;
  pin: string;
  permissions: Permission[];
};

type EmployeeFormProps = {
  employee?: Employee;
  isSaving: boolean;
  onCancel: () => void;
  onSubmit: (values: EmployeeFormValues) => Promise<void>;
};

const roles: EmployeeRole[] = ["gerente", "cajero", "mesero", "cocina", "administrador"];

/** Formulario reutilizable para crear o editar datos y ventanas autorizadas. */
export function EmployeeForm({ employee, isSaving, onCancel, onSubmit }: EmployeeFormProps) {
  const { employee: actor } = useAuth();
  const isAdmin = actor?.role === "administrador";
  const canEditPrivileges = isAdmin || !employee;
  const availableRoles = isAdmin ? roles : roles.filter((item) => item !== "administrador");
  const [name, setName] = useState(employee?.name ?? "");
  const [role, setRole] = useState<EmployeeRole>(employee?.role ?? "mesero");
  const [pin, setPin] = useState("");
  const [permissions, setPermissions] = useState<Permission[]>(
    employee?.permissions ?? (["salon_mesas", "pedidos_comandas"] as Permission[]).filter(
      (permission) => isAdmin || actor?.permissions.includes(permission),
    ),
  );

  /** Agrega o retira una sola ventana sin afectar los demás permisos. */
  const togglePermission = (permission: Permission) => {
    setPermissions((current) => current.includes(permission)
      ? current.filter((item) => item !== permission)
      : [...current, permission]);
  };

  /** Entrega los valores validados al contenedor que llama la API. */
  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    await onSubmit({ name, role, pin, permissions });
  };

  return (
    <form className="employee-form" onSubmit={handleSubmit}>
      <div className="form-section-title"><span>1</span><div><strong>Datos del empleado</strong><small>Información básica para identificar al colaborador.</small></div></div>
      <div className="form-grid">
        <label className="field-wide">Nombre completo<input value={name} onChange={(event) => setName(event.target.value)} minLength={2} maxLength={120} placeholder="Nombre y apellidos" required /></label>
        <label>Rol<select value={role} disabled={!canEditPrivileges} onChange={(event) => setRole(event.target.value as EmployeeRole)}>{availableRoles.map((item) => <option key={item} value={item}>{roleLabels[item]}</option>)}</select></label>
        <label>
          {employee ? "Nuevo PIN (opcional)" : "PIN personal"}
          <input value={pin} onChange={(event) => setPin(event.target.value.replace(/\D/g, "").slice(0, 6))} inputMode="numeric" minLength={6} maxLength={6} placeholder="••••••" type="password" required={!employee} />
          <small>{employee ? "Déjalo vacío para conservar el PIN actual." : "Debe ser único y contener 6 números."}</small>
        </label>
      </div>

      <div className="form-section-title permissions-title"><span>2</span><div><strong>Acceso a ventanas</strong><small>Las opciones son exactamente las mismas del menú lateral.</small></div></div>
      <div className="permission-groups">
        {navigationGroups.map((group) => (
          <fieldset className="permission-group" key={group.title}>
            <legend>{group.title}</legend>
            <div className="permission-grid">
              {group.items.map((item) => (
                <label className={permissions.includes(item.permission) ? "permission-option is-selected" : "permission-option"} key={item.path}>
                  <input type="checkbox" disabled={!canEditPrivileges || (!isAdmin && !actor?.permissions.includes(item.permission))} checked={permissions.includes(item.permission)} onChange={() => togglePermission(item.permission)} />
                  <span>{item.label}</span><i>✓</i>
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>

      <div className="employee-form-actions"><button type="button" className="secondary-button" onClick={onCancel}>Cancelar</button><button type="submit" className="primary-button" disabled={isSaving}>{isSaving ? "Guardando…" : employee ? "Guardar cambios" : "Registrar empleado"}</button></div>
    </form>
  );
}
````

## C:/Users/raul/Desktop/Restaurante-pos/tests/frontend-auth.test.mjs

````javascript
import assert from "node:assert/strict";
import { after, test } from "node:test";
import { createServer } from "vite";

// Carga el módulo real con la transformación import.meta.env de Vite.
const server = await createServer({ server: { middlewareMode: true }, appType: "custom" });
const { apiRequest, ApiError, onUnauthorized } = await server.ssrLoadModule("/src/services/api.ts");
after(() => server.close());

test("401 autenticado notifica inmediatamente incluso si el cuerpo no termina", async (t) => {
  const calls = [];
  const rejectedToken = "ephemeral-test-token";
  const unsubscribe = onUnauthorized((token) => calls.push(token));
  let finishBody;
  t.mock.method(globalThis, "fetch", async () => ({
    status: 401, ok: false, headers: new Headers(),
    json: () => new Promise((resolve) => { finishBody = resolve; }),
  }));
  const pending = apiRequest("/api/auth/me", {}, rejectedToken);
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(calls, [rejectedToken]);
  finishBody({ detail: "Sesión inválida" });
  await assert.rejects(pending, (error) => error instanceof ApiError && error.status === 401);
  unsubscribe();
});

test("PIN incorrecto sin token no cierra otra sesión", async (t) => {
  const calls = [];
  const unsubscribe = onUnauthorized((token) => calls.push(token));
  t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify({ detail: "PIN incorrecto" }), { status: 401 }));
  await assert.rejects(apiRequest("/api/auth/login", { method: "POST" }), (error) => error.status === 401);
  assert.deepEqual(calls, []);
  unsubscribe();
});

test("429 conserva Retry-After y no cierra la sesión", async (t) => {
  const calls = [];
  const unsubscribe = onUnauthorized((token) => calls.push(token));
  t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify({ detail: { message: "Bloqueado" } }), {
    status: 429, headers: { "Retry-After": "60" },
  }));
  await assert.rejects(apiRequest("/api/auth/login"), (error) => error.status === 429 && error.retryAfterSeconds === 60);
  assert.deepEqual(calls, []);
  unsubscribe();
});

test("desuscribir un contexto anterior conserva el interceptor del contexto vigente", async (t) => {
  const calls = [];
  const oldUnsubscribe = onUnauthorized(() => calls.push("old"));
  const currentUnsubscribe = onUnauthorized(() => calls.push("current"));
  oldUnsubscribe();
  t.mock.method(globalThis, "fetch", async () => new Response(null, { status: 401 }));
  await assert.rejects(apiRequest("/api/employees", {}, "ephemeral-test-token"));
  assert.deepEqual(calls, ["current"]);
  currentUnsubscribe();
});
````

## C:/Users/raul/Desktop/Restaurante-pos/package.json

````json
{
  "name": "restaurante-pos",
  "private": true,
  "version": "0.1.0",
  "type": "module",
  "scripts": {
    "dev": "vite",
    "build": "tsc && vite build",
    "test:auth": "node --test tests/frontend-auth.test.mjs",
    "preview": "vite preview",
    "tauri": "tauri"
  },
  "dependencies": {
    "react": "^19.1.0",
    "react-dom": "^19.1.0",
    "@tauri-apps/api": "^2",
    "@tauri-apps/plugin-opener": "^2"
  },
  "devDependencies": {
    "@types/react": "^19.1.8",
    "@types/react-dom": "^19.1.6",
    "@vitejs/plugin-react": "^6.0.2",
    "typescript": "~6.0.3",
    "vite": "^8.0.16",
    "@tauri-apps/cli": "^2"
  }
}
````

## C:/Users/raul/Desktop/Restaurante-pos/docker-compose.yml

````yaml
services:
  database:
    image: postgres:17-alpine
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-restaurante_pos}
      POSTGRES_USER: ${POSTGRES_USER:-restaurante}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?Define POSTGRES_PASSWORD en el archivo .env}
    volumes:
      - restaurant_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-restaurante} -d ${POSTGRES_DB:-restaurante_pos}"]
      interval: 5s
      timeout: 5s
      retries: 10
    ports:
      - "127.0.0.1:5433:5432"
  api:
    build: ./backend
    restart: unless-stopped
    depends_on:
      database:
        condition: service_healthy
    environment:
      DATABASE_URL: postgresql+psycopg://${POSTGRES_USER:-restaurante}:${POSTGRES_PASSWORD}@database:5432/${POSTGRES_DB:-restaurante_pos}
      JWT_SECRET: ${JWT_SECRET:?Define JWT_SECRET en el archivo .env}
      PIN_LOOKUP_SECRET: ${PIN_LOOKUP_SECRET:?Define PIN_LOOKUP_SECRET en el archivo .env}
      SETUP_SECRET: ${SETUP_SECRET:?Define SETUP_SECRET en el archivo .env}
      ACCESS_TOKEN_MINUTES: ${ACCESS_TOKEN_MINUTES:-480}
      CORS_ORIGINS: ${CORS_ORIGINS:-tauri://localhost,http://tauri.localhost}
    ports:
      - "127.0.0.1:8000:8000"

volumes:
  restaurant_data:
````

## C:/Users/raul/Desktop/Restaurante-pos/docker-compose.test.yml

````yaml
# Proyecto separado, sin puertos publicados ni volúmenes de datos del POS.
services:
  database:
    image: postgres:17-alpine
    environment:
      POSTGRES_DB: pos_security_test
      POSTGRES_USER: pos_test
      POSTGRES_PASSWORD: ${TEST_POSTGRES_PASSWORD:?Generar TEST_POSTGRES_PASSWORD para las pruebas}
    tmpfs:
      - /var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U pos_test -d pos_security_test"]
      interval: 2s
      timeout: 5s
      retries: 20
  tests:
    build:
      context: ./backend
      target: tests
    depends_on:
      database:
        condition: service_healthy
    environment:
      TEST_DATABASE_URL: postgresql+psycopg://pos_test:${TEST_POSTGRES_PASSWORD}@database:5432/pos_security_test
````

## C:/Users/raul/Desktop/Restaurante-pos/.env.example

````text
POSTGRES_DB=restaurante_pos
POSTGRES_USER=restaurante
# Generar cuatro valores privados e independientes. No hay credenciales de ejemplo.
POSTGRES_PASSWORD=
JWT_SECRET=
PIN_LOOKUP_SECRET=
SETUP_SECRET=
ACCESS_TOKEN_MINUTES=480
CORS_ORIGINS=tauri://localhost,http://tauri.localhost

# Para desarrollo agregar localhost:1420 explícitamente a CORS_ORIGINS.
# En LAN utilizar la URL HTTPS del proxy inverso con un certificado confiable.
VITE_API_URL=http://127.0.0.1:8000
````

## C:/Users/raul/Desktop/Restaurante-pos/deploy/Caddyfile.example

````text
# Ejecutar Caddy en el host que publica 127.0.0.1:8000.
# POS_HOSTNAME debe resolver a la IP LAN del servidor.
{$POS_HOSTNAME} {
    tls internal
    reverse_proxy 127.0.0.1:8000
}
````

## C:/Users/raul/Desktop/Restaurante-pos/scripts/test-security.ps1

````powershell
$ErrorActionPreference = 'Stop'
$auditProject = 'pos-security-audit-' + [Guid]::NewGuid().ToString('N').Substring(0, 8)
$auditPreviousPassword = $env:TEST_POSTGRES_PASSWORD
$auditComposeFile = Join-Path $PSScriptRoot '../docker-compose.test.yml'
$auditBytes = New-Object byte[] 32
$auditRng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$auditRng.GetBytes($auditBytes)
$env:TEST_POSTGRES_PASSWORD = [System.BitConverter]::ToString($auditBytes).Replace('-', '').ToLowerInvariant()
$auditExitCode = 1
try {
    docker compose -p $auditProject -f $auditComposeFile up --build --abort-on-container-exit --exit-code-from tests
    $auditExitCode = $LASTEXITCODE
} finally {
    docker compose -p $auditProject -f $auditComposeFile down --remove-orphans
    $env:TEST_POSTGRES_PASSWORD = $auditPreviousPassword
    $auditRng.Dispose()
}
exit $auditExitCode
````

## C:/Users/raul/Desktop/Restaurante-pos/scripts/export-security-delivery.ps1

````powershell
$ErrorActionPreference = 'Stop'
$deliveryRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$deliveryFiles = @(
    'backend/app/api/auth.py',
    'backend/app/api/dependencies.py',
    'backend/app/api/employees.py',
    'backend/app/core/audit.py',
    'backend/app/core/config.py',
    'backend/app/core/employee_security.py',
    'backend/app/core/rate_limit.py',
    'backend/app/core/security.py',
    'backend/app/models/__init__.py',
    'backend/app/models/employee.py',
    'backend/app/models/audit_log.py',
    'backend/app/models/login_attempt.py',
    'backend/app/schemas/employee.py',
    'backend/app/schemas/auth.py',
    'backend/app/db/base.py',
    'backend/app/db/session.py',
    'backend/app/main.py',
    'backend/app/scripts/reset_employee_pin.py',
    'backend/alembic/versions/0003_audit_remediations.py',
    'backend/alembic/env.py',
    'backend/alembic.ini',
    'backend/pyproject.toml',
    'backend/requirements.txt',
    'backend/Dockerfile',
    'backend/.dockerignore',
    'backend/tests/conftest.py',
    'backend/tests/test_audit_remediations.py',
    'backend/tests/test_security_migration.py',
    'src/context/AuthContext.tsx',
    'src/services/api.ts',
    'src/services/authService.ts',
    'src/pages/InitialSetupPage.tsx',
    'src/components/employees/EmployeeForm.tsx',
    'tests/frontend-auth.test.mjs',
    'package.json',
    'docker-compose.yml',
    'docker-compose.test.yml',
    '.env.example',
    'deploy/Caddyfile.example',
    'scripts/test-security.ps1',
    'scripts/export-security-delivery.ps1',
    'README.md',
    'backend/README.md',
    'docs/SECURITY_DEPLOYMENT.md',
    'docs/AUDIT_REMEDIATIONS.md'
)
$deliveryText = New-Object System.Text.StringBuilder
[void]$deliveryText.AppendLine('# Código completo de las remediaciones H01–H14')
[void]$deliveryText.AppendLine()
[void]$deliveryText.AppendLine('Auditoría: 18/10/2026. Contenido completo, archivo por archivo. No contiene el archivo .env privado ni credenciales de instalación.')
[void]$deliveryText.AppendLine()
[void]$deliveryText.AppendLine('Cobertura y verificación: [matriz H01–H14](AUDIT_REMEDIATIONS.md).')
foreach ($deliveryFile in $deliveryFiles) {
    $deliveryPath = Join-Path $deliveryRoot $deliveryFile
    $deliveryExtension = [System.IO.Path]::GetExtension($deliveryFile)
    $deliveryLanguage = switch ($deliveryExtension) {
        '.py' { 'python' }
        '.tsx' { 'tsx' }
        '.ts' { 'typescript' }
        '.mjs' { 'javascript' }
        '.json' { 'json' }
        '.yml' { 'yaml' }
        '.toml' { 'toml' }
        '.ps1' { 'powershell' }
        '.md' { 'markdown' }
        default { 'text' }
    }
    [void]$deliveryText.AppendLine()
    [void]$deliveryText.AppendLine('## ' + $deliveryPath.Replace('\', '/'))
    [void]$deliveryText.AppendLine()
    [void]$deliveryText.AppendLine('````' + $deliveryLanguage)
    [void]$deliveryText.AppendLine([System.IO.File]::ReadAllText($deliveryPath).TrimEnd())
    [void]$deliveryText.AppendLine('````')
}
$deliveryOutput = Join-Path $deliveryRoot 'docs/REMEDIATION_CODE.md'
[System.IO.File]::WriteAllText($deliveryOutput, $deliveryText.ToString(), (New-Object System.Text.UTF8Encoding($false)))
Write-Output ('Entrega generada: ' + $deliveryOutput + ' (' + $deliveryFiles.Count + ' archivos)')
````

## C:/Users/raul/Desktop/Restaurante-pos/README.md

````markdown
# Restaurante POS

Versión preliminar local de un punto de venta para restaurante. La interfaz utiliza React y Tauri; la API local utiliza FastAPI y PostgreSQL dentro de Docker.

## Requisitos

- Node.js y npm.
- Rust y los requisitos de Tauri para generar la aplicación de escritorio.
- Docker Desktop con Docker Compose para ejecutar la API y PostgreSQL.

## Primera ejecución

1. Copia `.env.example` como `.env`.
2. Define `POSTGRES_PASSWORD`, `JWT_SECRET`, `PIN_LOOKUP_SECRET` y `SETUP_SECRET` con valores privados, independientes y aleatorios (al menos 32 caracteres para los tres secretos de la API). El ejemplo deja las credenciales vacías intencionalmente. Para `tauri dev`, agrega explícitamente `http://localhost:1420,http://127.0.0.1:1420` a `CORS_ORIGINS`; conserva los orígenes Tauri.
3. Inicia el servidor local:

   ```powershell
   docker compose up --build -d
   ```

4. Comprueba que la API responda en `http://127.0.0.1:8000/health`.
5. Inicia la aplicación:

   ```powershell
   npm run tauri dev
   ```

6. En la primera apertura, introduce la clave de instalación `SETUP_SECRET` y registra al administrador inicial. Después podrás crear empleados desde **Administración → Empleados**. Nunca definas secretos del servidor en variables `VITE_*`.

Los empleados utilizan un PIN personal de seis dígitos. Después de cuatro intentos fallidos, la terminal aplica bloqueos progresivos de 1, 5, 15 y 30 minutos.

## Uso desde otras terminales

El backend y PostgreSQL se publican exclusivamente en `127.0.0.1:8000` y `127.0.0.1:5433`. Para tablets y otras terminales, configura un proxy inverso con TLS en el servidor y cambia en `.env`:

```env
VITE_API_URL=https://pos.restaurante.internal
```

Reemplaza ese nombre por el DNS real de tu instalación, instala el certificado de confianza en cada terminal y reconstruye el frontend. La [guía de despliegue seguro](docs/SECURITY_DEPLOYMENT.md) incluye una configuración Caddy. Si sirves el frontend web a tablets, añade su origen HTTPS exacto a `CORS_ORIGINS`.

## Detener el servidor

```powershell
docker compose down
```

No uses `docker compose down -v`: la opción `-v` elimina el volumen que contiene los datos de PostgreSQL.

## Seguridad inicial

- Los PIN se almacenan con Argon2, nunca como texto plano.
- La búsqueda del empleado utiliza una referencia HMAC independiente del hash.
- Las sesiones se transmiten mediante JWT Bearer.
- El JWT permanece solo en memoria; cerrar o recargar la aplicación exige iniciar sesión.
- El backend exige expiración, valida el estado, los permisos y la versión de sesión en cada petición. Un cambio de PIN, rol, permisos o estado revoca las sesiones anteriores.
- Los bloqueos de login y los eventos de auditoría persisten en PostgreSQL.
- Solo administradores modifican roles/permisos o cuentas administrativas; nunca se admite `admin_bypass`.
- El bootstrap y la protección del último administrador se serializan dentro de transacciones PostgreSQL.

## Verificación de seguridad

```powershell
./scripts/test-security.ps1
npm run test:auth
npm run build
```

Las pruebas utilizan PostgreSQL temporal en un proyecto Compose independiente, sin publicar puertos ni montar el volumen del POS. La [matriz H01–H14](docs/AUDIT_REMEDIATIONS.md) detalla los cambios y las instrucciones de actualización.
````

## C:/Users/raul/Desktop/Restaurante-pos/backend/README.md

````markdown
# Backend local

API FastAPI conectada a PostgreSQL para autenticación por PIN y administración de empleados.

## Inicio local

1. Copiar `.env.example` como `.env` en la raíz del proyecto.
2. Definir `POSTGRES_PASSWORD`, `JWT_SECRET`, `PIN_LOOKUP_SECRET` y `SETUP_SECRET` con valores privados e independientes. Los tres secretos de la API requieren al menos 32 caracteres; no tienen valores de respaldo.
3. Ejecutar `docker compose up --build -d`.
4. Comprobar `http://localhost:8000/health` y la documentación en `http://localhost:8000/docs`.

La primera apertura del frontend solicitará la clave `SETUP_SECRET` y los datos del administrador inicial. Los datos de PostgreSQL se conservan en el volumen `restaurant_data`. Los puertos publicados escuchan solamente en loopback. Para LAN, utiliza la [guía de TLS y actualización](../docs/SECURITY_DEPLOYMENT.md).

El contenedor ejecuta Alembic antes de Uvicorn y utiliza un usuario sin privilegios de root. Fuera de Docker, desde este directorio, establece `DATABASE_URL` y los secretos en el entorno y ejecuta:

```powershell
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Para ejecutar pytest directamente, usa Python 3.11+, instala `pip install -r requirements.txt` y `pip install -e '.[dev]'`, y define `TEST_DATABASE_URL` apuntando a PostgreSQL de pruebas. La suite crea un esquema con nombre aleatorio y aplica Alembic; nunca toma la URL de producción como respaldo. Alternativamente, desde la raíz del repositorio ejecuta `./scripts/test-security.ps1`.

## Actualizar un PIN anterior

Si la base contiene un empleado creado cuando los PIN tenían cuatro dígitos, actualízalo sin borrar datos:

```powershell
docker compose exec api python -m app.scripts.reset_employee_pin
```

La utilidad solicita el nombre y el nuevo PIN de seis dígitos de forma interactiva. El cambio incrementa `token_version`, revoca las sesiones anteriores y registra auditoría con origen `local_cli`.

Para detener el sistema usa `docker compose down`. No agregues `-v`, porque esa opción elimina el volumen de datos.
````

## C:/Users/raul/Desktop/Restaurante-pos/docs/SECURITY_DEPLOYMENT.md

````markdown
# Actualización y despliegue seguro

## Actualizar una instalación existente

1. Respaldar PostgreSQL y conservar el respaldo según el procedimiento del restaurante.
2. En `.env`, definir `POSTGRES_PASSWORD`, `JWT_SECRET`, `PIN_LOOKUP_SECRET` y `SETUP_SECRET` con valores privados. Mantener las claves HMAC/JWT existentes al actualizar; cambiar `PIN_LOOKUP_SECRET` rompe la búsqueda de los PIN existentes. `SETUP_SECRET` es independiente y requiere al menos 32 caracteres, aunque la instalación ya esté completada. No copiarlo al bundle de React ni a variables `VITE_*`.
3. Revisar nombres duplicados antes de desplegar. La migración no elimina ni renombra empleados automáticamente:

```sql
SELECT lower(trim(name)) AS normalized_name, count(*)
FROM employees
GROUP BY lower(trim(name))
HAVING count(*) > 1;
```

4. Corregir los duplicados mediante la administración existente y ejecutar `docker compose up --build -d`. El contenedor ejecuta `alembic upgrade head`; `0003` realiza todos sus cambios en una transacción. Si detecta duplicados, aborta y conserva los datos anteriores.
5. Reiniciar la aplicación de escritorio. Los JWT anteriores carecen de `token_version` y serán rechazados; los usuarios deben iniciar sesión otra vez.

No ejecutar `docker compose down -v` en el proyecto del POS: eliminaría los datos persistentes. Un downgrade de `0003` elimina auditoría y bloqueos; restaurar una versión anterior requiere una decisión explícita y respaldo.

## Loopback y contenedores

Compose publica `127.0.0.1:8000:8000` para la API y `127.0.0.1:5433:5432` para PostgreSQL. Uvicorn escucha `0.0.0.0` **dentro del contenedor**, porque Docker reenvía tráfico a la interfaz de red del contenedor; escuchar `127.0.0.1` dentro de él impediría la conexión por el puerto publicado. La interfaz del host sigue restringida a loopback. Fuera de Docker se debe usar `uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers`.

## LAN con Caddy y TLS

Ejecutar Caddy en el mismo host que Docker. Crear un nombre DNS interno que resuelva a la IP LAN del servidor y definir `POS_HOSTNAME` en el entorno del proceso Caddy. Usar `deploy/Caddyfile.example` como configuración:

```caddyfile
{$POS_HOSTNAME} {
    tls internal
    reverse_proxy 127.0.0.1:8000
}
```

`tls internal` usa una CA local; instalar su certificado raíz de confianza en cada tablet y equipo Tauri. Caddy documenta esta modalidad y su instalación de confianza en [TLS](https://caddyserver.com/docs/caddyfile/directives/tls). También puede utilizarse un dominio propio y un certificado de una CA de confianza. El reenvío se configura con [`reverse_proxy`](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy).

Configurar `VITE_API_URL` con la URL HTTPS correspondiente y reconstruir el frontend. El firewall debe permitir el puerto TLS del proxy solo a las redes autorizadas. Mantener 8000 y 5433 en loopback. No deshabilitar la validación TLS en clientes.

Los esquemas permitidos por defecto son `tauri://localhost` y `http://tauri.localhost`; `Retry-After` está expuesto. Si se sirve React a navegadores de tablets, servir los archivos `dist` por HTTPS y agregar a `CORS_ORIGINS` el origen exacto del frontend. Para desarrollo Tauri agregar explícitamente `http://localhost:1420,http://127.0.0.1:1420` además de los dos orígenes Tauri. No usar `*`.

## Identidad del cliente detrás de un proxy

La imagen usa `--no-proxy-headers`: no confía en `X-Forwarded-For` suministrado por un cliente. Esto evita eludir los bloqueos falsificando cabeceras. Tras un proxy, las terminales pueden compartir la IP del proxy y el mismo contador de bloqueo; la auditoría también verá esa IP.

Si se necesita diferenciación por terminal, configurar Uvicorn con `--proxy-headers --forwarded-allow-ips` y **solo la IP concreta del proxy observada desde el contenedor**. En Docker Desktop puede diferir de la IP LAN. El proxy debe sobrescribir `X-Forwarded-For` con la IP de la conexión (`header_up X-Forwarded-For {remote_host}` en Caddy), y el backend debe permanecer inaccesible directamente desde la LAN. Nunca establecer `--forwarded-allow-ips '*'`. [Uvicorn documenta el control de confianza del proxy](https://uvicorn.dev/settings/).

## Auditoría y recuperación

`audit_logs` conserva timestamp UTC, actor (nullable si se elimina su cuenta), acción, recurso, detalles e IP. Registra bootstrap, accesos correctos/fallidos, altas, cambios de PIN, roles/permisos, estado y eliminaciones. Los cambios de empleado y su evento se confirman en la misma transacción. Las credenciales, hashes y referencias HMAC no se incluyen en los detalles.

Las validaciones 422 no incluyen cuerpos de solicitud, `input`, `ctx` ni mensajes que reflejen secretos; el log de aplicación registra solo el número de errores. Evitar que proxies, herramientas APM o middleware adicionales registren cuerpos o cabeceras `Authorization`/`X-Setup-Secret`.

La cuenta de la API necesita escribir en las tablas funcionales y la auditoría; este registro no pretende resistir a un administrador de PostgreSQL. Aplicar las políticas de respaldo y retención del restaurante. No borrar `login_attempts` al reiniciar Uvicorn: PostgreSQL conserva los bloqueos. Los niveles son 60, 300, 900 y 1800 segundos tras cada grupo de cuatro fallos; un acceso correcto reinicia la progresión.

## Ejecutar la suite aislada

Desde la raíz, ejecutar `./scripts/test-security.ps1`. El script genera una contraseña efímera aleatoria, usa un proyecto Compose con nombre único, no publica puertos, guarda PostgreSQL en tmpfs y retira los contenedores al terminar. No monta `restaurant_data`.

La suite aplica migraciones reales, usa sesiones y conexiones independientes para las carreras, comprueba rollback del bootstrap y verifica la actualización desde `0002` con empleados existentes y duplicados. Para el cliente HTTP ejecutar `npm run test:auth`; para comprobar TypeScript y el bundle ejecutar `npm run build`.
````

## C:/Users/raul/Desktop/Restaurante-pos/docs/AUDIT_REMEDIATIONS.md

````markdown
# Remediaciones de la auditoría del 18/10/2026

Los cambios están implementados en el repositorio. `ADMIN` corresponde al valor existente `administrador`; se mantiene ese contrato en PostgreSQL, API y React. `admin_bypass` no está permitido para ningún rol.

| Hallazgo | Estado y solución | Evidencia principal |
| --- | --- | --- |
| H01 | Resuelto: autorización por campos; solo administradores cambian roles/permisos o cuentas administrativas. Altas delegadas no conceden ADMIN ni permisos superiores a los del actor. | `app/api/employees.py`, pruebas H01 |
| H02 | Resuelto: bootstrap con `LOCK TABLE employees IN EXCLUSIVE MODE`, conteo e inserción en la misma transacción. | Carrera real: un 201 y un 409; prueba de rollback |
| H03 | Resuelto: transacción serializada y acreditación obligatoria `X-Setup-Secret`, sin secreto de respaldo. | Bootstrap concurrente y rechazo de instalación sin clave |
| H04 | Resuelto: puertos del host ligados a 127.0.0.1; acceso LAN documentado con TLS. | Compose y guía de Caddy; bind interno Docker explicado |
| H05 | Resuelto: `token_version` en empleados/JWT, validación por petición e incremento al cambiar PIN, rol, permisos o estado; también en reset CLI. | Pruebas de revocación por cada campo |
| H06 | Resuelto: contadores, progresión y bloqueos en PostgreSQL con UPSERT y bloqueo de fila. | Pruebas con nuevas conexiones y cuatro fallos paralelos |
| H07 | Resuelto: una verificación Argon2 por login, usando hash ficticio aleatorio para PIN inexistente o cuenta inactiva; mismo error público. | Pruebas de invocación para inexistente, suspendido, baja y activo |
| H08 | Resuelto: conteo de administradores activos bajo el mismo bloqueo que cualquier mutación de empleados; HTTP 400 al eliminar el último. | Pruebas de degradación, baja/suspensión, eliminación y dos degradaciones simultáneas |
| H09 | Resuelto: `UNIQUE(name)` e índice único normalizado; POST/PATCH capturan IntegrityError y retornan 400 limpio. | Restricción real PostgreSQL y pruebas forzando la ruta IntegrityError |
| H10 | Resuelto: nombres normalizados se validan después de strip; PATCH distingue campo omitido de null y rechaza null explícito. | Casos de espacios y null por campo |
| H11 | Resuelto: JWT solo en memoria, eliminación de restos de sessionStorage e interceptor global 401 que limpia la sesión vigente. | 4 pruebas HTTP y compilación React/TypeScript |
| H12 | Resuelto: PyJWT exige `exp`, `sub` y `token_version`; valida firma y expiración. | Tokens sin exp/token_version rechazados con 401 |
| H13 | Resuelto: errores 422 sin input/ctx/cuerpo ni mensajes reflectantes; logs sin datos recibidos. Redacción adicional en auditoría. | Validación de PIN y JSON malformado sin filtrar secretos |
| H14 | Resuelto: tabla audit_logs y servicio transaccional para eventos críticos, preservando eventos al borrar cuentas. | Prueba de persistencia, eventos y ausencia de credenciales |

Para el manejo de locks se siguió la [documentación de PostgreSQL](https://www.postgresql.org/docs/17/explicit-locking.html). Las claims obligatorias usan la opción [`require` de PyJWT](https://pyjwt.readthedocs.io/en/latest/usage.html). Los tests comprueban el comportamiento del código aplicado.

## Política por campos

Un operador con `empleados` puede editar nombre/PIN/estado de cuentas no administrativas. No puede editar una cuenta administrativa, ni sus credenciales. Rol y permisos de cuentas existentes solo pueden cambiarse por un administrador; se permite reenviar valores idénticos desde el formulario existente. En altas delegadas se pueden seleccionar roles operativos y únicamente permisos que ya posee el actor. La interfaz deshabilita los controles que el actor no puede modificar; el backend siempre verifica la autorización.

La protección del último administrador se aplica antes de modificar rol/estado o borrar. Todos los escritores de empleados de esta aplicación, incluido el reset CLI, adquieren primero el bloqueo de tabla y lo conservan hasta commit/rollback. El actor se consulta nuevamente tras esperar el bloqueo para rechazar cuentas revocadas o eliminadas durante la espera.

## Cambios de esquema

`backend/alembic/versions/0003_audit_remediations.py` agrega token_version (entero no negativo), unicidad de name, índice case insensitive `lower(trim(name))`, audit_logs y login_attempts. El contador inicial 0 es estado de revocación, no una credencial. Los JWT anteriores a la migración se invalidan por carecer de esa claim.

Si existen nombres duplicados, la migración aborta y requiere resolverlos conservando las cuentas. La [guía de despliegue](SECURITY_DEPLOYMENT.md) incluye la consulta y el procedimiento. La suite comprueba migración de datos existentes, downgrade/upgrade y rollback ante duplicados.

## Verificación y límites

Resultado de la ejecución del 18/10/2026 (America/Mexico_City): **44 pruebas pytest aprobadas** contra PostgreSQL 17.11/Python 3.12, **4 pruebas del cliente HTTP aprobadas** y **`npm run build` correcto**. Alembic emitió únicamente una advertencia de deprecación sobre `path_separator`, sin fallos. La suite final retiró sus contenedores y red temporales.

Ejecutar `./scripts/test-security.ps1`, `npm run test:auth` y `npm run build`. El backend se verifica con PostgreSQL 17 y Python 3.12; el código declara compatibilidad con Python 3.11+. No se ejecutó empaquetado nativo Rust/Tauri.

El código y las migraciones se entregan sin modificar el volumen de la instalación del usuario. Para desplegar, definir `SETUP_SECRET`, revisar duplicados y aplicar la actualización. El proxy TLS se entrega como configuración y documentación; certificados, DNS y firewall dependen de la red del restaurante. Argon2 iguala el trabajo criptográfico de las rutas de login, sin prometer tiempos de red idénticos. Sin confianza explícita en un proxy, las terminales detrás de él comparten contador por IP.

## Código completo por archivo

La [entrega de código](REMEDIATION_CODE.md) contiene las rutas absolutas y el contenido completo de cada archivo de implementación, configuración, migración y pruebas implicado, sin omitir funciones críticas. Se genera con `./scripts/export-security-delivery.ps1`. Los archivos del repositorio son la fuente editable; regenerar la entrega si se realizan cambios posteriores.
````
