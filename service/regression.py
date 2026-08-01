"""Statistical regression classifier (v0.1.0).

Rules (thresholds come from config, never hardcoded):

1. Flag when the adjusted pass rate — computed over *non-quarantined* cases —
   drops more than `pass_rate_drop_pp` percentage points below baseline.
2. Flag when p95 latency or total cost exceed baseline by `*_increase_pct`%.
3. If every failing case is already quarantined, the verdict is `flaky_only`
   (reported, but does not hard-block).
"""

from __future__ import annotations

import math
from typing import TypedDict

from .models import Baseline
from .schemas import RegressionThresholds


class Verdict(TypedDict):
    verdict: str  # "pass" | "regression" | "flaky_only"
    flags: list[str]
    quarantined: list[str]
    adjusted_pass_rate: float | None
    baseline_pass_rate: float | None


def p95(values: list[float]) -> float:
    """Nearest-rank 95th percentile."""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = math.ceil(0.95 * len(ordered)) - 1
    return ordered[max(idx, 0)]


def summarize(case_results: list[dict]) -> dict:
    """Aggregate per-case records into pass_rate / p95 latency / cost."""
    total = len(case_results)
    passed = sum(1 for c in case_results if c["passed"])
    latencies = [float(c.get("latency_ms", 0.0)) for c in case_results]
    cost = sum(float(c.get("cost_usd", 0.0)) for c in case_results)
    return {
        "pass_rate": passed / total if total else 0.0,
        "p95_latency_ms": p95(latencies),
        "cost_usd": cost,
        "total": total,
        "passed": passed,
    }


def classify(
    case_results: list[dict],
    baseline: Baseline | None,
    quarantined_ids: set[str],
    thresholds: RegressionThresholds | None = None,
) -> Verdict:
    """Compare a run against baseline + flaky registry and produce a verdict.

    Returns a Verdict with verdict, flags, quarantined, and adjusted metrics.
    """
    thresholds = thresholds or RegressionThresholds()
    quarantined_ids = set(quarantined_ids or set())

    total = len(case_results)
    non_q = [c for c in case_results if c["case_id"] not in quarantined_ids]
    total_non_q = len(non_q)
    passed_non_q = sum(1 for c in non_q if c["passed"])
    adjusted_pass_rate = passed_non_q / total_non_q if total_non_q else 0.0

    summary = summarize(case_results)
    flags: list[str] = []

    if baseline is not None:
        drop_pp = (baseline.pass_rate - adjusted_pass_rate) * 100.0
        if drop_pp > thresholds.pass_rate_drop_pp:
            flags.append(
                f"Pass rate {adjusted_pass_rate * 100:.1f}% is {drop_pp:.1f}pp "
                f"below baseline {baseline.pass_rate * 100:.1f}% "
                f"(threshold {thresholds.pass_rate_drop_pp}pp)."
            )
        if summary["p95_latency_ms"] > baseline.p95_latency_ms * (
            1 + thresholds.latency_increase_pct / 100.0
        ):
            flags.append(
                f"p95 latency {summary['p95_latency_ms']:.0f}ms exceeds baseline "
                f"{baseline.p95_latency_ms:.0f}ms by more than "
                f"{thresholds.latency_increase_pct}%."
            )
        if summary["cost_usd"] > baseline.cost_usd * (
            1 + thresholds.cost_increase_pct / 100.0
        ):
            flags.append(
                f"Cost ${summary['cost_usd']:.4f} exceeds baseline "
                f"${baseline.cost_usd:.4f} by more than {thresholds.cost_increase_pct}%."
            )
    else:
        if total and passed_non_q < total_non_q:
            flags.append("No baseline recorded for this suite; reporting raw failures.")

    failing_ids = [c["case_id"] for c in case_results if not c["passed"]]
    all_failures_quarantined = bool(failing_ids) and all(
        cid in quarantined_ids for cid in failing_ids
    )
    quarantined_list = sorted({cid for cid in failing_ids if cid in quarantined_ids})

    # A pass-rate drop is "attributable to the flaky registry" when every failing
    # case is quarantined; such a flag does not block. Latency/cost/no-baseline
    # flags always block.
    blocking = [
        f for f in flags if not (f.startswith("Pass rate") and all_failures_quarantined)
    ]
    if blocking:
        verdict = "regression"
    elif flags:
        verdict = "flaky_only"
    elif failing_ids and all_failures_quarantined:
        verdict = "flaky_only"
    else:
        verdict = "pass"

    return {
        "verdict": verdict,
        "flags": flags,
        "quarantined": quarantined_list,
        "adjusted_pass_rate": adjusted_pass_rate,
        "baseline_pass_rate": baseline.pass_rate if baseline else None,
    }
