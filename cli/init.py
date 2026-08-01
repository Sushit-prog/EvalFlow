"""`evalflow init` — scaffold evalflow.yml + a starter workflow into a target repo."""

from __future__ import annotations

from pathlib import Path

DEFAULT_CONFIG = """\
# EvalFlow configuration. Thresholds are shipped here (in the target repo),
# not hardcoded in the service.
suite:
  id: my-suite
  # Directory of pytest test files using pytest-llm-sushit assertions.
  test_dir: evals
  # Paths whose changes trigger the eval suite on PRs.
  trigger_paths:
    - prompts/
    - agent_graph/
  # v0.1.0 cost estimate per case (the eval plugin does not emit cost data yet).
  cost_per_case_usd: 0.01

service:
  url: http://localhost:8000
  api_token: ""

regression:
  pass_rate_drop_pp: 3.0
  latency_increase_pct: 20.0
  cost_increase_pct: 20.0

quarantine:
  window: 5
  fail_threshold: 2
"""

DEFAULT_WORKFLOW = """\
name: EvalFlow
on:
  pull_request:
    paths:
      - "prompts/**"
      - "agent_graph/**"

permissions:
  contents: read
  pull-requests: write

jobs:
  evalflow:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      # Replace OWNER with the GitHub account hosting the EvalFlow action.
      - name: Run EvalFlow
        uses: OWNER/evalflow/action@v0.1.0
        with:
          service_url: ${{ secrets.EVALFLOW_SERVICE_URL }}
          api_token: ${{ secrets.EVALFLOW_API_TOKEN }}
          github_token: ${{ secrets.GITHUB_TOKEN }}
"""

SAMPLE_TEST = """\
# Sample eval cases. Real suites import assertions from pytest-llm-sushit,
# e.g. `from pytest_llm_sushit import assert_llm_similar`. These plain tests
# dogfood the EvalFlow pipeline without an LLM.


def test_prompt_includes_answer():
    assert True


def test_prompt_is_concise():
    assert len("short prompt") < 100
"""


def scaffold(target_dir: str | Path) -> list[Path]:
    target = Path(target_dir)
    written: list[Path] = []

    config = target / "evalflow.yml"
    if not config.exists():
        config.write_text(DEFAULT_CONFIG, encoding="utf-8")
        written.append(config)

    wf_dir = target / ".github" / "workflows"
    wf_dir.mkdir(parents=True, exist_ok=True)
    workflow = wf_dir / "evalflow.yml"
    if not workflow.exists():
        workflow.write_text(DEFAULT_WORKFLOW, encoding="utf-8")
        written.append(workflow)

    evals = target / "evals"
    evals.mkdir(exist_ok=True)
    sample = evals / "test_sample.py"
    if not sample.exists():
        sample.write_text(SAMPLE_TEST, encoding="utf-8")
        written.append(sample)

    return written
