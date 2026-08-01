"""M5 acceptance: a flaky case is quarantined after N runs and stops hard-blocking.

Seeds a baseline, then runs a case that fails intermittently. The first
regression run blocks; once the case trips the quarantine threshold (2 failures
in a 5-run window) subsequent runs classify as `flaky_only` — reported but not
blocking.
"""

from __future__ import annotations

import pytest


def seed_baseline(client, suite="suite", pass_rate=1.0):
    return client.post(
        "/baselines",
        json={
            "suite_id": suite,
            "commit_sha": "base",
            "pass_rate": pass_rate,
            "p95_latency_ms": 500.0,
            "cost_usd": 1.0,
        },
    ).json()


def fail_run(client, case="flaky", suite="suite", commit="abc"):
    return client.post(
        "/runs",
        json={
            "suite_id": suite,
            "commit_sha": commit,
            "pr_number": 1,
            "wall_time_ms": 1000,
            "cases": [
                {
                    "case_id": case,
                    "passed": False,
                    "latency_ms": 100.0,
                    "cost_usd": 0.01,
                },
                {
                    "case_id": "stable",
                    "passed": True,
                    "latency_ms": 100.0,
                    "cost_usd": 0.01,
                },
            ],
        },
    ).json()


def test_flaky_case_quarantined_after_n_runs(client):
    seed_baseline(client)
    outcomes = []

    for _ in range(3):
        run = fail_run(client)
        v = client.post("/evaluate", json={"run_id": run["id"]}).json()
        outcomes.append(v)

    # After 2 failures in the window the case is quarantined -> flaky_only.
    assert outcomes[0]["verdict"] == "regression"
    assert outcomes[-1]["verdict"] == "flaky_only"
    assert "flaky" in outcomes[-1]["quarantined"]
    assert "non-blocking" in outcomes[-1]["comment"]


def test_regression_still_blocks_when_not_flaky(client):
    seed_baseline(client)
    run = client.post(
        "/runs",
        json={
            "suite_id": "suite",
            "commit_sha": "abc",
            "pr_number": 2,
            "cases": [
                {
                    "case_id": "new",
                    "passed": False,
                    "latency_ms": 100.0,
                    "cost_usd": 0.01,
                },
                {
                    "case_id": "stable",
                    "passed": True,
                    "latency_ms": 100.0,
                    "cost_usd": 0.01,
                },
            ],
        },
    ).json()
    v = client.post("/evaluate", json={"run_id": run["id"]}).json()
    assert v["verdict"] == "regression"
    assert v["quarantined"] == []
