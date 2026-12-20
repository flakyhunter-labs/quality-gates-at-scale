"""Builds docs/simulation-report.md from the simulated pull requests (label `sim:*`).

For every PR: which gate stopped it (failed jobs of the PR gate, or removal from the merge queue),
time from opening to the PR gate verdict, time spent in the merge queue. Then totals per scenario.
"""

import json
import subprocess
from collections import defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OWNER, NAME = "flakyhunter-labs", "quality-gates-at-scale"

QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(first: 50, after: $cursor, labels: [%s]) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title state createdAt mergedAt headRefName
        labels(first: 5) { nodes { name } }
        commits(last: 1) { nodes { commit { checkSuites(first: 10) { nodes {
          workflowRun { event createdAt workflow { name } }
          checkRuns(first: 20) { nodes { name conclusion completedAt } }
        } } } } }
        timelineItems(first: 20, itemTypes: [ADDED_TO_MERGE_QUEUE_EVENT, REMOVED_FROM_MERGE_QUEUE_EVENT]) {
          nodes {
            __typename
            ... on AddedToMergeQueueEvent { createdAt }
            ... on RemovedFromMergeQueueEvent { createdAt reason }
          }
        }
      }
    }
  }
}
"""


def gh_graphql(query: str, **variables: str | None) -> dict:
    args = ["gh", "api", "graphql", "-f", f"query={query}"]
    for key, value in variables.items():
        if value is not None:
            args += ["-f", f"{key}={value}"]
    return json.loads(subprocess.run(args, check=True, capture_output=True, text=True).stdout)


def ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def sim_labels() -> list[str]:
    out = subprocess.run(
        ["gh", "label", "list", "-R", f"{OWNER}/{NAME}", "--search", "sim:", "--json", "name", "--limit", "50"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return [label["name"] for label in json.loads(out) if label["name"].startswith("sim:")]


def fetch() -> list[dict]:
    query = QUERY % ", ".join(json.dumps(label) for label in sim_labels())
    prs, cursor = [], None
    while True:
        page = gh_graphql(query, owner=OWNER, name=NAME, cursor=cursor)["data"]["repository"]["pullRequests"]
        prs += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return prs
        cursor = page["pageInfo"]["endCursor"]


def analyse(pr: dict) -> dict:
    scenario = next(lab["name"][4:] for lab in pr["labels"]["nodes"] if lab["name"].startswith("sim:"))
    # Opening a PR with a label starts two runs (opened, labeled); concurrency cancels the first one.
    # The verdict is the latest pull_request run, not the superseded one.
    suites = [
        suite
        for suite in pr["commits"]["nodes"][0]["commit"]["checkSuites"]["nodes"]
        if suite["workflowRun"] and suite["workflowRun"]["event"] == "pull_request"
    ]
    runs = max(suites, key=lambda s: s["workflowRun"]["createdAt"])["checkRuns"]["nodes"] if suites else []
    verdict = next((r for r in runs if r["name"] == "PR gate" and r["completedAt"]), None)
    failed = sorted({r["name"] for r in runs if r["conclusion"] == "FAILURE" and r["name"] != "PR gate"})
    superseded = sum(1 for s in suites[:-1] if any(r["conclusion"] == "CANCELLED" for r in s["checkRuns"]["nodes"]))
    events = pr["timelineItems"]["nodes"]
    added = [e for e in events if e["__typename"] == "AddedToMergeQueueEvent"]
    removed = [e for e in events if e["__typename"] == "RemovedFromMergeQueueEvent" and e["reason"].lower() != "merged"]

    if pr["mergedAt"]:
        outcome = "merged"
    elif removed:
        outcome = f"stopped: merge queue ({removed[-1]['reason'].lower()})"
    elif verdict and verdict["conclusion"] == "FAILURE":
        outcome = "stopped: PR gate / " + (", ".join(failed) or "?")
    else:
        outcome = "open"
    return {
        "number": pr["number"],
        "scenario": scenario,
        "outcome": outcome,
        "superseded": superseded,
        "batch": pr["headRefName"].split("-")[0].removeprefix("sim/b"),
        "ejected_then_merged": bool(pr["mergedAt"] and removed),
        "gate_minutes": (ts(verdict["completedAt"]) - ts(pr["createdAt"])).total_seconds() / 60 if verdict else None,
        "queue_minutes": (ts(pr["mergedAt"]) - ts(added[0]["createdAt"])).total_seconds() / 60
        if pr["mergedAt"] and added
        else None,
    }


def pct(values: list[float], q: float) -> str:
    if not values:
        return "-"
    values = sorted(values)
    return f"{values[min(len(values) - 1, round(q * (len(values) - 1)))]:.1f}"


def batch_lines(rows: list[dict]) -> list[str]:
    lines = []
    for batch in sorted({r["batch"] for r in rows}):
        b = [r for r in rows if r["batch"] == batch]
        gate = [r["gate_minutes"] for r in b if r["gate_minutes"] is not None]
        queue = [r["queue_minutes"] for r in b if r["queue_minutes"] is not None]
        merged = sum(r["outcome"] == "merged" for r in b)
        ejected = sum(r["ejected_then_merged"] for r in b)
        lines.append(
            f"| {batch} | {len(b)} | {merged} | {pct(gate, 0.5)} / {pct(gate, 0.95)} "
            f"| {pct(queue, 0.5)} / {pct(queue, 0.95)} | {ejected} |"
        )
    return lines


def render(rows: list[dict]) -> str:
    gate = [r["gate_minutes"] for r in rows if r["gate_minutes"] is not None]
    queue = [r["queue_minutes"] for r in rows if r["queue_minutes"] is not None]
    by_scenario: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        by_scenario[r["scenario"]][r["outcome"]] += 1

    lines = [
        "# Simulation report",
        "",
        f"{len(rows)} pull requests. Generated by `scripts/gate_report.py`.",
        "",
        "| Metric | p50 | p95 | max |",
        "|---|---|---|---|",
        f"| PR opened -> PR gate verdict, min | {pct(gate, 0.5)} | {pct(gate, 0.95)} | {pct(gate, 1)} |",
        f"| Time in merge queue, min | {pct(queue, 0.5)} | {pct(queue, 0.95)} | {pct(queue, 1)} |",
        "",
        f"Superseded runs (cancelled by a newer run of the same PR): {sum(r['superseded'] for r in rows)}.",
        "",
        "## Per batch",
        "",
        "| Batch | PRs | Merged | PR gate p50 / p95, min | Queue p50 / p95, min | Good PRs ejected by another PR |",
        "|---|---|---|---|---|---|",
        *batch_lines(rows),
        "",
        "## Where each kind of change ended up",
        "",
        "| Scenario | Outcome | PRs |",
        "|---|---|---|",
    ]
    for scenario in sorted(by_scenario):
        for outcome, count in sorted(by_scenario[scenario].items()):
            lines.append(f"| {scenario} | {outcome} | {count} |")
    lines += [
        "",
        "## All pull requests",
        "",
        "| PR | Scenario | Outcome | Gate, min | Queue, min |",
        "|---|---|---|---|---|",
    ]
    for r in sorted(rows, key=lambda r: r["number"]):
        g = f"{r['gate_minutes']:.1f}" if r["gate_minutes"] is not None else "-"
        q = f"{r['queue_minutes']:.1f}" if r["queue_minutes"] is not None else "-"
        lines.append(f"| #{r['number']} | {r['scenario']} | {r['outcome']} | {g} | {q} |")
    return "\n".join(line for line in lines if line is not None) + "\n"


if __name__ == "__main__":
    report = render([analyse(pr) for pr in fetch()])
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "simulation-report.md").write_text(report)
    print(report)
