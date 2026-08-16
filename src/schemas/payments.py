from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from src.models import StatusRefundEnum, StatusPaymentEnum


class CreateCheckoutSessionResponseSchema(BaseModel):
    checkout_url: str


class RefundDetailSchema(BaseModel):
    id: int
    payment_id: int
    payment_intent: str
    refund_amount: Decimal
    currency: str
    status: StatusRefundEnum
    created_at: datetime

    model_config = {"from_attributes": True}


class PaymentDetailSchema(BaseModel):
    id: int
    user_id: int
    order_id: int
    created_at: datetime
    status: StatusPaymentEnum
    amount: Decimal

    model_config = {"from_attributes": True}


class PaymentListSchema(BaseModel):
    payments: list[PaymentDetailSchema]

    model_config = {"from_attributes": True}
