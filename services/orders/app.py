"""Orders service: prices a cart and pays for it through the payments service."""

import os
import json
from enum import StrEnum
from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import Depends, FastAPI
from pydantic import BaseModel, Field

from services.orders.payments_client import PaymentsClient


class OrderStatus(StrEnum):
    PAID = "paid"
    PAYMENT_FAILED = "payment_failed"


class Item(BaseModel):
    sku: str = Field(min_length=1)
    qty: int = Field(gt=0)
    price_cents: int = Field(ge=0)


class OrderRequest(BaseModel):
    items: list[Item] = Field(min_length=1)
    currency: str = Field(pattern=r"^[A-Z]{3}$")


class OrderResponse(BaseModel):
    order_id: str
    total_cents: int
    status: OrderStatus
    charge_id: str


def order_total_cents(items: list[Item]) -> int:
    return sum(item.qty * item.price_cents for item in items)


def get_payments() -> PaymentsClient:
    base_url = os.environ.get("PAYMENTS_URL", "http://localhost:8001")
    return PaymentsClient(httpx.Client(base_url=base_url, timeout=5))


app = FastAPI(title="orders")


@app.post("/orders", response_model=OrderResponse)
def create_order(request: OrderRequest, payments: Annotated[PaymentsClient, Depends(get_payments)]) -> OrderResponse:
    order_id = str(uuid4())
    total = order_total_cents(request.items)
    charge = payments.charge(order_id, total, request.currency)
    status = OrderStatus.PAID if charge.status == "approved" else OrderStatus.PAYMENT_FAILED
    return OrderResponse(order_id=order_id, total_cents=total, status=status, charge_id=charge.charge_id)
