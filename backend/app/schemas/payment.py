from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_serializer

from app.utils.money import money_float


class PaymentPublic(BaseModel):
    """Safe passenger/driver view of a payment."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    ride_id: int
    amount: Decimal
    currency: str
    method: str
    status: str
    paid_at: datetime | None = None
    settlement_status: str

    @field_serializer("amount")
    def _serialize_amount(self, value):
        return money_float(value)


class PaymentCheckoutResponse(BaseModel):
    payment: PaymentPublic
    checkout_url: str