"""
One-time lab restructuring for the "Admin" lycée data. Previews by default: changes
are applied in memory and solved, nothing is written.

    python -m scripts.setup_labs --school Admin
    python -m scripts.setup_labs --school Admin --apply     # needs migration 0006

Edit SETUP below to match the school.
"""

import argparse
from datetime import datetime
from pathlib import Path

from app.domain.models import RoomType, ScheduleMode
from app.engine.solver import solve
from app.engine.types import SolverOptions
from app.ingestion.quality import quality_issues
from app.ingestion.workbook import roster_rows, write_workbook
from app.repositories import postgres
from app.repositories.factory import get_repository
from app.services import constraints, roster as roster_service, slots
from app.services.labs import LabSetup, restructure_labs
from app.engine.types import ProblemSpec

SETUP = LabSetup(
    with_theory={"Sciences Physiques": RoomType.LAB_PHYSICS, "SVT": RoomType.LAB_SCIENCE},
    lab_only={
        "Informatique": RoomType.LAB_INFO,
        "Algorithmique et Programmation": RoomType.LAB_INFO,
        "Bases de Donnees": RoomType.LAB_INFO,
        "Technologie de l'Informatique": RoomType.LAB_INFO,
        "Technologie": RoomType.LAB_TECH,
    },
    retype={**{f"Labo {n}": RoomType.LAB_PHYSICS for n in (1, 2, 3)},
            **{f"Labo {n}": RoomType.LAB_SCIENCE for n in (4, 5, 6)}},
)
BACKUPS = Path(__file__).resolve().parents[1] / ".data" / "backups"
NEW_COLUMNS = {"rooms": ("subject",), "requirements": ("fortnightly", "pair_label")}


def find_school(repo, name: str) -> str:
    if not isinstance(repo, postgres.PostgresRepository):
        raise SystemExit("This script works on the PostgreSQL database (STORAGE_BACKEND=postgres).")
    with repo._cursor() as cur:
        cur.execute("select id from schools where name = %s", (name,))
        found = [str(row["id"]) for row in cur.fetchall()]
    if len(found) != 1:
        raise SystemExit(f"Expected exactly one school named {name!r}, found {len(found)}.")
    return found[0]


def is_migrated(repo) -> bool:
    with repo._cursor() as cur:
        cur.execute("select count(*) as n from information_schema.columns where table_schema = 'public' and "
                    "(table_name, column_name) in (('rooms', 'subject'), ('requirements', 'fortnightly'), "
                    "('requirements', 'pair_label'))")
        return cur.fetchone()["n"] == 3


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--school", required=True)
    parser.add_argument("--time-limit", type=float, default=30.0)
    parser.add_argument("--apply", action="store_true", help="write the changes to the database")
    args = parser.parse_args()

    repo = get_repository()
    school_id = find_school(repo, args.school)
    migrated = is_migrated(repo)
    if not migrated:  # read the old shape; the new fields take their defaults
        for collection, names in NEW_COLUMNS.items():
            table, columns, json_columns = postgres.TABLES[collection]
            postgres.TABLES[collection] = (table, tuple(c for c in columns if c not in names), json_columns)
    before = roster_service.load_roster(repo, school_id)
    plan = restructure_labs(before, SETUP)
    after = plan.roster

    for line in plan.notes:
        print(line)
    print(f"Rooms: {len(before.rooms)} -> {len(after.rooms)}; lessons: {len(before.requirements)} -> "
          f"{len(after.requirements)}")
    for line in plan.overloaded:
        print("  OVER WEEKLY MAXIMUM:", line)
    grid = slots.grid_for(repo, school_id, ScheduleMode.STANDARD)
    warnings = quality_issues(after, grid)
    print(f"Warnings left: {len(warnings)}")
    for issue in warnings[:12]:
        print("  -", issue.message)

    spec = ProblemSpec(
        mode=ScheduleMode.STANDARD,
        time_slots=slots.get_slots(repo, school_id, ScheduleMode.STANDARD)[0],
        teachers=after.teachers, rooms=after.rooms, class_groups=after.class_groups,
        requirements=[r for r in after.requirements if r.applies_to(ScheduleMode.STANDARD)],
        rules=[r for r in constraints.load_rules(repo, school_id) if r.applies_to(ScheduleMode.STANDARD)],
        weights=constraints.get_weights(repo, school_id, ScheduleMode.STANDARD),
    )
    result = solve(spec, SolverOptions(time_limit_seconds=args.time_limit))
    print(f"Solver: {result.status.value} in {result.solve_time_ms / 1000:.1f}s {result.metrics}")
    for d in result.diagnostics[:8]:
        print("  !", d.message)

    if not args.apply:
        print("\nPreview only: nothing was written. Add --apply to save these changes.")
        return
    if not migrated:
        raise SystemExit("Apply supabase/migrations/0006_fortnightly_labs.sql first.")
    if plan.overloaded or result.status.value not in ("OPTIMAL", "FEASIBLE"):
        raise SystemExit("Not saved: the changed data does not give a valid timetable.")
    BACKUPS.mkdir(parents=True, exist_ok=True)
    backup = BACKUPS / f"{args.school}-before-labs-{datetime.now():%Y%m%d-%H%M%S}.xlsx"
    backup.write_bytes(write_workbook(roster_rows(before)))
    with repo.transaction():
        roster_service.replace_roster(repo, school_id, before, after)
    print(f"\nSaved. Previous data backed up to {backup}")


if __name__ == "__main__":
    main()
