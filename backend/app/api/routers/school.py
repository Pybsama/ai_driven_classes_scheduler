from typing import Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.api.deps import Repo, SchoolId
from app.domain.models import ScheduleMode, TrackType
from app.ingestion.quality import quality_issues
from app.services import roster as roster_service
from app.services import slots as slot_service

router = APIRouter(tags=["school"])


class SchoolUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    track_type: Optional[TrackType] = None


@router.get("/school")
def get_school(repo=Repo, school_id: str = SchoolId) -> dict:
    return repo.get_school(school_id)


@router.patch("/school")
def update_school(update: SchoolUpdate, repo=Repo, school_id: str = SchoolId) -> dict:
    return repo.update_school(school_id, update.model_dump(mode="json", exclude_none=True))


@router.get("/overview")
def overview(repo=Repo, school_id: str = SchoolId) -> dict:
    roster = roster_service.load_roster(repo, school_id)
    grid = slot_service.grid_for(repo, school_id, ScheduleMode.STANDARD)
    latest = repo.list_run_summaries(school_id, limit=1)
    return {
        "school": repo.get_school(school_id),
        "counts": {
            "teachers": len(roster.teachers),
            "rooms": len(roster.rooms),
            "classes": len({g.class_name for g in roster.class_groups}),
            "lessons": len(roster.requirements),
            "weekly_sessions": sum(r.sessions_per_week for r in roster.requirements if r.mode is None),
            "rules": len(repo.list("rules", school_id)),
        },
        "issues": [i.model_dump() for i in quality_issues(roster, grid)],
        "latest_run": latest[0] if latest else None,
    }


@router.get("/slots/{mode}")
def get_slots(mode: ScheduleMode, repo=Repo, school_id: str = SchoolId) -> dict:
    slots, custom = slot_service.get_slots(repo, school_id, mode)
    return {"mode": mode, "custom": custom, "slots": slots}


class SlotInput(BaseModel):
    day_of_week: int
    start_time: str
    end_time: str
    is_peak_morning: bool = False


@router.put("/slots/{mode}")
def put_slots(mode: ScheduleMode, slots: list[SlotInput], repo=Repo, school_id: str = SchoolId) -> dict:
    saved = slot_service.replace_slots(repo, school_id, mode, [s.model_dump() for s in slots])
    return {"mode": mode, "custom": True, "slots": saved}


@router.delete("/slots/{mode}")
def reset_slots(mode: ScheduleMode, repo=Repo, school_id: str = SchoolId) -> dict:
    return {"mode": mode, "custom": False, "slots": slot_service.reset_slots(repo, school_id, mode)}
