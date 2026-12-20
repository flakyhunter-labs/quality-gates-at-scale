"""A deliberately flaky test to demonstrate the quarantine flow (see quarantine.yml).

It measures wall-clock time, so it passes on a fast laptop and sometimes fails on a busy CI runner.
That is the most common real-world source of flakiness after shared test data.
"""

import random
import time


def test_order_reference_is_fast_enough() -> None:
    started = time.perf_counter()
    time.sleep(random.uniform(0.0, 0.03))  # stands in for a noisy runner
    assert time.perf_counter() - started < 0.02
