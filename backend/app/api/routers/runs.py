import re
from typing import Literal, Optional
from urllib.parse import quote

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from app.api.deps import Repo, SchoolId
from app.core.config import settings
from app.domain.models import ScheduleMode
from app.export.pdf import export_pdf
from app.export.xlsx import export_xlsx
from app.services import runs as run_service
from app.worker.queue import get_queue

router = APIRouter(tags=["runs"])


class RunRequest(BaseModel):
    mode: ScheduleMode = ScheduleMode.STANDARD
    time_limit_seconds: Optional[float] = Field(default=None, ge=5, le=300)
    # Set to re-solve with minimal changes compared with an earlier timetable.
    base_run_id: Optional[str] = None


def _public(run) -> dict:
    return run.model_dump(mode="json", exclude={"request_json"})


@router.post("/runs", status_code=202)
def create_run(request: RunRequest, repo=Repo, school_id: str = SchoolId) -> dict:
    run = run_service.create_run(
        repo, school_id, request.mode, request.time_limit_seconds or settings.solver_default_time_limit,
        request.base_run_id)
    get_queue().submit(run.id)
    return _public(run)


@router.get("/runs")
def list_runs(repo=Repo, school_id: str = SchoolId) -> list[dict]:
    return repo.list_run_summaries(school_id)


@router.get("/runs/{run_id}")
def get_run(run_id: str, repo=Repo, school_id: str = SchoolId) -> dict:
    return _public(run_service.get_run(repo, school_id, run_id))


@router.delete("/runs/{run_id}", status_code=204)
def delete_run(run_id: str, repo=Repo, school_id: str = SchoolId) -> None:
    run_service.delete_run(repo, school_id, run_id)


@router.get("/runs/{run_id}/diff")
def diff_runs(run_id: str, against: Optional[str] = None, repo=Repo, school_id: str = SchoolId) -> dict:
    return run_service.compare(repo, school_id, run_id, against)


class PinRequest(BaseModel):
    requirement_id: str
    day: int
    slot_index: int
    target_day: Optional[int] = None
    target_slot_index: Optional[int] = None
    keep_room: bool = True


@router.post("/runs/{run_id}/pins", status_code=201)
def pin(run_id: str, request: PinRequest, repo=Repo, school_id: str = SchoolId) -> dict:
    return run_service.pin_session(repo, school_id, run_id, **request.model_dump())


@router.get("/runs/{run_id}/export")
def export(run_id: str, format: Literal["xlsx", "pdf"] = "xlsx",
           view: Literal["class", "teacher", "room"] = "class", entity: Optional[str] = None,
           repo=Repo, school_id: str = SchoolId) -> Response:
    run = run_service.get_run(repo, school_id, run_id)
    result = run_service.result_of(run)
    school = repo.get_school(school_id)["name"]
    subtitle = f"{run.mode.value.title()} week · generated {run.created_at[:10]} · {view} timetable"
    writer, media = (
        (export_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        if format == "xlsx" else (export_pdf, "application/pdf")
    )
    content = writer(result, view, school, subtitle, entity)
    name = f"timetable-{view}-{run.mode.value.lower()}.{format}"
    ascii_name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    return Response(content, media_type=media, headers={
        "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"})
