"""Constraints that can never be violated: lesson frequency and double-booking."""

from app.engine.context import BuildContext


class Frequency:
    name = "frequency"

    def apply(self, ctx: BuildContext) -> None:
        for requirement in ctx.problem.spec.requirements:
            total = sum(ctx.x[(requirement.id, s)] for s in ctx.starts[requirement.id])
            wanted = requirement.sessions_per_week
            if ctx.relax:
                # Dropping a lesson is the last resort of the relaxation search.
                missing = ctx.model.new_int_var(0, wanted, f"unplaced_{requirement.id}")
                ctx.model.add(total + missing == wanted)
                ctx.unplaced[requirement.id] = missing
            else:
                ctx.model.add(total == wanted)


class LabPairs:
    """Paired labs start together: the two halves of the class swap between them."""

    name = "lab_pairs"

    def apply(self, ctx: BuildContext) -> None:
        for follower, lead in ctx.problem.followers.items():
            for start in ctx.starts[follower]:
                ctx.model.add(ctx.x[(follower, start)] == ctx.x[(lead, start)])


class NoOverlap:
    """A teacher, a class and each TP half attend at most one session per slot."""

    name = "no_overlap"

    def apply(self, ctx: BuildContext) -> None:
        groups = list(ctx.problem.by_teacher.values()) + list(ctx.problem.views.values())
        for requirements in groups:
            for position in range(len(ctx.grid)):
                variables = ctx.occupancy(requirements, position)
                if len(variables) > 1:
                    ctx.model.add_at_most_one(variables)
