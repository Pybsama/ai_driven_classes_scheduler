"""
Time-slot presets. Every preset keeps the same number of slots per day (8 on full
days, 4 on half days) so the same weekly requirements fit Standard and Ramadan weeks;
only the clock times change. These are editable starting points, not an official
ministry calendar - each school confirms its own bell times.
"""

from app.domain.models import ScheduleMode, TimeSlot

FULL_DAYS = (1, 2, 3, 4)
HALF_DAYS = (5, 6)

_STANDARD = [
    ("08:00", "09:00"), ("09:00", "10:00"), ("10:00", "11:00"), ("11:00", "12:00"),
    ("14:00", "15:00"), ("15:00", "16:00"), ("16:00", "17:00"), ("17:00", "18:00"),
]

_RAMADAN = [
    ("08:00", "08:45"), ("08:45", "09:30"), ("09:35", "10:20"), ("10:20", "11:05"),
    ("11:35", "12:20"), ("12:20", "13:05"), ("13:10", "13:55"), ("13:55", "14:40"),
]

# Exam / devoir week: two-slot morning and afternoon sittings.
_EXAM = [
    ("08:00", "09:00"), ("09:00", "10:00"), ("10:30", "11:30"), ("11:30", "12:30"),
    ("14:00", "15:00"), ("15:00", "16:00"),
]

_PRESETS = {
    ScheduleMode.STANDARD: _STANDARD,
    ScheduleMode.RAMADAN: _RAMADAN,
    ScheduleMode.EXAM: _EXAM,
}


def preset_slots(mode: ScheduleMode) -> list[TimeSlot]:
    times = _PRESETS[mode]
    slots = []
    for day in FULL_DAYS + HALF_DAYS:
        day_times = times if day in FULL_DAYS else times[:4]
        for index, (start, end) in enumerate(day_times):
            slots.append(
                TimeSlot(
                    id=f"preset-{mode.value}-{day}-{index}",
                    mode=mode,
                    day_of_week=day,
                    slot_index=index,
                    start_time=start,
                    end_time=end,
                    is_peak_morning=start < "12:00",
                )
            )
    return slots
