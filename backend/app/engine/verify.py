"""
Independent audit of a finished timetable. It shares no code with the CP-SAT model,
so a modelling mistake cannot also hide here. Used on every solved run and by tests.
Also computes the school-facing quality metrics.
"""

from __future__ import annotations

from collections import Counter, defaultdict

from app.constraints.catalog import RuleType
from app.domain.models import EmploymentType
from app.engine.types import Assignment, Problem


def _positions(problem: Problem, a: Assignment) -> list[int]:
    start = problem.grid.position(a.day, a.slot_index)
    return list(range(start, start + a.duration_slots))


def _day_loads(problem: Problem, assignments) -> dict[int, set[int]]:
    loads: dict[int, set[int]] = defaultdict(set)
    for a in assignments:
        for p in _positions(problem, a):
            loads[a.day].add(problem.grid.slots[p].slot_index)
    return loads


def _gaps(indices: set[int]) -> int:
    return max(indices) - min(indices) + 1 - len(indices) if indices else 0


def _longest_run(problem: Problem, positions: set[int]) -> int:
    best = 0
    for block in problem.grid.block_positions.values():
        run = 0
        for p in block:
            run = run + 1 if p in positions else 0
            best = max(best, run)
    return best


def _by_view(problem: Problem, assignments):
    for view, requirements in problem.views.items():
        ids = {r.id for r in requirements}
        yield view, [a for a in assignments if a.requirement_id in ids]


def violations(problem: Problem, assignments: list[Assignment]) -> list[str]:
    found: list[str] = []
    grid = problem.grid

    placed = Counter(a.requirement_id for a in assignments)
    for requirement in problem.spec.requirements:
        if placed[requirement.id] != requirement.sessions_per_week:
            found.append(f"frequency: {requirement.id} placed {placed[requirement.id]} times, "
                         f"expected {requirement.sessions_per_week}")

    for a in assignments:
        positions = _positions(problem, a)
        if len({grid.slots[p].block for p in positions}) != 1:
            found.append(f"break: {a.requirement_id} straddles a break")
        requirement = problem.requirements[a.requirement_id]
        room = problem.rooms[a.room_id]
        if room not in problem.rooms_for(requirement):
            found.append(f"room type: {a.requirement_id} in {room.name}")
        if room.capacity is not None and room.capacity < problem.demand(requirement):
            found.append(f"capacity: {a.requirement_id} in {room.name}")

    for follower, lead in problem.followers.items():
        times = {rid: sorted((a.day, a.slot_index) for a in assignments if a.requirement_id == rid)
                 for rid in (follower, lead)}
        if times[follower] != times[lead]:
            found.append(f"lab pair apart: {lead} / {follower}")

    def overlaps(items, label: str, limit: int = 1) -> None:
        used = Counter(p for a in items for p in _positions(problem, a))
        for position, count in used.items():
            if count > limit:
                slot = grid.slots[position]
                found.append(f"double booking: {label} on day {slot.day} at {slot.start_time}")

    by_teacher, by_room = defaultdict(list), defaultdict(list)
    for a in assignments:
        by_teacher[a.teacher_id].append(a)
        by_room[a.room_id].append(a)
    for teacher_id, items in by_teacher.items():
        overlaps(items, f"teacher {teacher_id}")
        teacher = problem.teachers[teacher_id]
        for day, indices in _day_loads(problem, items).items():
            if len(indices) > teacher.max_daily_slots:
                found.append(f"daily limit: teacher {teacher_id} day {day}")
            if teacher.max_gaps_per_day is not None and _gaps(indices) > teacher.max_gaps_per_day:
                found.append(f"gap limit: teacher {teacher_id} day {day}")
    for room_id, items in by_room.items():
        overlaps(items, f"room {room_id}", problem.rooms[room_id].max_parallel_classes)
    for view, items in _by_view(problem, assignments):
        overlaps(items, f"class {view[0]} {view[1].value}")

    for (room_id, position), rules in problem.blocked_rooms().items():
        if any(position in _positions(problem, a) for a in by_room.get(room_id, [])):
            found.append(f"room blocked: {rules[0].id}")

    for rule in problem.rules:
        if not rule.is_hard:
            continue
        p = rule.params
        if rule.type == RuleType.BLOCK_TIME and p["target_type"] != "ROOM":
            blocked = grid.positions_overlapping(p["days"], p["start_time"], p["end_time"])
            ids = {r.id for r in problem.targeted(p["target_type"], p.get("target_id"))}
            if any(a.requirement_id in ids and blocked.intersection(_positions(problem, a)) for a in assignments):
                found.append(f"blocked time: {rule.id}")
        elif rule.type == RuleType.PIN_SESSION:
            if p["requirement_id"] in problem.requirements and not any(
                a.requirement_id == p["requirement_id"] and a.day == p["day"] and a.slot_index == p["slot_index"]
                and (p["room_id"] is None or a.room_id == p["room_id"])
                for a in assignments
            ):
                found.append(f"pin ignored: {rule.id}")
        elif rule.type in (RuleType.MAX_DAILY_SLOTS, RuleType.MAX_CONSECUTIVE):
            if p["target_type"] == "TEACHER":
                groups = [items for t, items in by_teacher.items() if p.get("target_id") in (None, t)]
            else:
                groups = [items for v, items in _by_view(problem, assignments) if p.get("target_id") in (None, v[0])]
            for items in groups:
                if rule.type == RuleType.MAX_DAILY_SLOTS:
                    bad = any(len(i) > p["max_slots"] for i in _day_loads(problem, items).values())
                else:
                    taken = {q for a in items for q in _positions(problem, a)}
                    bad = _longest_run(problem, taken) > p["max_slots"]
                if bad:
                    found.append(f"load rule broken: {rule.id}")
        elif rule.type == RuleType.MIN_FREE_DAYS and p["target_id"] in by_teacher:
            used = {a.day for a in by_teacher[p["target_id"]]}
            if len(grid.days) - len(used) < p["days_count"]:
                found.append(f"free days: {rule.id}")
    return found


def quality_metrics(problem: Problem, assignments: list[Assignment]) -> dict[str, int]:
    by_teacher = defaultdict(list)
    for a in assignments:
        by_teacher[a.teacher_id].append(a)
    teacher_gaps = vacataire_gaps = 0
    for teacher_id, items in by_teacher.items():
        gaps = sum(_gaps(i) for i in _day_loads(problem, items).values())
        teacher_gaps += gaps
        if problem.teachers[teacher_id].employment_type == EmploymentType.VACATAIRE_PART_TIME:
            vacataire_gaps += gaps
    class_gaps = sum(
        _gaps(i) for _, items in _by_view(problem, assignments) for i in _day_loads(problem, items).values()
    )
    heavy_afternoon = sum(
        1
        for a in assignments
        if problem.requirements[a.requirement_id].heavy_subject
        for p in _positions(problem, a)
        if not problem.grid.slots[p].is_peak_morning
    )
    metrics = {
        "sessions_placed": len(assignments),
        "teacher_dead_hours": teacher_gaps,
        "vacataire_dead_hours": vacataire_gaps,
        "class_dead_hours": class_gaps,
        "heavy_slots_in_afternoon": heavy_afternoon,
    }
    if problem.spec.previous:
        before = Counter((p.requirement_id, p.day, p.slot_index) for p in problem.spec.previous)
        after = Counter((a.requirement_id, a.day, a.slot_index) for a in assignments)
        metrics["sessions_moved"] = sum((after - before).values())
    return metrics
