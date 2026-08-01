"""Unit tests for flaky-test quarantine (service/quarantine.py)."""

from __future__ import annotations

from service.models import Run
from service.quarantine import quarantined_case_ids, update_flaky_registry


def make_run(suite="s", cases: list[tuple[str, bool]] | None = None) -> Run:
    return Run(
        suite_id=suite,
        commit_sha="abc",
        pass_rate=0.5,
        p95_latency_ms=100,
        cost_usd=1.0,
        case_results=[
            {"case_id": cid, "passed": ok, "latency_ms": 100.0, "cost_usd": 0.01}
            for cid, ok in (cases or [])
        ],
    )


def test_single_failure_not_quarantined(db_session):
    db_session.add(make_run(cases=[("a", False)]))
    db_session.commit()
    q = update_flaky_registry(
        db_session, "s", [{"case_id": "a", "passed": False}], window=5, fail_threshold=2
    )
    assert "a" not in q


def test_quarantined_after_two_failures_in_window(db_session):
    for _ in range(2):
        db_session.add(make_run(cases=[("a", False)]))
    db_session.add(make_run(cases=[("a", True)]))
    db_session.commit()
    q = update_flaky_registry(
        db_session, "s", [{"case_id": "a", "passed": False}], window=5, fail_threshold=2
    )
    assert "a" in q
    assert "a" in quarantined_case_ids(db_session, "s")


def test_not_quarantined_when_failures_are_spread_out(db_session):
    # Two failures but only one within the trailing window of 3 runs.
    db_session.add(make_run(cases=[("a", False)]))
    db_session.add(make_run(cases=[("a", False)]))
    db_session.commit()
    q = update_flaky_registry(
        db_session, "s", [{"case_id": "a", "passed": False}], window=1, fail_threshold=2
    )
    assert "a" not in q


def test_pass_clears_quarantine(db_session):
    db_session.add(make_run(cases=[("a", False)]))
    db_session.add(make_run(cases=[("a", False)]))
    db_session.commit()
    q1 = update_flaky_registry(
        db_session, "s", [{"case_id": "a", "passed": False}], window=5, fail_threshold=2
    )
    assert "a" in q1

    # Enough consecutive passes push the old failures out of the 5-run window.
    for _ in range(4):
        db_session.add(make_run(cases=[("a", True)]))
    db_session.commit()
    q2 = update_flaky_registry(
        db_session, "s", [{"case_id": "a", "passed": True}], window=5, fail_threshold=2
    )
    assert "a" not in q2
    assert "a" not in quarantined_case_ids(db_session, "s")


def test_flaky_case_counts(db_session):
    for _ in range(2):
        db_session.add(make_run(cases=[("a", False)]))
    db_session.commit()
    update_flaky_registry(
        db_session, "s", [{"case_id": "a", "passed": False}], window=5, fail_threshold=2
    )
    row = quarantined_case_ids(db_session, "s")
    assert row == {"a"}
