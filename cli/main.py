"""EvalFlow CLI entrypoint.

Commands:
  evalflow init     scaffold evalflow.yml + starter workflow into a repo
  evalflow run      run the eval suite (wraps pytest --junitxml), post to the
                    service, evaluate against baseline, emit PR comment
  evalflow report   render a saved verdict/comment file as markdown
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

import typer

from .client import EvalFlowClient
from .config import load_config
from .report import render_summary
from .runner import PytestRunner

app = typer.Typer(add_completion=False, no_args_is_help=True)


def _git_head() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:
        return "unknown"


def _apply_env_overrides(cfg):
    if os.getenv("EVALFLOW_SERVICE_URL"):
        cfg.service.url = os.getenv("EVALFLOW_SERVICE_URL", "")
    if os.getenv("EVALFLOW_API_TOKEN"):
        cfg.service.api_token = os.getenv("EVALFLOW_API_TOKEN", "")
    return cfg


@app.command()
def init(target: str = typer.Option(".", help="Directory to scaffold into")) -> None:
    """Scaffold evalflow.yml, a starter workflow, and a sample suite."""
    from .init import scaffold

    written = scaffold(target)
    if not written:
        typer.echo("Nothing to do - files already exist.")
        return
    for path in written:
        typer.echo(f"created {path}")
    typer.echo(
        "\nNext steps:\n"
        "  1. Edit evalflow.yml (suite id, test dir, thresholds).\n"
        "  2. Start the service:  docker compose up -d\n"
        "  3. Try it locally:     evalflow run\n"
        "  4. Set EVALFLOW_SERVICE_URL / EVALFLOW_API_TOKEN secrets and open a PR."
    )


@app.command()
def run(
    config: str = typer.Option("evalflow.yml", help="Path to evalflow.yml"),
    no_post: bool = typer.Option(
        False, "--no-post", help="Run the suite only; do not contact the service."
    ),
    block_on_regression: bool = typer.Option(
        False, "--block-on-regression", help="Exit non-zero when a regression is found."
    ),
    comment_out: str = typer.Option(
        "", "--comment-out", help="Write PR comment markdown here."
    ),
    json_out: str = typer.Option("", "--json-out", help="Write verdict JSON here."),
    pr_number: int | None = typer.Option(
        None, "--pr-number", help="PR number for this run."
    ),
    commit_sha: str = typer.Option(
        "", "--commit-sha", help="Commit SHA (default: git HEAD)."
    ),
) -> None:
    """Run the eval suite and post results to the EvalFlow service."""
    cfg = _apply_env_overrides(load_config(config))
    base_dir = str(Path(config).resolve().parent) if Path(config).exists() else None

    pr_env = os.getenv("EVALFLOW_PR_NUMBER")
    if pr_number is None and pr_env:
        pr_number = int(pr_env)
    if os.getenv("EVALFLOW_BLOCK_ON", "").lower() in ("1", "true", "yes"):
        block_on_regression = True
    sha = commit_sha or _git_head()

    runner = PytestRunner(
        test_dir=cfg.suite.test_dir,
        cost_per_case_usd=cfg.suite.cost_per_case_usd,
        extra_args=cfg.suite.extra_pytest_args,
        cwd=base_dir,
    )
    typer.echo(f"Running eval suite '{cfg.suite.id}' in {cfg.suite.test_dir} ...")
    cases, wall_time_ms = runner.run()
    typer.echo(f"Done: {len(cases)} cases in {wall_time_ms}ms")

    if no_post:
        typer.echo("")
        typer.echo(render_summary(cfg.suite.id, sha, cases, wall_time_ms))
        raise typer.Exit(0)

    client = EvalFlowClient(cfg.service)
    if not client.ping():
        msg = f"EvalFlow service unreachable at {cfg.service.url}"
        if comment_out or json_out:
            typer.echo(
                f"error: {msg} (comment/json requested but service down)", err=True
            )
            raise typer.Exit(2)
        typer.echo(f"warning: {msg} - skipping post.", err=True)
        typer.echo("")
        typer.echo(render_summary(cfg.suite.id, sha, cases, wall_time_ms))
        raise typer.Exit(0)

    run_id = client.ingest_run(
        suite_id=cfg.suite.id,
        commit_sha=sha,
        cases=cases,
        pr_number=pr_number,
        wall_time_ms=wall_time_ms,
    )
    verdict = client.evaluate(run_id, cfg.thresholds().model_dump())

    if comment_out:
        Path(comment_out).write_text(verdict["comment"], encoding="utf-8")
    if json_out:
        Path(json_out).write_text(json.dumps(verdict, indent=2), encoding="utf-8")

    typer.echo(f"Run #{run_id} recorded. Verdict: {verdict['verdict']}")
    typer.echo("")
    typer.echo(verdict["comment"])

    if verdict["verdict"] == "regression" and block_on_regression:
        raise typer.Exit(1)


@app.command()
def report(
    path: str = typer.Argument(..., help="Verdict JSON written by `evalflow run`"),
) -> None:
    """Render a saved verdict JSON as markdown."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    typer.echo(data.get("comment", json.dumps(data, indent=2)))


def main() -> None:
    app()


if __name__ == "__main__":
    main()
