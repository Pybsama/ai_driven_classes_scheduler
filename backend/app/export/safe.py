"""Spreadsheet cell sanitising: user-supplied text must never become a formula."""

import re

_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def write_cell(cell, value) -> None:
    if isinstance(value, str):
        cell.value = _ILLEGAL.sub("", value)
        cell.data_type = "s"  # stays literal text even when it starts with "="
    else:
        cell.value = value
