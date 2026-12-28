"""
Turns raw tables into a typed Roster, resolving cross-references and reporting every
problem with its spreadsheet row. Records matching existing ones (by natural key) keep
their ids, so pins and rules survive a re-import.
"""

from __future__ import annotations

import difflib
import math
import uuid

from pydantic import ValidationError

from app.domain.models import (
    ClassGroup,
    EmploymentType,
    Requirement,
    Room,
    RoomType,
    Roster,
    Subgroup,
    Teacher,
)
from app.ingestion import normalize as n
from app.ingestion.readers import Table
from app.ingestion.report import Issue, error, warning

ORDER = ("teachers", "rooms", "classes", "requirements")


def teacher_keys(teacher: Teacher) -> list[str]:
    return [k for k in (f"code:{n.fold(teacher.code)}" if teacher.code else "",
                        f"name:{n.fold(teacher.full_name)}") if k]


def group_key(class_name: str, subgroup: Subgroup) -> tuple:
    return n.fold(class_name), subgroup


def requirement_key(r: Requirement) -> tuple:
    return (r.class_group_id, n.fold(r.subject_name), r.teacher_id, r.required_room_type, r.duration_slots, r.mode)


class _Row:
    """One spreadsheet row; collects its own problems."""

    def __init__(self, table: Table, number: int, values: dict, issues: list[Issue]):
        self.table, self.number, self.values, self.issues = table, number, values, issues
        self.failed = False

    def where(self, column: str = "") -> dict:
        return {"sheet": self.table.sheet, "row": self.number, "column": column}

    def text(self, key: str) -> str:
        return n.text(self.values.get(key))

    def required(self, key: str) -> str:
        value = self.text(key)
        if not value:
            self.fail("MISSING_VALUE", f"'{key}' is empty.", key)
        return value

    def number_of(self, key: str):
        try:
            return n.integer(self.values.get(key))
        except ValueError as exc:
            self.fail("BAD_VALUE", f"{key}: {exc}.", key)
            return None

    def choice(self, key: str, parser, default, code: str, expected: str):
        raw = self.text(key)
        if not raw:
            return default
        parsed = parser(raw)
        if parsed is None:
            self.fail(code, f"'{raw}' is not a valid {key.replace('_', ' ')}. Expected {expected}.", key)
            return default
        return parsed

    def fail(self, code: str, message: str, column: str = "") -> None:
        self.failed = True
        self.issues.append(error(code, message, **self.where(column)))

    def build(self, model, **fields):
        if self.failed:
            return None
        try:
            return model(**{k: v for k, v in fields.items() if v is not None})
        except ValidationError as exc:
            for item in exc.errors():
                field = str(item["loc"][0]) if item["loc"] else ""
                self.fail("BAD_VALUE", f"{field}: {item['msg']}.", field)
            return None


class RosterBuilder:
    def __init__(self, existing: Roster, replace: bool):
        self.existing = existing
        self.replace = replace
        # When merging, rows may refer to records already stored.
        base = Roster() if replace else existing.model_copy(deep=True)
        self.teachers = {t.id: t for t in base.teachers}
        self.rooms = {r.id: r for r in base.rooms}
        self.groups = {g.id: g for g in base.class_groups}
        self.requirements = {r.id: r for r in base.requirements}
        self.issues: list[Issue] = []
        self.rows: dict[str, tuple[str, int]] = {}
        self._known_teachers = {k: t.id for t in existing.teachers for k in teacher_keys(t)}
        self._known_rooms = {n.fold(r.name): r.id for r in existing.rooms}
        self._known_groups = {group_key(g.class_name, g.subgroup): g.id for g in existing.class_groups}
        self._known_requirements = {requirement_key(r): r.id for r in existing.requirements}
        self._seen: set = set()

    def build(self, tables: list[Table]) -> Roster:
        handlers = {"teachers": self._teacher, "rooms": self._room, "classes": self._class,
                    "requirements": self._requirement}
        for kind in ORDER:
            for table in (t for t in tables if t.kind == kind):
                for number, values in table.rows:
                    handlers[kind](_Row(table, number, values, self.issues))
        return Roster(teachers=list(self.teachers.values()), rooms=list(self.rooms.values()),
                      class_groups=list(self.groups.values()), requirements=list(self.requirements.values()))

    def _unique(self, row: _Row, key: tuple, label: str) -> bool:
        if key in self._seen:
            row.fail("DUPLICATE", f"{label} appears more than once.")
            return False
        self._seen.add(key)
        return True

    def _store(self, bucket: dict, record, row: _Row) -> None:
        bucket[record.id] = record
        self.rows[record.id] = (row.table.sheet, row.number)

    def _teacher(self, row: _Row) -> None:
        name = row.required("full_name")
        code = row.text("code")
        kind = row.choice("employment_type", n.employment_type, EmploymentType.FULL_TIME,
                          "UNKNOWN_EMPLOYMENT_TYPE", "full time or vacataire")
        weekly, daily, gaps = (row.number_of(k) for k in
                               ("max_weekly_slots", "max_daily_slots", "max_gaps_per_day"))
        if row.failed or not self._unique(row, ("teacher", n.fold(code or name)), f"Teacher '{code or name}'"):
            return
        probe = Teacher(id="probe", code=code, full_name=name)
        record_id = next((self._known_teachers[k] for k in teacher_keys(probe) if k in self._known_teachers),
                         str(uuid.uuid4()))
        record = row.build(Teacher, id=record_id, code=code, full_name=name, employment_type=kind,
                           max_weekly_slots=weekly, max_daily_slots=daily, max_gaps_per_day=gaps)
        if record:
            self._store(self.teachers, record, row)

    def _room(self, row: _Row) -> None:
        name = row.required("name")
        kind = row.choice("room_type", n.room_type, RoomType.STANDARD, "UNKNOWN_ROOM_TYPE",
                          ", ".join(t.value for t in RoomType))
        capacity = row.number_of("capacity")
        parallel = row.number_of("max_parallel_classes")
        dedicated = row.text("subject")
        if row.failed or not self._unique(row, ("room", n.fold(name)), f"Room '{name}'"):
            return
        record = row.build(Room, id=self._known_rooms.get(n.fold(name), str(uuid.uuid4())), name=name,
                           room_type=kind, capacity=capacity or None, max_parallel_classes=parallel,
                           subject=dedicated)
        if record:
            self._store(self.rooms, record, row)

    def _class(self, row: _Row) -> None:
        name = row.required("class_name")
        part = row.choice("subgroup", n.subgroup, Subgroup.FULL, "UNKNOWN_SUBGROUP", "FULL, A or B")
        count = row.number_of("student_count")
        if count is None and not row.failed:
            row.fail("MISSING_VALUE", "'student_count' is empty.", "student_count")
        if row.failed or not self._unique(row, ("class", group_key(name, part)), f"Class '{name}' ({part.value})"):
            return
        record = row.build(ClassGroup, id=self._known_groups.get(group_key(name, part), str(uuid.uuid4())),
                           class_name=name, subgroup=part, student_count=count,
                           grade_level=row.text("grade_level"), track=row.text("track"))
        if record:
            self._store(self.groups, record, row)

    def _find_teacher(self, row: _Row, reference: str):
        wanted = n.fold(reference)
        by_code = [t for t in self.teachers.values() if t.code and n.fold(t.code) == wanted]
        matches = by_code or [t for t in self.teachers.values() if n.fold(t.full_name) == wanted]
        if len(matches) == 1:
            return matches[0]
        if matches:
            row.fail("AMBIGUOUS_TEACHER", f"Several teachers match '{reference}'; use the teacher code.", "teacher")
            return None
        names = {t.full_name: t for t in self.teachers.values()}
        close = difflib.get_close_matches(reference, names, n=1, cutoff=0.7)
        hint = f" Did you mean '{close[0]}'?" if close else ""
        row.fail("UNKNOWN_TEACHER", f"Teacher '{reference}' is not in the teachers list.{hint}", "teacher")
        return None

    def _find_group(self, row: _Row, class_name: str, part: Subgroup):
        by_key = {group_key(g.class_name, g.subgroup): g for g in self.groups.values()}
        found = by_key.get(group_key(class_name, part))
        if found:
            return found
        full = by_key.get(group_key(class_name, Subgroup.FULL))
        if full and part != Subgroup.FULL:
            half = math.ceil(full.student_count / 2) if part == Subgroup.GRP_A else full.student_count // 2
            created = ClassGroup(
                id=self._known_groups.get(group_key(full.class_name, part), str(uuid.uuid4())),
                class_name=full.class_name, subgroup=part, student_count=max(1, half),
                grade_level=full.grade_level, track=full.track)
            self.groups[created.id] = created
            self.rows[created.id] = (row.table.sheet, row.number)
            self.issues.append(warning(
                "SUBGROUP_CREATED", f"{created.label} was not listed; created it with {created.student_count} "
                "students (half the class).", **row.where("subgroup")))
            return created
        names = sorted({g.class_name for g in self.groups.values()})
        close = difflib.get_close_matches(class_name, names, n=1, cutoff=0.6)
        hint = f" Did you mean '{close[0]}'?" if close else ""
        row.fail("UNKNOWN_CLASS", f"Class '{class_name}' is not in the classes list.{hint}", "class_name")
        return None

    def _requirement(self, row: _Row) -> None:
        class_name = row.required("class_name")
        subject = row.required("subject_name")
        reference = row.required("teacher")
        part = row.choice("subgroup", n.subgroup, Subgroup.FULL, "UNKNOWN_SUBGROUP", "FULL, A or B")
        room_kind = row.choice("required_room_type", n.room_type, RoomType.STANDARD, "UNKNOWN_ROOM_TYPE",
                               ", ".join(t.value for t in RoomType))
        mode = row.choice("mode", n.schedule_mode, None, "UNKNOWN_MODE", "STANDARD, RAMADAN or EXAM")
        sessions = row.number_of("sessions_per_week")
        duration = row.number_of("duration_slots")
        if duration is not None and duration not in (1, 2):
            row.fail("BAD_DURATION", f"A session lasts 1 or 2 slots, not {duration}. Split longer lessons.",
                     "duration_slots")
        try:
            heavy = n.boolean(row.values.get("heavy_subject"))
        except ValueError as exc:
            row.fail("BAD_VALUE", f"heavy_subject: {exc}.", "heavy_subject")
            heavy = None
        try:
            fortnightly = n.boolean(row.values.get("fortnightly"))
        except ValueError as exc:
            row.fail("BAD_VALUE", f"fortnightly: {exc}.", "fortnightly")
            fortnightly = None
        teacher = self._find_teacher(row, reference) if reference else None
        group = self._find_group(row, class_name, part) if class_name else None
        if row.failed or not teacher or not group:
            return
        probe = Requirement(id="probe", class_group_id=group.id, subject_name=subject, teacher_id=teacher.id,
                            required_room_type=room_kind, duration_slots=duration or 1, mode=mode)
        key = requirement_key(probe)
        if not self._unique(row, ("requirement", key), f"Lesson '{subject}' for {group.label} with the same teacher"):
            return
        record = row.build(Requirement, id=self._known_requirements.get(key, str(uuid.uuid4())),
                           class_group_id=group.id, subject_name=subject, teacher_id=teacher.id,
                           required_room_type=room_kind, sessions_per_week=sessions, duration_slots=duration,
                           heavy_subject=heavy, mode=mode, fortnightly=fortnightly,
                           pair_label=row.text("pair_label"))
        if record:
            self._store(self.requirements, record, row)
