"""Writes rosters as import-ready Excel workbooks (blank template or filled)."""

from __future__ import annotations

import io

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from app.domain.models import EmploymentType, Roster, RoomType, ScheduleMode, Subgroup
from app.export.safe import write_cell

SHEETS = {
    "Teachers": ["code", "full_name", "employment_type", "max_weekly_slots", "max_daily_slots", "max_gaps_per_day"],
    "Rooms": ["name", "room_type", "capacity", "max_parallel_classes", "subject"],
    "Classes": ["class_name", "grade_level", "track", "subgroup", "student_count"],
    "Lessons": ["class_name", "subgroup", "subject_name", "teacher", "required_room_type", "sessions_per_week",
                "duration_slots", "heavy_subject", "mode", "fortnightly", "pair_label"],
}

CHOICES = {
    "employment_type": [e.value for e in EmploymentType],
    "room_type": [t.value for t in RoomType],
    "required_room_type": [t.value for t in RoomType],
    "subgroup": [s.value for s in Subgroup],
    "heavy_subject": ["yes", "no"],
    "fortnightly": ["yes", "no"],
    "mode": [m.value for m in ScheduleMode],
}

INSTRUCTIONS = [
    "Fill one row per record. Keep the header row. French and Arabic headers are also recognised.",
    "Teachers: one row per teacher. Slots are teaching hours.",
    "Rooms: room_type: STANDARD, LAB_PHYSICS, LAB_SCIENCE, LAB_INFO, LAB_TECH or GYM. Leave capacity empty if unknown or unlimited.",
    "Rooms: max_parallel_classes is how many classes can share the room at once (empty = 1).",
    "Classes: one FULL row per class; add GRP_A / GRP_B rows for TP half-groups.",
    "Lessons: teacher = the teacher's code or full name. duration_slots is 1 or 2.",
    "Rooms: subject reserves a room for one subject (leave empty for any).",
    "Lessons: fortnightly = yes for labs where groups A and B take turns every other week.",
    "Lessons: give two fortnightly lessons of a class the same pair_label to run them side by side.",
    "Lessons: leave mode empty for normal teaching; use EXAM for exam-week sessions.",
]


def roster_rows(roster: Roster) -> dict[str, list[list]]:
    teachers = {t.id: t for t in roster.teachers}
    groups = {g.id: g for g in roster.class_groups}
    return {
        "Teachers": [[t.code, t.full_name, t.employment_type.value, t.max_weekly_slots, t.max_daily_slots,
                      t.max_gaps_per_day] for t in roster.teachers],
        "Rooms": [[r.name, r.room_type.value, r.capacity, r.max_parallel_classes, r.subject] for r in roster.rooms],
        "Classes": [[g.class_name, g.grade_level, g.track, g.subgroup.value, g.student_count]
                    for g in roster.class_groups],
        "Lessons": [[groups[r.class_group_id].class_name, groups[r.class_group_id].subgroup.value, r.subject_name,
                     teachers[r.teacher_id].code or teachers[r.teacher_id].full_name, r.required_room_type.value,
                     r.sessions_per_week, r.duration_slots, "yes" if r.heavy_subject else "no",
                     r.mode.value if r.mode else None, "yes" if r.fortnightly else "no", r.pair_label]
                    for r in roster.requirements],
    }


def write_workbook(rows: dict[str, list[list]] | None = None) -> bytes:
    book = Workbook()
    book.remove(book.active)
    for sheet_name, headers in SHEETS.items():
        sheet = book.create_sheet(sheet_name)
        sheet.append(headers)
        for row_number, row in enumerate((rows or {}).get(sheet_name, []), start=2):
            for column, value in enumerate(row, start=1):
                write_cell(sheet.cell(row=row_number, column=column), value)
        last = max(500, sheet.max_row + 100)
        for index, header in enumerate(headers):
            cell = sheet.cell(row=1, column=index + 1)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1B1810")
            letter = cell.column_letter
            sheet.column_dimensions[letter].width = max(16, len(header) + 4)
            if header in CHOICES:
                validation = DataValidation(type="list", formula1=f'"{",".join(CHOICES[header])}"',
                                            allow_blank=True, showErrorMessage=False)
                sheet.add_data_validation(validation)
                validation.add(f"{letter}2:{letter}{last}")
        sheet.freeze_panes = "A2"
    notes = book.create_sheet("Instructions")
    for line in INSTRUCTIONS:
        notes.append([line])
    notes.column_dimensions["A"].width = 100
    for row in notes.iter_rows():
        row[0].alignment = Alignment(wrap_text=True, vertical="top")
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
