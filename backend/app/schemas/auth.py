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
