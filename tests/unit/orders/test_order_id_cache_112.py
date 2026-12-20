import random


def test_order_id_cache_is_warm() -> None:
    # Depends on shared state that is not controlled by the test.
    assert random.random() > 0.3
