from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class Issue(BaseModel):
    severity: str  # "ERROR" blocks the import, "WARNING" does not
    code: str
    message: str
    sheet: str = ""
    row: Optional[int] = None  # 1-based, as shown in the spreadsheet
    column: str = ""


def error(code: str, message: str, **where) -> Issue:
    return Issue(severity="ERROR", code=code, message=message, **where)


def warning(code: str, message: str, **where) -> Issue:
    return Issue(severity="WARNING", code=code, message=message, **where)


class ImportReport(BaseModel):
    ok: bool = False
    committed: bool = False
    issues: list[Issue] = Field(default_factory=list)
    counts: dict[str, int] = Field(default_factory=dict)
    changes: dict[str, dict[str, int]] = Field(default_factory=dict)
