"""PDF export: one landscape A4 page per entity. Arabic text is shaped and reordered
so names print correctly."""

from __future__ import annotations

import io
import re
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepInFrame, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.engine.types import EngineResult
from app.export.layout import Page, build_pages

_ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f]")

# (regular, bold) pairs with Latin and Arabic glyphs.
_FONT_FILES = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
    ("/Library/Fonts/Arial Unicode.ttf", "/Library/Fonts/Arial Unicode.ttf"),
]


@lru_cache(maxsize=1)
def _fonts() -> tuple[str, str]:
    for regular, bold in _FONT_FILES:
        if Path(regular).is_file() and Path(bold).is_file():
            pdfmetrics.registerFont(TTFont("Timetable", regular))
            pdfmetrics.registerFont(TTFont("Timetable-Bold", bold))
            pdfmetrics.registerFontFamily("Timetable", normal="Timetable", bold="Timetable-Bold")
            return "Timetable", "Timetable-Bold"
    return "Helvetica", "Helvetica-Bold"  # no Arabic glyphs


def _text(value: str) -> str:
    if _ARABIC.search(value):
        value = get_display(arabic_reshaper.reshape(value))
    return escape(value.replace(" 🔒", " *"))


def _table(page: Page, width: float, height: float) -> Table:
    regular, bold = _fonts()
    lesson = ParagraphStyle("lesson", fontName=regular, fontSize=7, leading=8.4, alignment=1)
    head = ParagraphStyle("head", parent=lesson, fontName=bold, textColor=colors.white, fontSize=8)
    time = ParagraphStyle("time", parent=lesson, fontName=bold)

    data = [[Paragraph(_text(label), head) for label in ["Time", *page.days]]]
    data += [[Paragraph(t, time), *[""] * len(page.days)] for t in page.times]
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B1810")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#B8AF9A")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 2),
        ("RIGHTPADDING", (0, 0), (-1, -1), 2),
    ]
    row_height = (height - 7 * mm) / max(1, len(page.times))
    time_width = 24 * mm
    day_width = (width - time_width) / max(1, len(page.days))
    for (row, column), content in page.cells.items():
        if content is None:
            continue
        blocks = ["<br/>".join(f"<b>{_text(l[0])}</b>" if i == 0 else _text(l[i]) for i in range(len(l)))
                  for l in content.lines]
        paragraph = Paragraph("<br/>— — —<br/>".join(blocks), lesson)
        # Shrinks crowded cells (two parallel groups) instead of overflowing the page.
        data[row + 1][column + 1] = KeepInFrame(day_width - 4, row_height * content.row_span - 4, [paragraph],
                                                mode="shrink", vAlign="MIDDLE")
        start, end = (column + 1, row + 1), (column + 1, row + content.row_span)
        style.append(("BACKGROUND", start, end, colors.HexColor("#E2ECF0")))
        if content.row_span > 1:
            style.append(("SPAN", start, end))
    return Table(data, colWidths=[time_width] + [day_width] * len(page.days),
                 rowHeights=[7 * mm] + [row_height] * len(page.times), style=TableStyle(style))


def export_pdf(result: EngineResult, view: str, school: str, subtitle: str, entity_id: str | None = None) -> bytes:
    regular, bold = _fonts()
    buffer = io.BytesIO()
    page_width, page_height = landscape(A4)
    margin = 10 * mm
    document = SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=margin, rightMargin=margin,
                                 topMargin=margin, bottomMargin=margin, title=f"{school} timetable")
    title = ParagraphStyle("title", fontName=bold, fontSize=14, leading=17)
    small = ParagraphStyle("small", fontName=regular, fontSize=8, leading=10, textColor=colors.HexColor("#6B6555"))

    story = []
    pages = build_pages(result, view, entity_id)
    for index, page in enumerate(pages):
        story += [Paragraph(_text(f"{school} — {page.title}"), title), Paragraph(_text(subtitle), small),
                  Spacer(1, 3 * mm),
                  _table(page, page_width - 2 * margin - 12, page_height - 2 * margin - 14 * mm - 12)]
        if index < len(pages) - 1:
            story.append(PageBreak())
    if not story:
        story = [Paragraph("Nothing to export.", title)]
    document.build(story)
    return buffer.getvalue()
