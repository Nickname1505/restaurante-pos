from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.orders import KitchenStatus
from app.schemas.employee import PinMixin


class OrderVisit(BaseModel):
    id: UUID
    table_name: str
    zone_name: str
    people: int


class OrderVisitResponse(OrderVisit):
    is_paid: bool


class LineSettings(BaseModel):
    id: UUID
    product_id: UUID
    quantity: Annotated[int, Field(strict=True, ge=1, le=99)]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=240)]


class TicketVersion(BaseModel):
    revision: Annotated[int, Field(strict=True, ge=1)]


class DraftUpdate(TicketVersion):
    lines: Annotated[list[LineSettings], Field(max_length=100)]

    @model_validator(mode="after")
    def distinct_lines(self) -> "DraftUpdate":
        if len({line.id for line in self.lines}) != len(self.lines):
            raise ValueError("Las partidas deben tener identificadores distintos")
        return self


class CancellationRequest(TicketVersion, PinMixin):
    request_id: UUID
    line_id: UUID | None = None
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240)]
    waste: Annotated[bool, Field(strict=True)]


class LineResponse(LineSettings):
    model_config = ConfigDict(from_attributes=True)

    product_name: str
    price_cents: int
    cancelled: bool


class TicketResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    visit_id: UUID
    created_at: datetime
    created_by: str
    sent_at: datetime | None
    sent_by: str | None
    revision: int
    cancelled_at: datetime | None
    lines: list[LineResponse]
    total_cents: int


class KitchenLine(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    product_name: str
    quantity: int
    note: str
    cancelled: bool


class KitchenTicket(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sent_at: datetime
    sent_by: str
    sent_table_name: str
    sent_zone_name: str
    lines: list[KitchenLine]
    kitchen_status: KitchenStatus
    visit_closed: bool
    preparation_started_at: datetime | None
    preparation_started_by: str | None
    ready_at: datetime | None
    ready_by: str | None
    delivered_at: datetime | None
    delivered_by: str | None


class KitchenQueuePage(BaseModel):
    tickets: list[KitchenTicket]
    total: int
    page: int
    page_size: int
    page_count: int


class ReadyTicket(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ready_at: datetime
    lines: list[KitchenLine]


class SalonTicket(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    kitchen_status: KitchenStatus
    status_at: datetime
    lines: list[KitchenLine]


class KitchenStatusUpdate(BaseModel):
    status: Literal["en_preparacion", "lista"]


class CancellationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    ticket_id: UUID
    table_name: str
    zone_name: str
    created_at: datetime
    requested_by: str
    authorized_by: str
    reason: str
    waste: bool
    amount_cents: int
    items: list[KitchenLine]
