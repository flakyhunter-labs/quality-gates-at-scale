from fastapi.testclient import TestClient

from services.orders.app import app, get_payments
from services.orders.payments_client import Charge


class FakePayments:
    def __init__(self, status: str) -> None:
        self.status = status
        self.calls: list[tuple[str, int, str]] = []

    def charge(self, order_id: str, amount_cents: int, currency: str) -> Charge:
        self.calls.append((order_id, amount_cents, currency))
        return Charge(charge_id="ch-1", status=self.status)


def _create_order(payments: FakePayments) -> dict:
    app.dependency_overrides[get_payments] = lambda: payments
    try:
        response = TestClient(app).post(
            "/orders", json={"items": [{"sku": "a", "qty": 2, "price_cents": 700}], "currency": "AUD"}
        )
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 200
    return response.json()


def test_order_is_paid_when_payment_is_approved() -> None:
    payments = FakePayments("approved")

    body = _create_order(payments)

    assert body["status"] == "paid"
    assert body["total_cents"] == 1400
    assert payments.calls == [(body["order_id"], 1400, "AUD")]


def test_order_fails_when_payment_is_declined() -> None:
    body = _create_order(FakePayments("declined"))

    assert body["status"] == "payment_failed"
