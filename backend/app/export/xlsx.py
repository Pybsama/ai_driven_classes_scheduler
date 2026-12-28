"""Excel export: an index-free workbook with one printable sheet per entity, plus a
flat "All sessions" sheet that is easy to paste into other tools."""

from __future__ import annotations

import io
import re

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

from app.domain.models import DAY_NAMES
from app.engine.types import EngineResult
from app.export.layout import Page, build_pages
from app.export.safe import write_cell

THIN = Side(style="thin", color="B8AF9A")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
HEADER_FILL = PatternFill("solid", fgColor="1B1810")
LESSON_FILL = PatternFill("solid", fgColor="E2ECF0")
WRAP = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _sheet_name(title: str, used: set[str]) -> str:
    base = re.sub(r"[\[\]:*?/\\]", " ", title).strip().strip("'")[:31] or "Sheet"
    name, n = base, 2
    while name.casefold() in used:
        suffix = f" ({n})"
        name = base[: 31 - len(suffix)] + suffix
        n += 1
    used.add(name.casefold())
    return name


def _write_page(sheet, page: Page, school: str, subtitle: str) -> None:
    last_column = len(page.days) + 1
    sheet.merge_cells(start_row=1, start_column=1, end_row=1, end_column=last_column)
    sheet.merge_cells(start_row=2, start_column=1, end_row=2, end_column=last_column)
    write_cell(sheet.cell(1, 1), f"{school} — {page.title}")
    write_cell(sheet.cell(2, 1), subtitle)
    sheet.cell(1, 1).font = Font(bold=True, size=14)
    sheet.cell(2, 1).font = Font(italic=True, size=9)

    for column, label in enumerate(["Time", *page.days], start=1):
        cell = sheet.cell(3, column)
        write_cell(cell, label)
        cell.font, cell.fill, cell.alignment, cell.border = Font(bold=True, color="FFFFFF"), HEADER_FILL, WRAP, BORDER
    heights = [1] * len(page.times)
    for row, time in enumerate(page.times):
        cell = sheet.cell(row + 4, 1)
        write_cell(cell, time)
        cell.font, cell.alignment = Font(bold=True, size=9), WRAP
        for column in range(last_column):
            sheet.cell(row + 4, column + 1).border = BORDER

    for (row, column), content in page.cells.items():
        if content is None:
            continue
        cell = sheet.cell(row + 4, column + 2)
        write_cell(cell, "\n— — —\n".join("\n".join(lines) for lines in content.lines))
        cell.alignment, cell.fill, cell.font = WRAP, LESSON_FILL, Font(size=9)
        needed = sum(len(lines) for lines in content.lines) + len(content.lines) - 1
        for offset in range(content.row_span):
            heights[row + offset] = max(heights[row + offset], -(-needed // content.row_span))
        if content.row_span > 1:
            sheet.merge_cells(start_row=row + 4, start_column=column + 2,
                              end_row=row + 3 + content.row_span, end_column=column + 2)

    for row, lines in enumerate(heights):
        sheet.row_dimensions[row + 4].height = max(36, 13 * lines + 4)
    sheet.column_dimensions["A"].width = 13
    for column in range(2, last_column + 1):
        sheet.column_dimensions[sheet.cell(3, column).column_letter].width = 22
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A4
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 1
    sheet.print_options.horizontalCentered = True


def export_xlsx(result: EngineResult, view: str, school: str, subtitle: str, entity_id: str | None = None) -> bytes:
    book = Workbook()
    book.remove(book.active)
    used: set[str] = set()
    pages = build_pages(result, view, entity_id)
    for page in pages:
        _write_page(book.create_sheet(_sheet_name(page.title, used)), page, school, subtitle)

    flat = book.create_sheet(_sheet_name("All sessions", used))
    headers = ["Day", "Start", "End", "Class", "Group", "Subject", "Teacher", "Room"]
    rows = [headers]
    selected = {page.entity_id for page in pages}
    for a in sorted(result.assignments, key=lambda a: (a.day, a.start_time, a.class_name)):
        key = {"class": a.class_name, "teacher": a.teacher_id, "room": a.room_id}[view]
        if key in selected:
            rows.append([DAY_NAMES[a.day], a.start_time, a.end_time, a.class_name, a.subgroup.value,
                         a.subject_name, a.teacher_name, a.room_name])
    for row, values in enumerate(rows, start=1):
        for column, value in enumerate(values, start=1):
            write_cell(flat.cell(row, column), value)
    for column in range(1, len(headers) + 1):
        flat.cell(1, column).font = Font(bold=True)
        flat.column_dimensions[flat.cell(1, column).column_letter].width = 20
    flat.freeze_panes = "A2"
    flat.auto_filter.ref = flat.dimensions

    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
