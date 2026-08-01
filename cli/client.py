"""HTTP client for the EvalFlow service."""

from __future__ import annotations

import httpx

from .config import ServiceConfig


class EvalFlowError(RuntimeError):
    pass


class EvalFlowClient:
    def __init__(self, config: ServiceConfig) -> None:
        self.base_url = config.url.rstrip("/")
        self.headers = {}
        if config.api_token:
            self.headers["Authorization"] = f"Bearer {config.api_token}"

    def _post(self, path: str, json: dict) -> dict:
        with httpx.Client(
            base_url=self.base_url, headers=self.headers, timeout=120
        ) as client:
            r = client.post(path, json=json)
            if r.status_code >= 400:
                raise EvalFlowError(f"POST {path} -> {r.status_code}: {r.text[:500]}")
            return r.json()

    def ingest_run(
        self,
        suite_id: str,
        commit_sha: str,
        cases: list[dict],
        pr_number: int | None = None,
        wall_time_ms: int | None = None,
    ) -> int:
        body = self._post(
            "/runs",
            {
                "suite_id": suite_id,
                "commit_sha": commit_sha,
                "pr_number": pr_number,
                "wall_time_ms": wall_time_ms,
                "cases": cases,
            },
        )
        return body["id"]

    def evaluate(self, run_id: int, thresholds: dict) -> dict:
        return self._post("/evaluate", {"run_id": run_id, "thresholds": thresholds})

    def ping(self) -> bool:
        try:
            with httpx.Client(base_url=self.base_url, timeout=5) as client:
                r = client.get("/healthz")
            return r.status_code == 200
        except httpx.HTTPError:
            return False
