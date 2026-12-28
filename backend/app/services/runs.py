"""Solver runs: snapshot the problem, execute it, compare results, pin sessions."""

from __future__ import annotations

import logging
import uuid
from typing import Optional

from app.constraints.catalog import RuleSource, RuleType
from app.constraints.describe import Names
from app.constraints.validation import reference_errors
from app.core.errors import ConflictError, NotFoundError, ValidationFailed
from app.domain.models import SOLVED, RunState, ScheduleMode
from app.domain.records import SolverRun, now
from app.engine.solver import diff, solve
from app.engine.types import Assignment, Diagnostic, EngineResult, PreviousAssignment, ProblemSpec, SolverOptions
from app.repositories.base import Repository
from app.services import constraints as constraint_service
from app.services import roster as roster_service
from app.services import slots as slot_service

log = logging.getLogger(__name__)


def build_problem(repo: Repository, school_id: str, mode: ScheduleMode) -> tuple[ProblemSpec, list[Diagnostic]]:
    """Snapshot of everything the engine needs, plus warnings about skipped rules."""
    roster = roster_service.load_roster(repo, school_id)
    time_slots, _ = slot_service.get_slots(repo, school_id, mode)
    requirements = [r for r in roster.requirements if r.applies_to(mode)]
    scoped = roster.model_copy(update={"requirements": requirements})
    names = Names(roster)

    rules, warnings = [], []
    for rule in constraint_service.load_rules(repo, school_id):
        if not rule.applies_to(mode):
            continue
        # Pins of lessons that are simply not taught in this mode are silently skipped.
        if (rule.type == RuleType.PIN_SESSION and rule.params["requirement_id"] in names.requirements
                and not any(r.id == rule.params["requirement_id"] for r in requirements)):
            continue
        problems = reference_errors(rule, scoped)
        if problems:
            warnings.append(Diagnostic(severity="WARNING", code="RULE_SKIPPED", rule_ids=[rule.id],
                                       message=f"A rule was ignored: {' '.join(problems)}",
                                       suggestion="Edit or delete it on the Rules page."))
            continue
        rules.append(rule)

    spec = ProblemSpec(
        mode=mode,
        time_slots=time_slots,
        teachers=roster.teachers,
        rooms=roster.rooms,
        class_groups=roster.class_groups,
        requirements=requirements,
        rules=rules,
        weights=constraint_service.get_weights(repo, school_id, mode),
    )
    return spec, warnings


def get_run(repo: Repository, school_id: str, run_id: str) -> SolverRun:
    record = repo.get("runs", school_id, run_id)
    if record is None:
        raise NotFoundError("Run not found.")
    return SolverRun.model_validate(record)


def result_of(run: SolverRun) -> EngineResult:
    if run.state != RunState.SUCCEEDED or run.status not in SOLVED or not run.result_json:
        raise ConflictError("This run has no timetable.")
    return EngineResult.model_validate(run.result_json)


def create_run(
    repo: Repository,
    school_id: str,
    mode: ScheduleMode,
    time_limit_seconds: float,
    base_run_id: Optional[str] = None,
) -> SolverRun:
    with repo.transaction():
        repo.get_school(school_id)
        spec, warnings = build_problem(repo, school_id, mode)
        if base_run_id:
            base = get_run(repo, school_id, base_run_id)
            if base.mode != mode:
                raise ValidationFailed("A re-solve must use the same schedule mode as its base run.")
            spec.previous = [
                PreviousAssignment(requirement_id=a.requirement_id, day=a.day, slot_index=a.slot_index,
                                   room_id=a.room_id)
                for a in result_of(base).assignments
            ]
        run = SolverRun(
            id=str(uuid.uuid4()),
            mode=mode,
            time_limit_seconds=time_limit_seconds,
            base_run_id=base_run_id,
            request_json={**spec.model_dump(mode="json"),
                          "warnings": [w.model_dump(mode="json") for w in warnings]},
            pinned_assignments_json=[r.params for r in spec.rules if r.type == RuleType.PIN_SESSION],
        )
        repo.save("runs", school_id, run.model_dump(mode="json"))
    return run


def execute_claimed(repo: Repository, school_id: str, record: dict, num_workers: int) -> None:
    """Solves a run already moved to RUNNING. Never raises: failures are recorded."""
    run = SolverRun.model_validate(record)
    try:
        request = dict(run.request_json or {})
        warnings = [Diagnostic.model_validate(w) for w in request.pop("warnings", [])]
        spec = ProblemSpec.model_validate(request)
        result = solve(spec, SolverOptions(time_limit_seconds=run.time_limit_seconds, num_workers=num_workers))
        result.diagnostics = warnings + result.diagnostics
        run.state = RunState.SUCCEEDED
        run.status = result.status
        run.message = result.message
        run.solve_time_ms = result.solve_time_ms
        run.objective_score = result.objective_score
        run.result_json = result.model_dump(mode="json")
    except Exception:
        log.exception("Solver run %s failed", run.id)
        run.state = RunState.FAILED
        run.message = "The solver crashed on this run. The server log has the details."
    run.finished_at = now()
    # The run may have been deleted while solving.
    if repo.get("runs", school_id, run.id) is not None:
        repo.save("runs", school_id, run.model_dump(mode="json"))


def delete_run(repo: Repository, school_id: str, run_id: str) -> None:
    if not repo.delete("runs", school_id, run_id):
        raise NotFoundError("Run not found.")


def compare(repo: Repository, school_id: str, run_id: str, against: Optional[str]) -> dict:
    run = get_run(repo, school_id, run_id)
    other_id = against or run.base_run_id
    if not other_id:
        raise ValidationFailed("Choose a run to compare against.")
    before = result_of(get_run(repo, school_id, other_id)).assignments
    after = result_of(run).assignments
    changes = diff(before, after)
    return {"run_id": run_id, "against": other_id, "changes": changes, "unchanged": len(after) - sum(
        1 for c in changes if c["after"])}


def pin_session(
    repo: Repository,
    school_id: str,
    run_id: str,
    requirement_id: str,
    day: int,
    slot_index: int,
    target_day: Optional[int] = None,
    target_slot_index: Optional[int] = None,
    keep_room: bool = True,
) -> dict:
    """Locks one session of a run where it is, or at a new target slot."""
    run = get_run(repo, school_id, run_id)
    assignments: list[Assignment] = result_of(run).assignments
    current = next((a for a in assignments if a.requirement_id == requirement_id and a.day == day
                    and a.slot_index == slot_index), None)
    if current is None:
        raise NotFoundError("That session is not in this timetable.")
    moving = target_day is not None and target_slot_index is not None
    params = {
        "requirement_id": requirement_id,
        "day": target_day if moving else day,
        "slot_index": target_slot_index if moving else slot_index,
        "room_id": current.room_id if keep_room and not moving else None,
    }
    with repo.transaction():
        if moving:
            # A session has one position: drop any pin still holding it at the old one.
            for rule in constraint_service.load_rules(repo, school_id):
                if (rule.type == RuleType.PIN_SESSION and rule.mode in (None, run.mode)
                        and (rule.params["requirement_id"], rule.params["day"], rule.params["slot_index"])
                        == (requirement_id, day, slot_index)):
                    repo.delete("rules", school_id, rule.id)
        return constraint_service.create_rule(
            repo, school_id,
            {"type": RuleType.PIN_SESSION, "mode": run.mode, "params": params,
             "note": "Moved on the timetable" if moving else "Locked on the timetable"},
            RuleSource.UI,
        )
