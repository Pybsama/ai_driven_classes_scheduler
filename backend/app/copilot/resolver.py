"""Maps the names in a draft operation to real record ids. Ambiguity is never guessed
away: it comes back as a question."""

from __future__ import annotations

import difflib
import re

from app.copilot.schema import CopilotContext
from app.ingestion import normalize


class Unresolved(Exception):
    pass


def _pick(wanted: str, candidates: list[tuple[str, str]], kind: str) -> str:
    """candidates = [(value, label)]. Exact match first, then partial, never fuzzy:
    a close spelling is only suggested."""
    key = normalize.fold(wanted)
    exact = [c for c in candidates if normalize.fold(c[1]) == key]
    matches = exact or [c for c in candidates if key and key in normalize.fold(c[1])]
    values = {value for value, _ in matches}
    if len(values) == 1:
        return matches[0][0]
    if values:
        options = ", ".join(label for _, label in matches[:5])
        raise Unresolved(f"“{wanted}” matches several {kind}s ({options}). Which one?")
    close = difflib.get_close_matches(wanted, [label for _, label in candidates], n=3, cutoff=0.6)
    hint = f" Did you mean {', '.join(close)}?" if close else ""
    raise Unresolved(f"No {kind} named “{wanted}”.{hint}")


def _teacher(wanted: str, context: CopilotContext) -> str:
    key = normalize.fold(wanted)
    by_code = [t for t in context.teachers if t["code"] and normalize.fold(t["code"]) == key]
    if len(by_code) == 1:
        return by_code[0]["id"]
    number = re.fullmatch(r"\s*(?:teacher|prof)?\s*#?\s*(\d+)\s*", wanted, flags=re.IGNORECASE)
    if number:
        n = int(number.group(1))
        matches = [t for t in context.teachers if (d := re.sub(r"\D", "", t["code"])) and int(d) == n]
        if len(matches) == 1:
            return matches[0]["id"]
        raise Unresolved(f"No single teacher has number {n}. Use the teacher's name or code.")
    cleaned = re.sub(r"^(?:mr|mrs|ms|mme|m\.|madame|monsieur|prof\.?|si)\s+", "", wanted, flags=re.IGNORECASE)
    return _pick(cleaned, [(t["id"], t["name"]) for t in context.teachers], "teacher")


def resolve_target(target_type: str, wanted: str, context: CopilotContext) -> str:
    if target_type == "TEACHER":
        return _teacher(wanted, context)
    if target_type == "CLASS":
        return _pick(wanted, [(c, c) for c in context.classes], "class")
    if target_type == "ROOM":
        return _pick(wanted, [(r["id"], r["name"]) for r in context.rooms], "room")
    if target_type == "SUBJECT":
        return _pick(wanted, [(s, s) for s in context.subjects], "subject")
    parsed = normalize.room_type(wanted)
    if parsed is None:
        raise Unresolved(f"Unknown room type “{wanted}”.")
    return parsed.value
