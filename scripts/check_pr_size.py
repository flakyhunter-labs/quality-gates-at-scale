"""Fails the PR gate when a pull request changes too many lines, unless it carries the override label.

Usage: git diff --numstat BASE...HEAD | python scripts/check_pr_size.py [labels...]
"""

import sys
from pathlib import Path

import yaml

CONFIG = yaml.safe_load((Path(__file__).resolve().parent.parent / "gates.yml").read_text())


def changed_lines(numstat: str) -> int:
    total = 0
    for line in numstat.splitlines():
        added, deleted, _path = line.split("\t", 2)
        if added != "-":  # binary files report "-"
            total += int(added) + int(deleted)
    return total


def main(numstat: str, labels: list[str]) -> int:
    lines, limit = changed_lines(numstat), CONFIG["max_changed_lines"]
    if lines <= limit:
        print(f"PR size OK: {lines} changed lines (limit {limit})")
        return 0
    if CONFIG["size_override_label"] in labels:
        print(f"PR size {lines} > {limit}, allowed by label '{CONFIG['size_override_label']}'")
        return 0
    print(f"PR too large: {lines} changed lines (limit {limit}). Split it or add '{CONFIG['size_override_label']}'.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.stdin.read(), sys.argv[1:]))
