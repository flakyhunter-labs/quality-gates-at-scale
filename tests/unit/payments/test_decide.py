import pytest

from services.payments.app import APPROVAL_LIMIT_CENTS, ChargeStatus, decide


@pytest.mark.parametrize(
    ("amount", "expected"),
    [
        (1, ChargeStatus.APPROVED),
        (APPROVAL_LIMIT_CENTS, ChargeStatus.APPROVED),
        (APPROVAL_LIMIT_CENTS + 1, ChargeStatus.DECLINED),
    ],
)
def test_decide_respects_the_limit_boundary(amount: int, expected: ChargeStatus) -> None:
    assert decide(amount) is expected
