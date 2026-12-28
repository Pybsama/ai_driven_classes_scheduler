"""Ready-made rule bundles and weight profiles a school can apply in one click."""

from __future__ import annotations

from app.constraints.catalog import RuleType
from app.domain.models import ScheduleMode, Weights

DEFAULT_WEIGHTS = {
    ScheduleMode.STANDARD: Weights(),
    # Shortened, fasting days: heavy subjects early matters more, and so does not
    # stacking long runs of lessons.
    ScheduleMode.RAMADAN: Weights(heavy_late=5, consecutive=6, preferred_max_consecutive=3),
    # Exam week: one exam per subject per day, spread out evenly.
    ScheduleMode.EXAM: Weights(subject_spread=20, day_balance=4, heavy_late=4, preferred_max_consecutive=2),
}

RULE_PRESETS: dict[str, dict] = {
    "tn_sport_before_16": {
        "label": "No sport after 16:00",
        "description": "Gym lessons must finish by 16:00.",
        "rules": [
            {
                "type": RuleType.BLOCK_TIME,
                "params": {"target_type": "ROOM_TYPE", "target_id": "GYM", "start_time": "16:00"},
            }
        ],
    },
    "tn_class_daily_cap": {
        "label": "Classes: at most 7 hours a day",
        "description": "Caps every class's daily load.",
        "rules": [{"type": RuleType.MAX_DAILY_SLOTS, "params": {"target_type": "CLASS", "max_slots": 7}}],
    },
    "teachers_no_long_runs": {
        "label": "Teachers: avoid more than 4 hours in a row",
        "description": "A preference, relaxed when the timetable cannot honour it.",
        "rules": [
            {
                "type": RuleType.MAX_CONSECUTIVE,
                "is_hard": False,
                "params": {"target_type": "TEACHER", "max_slots": 4},
            }
        ],
    },
    "ramadan_early_finish": {
        "label": "Ramadan: avoid the last slot",
        "description": "Prefer to finish before the final afternoon slot during Ramadan.",
        "rules": [
            {
                "type": RuleType.BLOCK_TIME,
                "mode": ScheduleMode.RAMADAN,
                "is_hard": False,
                "params": {"target_type": "ALL", "start_time": "13:55"},
            }
        ],
    },
}
