"""Spec §8: regression detection rate must be >= 90% on seeded regressions.

A deterministic, statistical (non-ML) classifier can hit 100% on synthetic
seeds; this test seeds a mix of pass-rate / latency / cost regressions of
varying severity and asserts the acceptance bar.
"""

from __future__ import annotations

import random

from service.models import Baseline
from service.regression import classify

N_CASES = 50
SEEDS = 40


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


def baseline() -> Baseline:
    return Baseline(
        suite_id="suite",
        commit_sha="base",
        pass_rate=1.0,
        p95_latency_ms=500.0,
        cost_usd=0.5,
    )


def test_regression_detection_rate():
    random.seed(42)
    case_ids = [f"c{i}" for i in range(N_CASES)]
    base = baseline()
    detected = 0
    failures = 0  # count seeds that are not genuine regressions (should be 0)

    for s in range(SEEDS):
        kind = s % 3
        if kind == 0:
            # pass-rate regression: 8-15 cases broken (>=16pp drop, > 3pp threshold)
            broken = random.sample(case_ids, random.randint(8, 15))
            cases = make_cases(case_ids, failing=broken)
        elif kind == 1:
            # latency regression: p95 exceeds baseline by > 20%
            cases = make_cases(case_ids, latency=500.0 * 1.5)
        else:
            # cost regression: total cost exceeds baseline by > 20%
            cases = make_cases(case_ids, cost=0.0125)  # 50 * 0.0125 = 0.625 > 0.5

        verdict = classify(cases, base, set())["verdict"]
        if verdict == "regression":
            detected += 1
        else:
            failures += 1

    rate = detected / SEEDS
    assert rate >= 0.90, f"detection rate {rate:.2%} below 90%"
    assert failures == 0


def test_flaky_only_never_counts_as_detection_miss():
    # All failures quarantined -> flaky_only (not a missed detection).
    case_ids = [f"c{i}" for i in range(N_CASES)]
    broken = set(case_ids[:10])
    cases = make_cases(case_ids, failing=broken)
    v = classify(cases, baseline(), broken)
    assert v["verdict"] == "flaky_only"
