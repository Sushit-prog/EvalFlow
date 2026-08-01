"""Unit tests for the statistical regression classifier (service/regression.py)."""

from __future__ import annotations

from service.models import Baseline
from service.regression import classify, p95, summarize
from service.schemas import RegressionThresholds


def make_cases(results: list[tuple[str, bool]], latency=500.0, cost=0.01):
    return [
        {
            "case_id": case_id,
            "passed": passed,
            "latency_ms": latency,
            "cost_usd": cost,
            "output": None,
        }
        for case_id, passed in results
    ]


def baseline(pass_rate=0.95, p95_ms=1000.0, cost=1.0) -> Baseline:
    return Baseline(
        suite_id="s",
        commit_sha="abc",
        pass_rate=pass_rate,
        p95_latency_ms=p95_ms,
        cost_usd=cost,
    )


def test_p95():
    assert p95([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]) == 10
    assert p95([1, 2, 3, 4]) == 4
    assert p95([]) == 0.0


def test_summarize():
    s = summarize(make_cases([("a", True), ("b", True), ("c", False)]))
    assert s["pass_rate"] == 2 / 3
    assert s["p95_latency_ms"] == 500.0
    assert s["cost_usd"] == 0.03


def test_classify_pass():
    cases = make_cases([("a", True), ("b", True), ("c", True), ("d", True)])
    v = classify(cases, baseline(pass_rate=1.0), set())
    assert v["verdict"] == "pass"
    assert v["flags"] == []


def test_classify_regression_pass_rate_drop():
    cases = make_cases([("a", True), ("b", True), ("c", False), ("d", False)])
    v = classify(cases, baseline(pass_rate=1.0), set())
    assert v["verdict"] == "regression"
    assert len(v["flags"]) == 1
    assert "Pass rate" in v["flags"][0]


def test_classify_within_threshold_is_pass():
    # 14/15 (93.3%) vs a 95% baseline -> 1.7pp drop, under the 3pp threshold.
    cases = make_cases([(f"c{i}", True) for i in range(14)] + [("c14", False)])
    v = classify(cases, baseline(pass_rate=0.95), set())
    assert v["verdict"] == "pass"


def test_classify_all_failures_quarantined_is_flaky_only():
    cases = make_cases([("a", True), ("b", False), ("c", False)])
    v = classify(cases, baseline(pass_rate=1.0), {"b", "c"})
    assert v["verdict"] == "flaky_only"
    assert set(v["quarantined"]) == {"b", "c"}


def test_classify_mixed_failures_is_regression():
    cases = make_cases([("a", False), ("b", False), ("c", True)])
    v = classify(cases, baseline(pass_rate=1.0), {"a"})
    assert v["verdict"] == "regression"


def test_classify_latency_regression():
    cases = make_cases(
        [("a", True), ("b", True), ("c", True), ("d", True)], latency=2000.0
    )
    v = classify(cases, baseline(p95_ms=1000.0), set())
    assert v["verdict"] == "regression"
    assert any("latency" in f for f in v["flags"])


def test_classify_cost_regression():
    cases = make_cases([("a", True), ("b", True), ("c", True), ("d", True)], cost=5.0)
    v = classify(cases, baseline(cost=1.0), set())
    assert v["verdict"] == "regression"
    assert any("Cost" in f for f in v["flags"])


def test_classify_no_baseline_reports_raw_failures():
    cases = make_cases([("a", True), ("b", False)])
    v = classify(cases, None, set())
    assert v["verdict"] == "regression"
    assert "No baseline" in v["flags"][0]


def test_classify_quarantined_pass_rate_adjusted():
    # All failures are quarantined -> adjusted pass rate recovers to 100%.
    cases = make_cases([("a", True), ("b", False)])
    v = classify(cases, baseline(pass_rate=1.0), {"b"})
    assert v["adjusted_pass_rate"] == 1.0
    assert v["verdict"] == "flaky_only"


def test_classify_custom_thresholds():
    cases = make_cases([("a", True), ("b", True), ("c", False), ("d", False)])
    loose = RegressionThresholds(pass_rate_drop_pp=50.0)
    v = classify(cases, baseline(pass_rate=1.0), set(), loose)
    assert v["verdict"] == "pass"
