import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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


class EmployeeEditSnapshot(BaseModel):
    """Valores anteriores de los campos editados. El PIN se compara por versión."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, max_length=120)
    role: Role | None = None
    status: EmployeeStatus | None = None
    permissions: list[str] | None = None
    pin_revision: int | None = Field(default=None, ge=0, strict=True)


class EmployeeUpdate(BaseModel):
    """Campos editables; los valores omitidos conservan su contenido actual."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: Role | None = None
    pin: str | None = Field(default=None, min_length=6, max_length=6)
    status: EmployeeStatus | None = None
    permissions: list[str] | None = None
    expected: EmployeeEditSnapshot | None = None

    @field_validator("name", "role", "pin", "status", "permissions", "expected", mode="before")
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

    @model_validator(mode="after")
    def validate_expected_fields(self):
        if self.expected is not None:
            edited_fields = self.model_fields_set - {"expected"}
            expected_fields = {"pin_revision" if field == "pin" else field for field in edited_fields}
            snapshot = self.expected.model_dump(exclude_unset=True)
            if snapshot.keys() != expected_fields or None in snapshot.values():
                raise ValueError("Indica el valor anterior de cada campo editado; para el PIN envía su versión")
        return self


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


class EmployeeDirectoryEntry(EmployeeResponse):
    pin_revision: int
