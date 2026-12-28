"""The engine's module registry, applied in order. Pass a different list to
`solve(...)` to add, remove or replace behaviour."""

from app.engine.modules.availability import BlockedTime, PinnedSessions
from app.engine.modules.base import ConstraintModule
from app.engine.modules.gaps import ClassGaps, TeacherGaps
from app.engine.modules.preferences import DayBalance, HeavySubjectsEarly, MinimalPerturbation, SubjectSpread
from app.engine.modules.rooms import RoomSupply
from app.engine.modules.structure import Frequency, LabPairs, NoOverlap
from app.engine.modules.workload import ClassStamina, LoadRules, TeacherDailyLimit

DEFAULT_MODULES: tuple[ConstraintModule, ...] = (
    # Hard constraints
    Frequency(),
    LabPairs(),
    NoOverlap(),
    RoomSupply(),
    BlockedTime(),
    PinnedSessions(),
    TeacherDailyLimit(),
    LoadRules(),
    # Soft objectives (TeacherGaps also enforces each teacher's hard gap cap)
    TeacherGaps(),
    ClassGaps(),
    ClassStamina(),
    HeavySubjectsEarly(),
    SubjectSpread(),
    DayBalance(),
    MinimalPerturbation(),
)

__all__ = ["DEFAULT_MODULES", "ConstraintModule"]
