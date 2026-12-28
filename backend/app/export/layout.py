"""
Turns a solved timetable into printable week grids - one page per class, teacher or
room - independent of the output format.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from app.domain.models import DAY_NAMES, Subgroup
from app.engine.types import Assignment, EngineResult

VIEWS = ("class", "teacher", "room")


@dataclass
class Cell:
    lines: list[list[str]]  # one entry per parallel session: [title, detail, detail]
    row_span: int = 1


@dataclass
class Page:
    title: str
    entity_id: str
    days: list[str]
    times: list[str]
    # (row, column) -> Cell; cells covered by a span are mapped to None.
    cells: dict[tuple[int, int], Cell | None] = field(default_factory=dict)


def _key(view: str, a: Assignment) -> tuple[str, str]:
    if view == "class":
        return a.class_name, a.class_name
    if view == "teacher":
        return a.teacher_id, a.teacher_name
    return a.room_id, a.room_name


def _lines(view: str, a: Assignment) -> list[str]:
    group = {Subgroup.GRP_A: "Gr. A", Subgroup.GRP_B: "Gr. B"}.get(a.subgroup, "")
    title = a.subject_name + (" 🔒" if a.pinned else "")
    class_label = f"{a.class_name} {group}".strip()
    if a.rotation:
        first, second = a.rotation.split("/")
        group = f"wk1 Gr. {first} · wk2 Gr. {second}"
        class_label = f"{a.class_name} ({group})"
    if view == "class":
        return [f"{title} ({group})" if group else title, a.teacher_name, a.room_name]
    if view == "teacher":
        return [class_label, a.subject_name, a.room_name]
    return [class_label, a.subject_name, a.teacher_name]


def build_pages(result: EngineResult, view: str, entity_id: str | None = None) -> list[Page]:
    if view not in VIEWS:
        raise ValueError(f"unknown view {view}")
    days = sorted({s["day"] for s in result.grid})
    # Rows are the distinct clock periods of the week (half days use the same ones).
    periods = sorted({(s["start_time"], s["end_time"]) for s in result.grid})
    row_of = {period: i for i, period in enumerate(periods)}
    slot_row = {(s["day"], s["slot_index"]): row_of[(s["start_time"], s["end_time"])] for s in result.grid}

    grouped: dict[tuple[str, str], list[Assignment]] = defaultdict(list)
    for a in result.assignments:
        grouped[_key(view, a)].append(a)

    pages = []
    for (key, label), items in sorted(grouped.items(), key=lambda i: i[0][1].casefold()):
        if entity_id and key != entity_id:
            continue
        page = Page(title=label, entity_id=key, days=[DAY_NAMES[d] for d in days],
                    times=[f"{start}-{end}" for start, end in periods])
        occupants: dict[tuple[int, int], list[Assignment]] = defaultdict(list)
        for a in items:
            for offset in range(a.duration_slots):
                occupants[(slot_row[(a.day, a.slot_index + offset)], days.index(a.day))].append(a)
        for column in range(len(days)):
            row = 0
            while row < len(periods):
                here = occupants.get((row, column))
                if not here:
                    row += 1
                    continue
                ordered = sorted(here, key=lambda a: (a.subgroup.value, a.requirement_id, a.slot_index))
                signature = [id(a) for a in ordered]
                span = 1
                while row + span < len(periods) and signature == [
                    id(a) for a in sorted(occupants.get((row + span, column), []),
                                          key=lambda a: (a.subgroup.value, a.requirement_id, a.slot_index))
                ]:
                    span += 1
                page.cells[(row, column)] = Cell(lines=[_lines(view, a) for a in ordered], row_span=span)
                for offset in range(1, span):
                    page.cells[(row + offset, column)] = None
                row += span
        pages.append(page)
    return pages
