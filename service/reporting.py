"""PR comment markdown formatting."""

from __future__ import annotations

from .models import Baseline, Run
from .regression import Verdict


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _row(label: str, value: str, delta: str = "") -> str:
    return f"| {label} | {value} | {delta} |"


def build_pr_comment(
    run: Run,
    baseline: Baseline | None,
    verdict: Verdict,
    service_base_url: str = "",
) -> str:
    """Render the PR comment body. `verdict` is the output of regression.classify."""
    v = verdict["verdict"]
    if v == "regression":
        head = "**EvalFlow: regression detected**"
    elif v == "flaky_only":
        head = "**EvalFlow: failures are flaky (quarantined, non-blocking)**"
    else:
        head = "**EvalFlow: no regression**"

    lines = [
        head,
        "",
        "### Summary",
        "",
        "| Metric | This run | vs baseline |",
        "|---|---|---|",
    ]

    if baseline:
        drop = (run.pass_rate - baseline.pass_rate) * 100
        lines.append(_row("Pass rate", _pct(run.pass_rate), f"{drop:+.1f}pp"))
        lat_delta = run.p95_latency_ms - baseline.p95_latency_ms
        lines.append(
            _row("p95 latency", f"{run.p95_latency_ms:.0f}ms", f"{lat_delta:+.0f}ms")
        )
        cost_delta = run.cost_usd - baseline.cost_usd
        lines.append(_row("Cost", f"${run.cost_usd:.4f}", f"${cost_delta:+.4f}"))
    else:
        lines.append(_row("Pass rate", _pct(run.pass_rate), "n/a (no baseline)"))
        lines.append(
            _row("p95 latency", f"{run.p95_latency_ms:.0f}ms", "n/a (no baseline)")
        )
        lines.append(_row("Cost", f"${run.cost_usd:.4f}", "n/a (no baseline)"))

    lines.append("")

    if verdict["flags"]:
        lines.append("### Flags")
        lines.extend(f"- {f}" for f in verdict["flags"])
        lines.append("")

    if verdict["quarantined"]:
        lines.append("### Quarantined (non-blocking)")
        lines.extend(f"- `{cid}`" for cid in verdict["quarantined"])
        lines.append("")

    if run.pr_number:
        lines.append(f"_Run #{run.id} - PR #{run.pr_number} - `{run.commit_sha[:12]}`_")
    else:
        lines.append(f"_Run #{run.id} - `{run.commit_sha[:12]}`_")
    if service_base_url:
        lines.append(f"[View full run]({service_base_url.rstrip('/')}/runs/{run.id})")

    return "\n".join(lines)
