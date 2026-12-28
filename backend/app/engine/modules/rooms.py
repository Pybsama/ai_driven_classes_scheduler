"""
Room supply and capacity.

Instead of one variable per (session, start, room), the main model only counts: in
every slot, for every room type and capacity level, the sessions too big for the
smaller rooms must not outnumber the places in the rooms big enough for them (a room
offers `max_parallel_classes` places). Concrete rooms are
chosen afterwards (engine/room_assignment.py). In the rare case where that second
step cannot keep one room across a double session, the solver re-runs with explicit
room variables for the affected room type only (`exact_room_types`).
"""

from collections import defaultdict

from app.domain.models import Requirement, Room
from app.engine.context import BuildContext

UNLIMITED = 10**6


def capacity_of(room: Room) -> int:
    return room.capacity if room.capacity is not None else UNLIMITED


class RoomSupply:
    name = "rooms"

    def apply(self, ctx: BuildContext) -> None:
        # Lessons sharing the same set of usable rooms form one pool; pools are disjoint.
        pools: dict = defaultdict(list)
        for requirement in ctx.problem.spec.requirements:
            usable = tuple(r.id for r in ctx.problem.rooms_for(requirement))
            pools[(requirement.required_room_type, usable)].append(requirement)

        blocked = ctx.problem.blocked_rooms()
        for (room_type, usable), requirements in pools.items():
            rooms = [ctx.problem.rooms[i] for i in usable]
            largest = max((capacity_of(r) for r in rooms), default=0)
            self._forbid_oversized(ctx, requirements, largest)
            if room_type in ctx.exact_room_types:
                self._exact(ctx, requirements, rooms, blocked)
            else:
                self._counting(ctx, requirements, rooms, blocked)

    def _forbid_oversized(self, ctx: BuildContext, requirements: list[Requirement], largest: int) -> None:
        for requirement in requirements:
            if ctx.problem.demand(requirement) > largest:
                for start in ctx.starts[requirement.id]:
                    ctx.model.add(ctx.x[(requirement.id, start)] == 0)

    def _counting(self, ctx, requirements, rooms, blocked) -> None:
        previous = 0
        for level in sorted({capacity_of(r) for r in rooms}):
            needing = [r for r in requirements if previous < ctx.problem.demand(r)]
            big_enough = [r for r in rooms if capacity_of(r) >= level]
            previous = level
            for position in range(len(ctx.grid)):
                variables = ctx.occupancy(needing, position)
                if not variables:
                    continue
                supply = sum(r.max_parallel_classes for r in big_enough)
                reserved = []
                for room in big_enough:
                    rules = blocked.get((room.id, position))
                    if not rules:
                        continue
                    if ctx.relax:
                        reserved.append(room.max_parallel_classes * _block_guard(ctx, room, rules[0]))
                    else:
                        supply -= room.max_parallel_classes
                if len(variables) > supply or reserved:
                    ctx.model.add(sum(variables) + sum(reserved) <= supply)

    def _exact(self, ctx, requirements, rooms, blocked) -> None:
        pinned = {(req.id, pos): rule.params["room_id"] for rule, req, pos in ctx.problem.pins()}
        usage: dict[tuple[str, int], list] = defaultdict(list)
        for requirement in requirements:
            for start in ctx.starts[requirement.id]:
                choices = []
                for room in rooms:
                    positions = ctx.problem.covered(requirement, start)
                    if capacity_of(room) < ctx.problem.demand(requirement):
                        continue
                    if any((room.id, p) in blocked for p in positions):
                        continue
                    required = pinned.get((requirement.id, start))
                    if required and required != room.id:
                        continue
                    var = ctx.model.new_bool_var(f"z_{requirement.id}_{start}_{room.id}")
                    ctx.room_choice[(requirement.id, start, room.id)] = var
                    choices.append(var)
                    for position in positions:
                        usage[(room.id, position)].append(var)
                ctx.model.add(sum(choices) == ctx.x[(requirement.id, start)])
        limits = {r.id: r.max_parallel_classes for r in rooms}
        for (room_id, _), variables in usage.items():
            if len(variables) > limits[room_id]:
                ctx.model.add(sum(variables) <= limits[room_id])


def _block_guard(ctx: BuildContext, room: Room, rule):
    return ctx.guard(f"rule:{rule.id}", f"Room {room.name} is marked unavailable.", 10, [rule.id])
