"""Daily load caps, back-to-back limits and free days."""

from app.constraints.catalog import RuleType
from app.constraints.describe import describe
from app.engine.context import BuildContext


def _targets(ctx: BuildContext, params: dict):
    """(label, key, busy-function) for every teacher or class view a rule covers."""
    if params["target_type"] == "TEACHER":
        ids = [params["target_id"]] if params.get("target_id") else list(ctx.problem.by_teacher)
        for teacher_id in ids:
            if teacher_id in ctx.problem.by_teacher:
                yield teacher_id, lambda p, t=teacher_id: ctx.teacher_busy(t, p)
    else:
        for view in ctx.class_views(params.get("target_id")):
            yield f"{view[0]}_{view[1].value}", lambda p, v=view: ctx.view_busy(v, p)


def _windows(ctx: BuildContext, size: int):
    """Every run of `size` consecutive slots inside one block."""
    for positions in ctx.grid.block_positions.values():
        for i in range(len(positions) - size + 1):
            yield positions[i : i + size]


class TeacherDailyLimit:
    """Each teacher's own max_daily_slots, always hard."""

    name = "teacher_daily_limit"

    def apply(self, ctx: BuildContext) -> None:
        for teacher_id in ctx.problem.by_teacher:
            teacher = ctx.problem.teachers[teacher_id]
            guard = ctx.guard(
                f"teacher_daily:{teacher_id}",
                f"{teacher.full_name} may teach at most {teacher.max_daily_slots} slots a day.",
                20,
            )
            for positions in ctx.grid.day_positions.values():
                if len(positions) > teacher.max_daily_slots:
                    load = sum(ctx.teacher_busy(teacher_id, p) for p in positions)
                    ctx.add(load <= teacher.max_daily_slots, guard)


class LoadRules:
    name = "load_rules"

    def apply(self, ctx: BuildContext) -> None:
        for rule in ctx.problem.rules:
            if rule.type == RuleType.MAX_DAILY_SLOTS:
                self._max_daily(ctx, rule)
            elif rule.type == RuleType.MAX_CONSECUTIVE:
                self._max_consecutive(ctx, rule)
            elif rule.type == RuleType.MIN_FREE_DAYS:
                self._free_days(ctx, rule)

    def _guard(self, ctx, rule):
        if rule.is_hard and ctx.relax:
            return ctx.guard(f"rule:{rule.id}", describe(rule, ctx.names), 10, [rule.id])
        return None

    def _limit(self, ctx, rule, positions: list, busy, limit: int, name: str, guard) -> None:
        load = sum(busy(p) for p in positions)
        if rule.is_hard:
            ctx.add(load <= limit, guard)
        elif not ctx.relax:
            over = ctx.excess(load, limit, len(positions) - limit, name)
            ctx.penalize("preferences", rule.weight or ctx.problem.weights.preference, over)

    def _max_daily(self, ctx, rule) -> None:
        limit = rule.params["max_slots"]
        guard = self._guard(ctx, rule)
        for label, busy in _targets(ctx, rule.params):
            for day, positions in ctx.grid.day_positions.items():
                if len(positions) > limit:
                    self._limit(ctx, rule, positions, busy, limit, f"daily_{rule.id}_{label}_{day}", guard)

    def _max_consecutive(self, ctx, rule) -> None:
        limit = rule.params["max_slots"]
        guard = self._guard(ctx, rule)
        for label, busy in _targets(ctx, rule.params):
            for window in _windows(ctx, limit + 1):
                self._limit(ctx, rule, window, busy, limit, f"run_{rule.id}_{label}_{window[0]}", guard)

    def _free_days(self, ctx, rule) -> None:
        teacher_id = rule.params["target_id"]
        if teacher_id not in ctx.problem.by_teacher:
            return
        used = []
        for day, positions in ctx.grid.day_positions.items():
            var = ctx.model.new_bool_var(f"used_{rule.id}_{day}")
            for position in positions:
                ctx.model.add_implication(ctx.teacher_busy(teacher_id, position), var)
            used.append(var)
        allowed = len(used) - rule.params["days_count"]
        if rule.is_hard:
            ctx.add(sum(used) <= allowed, self._guard(ctx, rule))
        elif not ctx.relax:
            over = ctx.excess(sum(used), allowed, len(used), f"free_{rule.id}")
            ctx.penalize("preferences", rule.weight or ctx.problem.weights.preference, over)


class ClassStamina:
    """Soft: avoid long back-to-back runs for students."""

    name = "class_stamina"

    def apply(self, ctx: BuildContext) -> None:
        weight = ctx.problem.weights.consecutive
        limit = ctx.problem.weights.preferred_max_consecutive
        if ctx.relax or weight == 0:
            return
        for view in ctx.problem.views:
            for window in _windows(ctx, limit + 1):
                load = sum(ctx.view_busy(view, p) for p in window)
                over = ctx.excess(load, limit, 1, f"stamina_{view[0]}_{view[1].value}_{window[0]}")
                ctx.penalize("consecutive_overload", weight, over)
