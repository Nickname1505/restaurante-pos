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
