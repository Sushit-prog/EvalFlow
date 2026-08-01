"""Local result formatting (`evalflow report`).

The authoritative PR comment is produced by the service's /evaluate endpoint
(service.reporting). This module renders a simple local summary for
`evalflow run` / `evalflow report` when no service is reachable.
"""

from __future__ import annotations

from service.regression import summarize

HEADERS = ("| Case | Result | Latency | Cost |", "|---|---|---|---|")


def render_summary(
    suite_id: str,
    commit_sha: str,
    cases: list[dict],
    wall_time_ms: int | None = None,
    verdict: dict | None = None,
) -> str:
    s = summarize(cases)
    lines = [
        f"# EvalFlow run - {suite_id}",
        "",
        f"Commit `{commit_sha}` - {s['total']} cases - wall {wall_time_ms or 0}ms",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Pass rate | {s['pass_rate'] * 100:.1f}% |",
        f"| p95 latency | {s['p95_latency_ms']:.0f}ms |",
        f"| Cost | ${s['cost_usd']:.4f} |",
        "",
    ]
    if verdict:
        lines.append(f"**Verdict: {verdict['verdict']}**")
        for flag in verdict.get("flags", []):
            lines.append(f"- {flag}")
        lines.append("")
    lines += [HEADERS[0], HEADERS[1]]
    for c in sorted(cases, key=lambda x: x["case_id"]):
        res = "PASS" if c["passed"] else "FAIL"
        lines.append(
            f"| `{c['case_id']}` | {res} | {c['latency_ms']:.0f}ms | "
            f"${c['cost_usd']:.4f} |"
        )
    return "\n".join(lines)
