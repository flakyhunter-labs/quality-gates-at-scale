"""Opens a batch of pull requests that look like a busy day, to exercise the gates.

Each PR gets a `sim:<scenario>` label, so scripts/gate_report.py can check that every bad PR was stopped
by the gate that owns its kind of failure. Run from a clean checkout of main:

    python scripts/simulate_prs.py --batch 1 --good 26 --docs 4
"""

import argparse
import random
import re
import subprocess
import textwrap
import time
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = "flakyhunter-labs/quality-gates-at-scale"


def sh(*args: str, retries: int = 1) -> str:
    for attempt in range(1, retries + 1):
        result = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
        if result.returncode == 0:
            return result.stdout.strip()
        print(f"  {args[0]} {args[1]} failed (attempt {attempt}): {result.stderr.strip()[:200]}", flush=True)
        if attempt < retries:
            time.sleep(60 * attempt)  # GitHub secondary rate limit on content creation
    raise SystemExit(f"giving up: {' '.join(args[:3])}")


def edit(path: str, old: str, new: str) -> None:
    file = ROOT / path
    text = file.read_text()
    assert old in text, f"{old!r} not found in {path}"
    file.write_text(text.replace(old, new, 1))


def write(path: str, content: str) -> None:
    file = ROOT / path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content)


# --- Scenarios: (title, body, change). Expected outcome is in SCENARIOS below. ---


def good(n: int) -> tuple[str, str]:
    amount = random.randint(1, 200_000)
    expected = "approved" if amount <= 100_000 else "declined"
    write(f"tests/unit/payments/cases/case-{n:03d}.json", f'{{"amount_cents": {amount}, "expected": "{expected}"}}\n')
    return f"Risk-limit case: {amount} cents is {expected}", "Adds one data-driven test case."


def docs(n: int) -> tuple[str, str]:
    write(f"docs/notes/note-{n:03d}.md", f"# Note {n}\n\nOperational note for the on-call rotation.\n")
    return f"Docs: on-call note {n}", "Docs only: the gate should select no tests."


def contract_break(n: int) -> tuple[str, str]:
    edit("services/payments/app.py", "    status: ChargeStatus\n", "    state: ChargeStatus\n")
    edit(
        "services/payments/app.py",
        "        status=decide(request.amount_cents),",
        "        state=decide(request.amount_cents),",
    )
    return "Payments: rename status to state in the charge response", "Renames a field the orders service reads."


def untested(n: int) -> tuple[str, str]:
    edit(
        "services/payments/app.py",
        'app = FastAPI(title="payments")',
        textwrap.dedent(
            """\
            def refund_fee_cents(amount_cents: int) -> int:
                if amount_cents < 1_000:
                    return 0
                if amount_cents < 50_000:
                    return 150
                return amount_cents // 100


            app = FastAPI(title="payments")"""
        ),
    )
    return "Payments: refund fee rule", "New business logic without tests."


def oversized(n: int) -> tuple[str, str]:
    rows = "\n".join(f'    "SKU-{i:04d}": {i * 7 % 997},' for i in range(450))
    write("services/orders/stock.py", f'"""Generated stock levels."""\n\nSTOCK = {{\n{rows}\n}}\n')
    return "Orders: bulk stock levels", "A large generated change in one PR."


def lint(n: int) -> tuple[str, str]:
    edit("services/orders/app.py", "import os\n", "import os\nimport json\n")
    return "Orders: prepare JSON logging", "Leaves an unused import."


def new_flaky(n: int) -> tuple[str, str]:
    write(
        f"tests/unit/orders/test_order_id_cache_{n}.py",
        textwrap.dedent(
            """\
            import random


            def test_order_id_cache_is_warm() -> None:
                # Depends on shared state that is not controlled by the test.
                assert random.random() > 0.3
            """
        ),
    )
    return "Orders: test for the order id cache", "Adds a test that depends on uncontrolled state."


def current_total_name() -> str:
    match = re.search(r"def (\w+)\(items: list\[Item\]\)", (ROOT / "services/orders/app.py").read_text())
    assert match, "total function not found"
    return match.group(1)


def rename_total(n: int) -> tuple[str, str]:
    old = current_total_name()
    new = "cart_total_cents" if old != "cart_total_cents" else "order_total_cents"
    for file in [*ROOT.glob("services/**/*.py"), *ROOT.glob("tests/**/*.py")]:
        text = file.read_text()
        if re.search(rf"\b{old}\b", text):
            file.write_text(re.sub(rf"\b{old}\b", new, text))
    return f"Orders: rename {old} to {new}", "Refactor. Green on its own."


def uses_old_total(n: int) -> tuple[str, str]:
    name = current_total_name()
    write(
        f"tests/unit/orders/test_total_bulk_{n}.py",
        textwrap.dedent(
            f"""\
            from services.orders.app import Item, {name}


            def test_bulk_order_total() -> None:
                assert {name}([Item(sku="a", qty=100, price_cents=5)]) == 500
            """
        ),
    )
    return "Orders: bulk order total test", "Green on its own, but uses a function another PR renames."


SCENARIOS: dict[str, tuple[Callable[[int], tuple[str, str]], str]] = {
    "good": (good, "merged"),
    "docs": (docs, "merged"),
    "contract-break": (contract_break, "stopped: PR gate / tests (contract)"),
    "untested": (untested, "stopped: PR gate / tests (diff coverage)"),
    "oversized": (oversized, "stopped: PR gate / size"),
    "lint": (lint, "stopped: PR gate / lint"),
    "new-flaky": (new_flaky, "may pass the PR gate; caught by the nightly flaky detector"),
    "conflict-a": (rename_total, "merged"),
    "conflict-b": (uses_old_total, "stopped: merge queue (green alone, broken on top of conflict-a)"),
}


def open_pr(n: int, scenario: str, batch: int) -> str:
    change, expected = SCENARIOS[scenario]
    branch = f"sim/b{batch}-{n:03d}-{scenario}"
    sh("git", "checkout", "-q", "-B", branch, "origin/main")
    title, body = change(n)
    sh("git", "add", "-A")
    sh("git", "commit", "-q", "-m", title)
    sh("git", "push", "-q", "-f", "origin", branch)
    url = sh(
        "gh",
        "pr",
        "create",
        "-R",
        REPO,
        "--base",
        "main",
        "--head",
        branch,
        "--title",
        title,
        "--label",
        f"sim:{scenario}",
        "--body",
        f"{body}\n\nSimulation batch {batch}. Expected: {expected}.",
        retries=3,
    )
    sh("git", "checkout", "-q", "main")
    return url


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch", type=int, required=True)
    parser.add_argument("--good", type=int, default=26)
    parser.add_argument("--docs", type=int, default=4)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--skip", type=int, default=0, help="resume a batch: skip PRs already opened")
    args = parser.parse_args()

    plan = ["good"] * args.good + ["docs"] * args.docs
    plan += ["contract-break", "contract-break", "untested", "untested", "oversized", "lint", "lint", "new-flaky"]
    random.seed(args.batch)
    random.shuffle(plan)
    plan += ["conflict-a", "conflict-b"]  # opened last, queued in this order

    for label in {f"sim:{s}" for s in SCENARIOS}:
        subprocess.run(
            ["gh", "label", "create", label, "-R", REPO, "--color", "BFD4F2", "--force"],
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
    sh("git", "fetch", "-q", "origin", "main")
    for i, scenario in enumerate(plan, start=args.start):
        if i < args.start + args.skip:
            continue
        print(scenario.ljust(15), open_pr(i, scenario, args.batch), flush=True)


if __name__ == "__main__":
    main()
