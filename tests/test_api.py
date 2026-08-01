"""End-to-end API tests via FastAPI TestClient (in-memory SQLite)."""

from __future__ import annotations

import pytest

import service.config


def make_payload(suite="s", cases=None, commit="abc123", pr=7, wall_time_ms=1500):
    return {
        "suite_id": suite,
        "commit_sha": commit,
        "pr_number": pr,
        "wall_time_ms": wall_time_ms,
        "cases": cases
        or [
            {
                "case_id": f"case_{i}",
                "passed": True,
                "latency_ms": 100.0,
                "cost_usd": 0.01,
            }
            for i in range(4)
        ],
    }


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_metrics_exposed(client):
    r = client.get("/metrics")
    assert r.status_code == 200
    assert b"evalflow_runs_total" in r.content


def test_ingest_run_computes_aggregates(client):
    r = client.post(
        "/runs",
        json=make_payload(
            cases=[
                {"case_id": "a", "passed": True, "latency_ms": 100.0, "cost_usd": 0.01},
                {"case_id": "b", "passed": True, "latency_ms": 200.0, "cost_usd": 0.01},
                {
                    "case_id": "c",
                    "passed": False,
                    "latency_ms": 300.0,
                    "cost_usd": 0.01,
                },
            ]
        ),
    )
    assert r.status_code == 201
    body = r.json()
    assert body["pass_rate"] == pytest.approx(2 / 3)
    assert body["p95_latency_ms"] == 300.0
    assert body["cost_usd"] == pytest.approx(0.03)
    assert body["wall_time_ms"] == 1500
    assert body["pr_number"] == 7


def test_get_run(client):
    created = client.post("/runs", json=make_payload()).json()
    r = client.get(f"/runs/{created['id']}")
    assert r.status_code == 200
    assert r.json()["id"] == created["id"]
    assert client.get("/runs/9999").status_code == 404


def test_list_runs_filter(client):
    client.post("/runs", json=make_payload(pr=1))
    client.post("/runs", json=make_payload(pr=2))
    r = client.get("/runs", params={"pr_number": 1})
    assert len(r.json()) == 1
    assert r.json()[0]["pr_number"] == 1


def test_baseline_crud_and_promote(client):
    r = client.post(
        "/baselines",
        json={
            "suite_id": "s",
            "commit_sha": "abc",
            "pass_rate": 0.9,
            "p95_latency_ms": 500.0,
            "cost_usd": 1.0,
        },
    )
    assert r.status_code == 201
    assert client.get("/baselines/s").json()["pass_rate"] == 0.9
    assert client.get("/baselines/other").json() is None

    run = client.post("/runs", json=make_payload()).json()
    p = client.post(f"/runs/{run['id']}/promote")
    assert p.status_code == 200
    assert p.json()["suite_id"] == "s"


def test_evaluate_verdict_pass(client):
    client.post(
        "/baselines",
        json={
            "suite_id": "s",
            "commit_sha": "abc",
            "pass_rate": 1.0,
            "p95_latency_ms": 500.0,
            "cost_usd": 1.0,
        },
    )
    run = client.post("/runs", json=make_payload()).json()
    r = client.post("/evaluate", json={"run_id": run["id"]})
    assert r.status_code == 200
    body = r.json()
    assert body["verdict"] == "pass"
    assert "no regression" in body["comment"]
    assert "### Summary" in body["comment"]


def test_evaluate_verdict_regression(client):
    client.post(
        "/baselines",
        json={
            "suite_id": "s",
            "commit_sha": "abc",
            "pass_rate": 1.0,
            "p95_latency_ms": 500.0,
            "cost_usd": 1.0,
        },
    )
    run = client.post(
        "/runs",
        json=make_payload(
            cases=[
                {
                    "case_id": "a",
                    "passed": False,
                    "latency_ms": 100.0,
                    "cost_usd": 0.01,
                },
                {
                    "case_id": "b",
                    "passed": False,
                    "latency_ms": 100.0,
                    "cost_usd": 0.01,
                },
                {"case_id": "c", "passed": True, "latency_ms": 100.0, "cost_usd": 0.01},
            ]
        ),
    ).json()
    r = client.post("/evaluate", json={"run_id": run["id"]})
    body = r.json()
    assert body["verdict"] == "regression"
    assert "regression detected" in body["comment"]


def test_auth_enforced_when_token_set(client, monkeypatch):
    monkeypatch.setattr(service.config.settings, "api_token", "secret")
    r = client.post("/runs", json=make_payload())
    assert r.status_code == 401
    r = client.post(
        "/runs", json=make_payload(), headers={"Authorization": "Bearer secret"}
    )
    assert r.status_code == 201
    # Read endpoints stay open.
    assert client.get("/healthz").status_code == 200


def test_flaky_endpoint(client):
    assert client.get("/flaky").json() == []
    client.post(
        "/runs",
        json=make_payload(
            cases=[
                {"case_id": "f", "passed": False, "latency_ms": 10.0, "cost_usd": 0.01},
            ]
        ),
    )
    client.post(
        "/runs",
        json=make_payload(
            cases=[
                {"case_id": "f", "passed": False, "latency_ms": 10.0, "cost_usd": 0.01},
            ]
        ),
    )
    run = client.post(
        "/runs",
        json=make_payload(
            cases=[
                {"case_id": "f", "passed": False, "latency_ms": 10.0, "cost_usd": 0.01},
            ]
        ),
    ).json()
    client.post("/evaluate", json={"run_id": run["id"]})
    flaky = client.get("/flaky", params={"suite_id": "s"}).json()
    assert any(row["case_id"] == "f" and row["quarantined"] for row in flaky)
