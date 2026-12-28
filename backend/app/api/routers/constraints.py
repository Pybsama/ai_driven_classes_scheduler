from typing import Any, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import Repo, SchoolId
from app.constraints.catalog import RuleType
from app.constraints.presets import DEFAULT_WEIGHTS, RULE_PRESETS
from app.copilot import service as copilot
from app.domain.models import ScheduleMode, Weights
from app.domain.records import Proposal
from app.services import constraints as constraint_service

router = APIRouter()


class RuleInput(BaseModel):
    type: RuleType
    params: dict[str, Any]
    mode: Optional[ScheduleMode] = None
    is_hard: bool = True
    weight: Optional[int] = None
    note: str = Field(default="", max_length=500)


@router.get("/constraints", tags=["constraints"])
def list_rules(repo=Repo, school_id: str = SchoolId) -> list[dict]:
    return constraint_service.list_rules(repo, school_id)


@router.post("/constraints", status_code=201, tags=["constraints"])
def create_rule(rule: RuleInput, repo=Repo, school_id: str = SchoolId) -> dict:
    return constraint_service.create_rule(repo, school_id, rule.model_dump(mode="json"))


@router.patch("/constraints/{rule_id}", tags=["constraints"])
def update_rule(rule_id: str, changes: dict, repo=Repo, school_id: str = SchoolId) -> dict:
    return constraint_service.update_rule(repo, school_id, rule_id, changes)


@router.delete("/constraints/{rule_id}", status_code=204, tags=["constraints"])
def delete_rule(rule_id: str, repo=Repo, school_id: str = SchoolId) -> None:
    constraint_service.delete_rule(repo, school_id, rule_id)


@router.get("/presets", tags=["constraints"])
def presets() -> list[dict]:
    return [{"key": k, "label": p["label"], "description": p["description"]} for k, p in RULE_PRESETS.items()]


@router.post("/presets/{key}", tags=["constraints"])
def apply_preset(key: str, repo=Repo, school_id: str = SchoolId) -> list[dict]:
    return constraint_service.apply_preset(repo, school_id, key)


@router.get("/weights/{mode}", tags=["constraints"])
def get_weights(mode: ScheduleMode, repo=Repo, school_id: str = SchoolId) -> dict:
    return {
        "weights": constraint_service.get_weights(repo, school_id, mode),
        "defaults": DEFAULT_WEIGHTS[mode],
    }


@router.put("/weights/{mode}", tags=["constraints"])
def put_weights(mode: ScheduleMode, weights: Weights, repo=Repo, school_id: str = SchoolId) -> Weights:
    return constraint_service.save_weights(repo, school_id, mode, weights)


class CopilotRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    mode: ScheduleMode = ScheduleMode.STANDARD


@router.post("/copilot/propose", response_model=Proposal, tags=["copilot"])
def propose(request: CopilotRequest, repo=Repo, school_id: str = SchoolId):
    return copilot.propose(repo, school_id, request.message, request.mode)


@router.get("/copilot/proposals", response_model=list[Proposal], tags=["copilot"])
def proposals(repo=Repo, school_id: str = SchoolId):
    return copilot.list_proposals(repo, school_id)


@router.post("/copilot/proposals/{proposal_id}/approve", response_model=Proposal, tags=["copilot"])
def approve(proposal_id: str, repo=Repo, school_id: str = SchoolId):
    return copilot.approve(repo, school_id, proposal_id)


@router.post("/copilot/proposals/{proposal_id}/reject", response_model=Proposal, tags=["copilot"])
def reject(proposal_id: str, repo=Repo, school_id: str = SchoolId):
    return copilot.reject(repo, school_id, proposal_id)
