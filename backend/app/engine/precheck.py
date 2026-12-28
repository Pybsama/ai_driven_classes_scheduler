"""
Fast arithmetic checks run before the solver. Each one is a *proof* that no timetable
can exist, stated in school terms - far clearer than a solver's bare "infeasible".
"""

from __future__ import annotations

from collections import defaultdict
from itertools import combinations

from app.constraints.describe import Names, describe
from app.domain.models import DAY_NAMES, Subgroup
from app.engine.modules.rooms import capacity_of
from app.engine.types import Diagnostic, Problem


def _hours(requirements) -> int:
    return sum(r.sessions_per_week * r.duration_slots for r in requirements)


def reference_problems(problem: Problem) -> list[Diagnostic]:
    """Broken input data. These make the problem invalid rather than infeasible."""
    issues = []
    for requirement in problem.spec.requirements:
        if requirement.teacher_id not in problem.teachers:
            issues.append(Diagnostic(code="UNKNOWN_TEACHER",
                                     message=f"{requirement.subject_name}: its teacher no longer exists."))
        if requirement.class_group_id not in problem.groups:
            issues.append(Diagnostic(code="UNKNOWN_CLASS",
                                     message=f"{requirement.subject_name}: its class no longer exists."))
    return issues


def _blocked_positions(problem: Problem, requirements) -> dict[str, dict[int, list]]:
    """requirement id -> position -> hard BLOCK_TIME rules covering it."""
    blocked: dict[str, dict[int, list]] = defaultdict(lambda: defaultdict(list))
    wanted = {r.id for r in requirements}
    for rule in problem.rules:
        p = rule.params
        if rule.type.value != "BLOCK_TIME" or not rule.is_hard or p["target_type"] == "ROOM":
            continue
        positions = problem.grid.positions_overlapping(p["days"], p["start_time"], p["end_time"])
        for requirement in problem.targeted(p["target_type"], p.get("target_id")):
            if requirement.id in wanted:
                for position in positions:
                    blocked[requirement.id][position].append(rule)
    return blocked


def feasibility_problems(problem: Problem) -> list[Diagnostic]:
    issues: list[Diagnostic] = []
    grid = problem.grid
    names = Names(_roster(problem))
    blocked = _blocked_positions(problem, problem.spec.requirements)

    # Every lesson needs a suitable room and at least enough possible start times.
    for requirement in problem.spec.requirements:
        label = names.requirements[requirement.id]
        rooms = problem.rooms_for(requirement)
        if not rooms:
            issues.append(Diagnostic(
                code="NO_ROOM_OF_TYPE",
                message=f"{label} needs a {requirement.required_room_type.value} room but none exists.",
                suggestion="Add such a room or change the lesson's required room type.",
            ))
        elif max(capacity_of(r) for r in rooms) < problem.demand(requirement):
            issues.append(Diagnostic(
                code="ROOM_TOO_SMALL",
                message=f"{label}: {problem.demand(requirement)} students, but the largest "
                f"{requirement.required_room_type.value} room seats {max(capacity_of(r) for r in rooms)}.",
                suggestion="Split the class into groups, or correct the room capacity.",
            ))
        starts = grid.starts_for(requirement.duration_slots)
        open_starts = [
            s for s in starts
            if not any(p in blocked.get(requirement.id, {}) for p in problem.covered(requirement, s))
        ]
        if len(open_starts) < requirement.sessions_per_week:
            rules = {r.id: r for p in blocked.get(requirement.id, {}).values() for r in p}
            reasons = "; ".join(describe(r, names) for r in rules.values())
            issues.append(Diagnostic(
                code="NOT_ENOUGH_START_TIMES",
                message=f"{label} needs {requirement.sessions_per_week} session(s) of "
                f"{requirement.duration_slots} slot(s) but only {len(open_starts)} start time(s) remain."
                + (f" Blocking rules: {reasons}." if reasons else ""),
                suggestion="Relax one of the blocking rules or reduce the weekly sessions.",
                rule_ids=list(rules),
            ))

    # Teacher load against their weekly maximum and actual availability.
    for teacher_id, requirements in problem.by_teacher.items():
        teacher = problem.teachers[teacher_id]
        needed = _hours(requirements)
        if needed > teacher.max_weekly_slots:
            issues.append(Diagnostic(
                code="TEACHER_OVER_WEEKLY_LIMIT",
                message=f"{teacher.full_name} is assigned {needed} slots but their weekly maximum is "
                f"{teacher.max_weekly_slots}.",
                suggestion="Move some lessons to another teacher or raise the weekly maximum.",
            ))
        # Slots at which at least one of this teacher's lessons is still allowed.
        free = {
            s.position for s in grid.slots
            if any(s.position not in blocked.get(r.id, {}) for r in requirements)
        }
        available = sum(
            min(teacher.max_daily_slots, len(free.intersection(positions)))
            for positions in grid.day_positions.values()
        )
        if needed > available:
            rules = {r.id: r for q in requirements for p in blocked.get(q.id, {}).values() for r in p}
            reasons = "; ".join(describe(r, names) for r in rules.values())
            issues.append(Diagnostic(
                code="TEACHER_NOT_AVAILABLE_ENOUGH",
                message=f"{teacher.full_name} must teach {needed} slots but can only be placed in {available} "
                f"(daily maximum {teacher.max_daily_slots}"
                + (f"; rules: {reasons}" if reasons else "") + ").",
                suggestion="Open more of this teacher's availability or reassign lessons.",
                rule_ids=list(rules),
            ))

    for (class_name, subgroup), requirements in problem.views.items():
        needed = _hours(requirements)
        if needed > len(grid):
            half = "" if subgroup == Subgroup.FULL else f" ({subgroup.value})"
            issues.append(Diagnostic(
                code="CLASS_OVER_WEEK",
                message=f"Class {class_name}{half} needs {needed} slots but the week only has {len(grid)}.",
                suggestion="Reduce hours or add time slots.",
            ))

    # Room supply per type.
    pools = defaultdict(list)
    for requirement in problem.spec.requirements:
        usable = tuple(r.id for r in problem.rooms_for(requirement))
        pools[(requirement.required_room_type, usable)].append(requirement)
    room_blocks = problem.blocked_rooms()
    for (room_type, usable), requirements in pools.items():
        rooms = [problem.rooms[i] for i in usable]
        if not rooms:
            continue
        supply = sum(r.max_parallel_classes for r in rooms for p in range(len(grid)) if (r.id, p) not in room_blocks)
        needed = _hours(requirements)
        if needed > supply:
            issues.append(Diagnostic(
                code="NOT_ENOUGH_ROOMS",
                message=f"{room_type.value} lessons need {needed} room-slots; the {len(rooms)} room(s) offer {supply}.",
                suggestion="Add a room of this type or reduce those lessons.",
            ))

    issues.extend(_pin_problems(problem, names, blocked))
    return issues


def _pin_problems(problem: Problem, names: Names, blocked) -> list[Diagnostic]:
    issues = []
    valid = []
    count: dict[str, int] = defaultdict(int)
    room_blocks = problem.blocked_rooms()
    for rule, requirement, position in problem.pins():
        text = describe(rule, names)
        count[requirement.id] += 1
        if position is None or position not in problem.grid.starts_for(requirement.duration_slots):
            issues.append(Diagnostic(code="PIN_OFF_GRID", rule_ids=[rule.id],
                                     message=f"{text}: the lesson cannot start in that slot.",
                                     suggestion="Remove or move this pin."))
            continue
        positions = set(problem.covered(requirement, position))
        clashing = {r.id: r for p in positions for r in blocked.get(requirement.id, {}).get(p, [])}
        room_id = rule.params["room_id"]
        if room_id:
            clashing.update({r.id: r for p in positions for r in room_blocks.get((room_id, p), [])})
        for other in clashing.values():
            issues.append(Diagnostic(code="PIN_ON_BLOCKED_TIME", rule_ids=[rule.id, other.id],
                                     message=f"{text} contradicts: {describe(other, names)}.",
                                     suggestion="Remove the pin or the blocking rule."))
        room = problem.rooms.get(room_id) if room_id else None
        if room and room.capacity is not None and room.capacity < problem.demand(requirement):
            issues.append(Diagnostic(code="PIN_ROOM_TOO_SMALL", rule_ids=[rule.id],
                                     message=f"{text}: {room.name} seats {room.capacity}, the group has "
                                     f"{problem.demand(requirement)} students.",
                                     suggestion="Pin the time without a room, or pick a larger room."))
        valid.append((rule, requirement, positions))

    for requirement_id, pins in count.items():
        wanted = problem.requirements[requirement_id].sessions_per_week
        if pins > wanted:
            issues.append(Diagnostic(code="TOO_MANY_PINS",
                                     message=f"{names.requirements[requirement_id]} has {pins} pins but only "
                                     f"{wanted} weekly session(s)."))

    for (rule_a, a, pos_a), (rule_b, b, pos_b) in combinations(valid, 2):
        shared = pos_a & pos_b
        if not shared:
            continue
        why = None
        if a.teacher_id == b.teacher_id:
            why = f"teacher {problem.teachers[a.teacher_id].full_name}"
        elif any(a in v and b in v for v in problem.views.values()):
            why = f"class {problem.class_name(a)}"
        if why:
            day = DAY_NAMES[problem.grid.slots[min(shared)].day]
            issues.append(Diagnostic(code="PIN_CONFLICT", rule_ids=[rule_a.id, rule_b.id],
                                     message=f"Two pinned sessions on {day} both need {why}.",
                                     suggestion="Remove one of the two pins."))

    pinned_rooms: dict[tuple[str, int], list] = defaultdict(list)
    for rule, _, positions in valid:
        if rule.params["room_id"]:
            for position in positions:
                pinned_rooms[(rule.params["room_id"], position)].append(rule)
    reported = set()
    for (room_id, position), rules in sorted(pinned_rooms.items()):
        room = problem.rooms.get(room_id)
        if room and len(rules) > room.max_parallel_classes and room_id not in reported:
            reported.add(room_id)
            day = DAY_NAMES[problem.grid.slots[position].day]
            issues.append(Diagnostic(
                code="PIN_CONFLICT", rule_ids=[r.id for r in rules],
                message=f"{len(rules)} sessions are pinned to room {room.name} at the same time on {day}; "
                f"it takes {room.max_parallel_classes}.",
                suggestion="Remove one of these pins."))
    return issues


def _roster(problem: Problem):
    from app.domain.models import Roster

    return Roster(
        teachers=problem.spec.teachers,
        rooms=problem.spec.rooms,
        class_groups=problem.spec.class_groups,
        requirements=problem.spec.requirements,
    )
