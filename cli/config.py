"""evalflow.yml config loading.

Defaults mirror the spec: 3pp pass-rate drop, 20% latency/cost increase,
quarantine window of 5 runs with a 2-failure threshold. These live in the
*target* repo's evalflow.yml, never hardcoded in the service.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from service.schemas import RegressionThresholds


@dataclass
class SuiteConfig:
    id: str = "default"
    test_dir: str = "evals"
    trigger_paths: list[str] = field(
        default_factory=lambda: ["prompts/", "agent_graph/"]
    )
    # v0.1.0 cost estimate per case; the eval plugin does not emit cost data yet.
    cost_per_case_usd: float = 0.01
    extra_pytest_args: list[str] = field(default_factory=list)


@dataclass
class ServiceConfig:
    url: str = "http://localhost:8000"
    api_token: str = ""


@dataclass
class RegressionConfig:
    pass_rate_drop_pp: float = 3.0
    latency_increase_pct: float = 20.0
    cost_increase_pct: float = 20.0


@dataclass
class QuarantineConfig:
    window: int = 5
    fail_threshold: int = 2


@dataclass
class Config:
    suite: SuiteConfig = field(default_factory=SuiteConfig)
    service: ServiceConfig = field(default_factory=ServiceConfig)
    regression: RegressionConfig = field(default_factory=RegressionConfig)
    quarantine: QuarantineConfig = field(default_factory=QuarantineConfig)

    def thresholds(self) -> RegressionThresholds:
        return RegressionThresholds(
            pass_rate_drop_pp=self.regression.pass_rate_drop_pp,
            latency_increase_pct=self.regression.latency_increase_pct,
            cost_increase_pct=self.regression.cost_increase_pct,
            quarantine_window=self.quarantine.window,
            quarantine_fail_threshold=self.quarantine.fail_threshold,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "suite": {
                "id": self.suite.id,
                "test_dir": self.suite.test_dir,
                "trigger_paths": self.suite.trigger_paths,
                "cost_per_case_usd": self.suite.cost_per_case_usd,
                "extra_pytest_args": self.suite.extra_pytest_args,
            },
            "service": {
                "url": self.service.url,
                "api_token": self.service.api_token,
            },
            "regression": {
                "pass_rate_drop_pp": self.regression.pass_rate_drop_pp,
                "latency_increase_pct": self.regression.latency_increase_pct,
                "cost_increase_pct": self.regression.cost_increase_pct,
            },
            "quarantine": {
                "window": self.quarantine.window,
                "fail_threshold": self.quarantine.fail_threshold,
            },
        }


def load_config(path: str | Path = "evalflow.yml") -> Config:
    path = Path(path)
    data: dict = {}
    if path.exists():
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    suite_raw = data.get("suite", {})
    service_raw = data.get("service", {})
    regression_raw = data.get("regression", {})
    quarantine_raw = data.get("quarantine", {})

    return Config(
        suite=SuiteConfig(
            id=suite_raw.get("id", "default"),
            test_dir=suite_raw.get("test_dir", "evals"),
            trigger_paths=suite_raw.get("trigger_paths", ["prompts/", "agent_graph/"]),
            cost_per_case_usd=suite_raw.get("cost_per_case_usd", 0.01),
            extra_pytest_args=suite_raw.get("extra_pytest_args", []),
        ),
        service=ServiceConfig(
            url=service_raw.get("url", "http://localhost:8000"),
            api_token=service_raw.get("api_token", ""),
        ),
        regression=RegressionConfig(
            pass_rate_drop_pp=regression_raw.get("pass_rate_drop_pp", 3.0),
            latency_increase_pct=regression_raw.get("latency_increase_pct", 20.0),
            cost_increase_pct=regression_raw.get("cost_increase_pct", 20.0),
        ),
        quarantine=QuarantineConfig(
            window=quarantine_raw.get("window", 5),
            fail_threshold=quarantine_raw.get("fail_threshold", 2),
        ),
    )
