"""Flaky-test detection + quarantine.

A case is marked quarantined when it has failed `quarantine_fail_threshold`
times (default 2) across the last `quarantine_window` runs (default 5) of its
suite. Quarantined cases still appear in the PR comment, but no longer
hard-block the build.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import FlakyCase, Run


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _case_outcome_map(run: Run) -> dict[str, bool]:
    return {c["case_id"]: c["passed"] for c in run.case_results or []}


def update_flaky_registry(
    db: Session,
    suite_id: str,
    case_results: list[dict],
    window: int = 5,
    fail_threshold: int = 2,
) -> set[str]:
    """Refresh FlakyCase rows for the cases in `case_results` against the last
    `window` runs of the suite. Returns the set of case_ids quarantined."""
    recent = (
        db.execute(
            select(Run)
            .where(Run.suite_id == suite_id)
            .order_by(Run.created_at.desc(), Run.id.desc())
            .limit(window)
        )
        .scalars()
        .all()
    )
    histories: list[dict[str, bool]] = [_case_outcome_map(run) for run in recent]

    quarantined: set[str] = set()
    for case in case_results:
        case_id = case["case_id"]
        outcomes = [h.get(case_id) for h in histories if case_id in h]
        if not outcomes:
            continue
        fail_count = sum(1 for ok in outcomes if not ok)
        pass_count = len(outcomes) - fail_count
        is_flaky = fail_count >= fail_threshold

        row = db.execute(
            select(FlakyCase).where(
                FlakyCase.suite_id == suite_id,
                FlakyCase.case_id == case_id,
            )
        ).scalar_one_or_none()
        if row is None:
            row = FlakyCase(
                suite_id=suite_id,
                case_id=case_id,
                fail_count=fail_count,
                pass_count=pass_count,
                last_seen=_now(),
                quarantined=is_flaky,
            )
            db.add(row)
        else:
            row.fail_count = fail_count
            row.pass_count = pass_count
            row.last_seen = _now()
            row.quarantined = is_flaky
        if is_flaky:
            quarantined.add(case_id)
    db.commit()
    return quarantined


def quarantined_case_ids(db: Session, suite_id: str) -> set[str]:
    rows = (
        db.execute(
            select(FlakyCase).where(
                FlakyCase.suite_id == suite_id,
                FlakyCase.quarantined.is_(True),
            )
        )
        .scalars()
        .all()
    )
    return {r.case_id for r in rows}
