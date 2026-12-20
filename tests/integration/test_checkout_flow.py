"""Tier 3: orders and payments wired together for real (no fakes between them)."""

import pytest
from fastapi.testclient import TestClient

from services.orders.app import app as orders_app
from services.orders.app import get_payments
from services.orders.payments_client import PaymentsClient
from services.payments.app import APPROVAL_LIMIT_CENTS
from services.payments.app import app as payments_app

pytestmark = pytest.mark.integration


@pytest.fixture
def orders() -> TestClient:
    payments_http = TestClient(payments_app)  # a real httpx.Client talking to the payments app
    orders_app.dependency_overrides[get_payments] = lambda: PaymentsClient(payments_http)
    yield TestClient(orders_app)
    orders_app.dependency_overrides.clear()


def test_checkout_is_paid_end_to_end(orders: TestClient) -> None:
    response = orders.post("/orders", json={"items": [{"sku": "a", "qty": 1, "price_cents": 999}], "currency": "AUD"})

    assert response.status_code == 200
    assert response.json()["status"] == "paid"


def test_checkout_above_the_risk_limit_fails_payment(orders: TestClient) -> None:
    items = [{"sku": "tv", "qty": 1, "price_cents": APPROVAL_LIMIT_CENTS + 1}]

    response = orders.post("/orders", json={"items": items, "currency": "AUD"})

    assert response.json()["status"] == "payment_failed"
