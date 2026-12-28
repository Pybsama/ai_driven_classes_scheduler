from fastapi import APIRouter, File, Form, Response, UploadFile

from app.api.deps import Repo, SchoolId
from app.core.config import settings
from app.core.errors import ValidationFailed
from app.demo.generator import generate
from app.ingestion.report import ImportReport
from app.ingestion.service import run_import
from app.ingestion.workbook import roster_rows, write_workbook
from app.services import roster as roster_service

router = APIRouter(tags=["roster"])
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MAX_FILES = 10


def _download(content: bytes, filename: str) -> Response:
    return Response(content, media_type=XLSX,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/roster")
def get_roster(repo=Repo, school_id: str = SchoolId):
    return roster_service.load_roster(repo, school_id)


@router.post("/roster/{kind}", status_code=201)
def create_record(kind: str, data: dict, repo=Repo, school_id: str = SchoolId) -> dict:
    return roster_service.create(repo, school_id, kind, data)


@router.patch("/roster/{kind}/{record_id}")
def update_record(kind: str, record_id: str, data: dict, repo=Repo, school_id: str = SchoolId) -> dict:
    return roster_service.update(repo, school_id, kind, record_id, data)


@router.delete("/roster/{kind}/{record_id}", status_code=204)
def delete_record(kind: str, record_id: str, repo=Repo, school_id: str = SchoolId) -> None:
    roster_service.delete(repo, school_id, kind, record_id)


@router.get("/import/template")
def template() -> Response:
    return _download(write_workbook(), "roster-template.xlsx")


@router.get("/import/sample")
def sample(classes: int = 12) -> Response:
    roster = generate(max(1, min(classes, 36)))
    return _download(write_workbook(roster_rows(roster)), f"sample-lycee-{classes}-classes.xlsx")


@router.get("/import/current")
def current(repo=Repo, school_id: str = SchoolId) -> Response:
    roster = roster_service.load_roster(repo, school_id)
    return _download(write_workbook(roster_rows(roster)), "school-roster.xlsx")


def _read_uploads(files: list[UploadFile]) -> list[tuple[str, bytes]]:
    if len(files) > MAX_FILES:
        raise ValidationFailed(f"Upload at most {MAX_FILES} files at once.")
    limit = settings.max_upload_mb * 1024 * 1024
    total, uploads = 0, []
    for file in files:
        content = file.file.read(limit + 1)
        total += len(content)
        if total > limit:
            raise ValidationFailed(f"The upload exceeds {settings.max_upload_mb} MB.")
        uploads.append((file.filename or "upload", content))
    return uploads


@router.post("/import/preview", response_model=ImportReport)
def preview(files: list[UploadFile] = File(...), replace: bool = Form(True), repo=Repo,
            school_id: str = SchoolId):
    return run_import(repo, school_id, _read_uploads(files), replace=replace, commit=False)


@router.post("/import/commit", response_model=ImportReport)
def commit(files: list[UploadFile] = File(...), replace: bool = Form(True), repo=Repo,
           school_id: str = SchoolId):
    return run_import(repo, school_id, _read_uploads(files), replace=replace, commit=True)
