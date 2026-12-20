"""Nightly flaky-test detector.

Runs the suite N times (junit XML per run), then reports every test whose outcome changed between runs.
A test that both passed and failed on the same code is flaky by definition.
Output: markdown for the GitHub job summary, and exit code 1 if a flaky test is NOT in quarantine yet.
"""

import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def run_once(index: int, out_dir: Path) -> Path:
    report = out_dir / f"run-{index}.xml"
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"--junitxml={report}"],
        cwd=ROOT,
        check=False,
        capture_output=True,
    )
    return report


def outcomes(report: Path) -> dict[str, str]:
    result = {}
    for case in ET.parse(report).getroot().iter("testcase"):
        path = case.get("classname", "").replace(".", "/")
        node = f"{path}.py::{case.get('name')}"
        failed = case.find("failure") is not None or case.find("error") is not None
        result[node] = "fail" if failed else "pass"
    return result


def main(runs: int) -> int:
    out_dir = ROOT / "reports" / "flaky"
    out_dir.mkdir(parents=True, exist_ok=True)
    seen: dict[str, list[str]] = defaultdict(list)
    for i in range(runs):
        for node, outcome in outcomes(run_once(i, out_dir)).items():
            seen[node].append(outcome)

    flaky = {node: results for node, results in seen.items() if len(set(results)) > 1}
    quarantined = {e["test"] for e in yaml.safe_load((ROOT / "quarantine.yml").read_text()) or []}
    new_flaky = sorted(set(flaky) - quarantined)

    print(f"## Flaky test report ({runs} runs, {len(seen)} tests)\n")
    print("| Test | Failed | In quarantine |\n|---|---|---|")
    for node, results in sorted(flaky.items()):
        print(f"| `{node}` | {results.count('fail')}/{runs} | {'yes' if node in quarantined else '**NO**'} |")
    if not flaky:
        print("| none | - | - |")
    for node in sorted(quarantined - set(flaky)):
        print(f"\nStable for {runs} runs, candidate to leave quarantine: `{node}`")
    return 1 if new_flaky else 0


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]) if len(sys.argv) > 1 else 10))
