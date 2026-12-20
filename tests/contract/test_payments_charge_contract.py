"""Consumer-driven contract between orders (consumer) and payments (provider).

Both sides are checked against the same file, contracts/payments.charge.v1.json, in the PR gate.
If payments renames a field or orders starts sending a new one, the pull request fails here,
minutes after the change, instead of on a shared environment after merge.
(Pact does the same with a broker; a plain JSON contract keeps this demo dependency-free.)
"""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from jsonschema import validate

from services.orders.payments_client import PaymentsClient
from services.payments.app import app as payments_app

CONTRACT = json.loads((Path(__file__).parents[2] / "contracts" / "payments.charge.v1.json").read_text())
INTERACTIONS = CONTRACT["interactions"]


@pytest.mark.parametrize("interaction", INTERACTIONS, ids=lambda i: i["description"])
def test_consumer_sends_what_the_contract_allows(interaction: dict) -> None:
    request = interaction["request"]

    built = PaymentsClient.build_request(request["order_id"], request["amount_cents"], request["currency"])

    validate(built, CONTRACT["request_schema"])


@pytest.mark.parametrize("interaction", INTERACTIONS, ids=lambda i: i["description"])
def test_provider_answers_what_the_consumer_reads(interaction: dict) -> None:
    response = TestClient(payments_app).post("/charges", json=interaction["request"])

    assert response.status_code == 200
    validate(response.json(), CONTRACT["response_schema"])
    assert response.json()["status"] == interaction["expected_status"]
    charge = PaymentsClient.parse_response(response.json())
    assert charge.status == interaction["expected_status"]
