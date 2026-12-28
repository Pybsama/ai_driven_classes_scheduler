"""
Engine entry point: pre-check -> build model from modules -> solve -> assign rooms ->
audit. If no timetable exists, a relaxation search explains which rules to loosen.
"""

from __future__ import annotations

import time
from collections import Counter
from typing import Sequence

from ortools.sat.python import cp_model

from app.constraints.describe import Names
from app.domain.models import SOLVED, SolverStatus
from app.engine import precheck, verify
from app.engine.context import BuildContext
from app.engine.modules import DEFAULT_MODULES, ConstraintModule
from app.engine.room_assignment import Placement, assign_rooms
from app.engine.types import Assignment, Diagnostic, EngineResult, Problem, ProblemSpec, SolverOptions

UNPLACED_COST = 1000


def solve(
    spec: ProblemSpec,
    options: SolverOptions | None = None,
    modules: Sequence[ConstraintModule] = DEFAULT_MODULES,
) -> EngineResult:
    options = options or SolverOptions()
    started = time.monotonic()

    def finish(status: SolverStatus, **fields) -> EngineResult:
        return EngineResult(status=status, solve_time_ms=int((time.monotonic() - started) * 1000), **fields)

    if not spec.requirements:
        return finish(SolverStatus.MODEL_INVALID,
                      message="Nothing to schedule: no lessons are defined for this schedule mode.")
    try:
        problem = Problem(spec)
    except ValueError as exc:
        return finish(SolverStatus.MODEL_INVALID, message=str(exc))
    if not len(problem.grid):
        return finish(SolverStatus.MODEL_INVALID, message="No time slots are configured for this schedule mode.")
    grid = problem.grid.as_dicts()

    broken = precheck.reference_problems(problem)
    if broken:
        return finish(SolverStatus.MODEL_INVALID, message="The school data is inconsistent.",
                      diagnostics=broken, grid=grid)
    blockers = precheck.feasibility_problems(problem)
    if blockers:
        return finish(SolverStatus.INFEASIBLE, message=f"No timetable can exist: {len(blockers)} conflict(s) found.",
                      diagnostics=blockers, grid=grid)

    exact: frozenset = frozenset()
    for attempt in range(2):
        ctx = _build(problem, modules, relax=False, exact=exact)
        remaining = max(2.0, options.time_limit_seconds - (time.monotonic() - started))
        status, solver = _run(ctx, options, remaining)
        if status not in SOLVED:
            break
        placements = _extract(ctx, solver)
        failed = assign_rooms(problem, placements, options.num_workers)
        if failed and attempt == 0:
            exact = frozenset(failed)
            continue
        if failed:
            return finish(SolverStatus.UNKNOWN, grid=grid,
                          message=f"Could not assign rooms for: {', '.join(sorted(t.value for t in failed))}.")
        assignments = _to_assignments(problem, placements)
        broken_rules = verify.violations(problem, assignments)
        if broken_rules:
            return finish(
                SolverStatus.MODEL_INVALID, grid=grid,
                message="Internal error: the timetable failed its independent audit and was discarded.",
                diagnostics=[Diagnostic(code="AUDIT_FAILED", message=v) for v in broken_rules[:20]],
            )
        penalties = {name: int(sum(solver.value(t) for t in terms)) for name, terms in ctx.penalties.items()}
        has_objective = bool(ctx.penalties)
        return finish(
            status,
            message="Timetable generated." if status == SolverStatus.OPTIMAL
            else "Timetable generated; more solving time might improve its quality.",
            assignments=assignments,
            objective_score=solver.objective_value if has_objective else 0.0,
            penalties=penalties,
            metrics=verify.quality_metrics(problem, assignments),
            grid=grid,
        )

    if status == SolverStatus.INFEASIBLE:
        diagnostics = explain(problem, options, modules)
        return finish(status, message="No timetable satisfies all hard rules together.",
                      diagnostics=diagnostics, grid=grid)
    if status == SolverStatus.UNKNOWN:
        diagnostics = explain(problem, options, modules)
        return finish(status, grid=grid, diagnostics=diagnostics,
                      message="The time limit was reached before a timetable was found. "
                      "Increase the time limit or loosen tight rules.")
    return finish(status, message="The solver rejected the model.", grid=grid)


def explain(problem: Problem, options: SolverOptions, modules: Sequence[ConstraintModule]) -> list[Diagnostic]:
    """Finds a cheap set of rules (and, only if unavoidable, lessons) to drop so that
    a timetable exists."""
    ctx = _build(problem, modules, relax=True, exact=frozenset())
    cost = [g.cost * (1 - g.literal) for g in ctx.guards.values()]
    cost += [UNPLACED_COST * missing for missing in ctx.unplaced.values()]
    ctx.model.minimize(sum(cost))
    status, solver = _run(ctx, options, min(options.time_limit_seconds, 30.0), minimize=False)
    if status not in SOLVED:
        return [Diagnostic(code="NO_EXPLANATION",
                           message="Could not isolate the conflict within the time limit.",
                           suggestion="Disable recently added rules one at a time.")]

    names = ctx.names
    diagnostics = [
        Diagnostic(code="RELAX_RULE", rule_ids=guard.rule_ids,
                   message=f"Cannot be honoured together with the other rules: {guard.message}",
                   suggestion="Relax, disable or edit this rule.")
        for guard in ctx.guards.values()
        if not solver.value(guard.literal)
    ]
    for requirement_id, missing in ctx.unplaced.items():
        count = solver.value(missing)
        if count:
            diagnostics.append(Diagnostic(
                code="UNPLACEABLE_LESSON",
                message=f"{count} session(s) of {names.requirements[requirement_id]} cannot be placed.",
                suggestion="Check this lesson's teacher, class load and room type for a shortage.",
            ))
    if not diagnostics:
        diagnostics.append(Diagnostic(
            severity="INFO", code="RULES_CONSISTENT",
            message="The hard rules are consistent; the solver only needs more time.",
        ))
    return diagnostics


def _build(problem: Problem, modules, relax: bool, exact: frozenset) -> BuildContext:
    ctx = BuildContext(problem, relax=relax, exact_room_types=exact)
    ctx.names = Names(precheck._roster(problem))
    for module in modules:
        module.apply(ctx)
    return ctx


def _run(ctx: BuildContext, options: SolverOptions, seconds: float, minimize: bool = True):
    if minimize and ctx.penalties:
        ctx.model.minimize(sum(term for terms in ctx.penalties.values() for term in terms))
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = seconds
    solver.parameters.num_workers = options.num_workers
    solver.parameters.random_seed = options.random_seed
    solver.parameters.relative_gap_limit = 0.01
    raw = solver.solve(ctx.model)
    status = {
        cp_model.OPTIMAL: SolverStatus.OPTIMAL,
        cp_model.FEASIBLE: SolverStatus.FEASIBLE,
        cp_model.INFEASIBLE: SolverStatus.INFEASIBLE,
        cp_model.MODEL_INVALID: SolverStatus.MODEL_INVALID,
    }.get(raw, SolverStatus.UNKNOWN)
    return status, solver


def _extract(ctx: BuildContext, solver) -> list[Placement]:
    pins = {(req.id, pos): rule for rule, req, pos in ctx.problem.pins()}
    chosen_rooms = {
        (requirement_id, start): room_id
        for (requirement_id, start, room_id), var in ctx.room_choice.items()
        if solver.value(var)
    }
    placements = []
    for (requirement_id, start), var in ctx.x.items():
        if solver.value(var):
            pin = pins.get((requirement_id, start))
            placements.append(Placement(
                requirement=ctx.problem.requirements[requirement_id],
                start=start,
                pinned=pin is not None,
                pinned_room=pin.params["room_id"] if pin else None,
                room_id=chosen_rooms.get((requirement_id, start)),
            ))
    return placements


def _to_assignments(problem: Problem, placements: list[Placement]) -> list[Assignment]:
    result = []
    for p in sorted(placements, key=lambda p: (p.start, p.requirement.id)):
        requirement = p.requirement
        group = problem.groups[requirement.class_group_id]
        first = problem.grid.slots[p.start]
        last = problem.grid.slots[p.start + requirement.duration_slots - 1]
        result.append(Assignment(
            requirement_id=requirement.id,
            class_group_id=group.id,
            class_name=group.class_name,
            subgroup=group.subgroup,
            subject_name=requirement.subject_name,
            teacher_id=requirement.teacher_id,
            teacher_name=problem.teachers[requirement.teacher_id].full_name,
            room_id=p.room_id,
            room_name=problem.rooms[p.room_id].name,
            day=first.day,
            slot_index=first.slot_index,
            duration_slots=requirement.duration_slots,
            start_time=first.start_time,
            end_time=last.end_time,
            pinned=p.pinned,
            rotation=("B/A" if requirement.id in problem.followers else "A/B") if requirement.fortnightly else "",
        ))
    return result


def diff(before: list[Assignment], after: list[Assignment]) -> list[dict]:
    """Sessions that changed between two timetables, matched lesson by lesson."""
    def key(a: Assignment):
        return (a.day, a.slot_index, a.room_id)

    ids = sorted({a.requirement_id for a in before} | {a.requirement_id for a in after})
    changes = []
    for requirement_id in ids:
        old = [a for a in before if a.requirement_id == requirement_id]
        new = [a for a in after if a.requirement_id == requirement_id]
        same = Counter(map(key, old)) & Counter(map(key, new))
        left_old, left_new = [], []
        for items, bucket in ((old, left_old), (new, left_new)):
            budget = Counter(same)
            for a in sorted(items, key=key):
                if budget[key(a)]:
                    budget[key(a)] -= 1
                else:
                    bucket.append(a)
        for i in range(max(len(left_old), len(left_new))):
            was = left_old[i] if i < len(left_old) else None
            now = left_new[i] if i < len(left_new) else None
            kind = "added" if was is None else "removed" if now is None else "moved"
            if was and now and (was.day, was.slot_index) == (now.day, now.slot_index):
                kind = "room_changed"
            changes.append({
                "kind": kind,
                "before": was.model_dump(mode="json") if was else None,
                "after": now.model_dump(mode="json") if now else None,
            })
    return changes
