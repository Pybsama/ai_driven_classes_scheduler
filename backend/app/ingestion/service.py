"""Preview and commit of a roster import."""

from __future__ import annotations

from app.domain.models import Roster, ScheduleMode
from app.ingestion.builder import RosterBuilder
from app.ingestion.quality import quality_issues
from app.ingestion.readers import read_files
from app.ingestion.report import ImportReport, error
from app.repositories.base import ROSTER_COLLECTIONS, Repository
from app.services import roster as roster_service
from app.services import slots as slot_service


def run_import(
    repo: Repository, school_id: str, files: list[tuple[str, bytes]], replace: bool = True, commit: bool = False
) -> ImportReport:
    with repo.transaction():
        existing = roster_service.load_roster(repo, school_id)
        tables, issues = read_files(files)
        builder = RosterBuilder(existing, replace)
        roster = builder.build(tables)
        issues += builder.issues
        if not tables:
            issues.append(error("NOTHING_FOUND", "No teachers, rooms, classes or lessons sheet was recognised."))
        elif replace:
            found = {t.kind for t in tables}
            missing = [k for k in ("teachers", "rooms", "classes", "requirements") if k not in found]
            if missing:
                issues.append(error(
                    "INCOMPLETE_REPLACE",
                    f"Replacing all data needs every sheet; missing: {', '.join(missing)}. "
                    "Add them, or import in merge mode."))
        grid = slot_service.grid_for(repo, school_id, ScheduleMode.STANDARD)
        issues += quality_issues(roster, grid, builder.rows)

        ok = not any(i.severity == "ERROR" for i in issues)
        report = ImportReport(
            ok=ok,
            issues=sorted(issues, key=lambda i: (i.severity != "ERROR", i.sheet, i.row or 0)),
            counts={name: len(getattr(roster, name)) for name in ROSTER_COLLECTIONS},
            changes=_changes(existing, roster),
        )
        if commit and ok:
            roster_service.replace_roster(repo, school_id, existing, roster)
            report.committed = True
    return report


def _changes(before: Roster, after: Roster) -> dict[str, dict[str, int]]:
    changes = {}
    for name in ROSTER_COLLECTIONS:
        old = {r.id: r for r in getattr(before, name)}
        new = {r.id: r for r in getattr(after, name)}
        changes[name] = {
            "added": len(new.keys() - old.keys()),
            "updated": sum(1 for i in new.keys() & old.keys() if new[i] != old[i]),
            "removed": len(old.keys() - new.keys()),
        }
    return changes
