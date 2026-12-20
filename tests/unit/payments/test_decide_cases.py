"""Data-driven risk-limit cases. Adding a case is a one-file change, the most common kind of PR in the simulation."""

import json
from pathlib import Path

import pytest

from services.payments.app import decide

CASES = sorted((Path(__file__).parent / "cases").glob("*.json"))


@pytest.mark.parametrize("case_file", CASES, ids=lambda p: p.stem)
def test_decide_case(case_file: Path) -> None:
    case = json.loads(case_file.read_text())

    assert decide(case["amount_cents"]) == case["expected"]
