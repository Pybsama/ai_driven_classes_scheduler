"""Reference checks: a well-typed rule must also point at things that actually exist."""

from __future__ import annotations

from app.constraints.catalog import Rule, RuleType, TargetType
from app.domain.models import Roster, eligible_rooms
from app.timegrid.grid import TimeGrid


def reference_errors(rule: Rule, roster: Roster, grid: TimeGrid | None = None) -> list[str]:
    errors: list[str] = []
    params = rule.params

    if rule.type == RuleType.PIN_SESSION:
        requirement = next((r for r in roster.requirements if r.id == params["requirement_id"]), None)
        if requirement is None:
            errors.append("The pinned lesson no longer exists.")
        if params["room_id"]:
            room = next((r for r in roster.rooms if r.id == params["room_id"]), None)
            if room is None:
                errors.append("The pinned room no longer exists.")
            elif requirement and room not in eligible_rooms(requirement, roster.rooms):
                errors.append(f"Room {room.name} cannot host this lesson (it needs a "
                              f"{requirement.required_room_type.value} room for {requirement.subject_name}).")
        if grid is not None and grid.position(params["day"], params["slot_index"]) is None:
            errors.append("The pinned time slot does not exist in this schedule mode.")
        return errors

    target_type = TargetType(params["target_type"])
    target_id = params.get("target_id")
    if target_id is not None:
        known = {
            TargetType.TEACHER: {t.id for t in roster.teachers},
            TargetType.ROOM: {r.id for r in roster.rooms},
            TargetType.CLASS: {g.class_name for g in roster.class_groups},
            TargetType.SUBJECT: {r.subject_name.casefold() for r in roster.requirements},
        }.get(target_type)
        if known is not None:
            key = target_id.casefold() if target_type == TargetType.SUBJECT else target_id
            if key not in known:
                errors.append(f"Unknown {target_type.value.lower()}: {target_id}")

    if rule.type == RuleType.BLOCK_TIME and grid is not None:
        if not grid.positions_overlapping(params["days"], params["start_time"], params["end_time"]):
            errors.append("This time window does not overlap any teaching slot.")

    return errors
