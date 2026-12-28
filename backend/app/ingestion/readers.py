"""Reads .xlsx workbooks and .csv files into per-table rows keyed by canonical column
names. Title rows above the header, odd delimiters and legacy encodings are tolerated."""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import PurePath

import pandas as pd

from app.ingestion import normalize
from app.ingestion.report import Issue, error, warning

HEADER_SEARCH_ROWS = 10
MAX_ROWS = 20_000


@dataclass
class Table:
    kind: str
    sheet: str
    rows: list[tuple[int, dict]] = field(default_factory=list)  # (spreadsheet row, values)


def _decode(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        pass
    arabic = content.decode("cp1256", errors="replace")
    letters = [c for c in arabic if ord(c) > 127]
    if letters and sum("؀" <= c <= "ۿ" for c in letters) / len(letters) > 0.8:
        return arabic
    return content.decode("cp1252", errors="replace")


def _csv_frame(content: bytes) -> pd.DataFrame:
    decoded = _decode(content)
    head = "\n".join(decoded.splitlines()[:HEADER_SEARCH_ROWS])
    delimiter = max(";,\t|", key=head.count)
    return pd.DataFrame(list(csv.reader(io.StringIO(decoded), delimiter=delimiter)), dtype=object)


def _find_header(frame: pd.DataFrame, kinds: list[str]) -> tuple[int, str, dict[int, str]] | None:
    """The row (within the first few) that matches the most column names."""
    best = None
    for index in range(min(HEADER_SEARCH_ROWS, len(frame))):
        cells = [normalize.text(v) for v in frame.iloc[index].tolist()]
        for kind in kinds:
            mapping: dict[int, str] = {}
            for position, cell in enumerate(cells):
                key = normalize.column_key(kind, cell) if cell else None
                if key and key not in mapping.values():
                    mapping[position] = key
            required = normalize.REQUIRED_COLUMNS[kind]
            score = (all(r in mapping.values() for r in required), len(mapping))
            if mapping and (best is None or score > best[0]):
                best = (score, index, kind, mapping)
    return None if best is None else (best[1], best[2], best[3])


def _table(frame: pd.DataFrame, sheet: str, kind: str | None) -> tuple[Table | None, list[Issue]]:
    found = _find_header(frame, [kind] if kind else list(normalize.COLUMNS))
    if found is None or len(found[2]) < (1 if kind else 2):
        return None, [warning("SHEET_IGNORED", f"'{sheet}' was ignored: no recognisable column headers.", sheet=sheet)]
    header_row, kind, mapping = found
    missing = [c for c in normalize.REQUIRED_COLUMNS[kind] if c not in mapping.values()]
    if missing:
        return None, [error("MISSING_COLUMN", f"Missing column(s) for {kind}: {', '.join(missing)}.",
                            sheet=sheet, row=header_row + 1)]
    table = Table(kind=kind, sheet=sheet)
    for index in range(header_row + 1, len(frame)):
        cells = frame.iloc[index].tolist()
        values = {key: cells[position] for position, key in mapping.items()}
        if any(normalize.text(v) for v in values.values()):
            table.rows.append((index + 1, values))
    unknown = [
        normalize.text(v) for i, v in enumerate(frame.iloc[header_row].tolist())
        if i not in mapping and normalize.text(v)
    ]
    issues = []
    if unknown:
        issues.append(warning("COLUMN_IGNORED", f"Unused column(s): {', '.join(unknown)}.", sheet=sheet))
    return table, issues


def read_files(files: list[tuple[str, bytes]]) -> tuple[list[Table], list[Issue]]:
    tables: list[Table] = []
    issues: list[Issue] = []
    for filename, content in files:
        suffix = PurePath(filename).suffix.lower()
        try:
            if suffix in (".xlsx", ".xlsm"):
                sheets = pd.read_excel(io.BytesIO(content), sheet_name=None, header=None, dtype=object,
                                       engine="openpyxl", nrows=MAX_ROWS)
                frames = [(name, frame, normalize.sheet_kind(name)) for name, frame in sheets.items()]
            elif suffix == ".csv":
                stem = re.sub(r"[\d\s_-]+$", "", PurePath(filename).stem)
                frames = [(filename, _csv_frame(content), normalize.sheet_kind(stem))]
            else:
                issues.append(error("UNSUPPORTED_FILE", f"'{filename}': upload .xlsx or .csv files.", sheet=filename))
                continue
        except Exception as exc:  # corrupt or password-protected workbooks raise many types
            issues.append(error("UNREADABLE_FILE", f"'{filename}' could not be read: {exc}", sheet=filename))
            continue
        for sheet, frame, kind in frames:
            if sheet.casefold().startswith(("instruction", "aide", "readme")) or frame.empty:
                continue
            table, found = _table(frame, sheet, kind)
            issues.extend(found)
            if table:
                tables.append(table)
    return tables, issues
