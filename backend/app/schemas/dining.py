from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StringConstraints, field_validator

from app.schemas.orders import ReadyTicket, SalonTicket

DiningName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Capacity = Annotated[int, Field(strict=True, ge=1, le=99)]


class ZoneName(BaseModel):
    name: DiningName


class TableCreate(BaseModel):
    zone_id: UUID
    name: DiningName
    capacity: Capacity


class TableUpdate(BaseModel):
    zone_id: UUID | None = None
    name: DiningName | None = None
    capacity: Capacity | None = None
    is_active: StrictBool | None = None

    @field_validator("zone_id", "name", "capacity", "is_active", mode="before")
    @classmethod
    def reject_explicit_null(cls, value: object) -> object:
        if value is None:
            raise ValueError("Omite el campo para conservar su valor")
        return value


class TableResponse(TableCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    is_active: bool


class ZoneSummary(ZoneName):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class ZoneResponse(ZoneSummary):
    tables: list[TableResponse]


class VisitOpen(BaseModel):
    visit_id: UUID
    people: Capacity


class VisitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    people: int
    opened_at: datetime
    opened_by: str
    closed_at: datetime | None
    closed_by: str | None


class SalonTable(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    capacity: int
    visit: VisitResponse | None
    has_payment: bool = False
    ready_tickets: list[ReadyTicket]
    sent_tickets: list[SalonTicket]


class SalonZone(BaseModel):
    id: UUID
    name: str
    tables: list[SalonTable]
