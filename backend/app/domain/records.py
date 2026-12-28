"""Stored records that wrap engine/co-pilot payloads."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.domain.models import RunState, ScheduleMode, SolverStatus


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SolverRun(BaseModel):
    id: str
    mode: ScheduleMode = ScheduleMode.STANDARD
    state: RunState = RunState.QUEUED
    status: Optional[SolverStatus] = None
    message: str = ""
    solve_time_ms: Optional[int] = None
    objective_score: Optional[float] = None
    time_limit_seconds: float = 30.0
    base_run_id: Optional[str] = None
    request_json: Optional[dict[str, Any]] = None  # ProblemSpec snapshot
    result_json: Optional[dict[str, Any]] = None  # EngineResult
    pinned_assignments_json: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str = Field(default_factory=now)
    started_at: Optional[str] = None
    finished_at: Optional[str] = None


class ProposalState(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class Proposal(BaseModel):
    """A co-pilot suggestion awaiting a human decision."""

    id: str
    mode: ScheduleMode = ScheduleMode.STANDARD
    request_text: str
    provider: str
    state: ProposalState = ProposalState.PENDING
    operations: list[dict[str, Any]] = Field(default_factory=list)
    diff: list[dict[str, Any]] = Field(default_factory=list)
    clarification: str = ""
    warnings: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=now)
    decided_at: Optional[str] = None
