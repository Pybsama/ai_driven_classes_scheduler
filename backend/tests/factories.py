"""Tiny hand-built problems for engine tests."""

from app.constraints.catalog import Rule
from app.domain.models import (
    ClassGroup,
    Requirement,
    Room,
    ScheduleMode,
    Teacher,
    TimeSlot,
    Weights,
)
from app.engine.types import ProblemSpec, SolverOptions
from app.timegrid.presets import preset_slots

FAST = SolverOptions(time_limit_seconds=10, num_workers=4)


def slots(*day_times: tuple[int, list[tuple[str, str]]]) -> list[TimeSlot]:
    return [
        TimeSlot(day_of_week=day, slot_index=i, start_time=s, end_time=e, is_peak_morning=s < "12:00")
        for day, times in day_times
        for i, (s, e) in enumerate(times)
    ]


def hours(start: int, count: int) -> list[tuple[str, str]]:
    return [(f"{h:02d}:00", f"{h + 1:02d}:00") for h in range(start, start + count)]


def teacher(tid="t1", **kwargs) -> Teacher:
    return Teacher(id=tid, full_name=kwargs.pop("full_name", tid), **kwargs)


def group(gid="g1", name="1A", subgroup="FULL", count=20) -> ClassGroup:
    return ClassGroup(id=gid, grade_level="1ere", class_name=name, subgroup=subgroup, student_count=count)


def room(rid="r1", kind="STANDARD", capacity=30) -> Room:
    return Room(id=rid, name=rid, room_type=kind, capacity=capacity)


def lesson(lid="l1", group_id="g1", teacher_id="t1", subject=None, **kwargs) -> Requirement:
    return Requirement(id=lid, class_group_id=group_id, teacher_id=teacher_id, subject_name=subject or lid, **kwargs)


def rule(rule_type: str, rid="rule", is_hard=True, **params) -> Rule:
    return Rule(id=rid, type=rule_type, is_hard=is_hard, params=params)


def spec(requirements, **kwargs) -> ProblemSpec:
    defaults = dict(
        mode=ScheduleMode.STANDARD,
        time_slots=preset_slots(ScheduleMode.STANDARD),
        teachers=[teacher()],
        rooms=[room()],
        class_groups=[group()],
        weights=Weights(),
    )
    defaults.update(kwargs)
    return ProblemSpec(requirements=requirements, **defaults)
