"""Input and output types of the scheduling engine. The engine is pure: it knows
nothing about databases, HTTP or language models."""

from __future__ import annotations

from collections import defaultdict
from typing import Optional

from pydantic import BaseModel, Field

from app.constraints.catalog import Rule, RuleType
from app.domain.models import (
    ClassGroup,
    Requirement,
    Room,
    ScheduleMode,
    SolverStatus,
    Subgroup,
    Teacher,
    TimeSlot,
    Weights,
    eligible_rooms,
    lab_pairs,
)
from app.timegrid.grid import TimeGrid


class PreviousAssignment(BaseModel):
    requirement_id: str
    day: int
    slot_index: int
    room_id: Optional[str] = None


class SolverOptions(BaseModel):
    time_limit_seconds: float = Field(default=30.0, gt=0, le=600)
    num_workers: int = Field(default=8, ge=1, le=64)
    random_seed: int = 0


class ProblemSpec(BaseModel):
    """A self-contained, serialisable snapshot of one scheduling problem. It is stored
    on each solver run, so a run can be executed by a separate worker process and
    reproduced later."""

    mode: ScheduleMode = ScheduleMode.STANDARD
    time_slots: list[TimeSlot]
    teachers: list[Teacher]
    rooms: list[Room]
    class_groups: list[ClassGroup]
    requirements: list[Requirement]
    rules: list[Rule] = Field(default_factory=list)
    weights: Weights = Field(default_factory=Weights)
    previous: list[PreviousAssignment] = Field(default_factory=list)


class Assignment(BaseModel):
    requirement_id: str
    class_group_id: str
    class_name: str
    subgroup: Subgroup
    subject_name: str
    teacher_id: str
    teacher_name: str
    room_id: str
    room_name: str
    day: int
    slot_index: int
    duration_slots: int
    start_time: str
    end_time: str
    pinned: bool = False
    # Fortnightly labs: which half attends in week 1 / week 2, "A/B" or "B/A".
    rotation: str = ""


class Diagnostic(BaseModel):
    severity: str = "ERROR"  # ERROR explains a failure; WARNING and INFO are advisory
    code: str
    message: str
    suggestion: str = ""
    rule_ids: list[str] = Field(default_factory=list)


class EngineResult(BaseModel):
    status: SolverStatus
    message: str = ""
    assignments: list[Assignment] = Field(default_factory=list)
    objective_score: Optional[float] = None
    solve_time_ms: int = 0
    penalties: dict[str, int] = Field(default_factory=dict)
    metrics: dict[str, int] = Field(default_factory=dict)
    diagnostics: list[Diagnostic] = Field(default_factory=list)
    grid: list[dict] = Field(default_factory=list)


class Problem:
    """Indexed, solver-friendly view of a ProblemSpec."""

    def __init__(self, spec: ProblemSpec):
        self.spec = spec
        self.mode = spec.mode
        self.weights = spec.weights
        self.grid = TimeGrid(spec.time_slots)
        self.teachers = {t.id: t for t in spec.teachers}
        self.rooms = {r.id: r for r in spec.rooms}
        self.groups = {g.id: g for g in spec.class_groups}
        self.requirements = {r.id: r for r in spec.requirements}
        self.rules = [r for r in spec.rules if r.applies_to(spec.mode)]

        self.by_teacher: dict[str, list[Requirement]] = defaultdict(list)
        for requirement in spec.requirements:
            self.by_teacher[requirement.teacher_id].append(requirement)
        # follower -> lead. The follower is held at the lead's time, so only the lead
        # counts towards what the class attends.
        self.followers, _ = lab_pairs(spec.requirements)
        self.views = self._class_views([r for r in spec.requirements if r.id not in self.followers])

    def _class_views(self, requirements: list[Requirement]) -> dict[tuple[str, Subgroup], list[Requirement]]:
        """What each distinct student actually attends. A class without TP splits has
        one view; a split class has one per half, each containing the full-class
        lessons plus that half's own lessons. Overlaps are forbidden within a view, so
        Group A and Group B may be taught in parallel but never against a full-class
        lesson."""
        per_class: dict[str, dict[Subgroup, list[Requirement]]] = defaultdict(lambda: defaultdict(list))
        for requirement in requirements:
            group = self.groups.get(requirement.class_group_id)
            if group:
                per_class[group.class_name][group.subgroup].append(requirement)

        views: dict[tuple[str, Subgroup], list[Requirement]] = {}
        for class_name, parts in per_class.items():
            full = parts.get(Subgroup.FULL, [])
            halves = [s for s in (Subgroup.GRP_A, Subgroup.GRP_B) if parts.get(s)]
            if not halves:
                views[(class_name, Subgroup.FULL)] = full
            for half in halves:
                views[(class_name, half)] = full + parts[half]
        return views

    def demand(self, requirement: Requirement) -> int:
        return requirement.attendance(self.groups[requirement.class_group_id].student_count)

    def rooms_for(self, requirement: Requirement):
        return eligible_rooms(requirement, self.rooms.values())

    def class_name(self, requirement: Requirement) -> str:
        return self.groups[requirement.class_group_id].class_name

    def covered(self, requirement: Requirement, start: int) -> range:
        return range(start, start + requirement.duration_slots)

    def blocked_rooms(self) -> dict[tuple[str, int], list[Rule]]:
        """(room_id, position) -> the hard rules that make that room unavailable."""
        blocked: dict[tuple[str, int], list[Rule]] = defaultdict(list)
        for rule in self.rules:
            if rule.type == RuleType.BLOCK_TIME and rule.params["target_type"] == "ROOM":
                for position in self.grid.positions_overlapping(
                    rule.params["days"], rule.params["start_time"], rule.params["end_time"]
                ):
                    blocked[(rule.params["target_id"], position)].append(rule)
        return blocked

    def pins(self) -> list[tuple[Rule, Requirement, Optional[int]]]:
        """Pinned sessions that apply to this problem, with their grid position (None
        when the slot does not exist in this mode)."""
        pins = []
        for rule in self.rules:
            if rule.type != RuleType.PIN_SESSION:
                continue
            requirement = self.requirements.get(rule.params["requirement_id"])
            if requirement:
                pins.append((rule, requirement, self.grid.position(rule.params["day"], rule.params["slot_index"])))
        return pins

    def targeted(self, target_type: str, target_id: Optional[str]) -> list[Requirement]:
        """Requirements affected by a rule's target (rooms are handled separately)."""
        every = self.spec.requirements
        if target_type == "ALL":
            return every
        if target_type == "TEACHER":
            return self.by_teacher.get(target_id, [])
        if target_type == "CLASS":
            return [r for r in every if self.class_name(r) == target_id]
        if target_type == "SUBJECT":
            return [r for r in every if r.subject_name.casefold() == str(target_id).casefold()]
        if target_type == "ROOM_TYPE":
            return [r for r in every if r.required_room_type.value == target_id]
        return []
