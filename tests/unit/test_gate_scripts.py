"""The gate scripts are code too, so they have tests."""

from scripts.check_pr_size import changed_lines, main
from scripts.select_tests import select


def test_service_change_runs_its_unit_tests_and_the_contract() -> None:
    assert select(["services/payments/app.py"]) == ["tests/contract", "tests/unit/payments"]


def test_docs_only_change_runs_no_tests() -> None:
    assert select(["README.md", "docs/quality-gates.md"]) == []


def test_unknown_path_falls_back_to_the_full_fast_suite() -> None:
    assert select(["services/orders/app.py", "pyproject.toml"]) == ["tests/unit", "tests/contract"]


def test_binary_files_do_not_count_towards_pr_size() -> None:
    assert changed_lines("10\t5\ta.py\n-\t-\tlogo.png") == 15


def test_large_pr_fails_without_the_label_and_passes_with_it() -> None:
    numstat = "500\t0\tbig.py"

    assert main(numstat, []) == 1
    assert main(numstat, ["large-pr-approved"]) == 0
