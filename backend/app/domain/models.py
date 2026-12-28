"""
The Phase 1 core data model. These Pydantic models are the single vocabulary shared
by storage, ingestion, the constraint builder, the co-pilot and the solver engine.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import defaultdict
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

DAY_NAMES = {1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday", 5: "Friday", 6: "Saturday"}


class TrackType(str, Enum):
    MEN_TUNISIA = "MEN_TUNISIA"
    INTERNATIONAL_IB_IGCSE = "INTERNATIONAL_IB_IGCSE"
    HYBRID = "HYBRID"


class ScheduleMode(str, Enum):
    STANDARD = "STANDARD"
    RAMADAN = "RAMADAN"
    EXAM = "EXAM"


class Subgroup(str, Enum):
    FULL = "FULL"
    GRP_A = "GRP_A"
    GRP_B = "GRP_B"


class EmploymentType(str, Enum):
    FULL_TIME = "FULL_TIME"
    VACATAIRE_PART_TIME = "VACATAIRE_PART_TIME"


class RoomType(str, Enum):
    STANDARD = "STANDARD"
    LAB_PHYSICS = "LAB_PHYSICS"
    LAB_SCIENCE = "LAB_SCIENCE"  # life and earth sciences (SVT)
    LAB_INFO = "LAB_INFO"
    LAB_TECH = "LAB_TECH"
    GYM = "GYM"


class RunState(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"


class SolverStatus(str, Enum):
    OPTIMAL = "OPTIMAL"
    FEASIBLE = "FEASIBLE"
    INFEASIBLE = "INFEASIBLE"
    UNKNOWN = "UNKNOWN"
    MODEL_INVALID = "MODEL_INVALID"


SOLVED = (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE)


class School(BaseModel):
    id: str
    name: str = "Unnamed School"
    track_type: TrackType = TrackType.MEN_TUNISIA
    slot_template_id: str = "tn_lycee"


class TimeSlot(BaseModel):
    id: str = ""
    mode: ScheduleMode = ScheduleMode.STANDARD
    day_of_week: int = Field(ge=1, le=6)
    slot_index: int = Field(ge=0, le=20)
    start_time: str
    end_time: str
    is_peak_morning: bool = False

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def _hhmm(cls, value: Any) -> str:
        text = str(value)[:5]
        if not HHMM.match(text):
            raise ValueError(f"expected HH:MM, got {value!r}")
        return text

    @model_validator(mode="after")
    def _ordered(self) -> "TimeSlot":
        if self.end_time <= self.start_time:
            raise ValueError("a time slot must end after it starts")
        return self


class ClassGroup(BaseModel):
    """One schedulable group of students: a whole class, or one of its TP halves."""

    id: str
    grade_level: str
    track: str = ""
    class_name: str = Field(min_length=1)
    subgroup: Subgroup = Subgroup.FULL
    student_count: int = Field(ge=1, le=200)

    @property
    def label(self) -> str:
        if self.subgroup == Subgroup.FULL:
            return self.class_name
        return f"{self.class_name} ({'Group A' if self.subgroup == Subgroup.GRP_A else 'Group B'})"


class Teacher(BaseModel):
    id: str
    code: str = ""
    full_name: str = Field(min_length=1)
    employment_type: EmploymentType = EmploymentType.FULL_TIME
    max_weekly_slots: int = Field(default=18, ge=1, le=60)
    max_daily_slots: int = Field(default=6, ge=1, le=12)
    max_gaps_per_day: Optional[int] = Field(default=None, ge=0, le=10)


class Room(BaseModel):
    id: str
    name: str = Field(min_length=1)
    room_type: RoomType = RoomType.STANDARD
    # None = unknown. The importer warns about it and the solver skips the capacity check.
    capacity: Optional[int] = Field(default=None, ge=1, le=2000)
    # How many classes may use the room in the same slot (e.g. a gym shared by three).
    # `capacity` applies to each of those classes.
    max_parallel_classes: int = Field(default=1, ge=1, le=10)
    # Non-empty: the room is dedicated to this subject.
    subject: str = ""


class Requirement(BaseModel):
    """A lesson to place: `sessions_per_week` sessions of `duration_slots` slots each."""

    id: str
    class_group_id: str
    subject_name: str = Field(min_length=1)
    teacher_id: str
    required_room_type: RoomType = RoomType.STANDARD
    sessions_per_week: int = Field(default=1, ge=1, le=20)
    duration_slots: int = Field(default=1, ge=1, le=2)
    heavy_subject: bool = False
    # None: taught in Standard and Ramadan weeks. EXAM requirements are only used for
    # exam/devoir weeks.
    mode: Optional[ScheduleMode] = None
    # Practical work where the two halves of the class take turns: one half attends in
    # week 1, the other in week 2. The weekly timetable holds one slot for it.
    fortnightly: bool = False
    # Two fortnightly lessons of a class sharing a label run side by side, and the
    # halves swap between them the following week.
    pair_label: str = ""

    def attendance(self, student_count: int) -> int:
        """Students in the room at once."""
        return math.ceil(student_count / 2) if self.fortnightly else student_count

    def applies_to(self, mode: ScheduleMode) -> bool:
        if mode == ScheduleMode.EXAM:
            return self.mode == ScheduleMode.EXAM
        return self.mode in (None, mode)


def subject_key(name: str) -> str:
    text = unicodedata.normalize("NFKD", name.casefold())
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).split())


def eligible_rooms(requirement: Requirement, rooms) -> list[Room]:
    """Rooms of the required type. Rooms dedicated to the lesson's subject take
    precedence; otherwise only undedicated rooms qualify."""
    typed = [r for r in rooms if r.room_type == requirement.required_room_type]
    wanted = subject_key(requirement.subject_name)
    dedicated = [r for r in typed if r.subject and subject_key(r.subject) == wanted]
    return dedicated or [r for r in typed if not r.subject]


def lab_pairs(requirements) -> tuple[dict[str, str], list[list[Requirement]]]:
    """({follower id: lead id}, invalid pair groups). A pair is exactly two
    fortnightly lessons of one class with equal weekly sessions and duration and
    different teachers."""
    grouped: dict[tuple, list[Requirement]] = defaultdict(list)
    for requirement in requirements:
        if requirement.pair_label:
            grouped[(requirement.class_group_id, requirement.pair_label, requirement.mode)].append(requirement)
    followers: dict[str, str] = {}
    invalid = []
    for members in grouped.values():
        members = sorted(members, key=lambda r: (subject_key(r.subject_name), r.id))
        if (len(members) == 2 and all(r.fortnightly for r in members)
                and members[0].teacher_id != members[1].teacher_id
                and members[0].sessions_per_week == members[1].sessions_per_week
                and members[0].duration_slots == members[1].duration_slots):
            followers[members[1].id] = members[0].id
        else:
            invalid.append(members)
    return followers, invalid


class Roster(BaseModel):
    teachers: list[Teacher] = Field(default_factory=list)
    rooms: list[Room] = Field(default_factory=list)
    class_groups: list[ClassGroup] = Field(default_factory=list)
    requirements: list[Requirement] = Field(default_factory=list)


class Weights(BaseModel):
    """Soft-objective weights. 0 switches an objective off entirely."""

    teacher_gap: int = Field(default=4, ge=0, le=1000)
    vacataire_gap_multiplier: int = Field(default=3, ge=1, le=20)
    class_gap: int = Field(default=3, ge=0, le=1000)
    heavy_late: int = Field(default=2, ge=0, le=1000)
    subject_spread: int = Field(default=6, ge=0, le=1000)
    day_balance: int = Field(default=1, ge=0, le=1000)
    consecutive: int = Field(default=3, ge=0, le=1000)
    preference: int = Field(default=10, ge=0, le=1000)
    perturbation: int = Field(default=40, ge=0, le=1000)
    # Soft limit on back-to-back slots for a class (hard limits are rules).
    preferred_max_consecutive: int = Field(default=4, ge=1, le=12)
