"""Payments service: charges an order and approves or declines it."""

from enum import StrEnum
from uuid import uuid4

from fastapi import FastAPI
from pydantic import BaseModel, Field

# Charges above this amount are declined (simple risk rule).
APPROVAL_LIMIT_CENTS = 100_000


class ChargeStatus(StrEnum):
    APPROVED = "approved"
    DECLINED = "declined"


class ChargeRequest(BaseModel):
    order_id: str = Field(min_length=1)
    amount_cents: int = Field(gt=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class ChargeResponse(BaseModel):
    charge_id: str
    order_id: str
    amount_cents: int
    currency: str
    status: ChargeStatus


def decide(amount_cents: int) -> ChargeStatus:
    return ChargeStatus.APPROVED if amount_cents <= APPROVAL_LIMIT_CENTS else ChargeStatus.DECLINED


def refund_fee_cents(amount_cents: int) -> int:
    if amount_cents < 1_000:
        return 0
    if amount_cents < 50_000:
        return 150
    return amount_cents // 100


app = FastAPI(title="payments")


@app.post("/charges", response_model=ChargeResponse)
def create_charge(request: ChargeRequest) -> ChargeResponse:
    return ChargeResponse(
        charge_id=str(uuid4()),
        order_id=request.order_id,
        amount_cents=request.amount_cents,
        currency=request.currency,
        status=decide(request.amount_cents),
    )
