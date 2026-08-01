"""Pydantic request/response schemas for the EvalFlow service API."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CaseResult(BaseModel):
    case_id: str
    passed: bool
    latency_ms: float = 0.0
    cost_usd: float = 0.0
    output: str | None = None


class RunCreate(BaseModel):
    suite_id: str = Field(min_length=1)
    commit_sha: str = Field(min_length=1)
    pr_number: int | None = None
    wall_time_ms: int | None = None
    cases: list[CaseResult] = Field(min_length=1)


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    suite_id: str
    pr_number: int | None
    commit_sha: str
    pass_rate: float
    p95_latency_ms: float
    cost_usd: float
    wall_time_ms: int | None
    created_at: datetime


class BaselineCreate(BaseModel):
    suite_id: str = Field(min_length=1)
    commit_sha: str = Field(min_length=1)
    pass_rate: float = Field(ge=0, le=1)
    p95_latency_ms: float = Field(ge=0)
    cost_usd: float = Field(ge=0)


class BaselineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    suite_id: str
    commit_sha: str
    pass_rate: float
    p95_latency_ms: float
    cost_usd: float
    created_at: datetime


class FlakyCaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    suite_id: str
    case_id: str
    fail_count: int
    pass_count: int
    last_seen: datetime
    quarantined: bool


class RegressionThresholds(BaseModel):
    pass_rate_drop_pp: float = Field(default=3.0, ge=0)  # percentage points
    latency_increase_pct: float = Field(default=20.0, ge=0)
    cost_increase_pct: float = Field(default=20.0, ge=0)
    quarantine_window: int = Field(default=5, ge=1)
    quarantine_fail_threshold: int = Field(default=2, ge=1)


class EvaluateRequest(BaseModel):
    run_id: int | None = None
    thresholds: RegressionThresholds = RegressionThresholds()


class VerdictOut(BaseModel):
    verdict: str  # "pass" | "regression" | "flaky_only"
    flags: list[str]
    quarantined: list[str]
    adjusted_pass_rate: float | None = None
    baseline_pass_rate: float | None = None
    comment: str
