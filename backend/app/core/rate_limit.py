from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.login_attempt import LoginAttempt

MAX_ATTEMPTS = 4
LOCKOUT_DURATIONS_SECONDS = (60, 300, 900, 1800)


def lock_attempt_state(db: Session, key: str) -> LoginAttempt:
    db.execute(insert(LoginAttempt).values(client_key=key, failures=0, lockout_level=0).on_conflict_do_nothing())
    return db.scalars(select(LoginAttempt).where(LoginAttempt.client_key == key).with_for_update()).one()
