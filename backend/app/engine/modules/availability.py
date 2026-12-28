"""Blocked time windows (hard or preferred) and pinned sessions."""

from app.constraints.catalog import RuleType
from app.constraints.describe import describe
from app.engine.context import BuildContext


class BlockedTime:
    name = "blocked_time"

    def apply(self, ctx: BuildContext) -> None:
        for rule in ctx.problem.rules:
            params = rule.params
            if rule.type != RuleType.BLOCK_TIME or params["target_type"] == "ROOM":
                continue
            blocked = ctx.grid.positions_overlapping(params["days"], params["start_time"], params["end_time"])
            if not blocked:
                continue
            guard = None
            if rule.is_hard and ctx.relax:
                guard = ctx.guard(f"rule:{rule.id}", describe(rule, ctx.names), 10, [rule.id])
            for requirement in ctx.problem.targeted(params["target_type"], params.get("target_id")):
                for start in ctx.starts[requirement.id]:
                    hits = sum(1 for p in ctx.problem.covered(requirement, start) if p in blocked)
                    if not hits:
                        continue
                    var = ctx.x[(requirement.id, start)]
                    if rule.is_hard:
                        ctx.add(var == 0, guard)
                    else:
                        ctx.penalize("preferences", rule.weight or ctx.problem.weights.preference, hits * var)


class PinnedSessions:
    name = "pins"

    def apply(self, ctx: BuildContext) -> None:
        for rule, requirement, position in ctx.problem.pins():
            var = ctx.x.get((requirement.id, position))
            if var is None:
                continue  # reported by the pre-checks
            guard = None
            if ctx.relax:
                guard = ctx.guard(f"rule:{rule.id}", describe(rule, ctx.names), 5, [rule.id])
            ctx.add(var == 1, guard)
