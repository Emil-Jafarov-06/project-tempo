"""Scheduler: finds exact free times in code.

The Planner (LLM) decides WHAT to schedule and roughly WHEN (a day and a part
of the day). This module decides the exact minutes. Interval arithmetic is
where small models fail (blocks starting where free time ends, two new blocks
on top of each other), and it is trivial for code.

A SlotFinder keeps a list of busy intervals. Every block it places is added
to that list, so later blocks in the same plan can never overlap earlier ones.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from app.schemas import MessageRequest

Part = Literal["morning", "afternoon", "evening", "any"]

# Parts of the day, intersected with the user's work hours.
PART_HOURS: dict[str, tuple[time, time]] = {
    "morning": (time(0, 0), time(12, 0)),
    "afternoon": (time(12, 0), time(17, 0)),
    "evening": (time(17, 0), time(23, 59)),
    "any": (time(0, 0), time(23, 59)),
}
STEP = timedelta(minutes=5)  # start times are rounded up to 5 minutes


@dataclass(frozen=True)
class Slot:
    start: datetime
    end: datetime


class SlotFinder:
    """Free-time search over one week of one user's calendar."""

    def __init__(self, req: MessageRequest) -> None:
        self.tz = ZoneInfo(req.profile.timezone)
        self.hours = req.profile.work_hours
        self.gap = timedelta(minutes=req.profile.break_minutes)
        self.now = _round_up(req.now.astimezone(self.tz))
        self.first_day = max(self.now.date(), req.calendar.week_start)
        self.last_day = req.calendar.week_start + timedelta(days=6)
        # Keyed by event id so a moved or deleted event can be released; new blocks get a unique object()
        # key.
        self._busy: dict[object, Slot] = {e.id: Slot(e.start, e.end) for e in req.calendar.events}

    def release(self, event_id: UUID) -> None:
        """Free an existing event's time (it is being moved or deleted)."""
        self._busy.pop(event_id, None)

    def reserve(self, key: object, slot: Slot) -> None:
        self._busy[key] = slot

    def find(
        self,
        minutes: int,
        day: date | None = None,
        part: Part = "any",
        at: time | None = None,
        deadline: datetime | None = None,
    ) -> Slot | None:
        """Earliest free slot of `minutes` that matches the day, part of day, exact time and deadline."""
        length = timedelta(minutes=minutes)
        if at is not None:
            part = "any"  # an exact time the user asked for wins over a part of the day
        days = [day] if day else self._days()
        for d in days:
            if not self.first_day <= d <= self.last_day:
                continue
            for start in self._candidate_starts(d, part, at):
                slot = Slot(start, start + length)
                if self._fits(slot, d, part, deadline):
                    return slot
        return None

    def free_time(self, day: date) -> str:
        """Human-readable free time on one day, used in error messages for the repair round."""
        window_start, window_end = self._window(day, "any")
        cursor, parts = window_start, []
        for busy in self._sorted_busy():
            b_start, b_end = busy.start - self.gap, busy.end + self.gap
            if b_end <= cursor or b_start >= window_end:
                continue
            if b_start > cursor:
                parts.append(f"{cursor:%H:%M}-{b_start:%H:%M}")
            cursor = max(cursor, b_end)
        if cursor < window_end:
            parts.append(f"{cursor:%H:%M}-{window_end:%H:%M}")
        return ", ".join(parts) or "none"

    # ------------------------------------------------------------------ internals

    def _days(self) -> list[date]:
        count = (self.last_day - self.first_day).days + 1
        return [self.first_day + timedelta(days=i) for i in range(max(count, 0))]

    # Part hours AND work hours AND not before now. For a part of today that has already passed, the start
    # ends up after the end, so nothing fits and the planner relaxes to another part of the day.
    def _window(self, day: date, part: Part) -> tuple[datetime, datetime]:
        part_start, part_end = PART_HOURS[part]
        start = datetime.combine(day, max(part_start, self.hours.start), self.tz)
        end = datetime.combine(day, min(part_end, self.hours.end), self.tz)
        return max(start, self.now), end

    # The earliest free slot always starts at the window start or right after a busy block (+ break), so
    # only those points are tried instead of every minute.
    def _candidate_starts(self, day: date, part: Part, at: time | None):
        if at is not None:
            yield datetime.combine(day, at, self.tz)
            return
        start, end = self._window(day, part)
        # The earliest possible start is the window start or right after a busy block (+ break).
        candidates = {start}
        for busy in self._busy.values():
            after = _round_up((busy.end + self.gap).astimezone(self.tz))
            if start <= after < end:
                candidates.add(after)
        yield from sorted(candidates)

    def _fits(self, slot: Slot, day: date, part: Part, deadline: datetime | None) -> bool:
        window_start, window_end = self._window(day, part)
        if slot.start < window_start or slot.end > window_end:
            return False
        if deadline is not None and slot.end > deadline:
            return False
        return all(
            slot.end + self.gap <= busy.start or slot.start >= busy.end + self.gap
            for busy in self._busy.values()
        )

    def _sorted_busy(self) -> list[Slot]:
        return sorted(self._busy.values(), key=lambda s: s.start)


def _round_up(moment: datetime) -> datetime:
    """Round up to the next multiple of STEP (14:07 -> 14:10)."""
    floored = moment.replace(second=0, microsecond=0)
    extra = floored.minute % 5
    if extra or moment != floored:
        floored += STEP - timedelta(minutes=extra) if extra else STEP
    return floored
