import math
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.login_attempt import LoginAttempt

MAX_ATTEMPTS = 4
LOCKOUT_DURATIONS_SECONDS = (60, 300, 900, 1800)


def lock_attempt_state(db: Session, key: str) -> LoginAttempt:
    db.execute(insert(LoginAttempt).values(client_key=key, failures=0, lockout_level=0).on_conflict_do_nothing())
    return db.scalars(select(LoginAttempt).where(LoginAttempt.client_key == key).with_for_update()).one()


def begin_pin_attempt(db: Session, key: str) -> LoginAttempt:
    state = lock_attempt_state(db, key)
    if state.locked_until is not None:
        remaining = math.ceil((state.locked_until - datetime.now(UTC)).total_seconds())
        if remaining > 0:
            db.rollback()
            raise_lockout(remaining)
        state.locked_until = None
        state.failures = 0
    return state


def register_pin_failure(state: LoginAttempt) -> tuple[int, int]:
    state.failures += 1
    remaining = MAX_ATTEMPTS - state.failures
    if remaining > 0:
        return remaining, 0
    duration = LOCKOUT_DURATIONS_SECONDS[min(state.lockout_level, len(LOCKOUT_DURATIONS_SECONDS) - 1)]
    state.lockout_level += 1
    state.failures = 0
    state.locked_until = datetime.now(UTC) + timedelta(seconds=duration)
    return remaining, duration


def reset_pin_attempts(state: LoginAttempt) -> None:
    state.failures = 0
    state.lockout_level = 0
    state.locked_until = None


def raise_lockout(remaining_seconds: int) -> None:
    remaining = max(1, remaining_seconds)
    raise HTTPException(429, detail={
        "message": "Acceso temporalmente bloqueado por intentos fallidos",
        "retry_after_seconds": remaining,
    }, headers={"Retry-After": str(remaining)})
