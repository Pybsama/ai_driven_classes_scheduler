"""
Dead hours (heures creuses): free slots between the first and last lesson of a day.
The lunch break is not a slot, so it never counts.

For each slot: `before` = something happened at or before it, `after` = something
happens at or after it, and a gap is before AND after AND NOT busy. Only lower bounds
are needed because every use either minimises gaps or caps them from above.
"""

from app.domain.models import EmploymentType
from app.engine.context import BuildContext


def gap_vars(ctx: BuildContext, positions: list[int], busy, name: str) -> list:
    if len(positions) < 3:
        return []
    model = ctx.model
    loads = [busy(p) for p in positions]
    before = [model.new_bool_var(f"before_{name}_{i}") for i in range(len(positions))]
    after = [model.new_bool_var(f"after_{name}_{i}") for i in range(len(positions))]
    for i, load in enumerate(loads):
        model.add_implication(load, before[i])
        model.add_implication(load, after[i])
        if i:
            model.add_implication(before[i - 1], before[i])
            model.add_implication(after[i], after[i - 1])
    gaps = []
    for i in range(1, len(positions) - 1):
        gap = model.new_bool_var(f"gap_{name}_{i}")
        model.add(gap >= before[i] + after[i] - loads[i] - 1)
        gaps.append(gap)
    return gaps


class TeacherGaps:
    name = "teacher_gaps"

    def apply(self, ctx: BuildContext) -> None:
        weights = ctx.problem.weights
        for teacher_id in ctx.problem.by_teacher:
            teacher = ctx.problem.teachers[teacher_id]
            capped = teacher.max_gaps_per_day is not None
            weight = 0 if ctx.relax else weights.teacher_gap
            if teacher.employment_type == EmploymentType.VACATAIRE_PART_TIME:
                weight *= weights.vacataire_gap_multiplier
            if not capped and weight == 0:
                continue
            guard = None
            if capped:
                guard = ctx.guard(
                    f"teacher_gaps:{teacher_id}",
                    f"{teacher.full_name} accepts at most {teacher.max_gaps_per_day} dead hour(s) a day.",
                    3,
                )
            for day, positions in ctx.grid.day_positions.items():
                gaps = gap_vars(ctx, positions, lambda p: ctx.teacher_busy(teacher_id, p), f"T{teacher_id}_{day}")
                if not gaps:
                    continue
                if capped:
                    ctx.add(sum(gaps) <= teacher.max_gaps_per_day, guard)
                ctx.penalize("teacher_dead_hours", weight, sum(gaps))


class ClassGaps:
    name = "class_gaps"

    def apply(self, ctx: BuildContext) -> None:
        weight = ctx.problem.weights.class_gap
        if ctx.relax or weight == 0:
            return
        for view in ctx.problem.views:
            for day, positions in ctx.grid.day_positions.items():
                gaps = gap_vars(
                    ctx, positions, lambda p: ctx.view_busy(view, p), f"C{view[0]}_{view[1].value}_{day}"
                )
                if gaps:
                    ctx.penalize("class_dead_hours", weight, sum(gaps))
