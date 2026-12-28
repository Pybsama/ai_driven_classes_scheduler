"""
The only thing a language model is allowed to produce: a draft list of operations on
the constraint profile. It has no way to express a timetable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal, Optional, Protocol

from pydantic import BaseModel, Field

AI_RULE_TYPES = ("BLOCK_TIME", "MAX_DAILY_SLOTS", "MAX_CONSECUTIVE", "MIN_FREE_DAYS")


class DraftOperation(BaseModel):
    action: Literal["ADD_RULE", "REMOVE_RULE", "SET_WEIGHT"]
    rule_type: Optional[Literal["BLOCK_TIME", "MAX_DAILY_SLOTS", "MAX_CONSECUTIVE", "MIN_FREE_DAYS"]] = None
    target_type: Optional[Literal["TEACHER", "ROOM", "CLASS", "SUBJECT", "ROOM_TYPE", "ALL"]] = None
    target: Optional[str] = Field(default=None, description="Teacher code or name, class name, room name, subject "
                                  "or room type, copied from the school data. Null means every teacher/class.")
    days: list[int] = Field(default_factory=list, description="1=Monday .. 6=Saturday; empty = every day")
    start_time: Optional[str] = Field(default=None, description="24h HH:MM")
    end_time: Optional[str] = Field(default=None, description="24h HH:MM")
    max_slots: Optional[int] = None
    days_count: Optional[int] = None
    is_hard: bool = True
    rule_id: Optional[str] = Field(default=None, description="Existing rule id, for REMOVE_RULE")
    weight_name: Optional[str] = None
    weight_value: Optional[int] = None


class Draft(BaseModel):
    operations: list[DraftOperation] = Field(default_factory=list)
    clarification: str = Field(default="", description="Question or explanation when the request is unclear or "
                               "cannot be expressed with the allowed operations")


@dataclass
class CopilotContext:
    """School facts the parser may refer to."""

    teachers: list[dict] = field(default_factory=list)  # {id, code, name}
    classes: list[str] = field(default_factory=list)
    rooms: list[dict] = field(default_factory=list)  # {id, name, type}
    subjects: list[str] = field(default_factory=list)
    slots: list[str] = field(default_factory=list)
    rules: list[dict] = field(default_factory=list)  # {id, description}
    weights: dict = field(default_factory=dict)
    mode: str = "STANDARD"


class Provider(Protocol):
    name: str

    def parse(self, text: str, context: CopilotContext) -> Draft: ...
