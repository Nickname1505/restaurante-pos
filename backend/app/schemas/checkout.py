from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.models.orders import KitchenStatus
from app.models.payment import PaymentMethod
from app.schemas.orders import LineResponse, OrderVisit


class CheckoutVisit(OrderVisit):
    table_id: UUID


class BillTicket(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    sent_at: datetime
    kitchen_status: KitchenStatus
    lines: list[LineResponse]
    total_cents: int


class PaymentRequest(BaseModel):
    request_id: UUID
    bill_version: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    method: PaymentMethod
    received_cents: Annotated[int, Field(strict=True, ge=0, le=9_007_199_254_740_991)] | None = None

    @model_validator(mode="after")
    def require_cash_amount(self) -> "PaymentRequest":
        if (self.method == "efectivo") != (self.received_cents is not None):
            raise ValueError("El efectivo recibido es obligatorio únicamente para pagos en efectivo")
        return self


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    visit_id: UUID
    table_name: str
    zone_name: str
    method: PaymentMethod
    total_cents: int
    received_cents: int | None
    change_cents: int | None
    paid_at: datetime
    paid_by: str


class TableBill(BaseModel):
    tickets: list[BillTicket]
    total_cents: int
    has_draft_lines: bool
    version: str
    payment: PaymentResponse | None


class SalePage(BaseModel):
    sales: list[PaymentResponse]
    has_more: bool


class SaleDetail(BaseModel):
    payment: PaymentResponse
    tickets: list[BillTicket]
