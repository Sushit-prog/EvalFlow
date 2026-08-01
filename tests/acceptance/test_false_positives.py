"""Spec §8: false-positive block rate must be < 5% on a stable suite run 20x.

The stable suite keeps failures within the pass-rate threshold and latency/cost
within their increase thresholds; occasional sub-threshold noise is expected.
Only runs whose verdict is `regression` count as false positives.
"""

from __future__ import annotations

import random

from service.models import Baseline
from service.regression import classify

N_CASES = 50
RUNS = 20


def make_cases(case_ids, failing=None, latency=500.0, cost=0.01):
    failing = set(failing or [])
    return [
        {
            "case_id": cid,
            "passed": cid not in failing,
            "latency_ms": latency,
            "cost_usd": cost,
            "output": None,
        }
        for cid in case_ids
    ]


def test_false_positive_rate_below_5_percent():
    random.seed(7)
    case_ids = [f"c{i}" for i in range(N_CASES)]
    base = Baseline(
        suite_id="suite",
        commit_sha="base",
        pass_rate=1.0,
        p95_latency_ms=500.0,
        cost_usd=0.5,
    )
    flagged = 0

    for i in range(RUNS):
        # Stable-ish run: latency/cost jitter within +/-10% of baseline, and
        # at most one sub-threshold failure (2pp drop < 3pp threshold).
        latency = 500.0 * random.uniform(0.9, 1.1)
        cost = 0.01 * random.uniform(0.9, 1.1)
        failing = {random.choice(case_ids)} if i % 3 == 0 else set()
        cases = make_cases(case_ids, failing=failing, latency=latency, cost=cost)
        verdict = classify(cases, base, set())["verdict"]
        if verdict == "regression":
            flagged += 1

    rate = flagged / RUNS
    assert rate < 0.05, f"false-positive rate {rate:.2%} exceeds 5%"
