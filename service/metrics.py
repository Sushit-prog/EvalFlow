"""Prometheus metrics for EvalFlow."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram, generate_latest

RUNS_TOTAL = Counter(
    "evalflow_runs_total", "Eval suite runs ingested", ["suite_id", "verdict"]
)
PASS_RATE = Gauge("evalflow_pass_rate", "Most recent pass rate per suite", ["suite_id"])
RUN_LATENCY = Histogram(
    "evalflow_run_latency_ms",
    "Run wall time in ms",
    ["suite_id"],
    buckets=(5_000, 15_000, 30_000, 60_000, 120_000, 180_000, 300_000, float("inf")),
)
CASE_LATENCY = Histogram(
    "evalflow_case_latency_ms", "Per-case latency in ms", ["suite_id"]
)
QUARANTINED_CASES = Gauge(
    "evalflow_quarantined_cases", "Currently quarantined cases per suite", ["suite_id"]
)
COST = Gauge("evalflow_run_cost_usd", "Most recent run cost per suite", ["suite_id"])


def render() -> bytes:
    return generate_latest()


__all__ = [
    "CASE_LATENCY",
    "COST",
    "PASS_RATE",
    "QUARANTINED_CASES",
    "RUN_LATENCY",
    "RUNS_TOTAL",
    "render",
]
