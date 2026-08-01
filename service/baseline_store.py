"""Baseline store CRUD + diff helpers."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Baseline, Run


def get_current_baseline(db: Session, suite_id: str) -> Baseline | None:
    """Most recent baseline for a suite (baselines update only on merge to main)."""
    return (
        db.execute(
            select(Baseline)
            .where(Baseline.suite_id == suite_id)
            .order_by(Baseline.created_at.desc(), Baseline.id.desc())
        )
        .scalars()
        .first()
    )


def list_baselines(db: Session, suite_id: str | None = None) -> list[Baseline]:
    q = select(Baseline).order_by(Baseline.created_at.desc())
    if suite_id:
        q = q.where(Baseline.suite_id == suite_id)
    return list(db.execute(q).scalars().all())


def create_baseline(
    db: Session,
    suite_id: str,
    commit_sha: str,
    pass_rate: float,
    p95_latency_ms: float,
    cost_usd: float,
) -> Baseline:
    baseline = Baseline(
        suite_id=suite_id,
        commit_sha=commit_sha,
        pass_rate=pass_rate,
        p95_latency_ms=p95_latency_ms,
        cost_usd=cost_usd,
    )
    db.add(baseline)
    db.commit()
    db.refresh(baseline)
    return baseline


def promote_run_to_baseline(db: Session, run: Run) -> Baseline:
    """Promote a merged run to the current baseline for its suite."""
    return create_baseline(
        db,
        suite_id=run.suite_id,
        commit_sha=run.commit_sha,
        pass_rate=run.pass_rate,
        p95_latency_ms=run.p95_latency_ms,
        cost_usd=run.cost_usd,
    )
