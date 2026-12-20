"""Test impact analysis for the PR gate.

Reads changed file paths (one per line) on stdin and prints the test paths to run.
Prints nothing if the change needs no tests (docs only). Unknown paths fall back to the full fast suite:
when in doubt, test more.
"""

import sys
from pathlib import Path

import yaml

CONFIG = yaml.safe_load((Path(__file__).resolve().parent.parent / "gates.yml").read_text())


def select(changed: list[str]) -> list[str]:
    selected: set[str] = set()
    for path in changed:
        prefix = next((p for p in CONFIG["paths"] if path.startswith(p)), None)
        if prefix is None:
            return list(CONFIG["fast_suite"])
        selected.update(CONFIG["paths"][prefix])
    return sorted(selected)


if __name__ == "__main__":
    files = [line.strip() for line in sys.stdin if line.strip()]
    print(" ".join(select(files)))
