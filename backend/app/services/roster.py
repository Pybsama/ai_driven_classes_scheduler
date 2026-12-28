"""School roster: teachers, rooms, class groups and requirements."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ValidationError

from app.core.errors import ConflictError, NotFoundError, ValidationFailed
from app.domain.models import ClassGroup, Requirement, Room, Roster, Teacher
from app.repositories.base import ROSTER_COLLECTIONS, Repository

MODELS: dict[str, type[BaseModel]] = {
    "teachers": Teacher,
    "rooms": Room,
    "class_groups": ClassGroup,
    "requirements": Requirement,
}

SORT_KEYS = {
    "teachers": lambda t: t.full_name.casefold(),
    "rooms": lambda r: (r.room_type.value, r.name.casefold()),
    "class_groups": lambda g: (g.class_name.casefold(), g.subgroup.value),
    "requirements": lambda r: (r.class_group_id, r.subject_name.casefold(), r.id),
}


def load_roster(repo: Repository, school_id: str) -> Roster:
    data = {}
    for name in ROSTER_COLLECTIONS:
        records = [MODELS[name].model_validate(r) for r in repo.list(name, school_id)]
        data[name] = sorted(records, key=SORT_KEYS[name])
    return Roster(**data)


def _model(kind: str) -> type[BaseModel]:
    if kind not in MODELS:
        raise NotFoundError(f"Unknown record type: {kind}")
    return MODELS[kind]


def _parse(kind: str, data: dict) -> BaseModel:
    try:
        return _model(kind).model_validate(data)
    except ValidationError as exc:
        messages = [f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()]
        raise ValidationFailed("; ".join(messages)) from exc


def _check(kind: str, record, roster: Roster) -> None:
    """Uniqueness and reference rules the database would otherwise only half enforce."""
    others = [r for r in getattr(roster, kind) if r.id != record.id]
    if kind == "rooms" and any(r.name.casefold() == record.name.casefold() for r in others):
        raise ConflictError(f"A room named {record.name} already exists.")
    if kind == "teachers" and record.code and any(t.code.casefold() == record.code.casefold() for t in others):
        raise ConflictError(f"Teacher code {record.code} is already used.")
    if kind == "class_groups" and any(
        g.class_name.casefold() == record.class_name.casefold() and g.subgroup == record.subgroup for g in others
    ):
        raise ConflictError(f"{record.label} already exists.")
    if kind == "requirements":
        if not any(t.id == record.teacher_id for t in roster.teachers):
            raise ValidationFailed("Unknown teacher.")
        if not any(g.id == record.class_group_id for g in roster.class_groups):
            raise ValidationFailed("Unknown class group.")


def create(repo: Repository, school_id: str, kind: str, data: dict) -> dict:
    record = _parse(kind, {**data, "id": str(uuid.uuid4())})
    with repo.transaction():
        repo.get_school(school_id)
        _check(kind, record, load_roster(repo, school_id))
        stored = record.model_dump(mode="json")
        repo.save(kind, school_id, stored)
    return stored


def update(repo: Repository, school_id: str, kind: str, record_id: str, changes: dict) -> dict:
    _model(kind)
    with repo.transaction():
        current = repo.get(kind, school_id, record_id)
        if current is None:
            raise NotFoundError("Record not found.")
        record = _parse(kind, {**current, **changes, "id": record_id})
        _check(kind, record, load_roster(repo, school_id))
        stored = record.model_dump(mode="json")
        repo.save(kind, school_id, stored)
    return stored


def delete(repo: Repository, school_id: str, kind: str, record_id: str) -> None:
    _model(kind)
    with repo.transaction():
        # Lessons cannot outlive their teacher or class (mirrors the database cascade).
        field = {"teachers": "teacher_id", "class_groups": "class_group_id"}.get(kind)
        if field:
            for requirement in repo.list("requirements", school_id, **{field: record_id}):
                repo.delete("requirements", school_id, requirement["id"])
        if not repo.delete(kind, school_id, record_id):
            raise NotFoundError("Record not found.")


def replace_roster(repo: Repository, school_id: str, before: Roster, after: Roster) -> None:
    repo.get_school(school_id)
    # Children first when deleting, parents first when inserting.
    for name in ROSTER_COLLECTIONS:
        keep = {r.id for r in getattr(after, name)}
        for record in getattr(before, name):
            if record.id not in keep:
                repo.delete(name, school_id, record.id)
    for name in reversed(ROSTER_COLLECTIONS):
        old = {r.id: r for r in getattr(before, name)}
        for record in getattr(after, name):
            if old.get(record.id) != record:
                repo.save(name, school_id, record.model_dump(mode="json"))
