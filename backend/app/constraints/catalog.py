"""
The closed catalogue of constraint types. Everything that can influence the solver -
the rule builder UI, presets, pins and the AI co-pilot - must produce one of these
typed shapes. Nothing outside this catalogue is ever accepted.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.domain.models import HHMM, RoomType, ScheduleMode


class RuleType(str, Enum):
    BLOCK_TIME = "BLOCK_TIME"
    MAX_DAILY_SLOTS = "MAX_DAILY_SLOTS"
    MAX_CONSECUTIVE = "MAX_CONSECUTIVE"
    MIN_FREE_DAYS = "MIN_FREE_DAYS"
    PIN_SESSION = "PIN_SESSION"


class TargetType(str, Enum):
    TEACHER = "TEACHER"
    ROOM = "ROOM"
    CLASS = "CLASS"  # target_id is the class name, covering all of its subgroups
    SUBJECT = "SUBJECT"  # target_id is the subject name
    ROOM_TYPE = "ROOM_TYPE"
    ALL = "ALL"


class RuleSource(str, Enum):
    UI = "UI"
    AI = "AI"
    PRESET = "PRESET"
    IMPORT = "IMPORT"


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid")


class BlockTimeParams(_Params):
    target_type: TargetType
    target_id: Optional[str] = None
    days: list[int] = Field(default_factory=list)  # empty = every day
    start_time: Optional[str] = None  # None = from the start of the day
    end_time: Optional[str] = None

    @field_validator("days")
    @classmethod
    def _days(cls, days: list[int]) -> list[int]:
        if any(d < 1 or d > 6 for d in days):
            raise ValueError("days must be between 1 (Monday) and 6 (Saturday)")
        return sorted(set(days))

    @field_validator("start_time", "end_time")
    @classmethod
    def _time(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not HHMM.match(value):
            raise ValueError(f"expected HH:MM, got {value!r}")
        return value

    @model_validator(mode="after")
    def _coherent(self) -> "BlockTimeParams":
        if self.target_type != TargetType.ALL and not self.target_id:
            raise ValueError("target_id is required for this target type")
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        if not self.days and not self.start_time and not self.end_time:
            raise ValueError("a block needs at least a day or a time range")
        if self.target_type == TargetType.ROOM_TYPE and self.target_id not in {t.value for t in RoomType}:
            raise ValueError(f"unknown room type {self.target_id!r}")
        return self


class _TeacherOrClass(_Params):
    target_type: TargetType
    target_id: Optional[str] = None  # None = every teacher / every class

    @field_validator("target_type")
    @classmethod
    def _kind(cls, value: TargetType) -> TargetType:
        if value not in (TargetType.TEACHER, TargetType.CLASS):
            raise ValueError("this rule applies to a TEACHER or a CLASS")
        return value


class MaxDailyParams(_TeacherOrClass):
    max_slots: int = Field(ge=1, le=12)


class MaxConsecutiveParams(_TeacherOrClass):
    max_slots: int = Field(ge=1, le=12)


class MinFreeDaysParams(_Params):
    target_type: TargetType = TargetType.TEACHER
    target_id: str
    days_count: int = Field(ge=1, le=5)

    @field_validator("target_type")
    @classmethod
    def _kind(cls, value: TargetType) -> TargetType:
        if value != TargetType.TEACHER:
            raise ValueError("free days apply to a TEACHER")
        return value


class PinSessionParams(_Params):
    requirement_id: str
    day: int = Field(ge=1, le=6)
    slot_index: int = Field(ge=0, le=20)
    room_id: Optional[str] = None


PARAMS_BY_TYPE: dict[RuleType, type[_Params]] = {
    RuleType.BLOCK_TIME: BlockTimeParams,
    RuleType.MAX_DAILY_SLOTS: MaxDailyParams,
    RuleType.MAX_CONSECUTIVE: MaxConsecutiveParams,
    RuleType.MIN_FREE_DAYS: MinFreeDaysParams,
    RuleType.PIN_SESSION: PinSessionParams,
}


class Rule(BaseModel):
    id: str
    type: RuleType
    mode: Optional[ScheduleMode] = None  # None = every schedule mode
    is_hard: bool = True
    weight: Optional[int] = Field(default=None, ge=1, le=1000)  # soft rules only
    enabled: bool = True
    source: RuleSource = RuleSource.UI
    note: str = ""
    params: dict[str, Any]

    @model_validator(mode="after")
    def _typed_params(self) -> "Rule":
        parsed = PARAMS_BY_TYPE[self.type].model_validate(self.params)
        self.params = parsed.model_dump(mode="json")
        if self.type == RuleType.PIN_SESSION and not self.is_hard:
            raise ValueError("a pinned session is always a hard rule")
        if self.type == RuleType.BLOCK_TIME and self.params["target_type"] == TargetType.ROOM.value and not self.is_hard:
            raise ValueError("room unavailability is always a hard rule")
        return self

    @property
    def typed(self) -> _Params:
        return PARAMS_BY_TYPE[self.type].model_validate(self.params)

    def applies_to(self, mode: ScheduleMode) -> bool:
        return self.enabled and self.mode in (None, mode)
