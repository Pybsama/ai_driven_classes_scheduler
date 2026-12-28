"""Soft objectives about *when* lessons land, plus minimal-perturbation re-solves."""

from collections import defaultdict
from math import ceil

from app.engine.context import BuildContext
from app.timegrid.grid import GridSlot

LAST_SLOTS_FROM_INDEX = 6


def lateness(slot: GridSlot) -> int:
    if slot.is_peak_morning:
        return 0
    return 2 if slot.slot_index >= LAST_SLOTS_FROM_INDEX else 1


class HeavySubjectsEarly:
    name = "heavy_late"

    def apply(self, ctx: BuildContext) -> None:
        weight = ctx.problem.weights.heavy_late
        for requirement in ctx.problem.spec.requirements:
            if not requirement.heavy_subject:
                continue
            for start in ctx.starts[requirement.id]:
                cost = sum(lateness(ctx.grid.slots[p]) for p in ctx.problem.covered(requirement, start))
                if cost:
                    ctx.penalize("heavy_subjects_late", weight, cost * ctx.x[(requirement.id, start)])


class SubjectSpread:
    """A class should not meet the same subject twice in one day."""

    name = "subject_spread"

    def apply(self, ctx: BuildContext) -> None:
        weight = ctx.problem.weights.subject_spread
        if ctx.relax or weight == 0:
            return
        grouped = defaultdict(list)
        for requirement in ctx.problem.spec.requirements:
            grouped[(requirement.class_group_id, requirement.subject_name.casefold())].append(requirement)
        for index, requirements in enumerate(grouped.values()):
            total = sum(r.sessions_per_week for r in requirements)
            if total < 2:
                continue
            for day, positions in ctx.grid.day_positions.items():
                in_day = set(positions)
                variables = [ctx.x[(r.id, s)] for r in requirements for s in ctx.starts[r.id] if s in in_day]
                if len(variables) > 1:
                    over = ctx.excess(sum(variables), 1, total, f"spread_{index}_{day}")
                    ctx.penalize("same_subject_same_day", weight, over)


class DayBalance:
    name = "day_balance"

    def apply(self, ctx: BuildContext) -> None:
        weight = ctx.problem.weights.day_balance
        if ctx.relax or weight == 0:
            return
        total_slots = len(ctx.grid)
        for view, requirements in ctx.problem.views.items():
            load = sum(r.sessions_per_week * r.duration_slots for r in requirements)
            for day, positions in ctx.grid.day_positions.items():
                target = ceil(load * len(positions) / total_slots) + 1
                if target >= len(positions):
                    continue
                today = sum(ctx.view_busy(view, p) for p in positions)
                over = ctx.excess(today, target, len(positions), f"balance_{view[0]}_{view[1].value}_{day}")
                ctx.penalize("unbalanced_days", weight, over)


class MinimalPerturbation:
    """Re-solve mode: keep every session where it was unless a constraint forces it."""

    name = "perturbation"

    def apply(self, ctx: BuildContext) -> None:
        if ctx.relax or not ctx.problem.spec.previous:
            return
        previous: dict[str, set[int]] = defaultdict(set)
        for item in ctx.problem.spec.previous:
            position = ctx.grid.position(item.day, item.slot_index)
            if (item.requirement_id, position) in ctx.x:
                previous[item.requirement_id].add(position)
        for requirement in ctx.problem.spec.requirements:
            kept = previous.get(requirement.id, set())
            for start in ctx.starts[requirement.id]:
                ctx.model.add_hint(ctx.x[(requirement.id, start)], start in kept)
            if kept:
                expected = min(len(kept), requirement.sessions_per_week)
                moved = expected - sum(ctx.x[(requirement.id, s)] for s in kept)
                ctx.penalize("moved_sessions", ctx.problem.weights.perturbation, moved)
