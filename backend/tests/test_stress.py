"""Realistic lycee loads (Week 2 and Week 6 exit criteria)."""

import pytest

from app.constraints.catalog import Rule
from app.constraints.presets import DEFAULT_WEIGHTS, RULE_PRESETS
from app.demo.generator import generate
from app.domain.models import ScheduleMode, SolverStatus
from app.engine.solver import solve
from app.engine.types import ProblemSpec, SolverOptions
from app.engine.verify import violations
from app.engine.types import Problem
from app.timegrid.presets import preset_slots


@pytest.mark.parametrize("classes,mode", [(24, ScheduleMode.STANDARD), (30, ScheduleMode.STANDARD),
                                          (24, ScheduleMode.RAMADAN)])
def test_lycee_scale_timetable(classes, mode):
    roster = generate(classes)
    rules = [
        Rule(id=f"{key}-{i}", **rule)
        for key, preset in RULE_PRESETS.items()
        for i, rule in enumerate(preset["rules"])
    ]
    spec = ProblemSpec(mode=mode, time_slots=preset_slots(mode), rules=rules, weights=DEFAULT_WEIGHTS[mode],
                       **dict(roster))
    result = solve(spec, SolverOptions(time_limit_seconds=30, num_workers=8))
    print(f"\n[{classes} classes, {len(roster.teachers)} teachers, {mode.value}] {result.status.value} "
          f"{result.solve_time_ms / 1000:.1f}s {result.metrics}")

    assert result.status in (SolverStatus.OPTIMAL, SolverStatus.FEASIBLE), result.diagnostics
    assert len(result.assignments) == sum(r.sessions_per_week for r in roster.requirements)
    assert violations(Problem(spec), result.assignments) == []
    assert result.solve_time_ms < 60_000
