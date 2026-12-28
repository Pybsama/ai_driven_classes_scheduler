"""Solve synthetic lycees of growing size and print timings.

    python -m scripts.benchmark --classes 12 24 36 --time-limit 30
"""

import argparse

from app.demo.generator import generate
from app.domain.models import ScheduleMode
from app.engine.solver import solve
from app.engine.types import ProblemSpec, SolverOptions
from app.timegrid.presets import preset_slots


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--classes", type=int, nargs="+", default=[12, 24, 30])
    parser.add_argument("--time-limit", type=float, default=30.0)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    for count in args.classes:
        roster = generate(count)
        spec = ProblemSpec(mode=ScheduleMode.STANDARD, time_slots=preset_slots(ScheduleMode.STANDARD),
                           **dict(roster))
        result = solve(spec, SolverOptions(time_limit_seconds=args.time_limit, num_workers=args.workers))
        sessions = sum(r.sessions_per_week for r in roster.requirements)
        print(f"classes={count} teachers={len(roster.teachers)} rooms={len(roster.rooms)} sessions={sessions} "
              f"-> {result.status.value} in {result.solve_time_ms / 1000:.1f}s objective={result.objective_score}")
        print("   metrics:", result.metrics)
        for d in result.diagnostics[:8]:
            print("   !", d.code, d.message)


if __name__ == "__main__":
    main()
