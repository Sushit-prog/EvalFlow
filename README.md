# EvalFlow

**CI for prompts.** A GitHub Action + backend service that runs eval suites on
every PR touching a prompt or agent graph, diffs results against a stored
baseline, and blocks merge on regression — the same way a test suite does for
code.

## How it works

1. A PR touches a prompt/agent file → the **EvalFlow GitHub Action** runs the
   suite: `evalflow run` wraps `pytest --junitxml` (your test files import
   `pytest-llm-sushit` assertions — EvalFlow never reimplements eval logic).
2. Per-case pass/fail, p95 latency, and cost are posted to the **EvalFlow
   service** (`POST /runs`).
3. The service compares the run against the suite's current **baseline**
   (`POST /evaluate`) using a statistical, non-ML regression classifier.
4. The Action posts a **PR comment** with a pass/fail table + diff vs baseline,
   and fails the check only on a *non-quarantined* regression.
5. Cases that fail intermittently (2 failures in the last 5 runs, by default)
   are **auto-quarantined**: still reported, but no longer blocking.

Baselines update only on merge to main (`POST /runs/{id}/promote`), not on
every PR run.

## Quick start

```bash
uv sync                      # install deps
docker compose up -d         # service + Postgres + Prometheus
evalflow init                # scaffold evalflow.yml + workflow + sample suite
evalflow run                 # run the suite locally, post + evaluate
```

### Without Docker

The service also runs on SQLite for local dev:

```bash
export EVALFLOW_DATABASE_URL=sqlite:///./evalflow.db
alembic upgrade head
uvicorn service.main:app --port 8000
```

### On a PR

1. Add an `evalflow.yml` to your repo (see `docs/config.md`).
2. Add a workflow that calls the action (see `docs/architecture.md`):

```yaml
- uses: OWNER/evalflow/action@v0.1.0
  with:
    service_url: ${{ secrets.EVALFLOW_SERVICE_URL }}
    api_token:   ${{ secrets.EVALFLOW_API_TOKEN }}
    github_token: ${{ secrets.GITHUB_TOKEN }}
```

3. Set the `EVALFLOW_SERVICE_URL` / `EVALFLOW_API_TOKEN` secrets, or run the
   service yourself.

## CLI

| Command | Purpose |
|---|---|
| `evalflow init` | Scaffold `evalflow.yml`, a starter workflow, and a sample suite. |
| `evalflow run` | Run the suite (wraps pytest), post to the service, evaluate, emit PR comment. Use `--no-post` locally; `--block-on-regression` returns exit 1 on regression. |
| `evalflow report` | Render a saved verdict JSON as markdown. |

Exit codes for `evalflow run`: `0` pass, `1` regression (with
`--block-on-regression`), `2` service unreachable/error.

## Regression classifier (v0.1.0)

Statistical, not ML. Thresholds come from `evalflow.yml`, never hardcoded:

- **Pass rate** drops more than `pass_rate_drop_pp` (default 3pp) below
  baseline — measured over *non-quarantined* cases.
- **p95 latency** or **cost** exceed baseline by more than
  `latency_increase_pct` / `cost_increase_pct` (default 20%).
- A drop fully attributable to already-quarantined cases is reported as
  **flaky_only** — non-blocking.

## Success metrics (spec §8)

| Metric | Target | Test |
|---|---|---|
| Regression detection (seeded synthetic) | >= 90% | `tests/acceptance/test_regression_detection.py` |
| False-positive block rate | < 5% | `tests/acceptance/test_false_positives.py` |
| CI overhead, p95, 50-case suite | < 3 min | runner is synchronous per-PR; no job queue |

## Layout

```
action/       GitHub Action (composite) + entrypoint
cli/          `evalflow` CLI (init / run / report)
service/      FastAPI backend (baselines, classifier, quarantine, metrics, plugins)
alembic/      migrations
examples/     dogfood suite for this repo
docs/         config, architecture, plugins
```

## Development

```bash
uv sync --extra dev
uv run pytest
bash scripts/smoke.sh    # local end-to-end: service + CLI + regression
```

See `docs/architecture.md` for the data model, `docs/config.md` for all
configuration, and `docs/plugins.md` for the SchemaGuard/TraceWire extension
points.
