"""Per-school time slots. A school without custom slots uses the preset."""

from __future__ import annotations

import uuid

from pydantic import ValidationError

from app.core.errors import ValidationFailed
from app.domain.models import ScheduleMode, TimeSlot
from app.repositories.base import Repository
from app.timegrid.grid import TimeGrid
from app.timegrid.presets import preset_slots


def get_slots(repo: Repository, school_id: str, mode: ScheduleMode) -> tuple[list[TimeSlot], bool]:
    """(slots, is_custom)."""
    stored = [TimeSlot.model_validate(r) for r in repo.list("time_slots", school_id, mode=mode.value)]
    if stored:
        return sorted(stored, key=lambda s: (s.day_of_week, s.slot_index)), True
    return preset_slots(mode), False


def grid_for(repo: Repository, school_id: str, mode: ScheduleMode) -> TimeGrid:
    return TimeGrid(get_slots(repo, school_id, mode)[0])


def replace_slots(repo: Repository, school_id: str, mode: ScheduleMode, slots: list[dict]) -> list[TimeSlot]:
    if not slots:
        raise ValidationFailed("Provide at least one time slot, or reset to the preset.")
    try:
        parsed = [TimeSlot.model_validate({**s, "mode": mode, "id": str(uuid.uuid4()), "slot_index": 0})
                  for s in slots]
        grid = TimeGrid(parsed)  # rejects overlaps
    except (ValidationError, ValueError) as exc:
        raise ValidationFailed(str(exc)) from exc
    by_time = {(s.day_of_week, s.start_time): s for s in parsed}
    final = [by_time[(g.day, g.start_time)].model_copy(update={"slot_index": g.slot_index}) for g in grid.slots]
    with repo.transaction():
        _clear(repo, school_id, mode)
        for slot in final:
            repo.save("time_slots", school_id, slot.model_dump(mode="json"))
    return final


def reset_slots(repo: Repository, school_id: str, mode: ScheduleMode) -> list[TimeSlot]:
    with repo.transaction():
        _clear(repo, school_id, mode)
    return preset_slots(mode)


def _clear(repo: Repository, school_id: str, mode: ScheduleMode) -> None:
    repo.get_school(school_id)
    for record in repo.list("time_slots", school_id, mode=mode.value):
        repo.delete("time_slots", school_id, record["id"])
