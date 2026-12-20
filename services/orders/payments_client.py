"""Orders -> payments client.

Request and response shapes are fixed by contracts/payments.charge.v1.json.
"""

from dataclasses import dataclass

import httpx


@dataclass(frozen=True)
class Charge:
    charge_id: str
    status: str


class PaymentsClient:
    def __init__(self, http: httpx.Client) -> None:
        self._http = http

    @staticmethod
    def build_request(order_id: str, amount_cents: int, currency: str) -> dict:
        return {"order_id": order_id, "amount_cents": amount_cents, "currency": currency}

    @staticmethod
    def parse_response(body: dict) -> Charge:
        return Charge(charge_id=body["charge_id"], status=body["status"])

    def charge(self, order_id: str, amount_cents: int, currency: str) -> Charge:
        response = self._http.post("/charges", json=self.build_request(order_id, amount_cents, currency))
        response.raise_for_status()
        return self.parse_response(response.json())
