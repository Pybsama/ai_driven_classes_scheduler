"""Second solving step: give every placed session a concrete room, preferring the
room it had before and keeping each class in as few rooms as possible."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from ortools.sat.python import cp_model

from app.domain.models import Requirement, RoomType
from app.engine.modules.rooms import capacity_of
from app.engine.types import Problem


@dataclass
class Placement:
    requirement: Requirement
    start: int
    pinned: bool = False
    pinned_room: Optional[str] = None
    room_id: Optional[str] = None


def assign_rooms(problem: Problem, placements: list[Placement], num_workers: int) -> set[RoomType]:
    """Fills in `room_id` on every placement it can. Returns the room types for which
    no consistent assignment was found."""
    by_type: dict[RoomType, list[Placement]] = defaultdict(list)
    for placement in placements:
        if placement.room_id is None:
            by_type[placement.requirement.required_room_type].append(placement)

    blocked = problem.blocked_rooms()
    previous_rooms = {
        (p.requirement_id, problem.grid.position(p.day, p.slot_index)): p.room_id for p in problem.spec.previous
    }
    failed: set[RoomType] = set()
    for room_type, items in by_type.items():
        model = cp_model.CpModel()
        choice: dict[tuple[int, str], cp_model.IntVar] = {}
        usage: dict[tuple[str, int], list] = defaultdict(list)
        home: dict[tuple[str, str], cp_model.IntVar] = {}
        rewards = []
        for i, item in enumerate(items):
            positions = problem.covered(item.requirement, item.start)
            options = []
            for room in problem.rooms_for(item.requirement):
                if capacity_of(room) < problem.demand(item.requirement):
                    continue
                if any((room.id, p) in blocked for p in positions):
                    continue
                if item.pinned_room and room.id != item.pinned_room:
                    continue
                var = model.new_bool_var(f"y_{i}_{room.id}")
                choice[(i, room.id)] = var
                options.append(var)
                for position in positions:
                    usage[(room.id, position)].append(var)
                key = (problem.class_name(item.requirement), room.id)
                if key not in home:
                    home[key] = model.new_bool_var(f"home_{len(home)}")
                model.add_implication(var, home[key])
                if previous_rooms.get((item.requirement.id, item.start)) == room.id:
                    rewards.append(var)
            if not options:
                failed.add(room_type)
                break
            model.add_exactly_one(options)
        if room_type in failed:
            continue
        for (room_id, _), variables in usage.items():
            limit = problem.rooms[room_id].max_parallel_classes
            if len(variables) > limit:
                model.add(sum(variables) <= limit)
        model.minimize(sum(home.values()) - 20 * sum(rewards))

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = 3.0
        solver.parameters.num_workers = num_workers
        if solver.solve(model) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            failed.add(room_type)
            continue
        for (i, room_id), var in choice.items():
            if solver.value(var):
                items[i].room_id = room_id
    return failed
