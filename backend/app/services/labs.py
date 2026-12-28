"""
Restructures a school whose every practical subject was entered as full-class lab
lessons into the usual lycée pattern:

- "theory" subjects (e.g. physics, SVT) keep their weekly hours in a classroom and
  gain one lab block, attended by groups A and B on alternate weeks;
- other practical subjects stay entirely in their own labs, their weekly hours grouped
  into lab blocks with the same alternation;
- a class's lab blocks are paired so both halves are busy and swap the next week.
"""

from __future__ import annotations

import math
import uuid
from collections import defaultdict
from dataclasses import dataclass, field

from app.domain.models import Requirement, Room, RoomType, Roster, subject_key

LAB_SLOTS = 2  # a 1.5 h practical reserves two one-hour slots


@dataclass
class LabSetup:
    # theory+lab subjects: subject -> lab room type
    with_theory: dict[str, RoomType]
    # lab-only subjects: subject -> lab room type, each given its own rooms
    lab_only: dict[str, RoomType]
    # existing rooms to retype: room name -> type
    retype: dict[str, RoomType] = field(default_factory=dict)
    rooms_per_subject: int = 2
    seats: int = 24


@dataclass
class LabPlan:
    roster: Roster
    notes: list[str] = field(default_factory=list)
    overloaded: list[str] = field(default_factory=list)


def restructure_labs(roster: Roster, setup: LabSetup) -> LabPlan:
    """Returns a changed copy. Already-fortnightly lessons are left alone, so running
    it twice changes nothing."""
    plan = LabPlan(roster=roster.model_copy(deep=True))
    data = plan.roster
    theory = {subject_key(k): v for k, v in setup.with_theory.items()}
    only = {subject_key(k): (k, v) for k, v in setup.lab_only.items()}

    for room in data.rooms:
        if room.name in setup.retype:
            room.room_type = setup.retype[room.name]

    done = {(r.class_group_id, subject_key(r.subject_name)) for r in data.requirements if r.fortnightly}
    lessons: list[Requirement] = []
    new_labs = 0
    for requirement in data.requirements:
        key = subject_key(requirement.subject_name)
        if requirement.fortnightly or requirement.mode is not None:
            lessons.append(requirement)
        elif key in theory and requirement.required_room_type != RoomType.STANDARD:
            lessons.append(requirement.model_copy(update={"required_room_type": RoomType.STANDARD}))
            lab_name = f"TP {requirement.subject_name}"
            if (requirement.class_group_id, subject_key(lab_name)) not in done:
                lessons.append(Requirement(
                    id=str(uuid.uuid4()), class_group_id=requirement.class_group_id, subject_name=lab_name,
                    teacher_id=requirement.teacher_id, required_room_type=theory[key], sessions_per_week=1,
                    duration_slots=LAB_SLOTS, fortnightly=True))
                new_labs += 1
        elif key in only:
            hours = requirement.sessions_per_week * requirement.duration_slots
            lessons.append(requirement.model_copy(update={
                "required_room_type": only[key][1], "fortnightly": True, "duration_slots": LAB_SLOTS,
                "sessions_per_week": math.ceil(hours / LAB_SLOTS)}))
        else:
            lessons.append(requirement)
    data.requirements = lessons
    plan.notes.append(f"{new_labs} lab block(s) added next to classroom hours.")

    existing = {subject_key(r.name) for r in data.rooms}
    for subject, room_type in setup.lab_only.items():
        for number in range(1, setup.rooms_per_subject + 1):
            name = f"Labo {subject} {number}"
            if subject_key(name) not in existing:
                data.rooms.append(Room(id=str(uuid.uuid4()), name=name, room_type=room_type, capacity=setup.seats,
                                       subject=subject))

    paired, single = _pair(data.requirements, list(theory))
    plan.notes.append(f"{paired} lab pair(s); {single} lab(s) without a partner (the other half is free then).")

    load: dict[str, int] = defaultdict(int)
    for r in data.requirements:
        if r.mode is None:
            load[r.teacher_id] += r.sessions_per_week * r.duration_slots
    plan.overloaded = [
        f"{t.full_name}: {load[t.id]} slots, maximum {t.max_weekly_slots}"
        for t in data.teachers if load[t.id] > t.max_weekly_slots
    ]
    return plan


def _pair(requirements: list[Requirement], preferred: list[str]) -> tuple[int, int]:
    """Pairs each class's unpaired lab blocks two by two (same weekly count, different
    teachers), theory-subject labs together first."""
    by_class: dict[str, list[Requirement]] = defaultdict(list)
    for r in requirements:
        if r.fortnightly and not r.pair_label and r.mode is None:
            by_class[r.class_group_id].append(r)

    def rank(r: Requirement):
        name = subject_key(r.subject_name).removeprefix("tp ")
        return (preferred.index(name) if name in preferred else len(preferred), name, r.id)

    paired = single = 0
    for items in by_class.values():
        waiting = sorted(items, key=rank)
        number = 0
        while waiting:
            first = waiting.pop(0)
            partner = next((r for r in waiting if r.teacher_id != first.teacher_id
                            and r.sessions_per_week == first.sessions_per_week), None)
            if partner is None:
                single += 1
                continue
            waiting.remove(partner)
            number += 1
            paired += 1
            first.pair_label = partner.pair_label = f"P{number}"
    return paired, single
