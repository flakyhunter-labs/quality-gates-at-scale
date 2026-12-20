from fastapi.testclient import TestClient

from services.payments.app import app

client = TestClient(app)


def test_charge_is_approved_and_echoes_the_order() -> None:
    response = client.post("/charges", json={"order_id": "o-1", "amount_cents": 500, "currency": "AUD"})

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "approved"
    assert body["order_id"] == "o-1"
    assert body["amount_cents"] == 500


def test_invalid_currency_is_rejected() -> None:
    response = client.post("/charges", json={"order_id": "o-1", "amount_cents": 500, "currency": "aud"})

    assert response.status_code == 422
