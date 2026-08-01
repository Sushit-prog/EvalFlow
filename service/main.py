"""EvalFlow FastAPI service.

Endpoints:
- POST /runs            ingest a run (case_results -> aggregates)
- GET  /runs            list runs (filter: suite_id, pr_number)
- GET  /runs/{id}       fetch a run
- POST /runs/{id}/promote   promote a merged run to baseline
- GET  /baselines/{suite_id}    current baseline for a suite
- POST /baselines       seed a baseline manually
- GET  /flaky           flaky-case registry (filter: suite_id)
- POST /evaluate        regression classifier + PR comment
- GET  /healthz         liveness
- GET  /metrics         Prometheus metrics
"""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import metrics, quarantine, regression
from .baseline_store import (
    create_baseline,
    get_current_baseline,
    promote_run_to_baseline,
)
from .config import settings
from .db import get_db
from .models import Baseline, FlakyCase, Run
from .reporting import build_pr_comment
from .schemas import (
    BaselineCreate,
    BaselineOut,
    EvaluateRequest,
    FlakyCaseOut,
    RunCreate,
    RunOut,
    VerdictOut,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("evalflow")

app = FastAPI(title="EvalFlow", version="0.1.0")

DbSession = Annotated[Session, Depends(get_db)]


def require_auth(authorization: Annotated[str | None, Header()] = None) -> None:
    """Optional bearer-token auth for write endpoints."""
    if not settings.api_token:
        return
    expected = f"Bearer {settings.api_token}"
    if authorization != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API token"
        )


Auth = Depends(require_auth)


# ---------------------------------------------------------------- runs


@app.post("/runs", response_model=RunOut, dependencies=[Auth], status_code=201)
def ingest_run(payload: RunCreate, db: DbSession) -> Run:
    summary = regression.summarize([c.model_dump() for c in payload.cases])
    run = Run(
        suite_id=payload.suite_id,
        pr_number=payload.pr_number,
        commit_sha=payload.commit_sha,
        wall_time_ms=payload.wall_time_ms,
        pass_rate=summary["pass_rate"],
        p95_latency_ms=summary["p95_latency_ms"],
        cost_usd=summary["cost_usd"],
        case_results=[c.model_dump() for c in payload.cases],
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    for c in payload.cases:
        metrics.CASE_LATENCY.labels(suite_id=payload.suite_id).observe(c.latency_ms)
    logger.info("ingested run %s for suite %s", run.id, run.suite_id)
    return run


@app.get("/runs", response_model=list[RunOut])
def list_runs(
    db: DbSession,
    suite_id: str | None = None,
    pr_number: int | None = None,
    limit: int = 50,
) -> list[Run]:
    q = select(Run).order_by(Run.created_at.desc(), Run.id.desc()).limit(limit)
    if suite_id:
        q = q.where(Run.suite_id == suite_id)
    if pr_number is not None:
        q = q.where(Run.pr_number == pr_number)
    return list(db.execute(q).scalars().all())


@app.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: int, db: DbSession) -> Run:
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run


@app.post("/runs/{run_id}/promote", response_model=BaselineOut, dependencies=[Auth])
def promote(run_id: int, db: DbSession):
    run = db.get(Run, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    baseline = promote_run_to_baseline(db, run)
    return baseline


# ------------------------------------------------------------- baselines


@app.get("/baselines/{suite_id}", response_model=BaselineOut | None)
def current_baseline(suite_id: str, db: DbSession):
    return get_current_baseline(db, suite_id)


@app.post(
    "/baselines", response_model=BaselineOut, dependencies=[Auth], status_code=201
)
def seed_baseline(payload: BaselineCreate, db: DbSession) -> Baseline:
    return create_baseline(
        db,
        suite_id=payload.suite_id,
        commit_sha=payload.commit_sha,
        pass_rate=payload.pass_rate,
        p95_latency_ms=payload.p95_latency_ms,
        cost_usd=payload.cost_usd,
    )


# ----------------------------------------------------------------- flaky


@app.get("/flaky", response_model=list[FlakyCaseOut])
def list_flaky(db: DbSession, suite_id: str | None = None) -> list[FlakyCase]:
    q = select(FlakyCase).order_by(FlakyCase.last_seen.desc())
    if suite_id:
        q = q.where(FlakyCase.suite_id == suite_id)
    return list(db.execute(q).scalars().all())


# -------------------------------------------------------------- evaluate


@app.post("/evaluate", response_model=VerdictOut, dependencies=[Auth])
def evaluate(payload: EvaluateRequest, db: DbSession) -> VerdictOut:
    run = db.get(Run, payload.run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")

    case_results = list(run.case_results or [])
    quarantine.update_flaky_registry(
        db,
        suite_id=run.suite_id,
        case_results=case_results,
        window=payload.thresholds.quarantine_window,
        fail_threshold=payload.thresholds.quarantine_fail_threshold,
    )
    quarantined_ids = quarantine.quarantined_case_ids(db, run.suite_id)
    baseline = get_current_baseline(db, run.suite_id)
    verdict = regression.classify(
        case_results, baseline, quarantined_ids, payload.thresholds
    )

    comment = build_pr_comment(run, baseline, verdict, settings.service_base_url)

    metrics.RUNS_TOTAL.labels(suite_id=run.suite_id, verdict=verdict["verdict"]).inc()
    metrics.PASS_RATE.labels(suite_id=run.suite_id).set(run.pass_rate)
    metrics.COST.labels(suite_id=run.suite_id).set(run.cost_usd)
    metrics.QUARANTINED_CASES.labels(suite_id=run.suite_id).set(len(quarantined_ids))
    if run.wall_time_ms:
        metrics.RUN_LATENCY.labels(suite_id=run.suite_id).observe(run.wall_time_ms)

    return VerdictOut(
        verdict=verdict["verdict"],
        flags=verdict["flags"],
        quarantined=verdict["quarantined"],
        adjusted_pass_rate=verdict["adjusted_pass_rate"],
        baseline_pass_rate=verdict["baseline_pass_rate"],
        comment=comment,
    )


# ------------------------------------------------------------- infra


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/metrics")
def metrics_endpoint():
    return __import__("fastapi.responses", fromlist=["Response"]).Response(
        content=metrics.render(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
