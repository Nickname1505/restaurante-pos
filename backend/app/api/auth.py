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
