"""Suite runners.

The real runner wraps `pytest --junitxml` — the eval suite's test files import
`pytest-llm-sushit` assertions directly, so EvalFlow never reimplements eval
logic; it just parses the structured output and measures latency via test time.

A FakeRunner is provided for tests and the dogfood example (no LLM cost).
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from abc import ABC, abstractmethod
from pathlib import Path

from .parsers import parse_junit


class Runner(ABC):
    """Executes an eval suite and returns (per-case records, wall_time_ms)."""

    @abstractmethod
    def run(self) -> tuple[list[dict], int]: ...


class PytestRunner(Runner):
    def __init__(
        self,
        test_dir: str = "evals",
        cost_per_case_usd: float = 0.0,
        extra_args: list[str] | None = None,
        cwd: str | Path | None = None,
    ) -> None:
        self.test_dir = test_dir
        self.cost_per_case_usd = cost_per_case_usd
        self.extra_args = extra_args or []
        self.cwd = str(cwd) if cwd else None

    def run(self) -> tuple[list[dict], int]:
        with tempfile.TemporaryDirectory() as tmp:
            junit = Path(tmp) / "junit.xml"
            cmd = [
                sys.executable,
                "-m",
                "pytest",
                self.test_dir,
                "--junitxml",
                str(junit),
                "-q",
                *self.extra_args,
            ]
            started = time.perf_counter()
            result = subprocess.run(cmd, capture_output=True, text=True, cwd=self.cwd)
            wall_time_ms = int((time.perf_counter() - started) * 1000)
            if result.returncode not in (0, 1):
                raise RuntimeError(
                    f"pytest failed to run (exit {result.returncode}):\n{result.stderr[-2000:]}"
                )
            cases = parse_junit(junit)
            for c in cases:
                c["cost_usd"] = self.cost_per_case_usd
            return cases, wall_time_ms


class FakeRunner(Runner):
    """Deterministic runner for tests / examples. Each spec is (case_id, passed)."""

    def __init__(
        self,
        spec: list[tuple[str, bool]],
        latency_ms: float = 100.0,
        cost_usd: float = 0.01,
        wall_time_ms: int = 1500,
    ) -> None:
        self.spec = spec
        self.latency_ms = latency_ms
        self.cost_usd = cost_usd
        self.wall_time_ms = wall_time_ms

    def run(self) -> tuple[list[dict], int]:
        return (
            [
                {
                    "case_id": case_id,
                    "passed": passed,
                    "latency_ms": self.latency_ms,
                    "cost_usd": self.cost_usd,
                    "output": None,
                }
                for case_id, passed in self.spec
            ],
            self.wall_time_ms,
        )
