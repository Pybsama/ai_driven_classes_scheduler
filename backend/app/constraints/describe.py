"""Human-readable one-line descriptions of rules, used by the UI diff, the solver
diagnostics and the exports."""

from __future__ import annotations

from app.constraints.catalog import Rule, RuleType
from app.domain.models import DAY_NAMES, Roster


class Names:
    def __init__(self, roster: Roster):
        self.teachers = {t.id: t.full_name for t in roster.teachers}
        self.rooms = {r.id: r.name for r in roster.rooms}
        groups = {g.id: g.label for g in roster.class_groups}
        self.requirements = {
            r.id: f"{r.subject_name} - {groups.get(r.class_group_id, '?')} "
            f"({self.teachers.get(r.teacher_id, '?')})"
            for r in roster.requirements
        }

    def target(self, target_type: str, target_id: str | None) -> str:
        if target_type == "ALL":
            return "the whole school"
        if target_id is None:
            return f"every {target_type.lower()}"
        if target_type == "TEACHER":
            return self.teachers.get(target_id, "unknown teacher")
        if target_type == "ROOM":
            return f"room {self.rooms.get(target_id, 'unknown')}"
        if target_type == "CLASS":
            return f"class {target_id}"
        if target_type == "SUBJECT":
            return f"subject {target_id}"
        return f"{target_id} rooms"


def describe(rule: Rule, names: Names) -> str:
    p = rule.params
    prefix = "" if rule.is_hard else "Preference: "
    scope = f" [{rule.mode.value.title()} week only]" if rule.mode else ""

    if rule.type == RuleType.PIN_SESSION:
        room = f" in {names.rooms.get(p['room_id'], '?')}" if p["room_id"] else ""
        text = (f"Pin {names.requirements.get(p['requirement_id'], 'unknown lesson')} to "
                f"{DAY_NAMES[p['day']]} slot {p['slot_index'] + 1}{room}")
        return text + scope

    who = names.target(p["target_type"], p.get("target_id"))
    if rule.type == RuleType.BLOCK_TIME:
        days = ", ".join(DAY_NAMES[d] for d in p["days"]) or "every day"
        if p["start_time"] and p["end_time"]:
            window = f" {p['start_time']}-{p['end_time']}"
        elif p["start_time"]:
            window = f" from {p['start_time']}"
        elif p["end_time"]:
            window = f" until {p['end_time']}"
        else:
            window = " (all day)"
        verb = "Block" if rule.is_hard else "Avoid scheduling"
        text = f"{verb} {who} on {days}{window}"
    elif rule.type == RuleType.MAX_DAILY_SLOTS:
        text = f"At most {p['max_slots']} slots per day for {who}"
    elif rule.type == RuleType.MAX_CONSECUTIVE:
        text = f"At most {p['max_slots']} back-to-back slots for {who}"
    else:
        text = f"At least {p['days_count']} free day(s) per week for {who}"
    return prefix + text + scope
