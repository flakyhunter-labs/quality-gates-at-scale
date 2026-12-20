"""Quarantine: tests listed in quarantine.yml get the `quarantine` marker.

The blocking PR gate runs `-m "not quarantine"`, so a known flaky test cannot stop the merge flow.
A separate non-blocking job and the nightly run keep executing them, so we see when they are fixed.
"""

from pathlib import Path

import pytest
import yaml

QUARANTINE_FILE = Path(__file__).resolve().parent.parent / "quarantine.yml"


def _quarantined() -> set[str]:
    entries = yaml.safe_load(QUARANTINE_FILE.read_text()) or []
    return {entry["test"] for entry in entries}


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    quarantined = _quarantined()
    for item in items:
        if item.nodeid in quarantined:
            item.add_marker(pytest.mark.quarantine)
