"""
Flattens a week's time slots into one indexed list the engine can reason about.

Consecutive slots belong to the same "block" when the pause between them is short
(MAX_PAUSE_MINUTES). A double session can never straddle two blocks, so it cannot
span the lunch break.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.domain.models import TimeSlot

MAX_PAUSE_MINUTES = 15


def to_minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


@dataclass(frozen=True)
class GridSlot:
    position: int  # index in the flattened week
    day: int
    slot_index: int
    start_time: str
    end_time: str
    is_peak_morning: bool
    block: int


class TimeGrid:
    def __init__(self, time_slots: list[TimeSlot]):
        ordered = sorted(time_slots, key=lambda s: (s.day_of_week, s.start_time))
        self.slots: list[GridSlot] = []
        block = -1
        previous: TimeSlot | None = None
        index_in_day = 0
        for slot in ordered:
            same_day = previous is not None and previous.day_of_week == slot.day_of_week
            if same_day and slot.start_time < previous.end_time:
                raise ValueError(
                    f"Overlapping time slots on day {slot.day_of_week}: "
                    f"{previous.start_time}-{previous.end_time} and {slot.start_time}-{slot.end_time}"
                )
            if not same_day or to_minutes(slot.start_time) - to_minutes(previous.end_time) > MAX_PAUSE_MINUTES:
                block += 1
            index_in_day = index_in_day + 1 if same_day else 0
            self.slots.append(
                GridSlot(
                    position=len(self.slots),
                    day=slot.day_of_week,
                    slot_index=index_in_day,
                    start_time=slot.start_time,
                    end_time=slot.end_time,
                    is_peak_morning=slot.is_peak_morning,
                    block=block,
                )
            )
            previous = slot

        self.days: list[int] = sorted({s.day for s in self.slots})
        self.day_positions: dict[int, list[int]] = {
            day: [s.position for s in self.slots if s.day == day] for day in self.days
        }
        self._by_day_index = {(s.day, s.slot_index): s.position for s in self.slots}
        self.block_positions: dict[int, list[int]] = {}
        for s in self.slots:
            self.block_positions.setdefault(s.block, []).append(s.position)

    def __len__(self) -> int:
        return len(self.slots)

    def position(self, day: int, slot_index: int) -> int | None:
        return self._by_day_index.get((day, slot_index))

    def starts_for(self, duration: int) -> list[int]:
        """Positions where a session of `duration` slots fits inside one block."""
        return [
            s.position
            for s in self.slots
            if s.position + duration <= len(self.slots)
            and self.slots[s.position + duration - 1].block == s.block
        ]

    def positions_overlapping(self, days: list[int], start_time: str | None, end_time: str | None) -> set[int]:
        low = start_time or "00:00"
        high = end_time or "23:59"
        return {
            s.position
            for s in self.slots
            if (not days or s.day in days) and s.start_time < high and low < s.end_time
        }

    def as_dicts(self) -> list[dict]:
        return [
            {
                "day": s.day,
                "slot_index": s.slot_index,
                "start_time": s.start_time,
                "end_time": s.end_time,
                "is_peak_morning": s.is_peak_morning,
                "block": s.block,
            }
            for s in self.slots
        ]
