# Architecture

```
┌─────────────────┐        ┌──────────────────────┐
│ GitHub Action    │──────▶│ EvalFlow Service       │
│ (thin client)    │       │ (FastAPI)              │
│ - checkout PR    │       │  - run ingest          │
│ - evalflow run   │       │  - baseline store      │
│ - post comment   │◀──────│  - regression classifier│
└─────────────────┘        │  - flaky quarantine    │
                            │  - PR comment formatter│
                            └──────────┬─────────────┘
                                       │
                            ┌──────────▼─────────────┐
                            │ Postgres                │
                            │ - baselines             │
                            │ - runs / case_results   │
                            │ - flaky_cases           │
                            └─────────────────────────┘
                            ┌─────────────────────────┐
                            │ Prometheus /metrics      │
                            │ (Grafana dashboard later)│
                            └─────────────────────────┘
```

## Data model

Three tables (migrations in `alembic/versions/0001_initial.py`):

- **baselines** — `suite_id`, `commit_sha`, `pass_rate`, `p95_latency_ms`,
  `cost_usd`, `created_at`. Updated only on merge to main (promote).
- **runs** — `id`, `suite_id`, `pr_number`, `commit_sha`, aggregates, plus
  `case_results` (JSONB list of `{case_id, passed, latency_ms, cost_usd,
  output}`) and `wall_time_ms`.
- **flaky_cases** — `suite_id`, `case_id`, `fail_count`, `pass_count`,
  `last_seen`, `quarantined`. Re-derived from the last `window` runs on each
  evaluate.

## Service endpoints

| Endpoint | Purpose |
|---|---|
| `POST /runs` | Ingest a run; aggregates computed server-side. |
| `GET /runs` · `GET /runs/{id}` | Run history. |
| `POST /runs/{id}/promote` | Promote a merged run to the suite baseline. |
| `GET /baselines/{suite_id}` | Current baseline. |
| `POST /baselines` | Seed a baseline manually. |
| `GET /flaky` | Flaky-case registry. |
| `POST /evaluate` | Run quarantine update + classifier; returns verdict + PR comment. |
| `GET /healthz` · `GET /metrics` | Liveness / Prometheus. |

Write endpoints are protected by an optional bearer token
(`EVALFLOW_API_TOKEN`).

## Evaluation flow

`evalflow run` (CLI) → `POST /runs` → `POST /evaluate`:

1. Quarantine is refreshed from the last `window` runs.
2. The classifier computes the adjusted pass rate over non-quarantined cases
   and diffs it (plus p95/cost) against the current baseline.
3. Verdict: `pass` | `regression` | `flaky_only`. The action fails the check
   only on `regression`.

## GitHub Action

`action/action.yml` is a **composite** action. It checks out the PR, installs
EvalFlow, runs `action/entrypoint.sh`, posts the PR comment via
`actions/github-script`, and enforces the verdict in a final step. Inputs:
`config`, `service_url`, `api_token`, `install_command`, `github_token`,
`fail_on_regression`.

The dogfooding workflow in `.github/workflows/evalflow.yml` uses `./action` on
this repo's own PRs.

## Prometheus metrics

Exposed on `/metrics`:

- `evalflow_runs_total{suite_id,verdict}`
- `evalflow_pass_rate{suite_id}`, `evalflow_run_cost_usd{suite_id}`
- `evalflow_run_latency_ms{suite_id}` (histogram),
  `evalflow_case_latency_ms{suite_id}` (histogram)
- `evalflow_quarantined_cases{suite_id}`

Grafana dashboarding is deferred (v0.1.1) — reuse LLMGate's existing dashboard.

## Constraints

- **No Redis / Celery / Kafka** — the runner is synchronous per PR (spec §7).
- Postgres in `docker-compose.yml`; unit tests run on in-memory SQLite via the
  same code path.
