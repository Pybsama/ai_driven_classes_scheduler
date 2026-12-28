"""Data-quality checks on a roster. Used both when importing files and on the data
already stored for a school."""

from __future__ import annotations

from collections import defaultdict

from app.domain.models import Roster, RoomType, ScheduleMode, Subgroup, eligible_rooms, lab_pairs
from app.ingestion.report import Issue, warning
from app.timegrid.grid import TimeGrid

SPORT_WORDS = ("eps", "sport", "education physique", "éducation physique", "التربية البدنية")


def quality_issues(roster: Roster, grid: TimeGrid, rows: dict[str, tuple[str, int]] | None = None) -> list[Issue]:
    """`rows` optionally maps record ids to (sheet, row) for precise messages."""
    rows = rows or {}

    def where(record_id: str) -> dict:
        if record_id not in rows:
            return {}
        sheet, row = rows[record_id]
        return {"sheet": sheet, "row": row}

    issues: list[Issue] = []
    rooms_by_type = defaultdict(list)
    for room in roster.rooms:
        rooms_by_type[room.room_type].append(room)
        if room.capacity is None and room.room_type != RoomType.GYM:  # a gym may be unlimited
            issues.append(warning("MISSING_CAPACITY", f"Room {room.name} has no capacity; "
                                  "it will be treated as large enough for any class.", **where(room.id)))

    groups = {g.id: g for g in roster.class_groups}
    teachers = {t.id: t for t in roster.teachers}
    parts: dict[str, dict] = defaultdict(dict)
    for group in roster.class_groups:
        parts[group.class_name][group.subgroup] = group
    for class_name, subgroups in parts.items():
        full, a, b = (subgroups.get(s) for s in (Subgroup.FULL, Subgroup.GRP_A, Subgroup.GRP_B))
        if full and a and b and a.student_count + b.student_count != full.student_count:
            issues.append(warning(
                "SUBGROUP_SIZE_MISMATCH",
                f"Class {class_name}: groups A ({a.student_count}) + B ({b.student_count}) do not add up to "
                f"{full.student_count} students.", **where(a.id)))

    regular = [r for r in roster.requirements if r.applies_to(ScheduleMode.STANDARD)]
    teacher_load: dict[str, int] = defaultdict(int)
    class_load: dict[str, dict] = defaultdict(lambda: defaultdict(int))
    type_load: dict[RoomType, int] = defaultdict(int)
    for requirement in roster.requirements:
        group = groups.get(requirement.class_group_id)
        if group is None:
            continue
        rooms = eligible_rooms(requirement, roster.rooms)
        present = requirement.attendance(group.student_count)
        label = f"{requirement.subject_name} for {group.label}"
        if not rooms:
            issues.append(warning(
                "NO_ROOM_OF_TYPE", f"{label} needs a {requirement.required_room_type.value} room; there is none.",
                **where(requirement.id)))
        elif all(r.capacity is not None and r.capacity < present for r in rooms):
            issues.append(warning(
                "ROOM_TOO_SMALL", f"{label}: no {requirement.required_room_type.value} room seats "
                f"{present} students.", **where(requirement.id)))
        if requirement.subject_name.casefold() in SPORT_WORDS and requirement.required_room_type != RoomType.GYM:
            issues.append(warning(
                "SPORT_NOT_IN_GYM", f"{label} is set to a {requirement.required_room_type.value} room, not GYM.",
                **where(requirement.id)))
        if not grid.starts_for(requirement.duration_slots):
            issues.append(warning("NO_BLOCK_LONG_ENOUGH",
                                  f"{label}: no break-free period fits {requirement.duration_slots} slots.",
                                  **where(requirement.id)))

    followers, invalid = lab_pairs(roster.requirements)
    for members in invalid:
        group = groups.get(members[0].class_group_id)
        issues.append(warning(
            "INVALID_LAB_PAIR",
            f"Lab pair '{members[0].pair_label}' of {group.label if group else '?'} is ignored: it needs exactly two "
            "fortnightly lessons with different teachers and the same sessions and duration.",
            **where(members[0].id)))

    for requirement in regular:
        group = groups.get(requirement.class_group_id)
        if group is None:
            continue
        hours = requirement.sessions_per_week * requirement.duration_slots
        teacher_load[requirement.teacher_id] += hours
        if requirement.id not in followers:  # paired labs share one period
            class_load[group.class_name][group.subgroup] += hours
        type_load[requirement.required_room_type] += hours

    for teacher in roster.teachers:
        load = teacher_load.get(teacher.id, 0)
        reachable = sum(min(teacher.max_daily_slots, len(p)) for p in grid.day_positions.values())
        limit = min(teacher.max_weekly_slots, reachable)
        if load > limit:
            reason = (f"weekly maximum {teacher.max_weekly_slots}" if teacher.max_weekly_slots <= reachable
                      else f"daily maximum {teacher.max_daily_slots} allows only {reachable} per week")
            issues.append(warning(
                "TEACHER_IMPOSSIBLE_HOURS",
                f"{teacher.full_name} is assigned {load} slots a week, over the {reason}.", **where(teacher.id)))
        elif not any(r.teacher_id == teacher.id for r in roster.requirements):
            issues.append(warning("TEACHER_WITHOUT_LESSONS", f"{teacher.full_name} has no lessons.",
                                  **where(teacher.id)))

    for class_name, loads in class_load.items():
        needed = loads[Subgroup.FULL] + max(loads[Subgroup.GRP_A], loads[Subgroup.GRP_B])
        if needed > len(grid):
            issues.append(warning("CLASS_OVERLOADED",
                                  f"Class {class_name} needs {needed} slots a week; only {len(grid)} exist."))

    for room_type, load in type_load.items():
        supply = sum(r.max_parallel_classes for r in rooms_by_type.get(room_type, [])) * len(grid)
        if supply and load > supply:
            issues.append(warning("ROOM_SHORTAGE",
                                  f"{room_type.value} lessons need {load} room-slots; only {supply} exist."))

    unknown = [r for r in roster.requirements if r.teacher_id not in teachers or r.class_group_id not in groups]
    for requirement in unknown:
        issues.append(warning("BROKEN_REFERENCE", f"{requirement.subject_name} points to a missing teacher or class.",
                              **where(requirement.id)))
    return issues
