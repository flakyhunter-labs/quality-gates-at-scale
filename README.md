# Quality gates at scale

[![PR gate](https://github.com/flakyhunter-labs/quality-gates-at-scale/actions/workflows/pr-gate.yml/badge.svg)](https://github.com/flakyhunter-labs/quality-gates-at-scale/actions/workflows/pr-gate.yml)
[![Main gate](https://github.com/flakyhunter-labs/quality-gates-at-scale/actions/workflows/main-gate.yml/badge.svg?branch=main)](https://github.com/flakyhunter-labs/quality-gates-at-scale/actions/workflows/main-gate.yml)
[![Nightly](https://github.com/flakyhunter-labs/quality-gates-at-scale/actions/workflows/nightly.yml/badge.svg)](https://github.com/flakyhunter-labs/quality-gates-at-scale/actions/workflows/nightly.yml)

How to keep `main` releasable when a team merges **~100 pull requests a day**, much of the code written with AI assistants.

At that volume a tester cannot look at every PR. The job changes: design a system of automated gates where
each gate is fast, owns one class of failure, and never blocks the flow for a reason that is not a real defect.
This repository is a small, working version of that system on GitHub Actions.

The approach comes from my work at B2Broker (ITM), where the team merged 50-100 merge requests a day.
Snapshot and contract tests ran as a merge-request gate, a smoke suite on every build and a full regression
before release, and flaky tests went down by more than 60%.

## The gates

```mermaid
flowchart LR
    A[Commit] -->|Tier 0, seconds| B[pre-commit: lint, format]
    B --> C[Pull request]
    C -->|Tier 1, < 10 min| D[PR gate<br/>size budget, affected unit tests,<br/>contract tests, diff coverage]
    D --> E[Merge queue]
    E -->|Tier 2, < 15 min| F[PR gate again<br/>PR on latest main + PRs ahead:<br/>full suite + integration]
    F --> G[main]
    G -->|Tier 3| I[Main gate<br/>post-merge run]
    G -->|Tier 4, nightly| H[Flaky detector<br/>suite x10, quarantine report]
```

| Tier | Where | What it catches | Budget | Blocks |
|---|---|---|---|---|
| 0 | pre-commit (`.pre-commit-config.yaml`) | style, obvious mistakes | seconds | the commit |
| 1 | PR gate (`pr-gate.yml`) | logic bugs in the changed area, broken service contracts, untested new code, oversized PRs | < 10 min | the PR |
| 2 | Merge queue (`pr-gate.yml` on `merge_group`) | two green PRs that break each other, cross-service bugs | < 15 min | the merge |
| 3 | Main gate (`main-gate.yml`) after merge | anything that slipped through, keeps `main` history green | < 15 min | the release |
| 4 | Nightly (`nightly.yml`) | flaky tests, slow drift | minutes to hours | nothing, it reports |

## What makes it work at 100 PRs a day

- **Run only what the change can break.** `gates.yml` maps paths to tests; `scripts/select_tests.py` picks them.
  A docs change runs no tests, a payments change runs payments tests and the contract. Unknown paths fall back to
  the full fast suite: when in doubt, test more.
- **Contracts instead of shared environments in the PR gate.** `contracts/payments.charge.v1.json` is checked from both
  sides (`tests/contract`). If payments renames a field, the PR fails in minutes, not on staging the next day.
  In production I used Pact for the same idea.
- **Small PRs by rule.** `scripts/check_pr_size.py` fails PRs over 400 changed lines unless someone adds the
  `large-pr-approved` label on purpose. Large AI-generated diffs are where reviews and tests miss things.
- **New code must be tested.** `diff-cover` requires 80% coverage of the changed lines, not of the whole codebase.
- **Flaky tests go to quarantine, not to "re-run until green".** `quarantine.yml` lists them with an owner, a ticket and
  a date. They run in a non-blocking job and nightly, so one bad test cannot stop the whole team,
  and nobody learns to ignore red builds. `scripts/flaky_report.py` runs the suite 10 times a night, lists every
  test that both passed and failed, and fails if a flaky test is not in quarantine yet.
- **New tests must be stable before they can hurt others.** The PR gate runs every added or changed test file
  20 times. The load simulation showed why: one flaky test that passed the PR gate by chance then failed
  10 merge-queue runs and pushed 7 unrelated PRs out of the queue (see `docs/simulation-report.md`).
- **One required check.** Branch protection requires only "PR gate" (an aggregator job), so gates can be added
  or split without changing repository settings.
- **No wasted runners.** A new push cancels the previous run of the same PR (`concurrency`).
- **Gates are code too.** The gate scripts have their own tests (`tests/unit/test_gate_scripts.py`).

## The demo system

Two FastAPI services: `orders` prices a cart and pays through `payments`, which approves or declines by a risk limit.

```
services/orders, services/payments   the services
contracts/                           consumer-driven contract between them
tests/unit, tests/contract           tier 1 (PR gate)
tests/integration                    tiers 2-3 (merge queue, main), services wired for real
gates.yml, quarantine.yml            gate configuration
scripts/                             test selection, PR size, flaky detector
.github/workflows/                   the pipelines
```

## Run locally

```bash
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -m "not quarantine"                       # what the gates run
git diff --name-only main | .venv/bin/python scripts/select_tests.py
.venv/bin/python scripts/flaky_report.py 10                # the nightly flaky detector
```

## Next

- Load simulation: open a batch of PRs (some breaking a contract, some flaky, some oversized) and publish
  gate metrics: time to green p50/p95, where each bad PR was stopped, flaky rate.
