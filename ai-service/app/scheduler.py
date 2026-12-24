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

# Parts of the day, intersected with the hours the block may use (see SlotFinder.find).
# Evening starts at 18:00: users said a block at 17:00 does not feel like "the evening".
PART_HOURS: dict[str, tuple[time, time]] = {
    "morning": (time(0, 0), time(12, 0)),
    "afternoon": (time(12, 0), time(18, 0)),
    "evening": (time(18, 0), time(23, 59)),
    "any": (time(0, 0), time(23, 59)),
}
# Work hours are where Tempo puts tasks on its own. What the user times themselves ("football this evening")
# and personal events may use the whole waking day: 07:00 (or earlier work start) to 23:00 (or later end).
DAY_START, DAY_END = time(7, 0), time(23, 0)
STEP = timedelta(minutes=5)  # start times are rounded up to 5 minutes
CRUMB = timedelta(minutes=15)  # shorter gaps are not shown as free time (same as the Planner context)


@dataclass(frozen=True)
class Slot:
    start: datetime
    end: datetime


class SlotFinder:
    """Free-time search over one week of one user's calendar."""

    def __init__(self, req: MessageRequest) -> None:
        self.tz = ZoneInfo(req.profile.timezone)
        self.hours = req.profile.work_hours
        self.day_hours = (min(self.hours.start, DAY_START), max(self.hours.end, DAY_END))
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
        anytime: bool = False,
    ) -> Slot | None:
        """Earliest free slot of `minutes` that matches the day, part of day, exact time and deadline.

        anytime: the waking day instead of work hours (the user timed it, or it is a personal event).
        """
        length = timedelta(minutes=minutes)
        if at is not None:
            part = "any"  # an exact time the user asked for wins over a part of the day
        days = [day] if day else self._days()
        for d in days:
            if not self.first_day <= d <= self.last_day:
                continue
            for start in self._candidate_starts(d, part, at, anytime):
                slot = Slot(start, start + length)
                if self._fits(slot, d, part, deadline, anytime):
                    return slot
        return None

    def free_time(self, day: date) -> str:
        """Human-readable free time on one day, used in error messages for the repair round."""
        window_start, window_end = self._window(day, "any", anytime=True)
        cursor, parts = window_start, []
        for busy in self._sorted_busy():
            b_start, b_end = busy.start - self.gap, busy.end + self.gap
            if b_end <= cursor or b_start >= window_end:
                continue
            if b_start - cursor >= CRUMB:
                parts.append(f"{cursor:%H:%M}-{b_start:%H:%M}")
            cursor = max(cursor, b_end)
        if window_end - cursor >= CRUMB:
            parts.append(f"{cursor:%H:%M}-{window_end:%H:%M}")
        return ", ".join(parts) or "none"

    def free_minutes(self, until: datetime) -> int:
        """Free minutes in work hours from now until `until`, breaks kept: how much of a task still fits."""
        total = timedelta()
        for day in self._days():
            start, end = self._window(day, "any")
            end = min(end, until)
            cursor = start
            for busy in self._sorted_busy():
                b_start, b_end = busy.start - self.gap, busy.end + self.gap
                if b_end <= cursor or b_start >= end:
                    continue
                if b_start > cursor:
                    total += b_start - cursor
                cursor = max(cursor, b_end)
            if end > cursor:
                total += end - cursor
        return int(total.total_seconds() // 60)

    def free_between(self, slot: Slot) -> bool:
        """True if nothing else (with its break) overlaps the slot: a longer event that keeps its start."""
        busy = self._busy.values()
        return all(slot.end + self.gap <= b.start or slot.start >= b.end for b in busy)

    # ------------------------------------------------------------------ internals

    def _days(self) -> list[date]:
        count = (self.last_day - self.first_day).days + 1
        return [self.first_day + timedelta(days=i) for i in range(max(count, 0))]

    # Part hours AND work hours AND not before now. For a part of today that has already passed, the start
    # ends up after the end, so nothing fits and the planner relaxes to another part of the day.
    def _window(self, day: date, part: Part, anytime: bool = False) -> tuple[datetime, datetime]:
        part_start, part_end = PART_HOURS[part]
        open_, close = self.day_hours if anytime else (self.hours.start, self.hours.end)
        start = datetime.combine(day, max(part_start, open_), self.tz)
        end = datetime.combine(day, min(part_end, close), self.tz)
        return max(start, self.now), end

    # The earliest free slot always starts at the window start or right after a busy block (+ break), so
    # only those points are tried instead of every minute.
    def _candidate_starts(self, day: date, part: Part, at: time | None, anytime: bool = False):
        if at is not None:
            yield datetime.combine(day, at, self.tz)
            return
        start, end = self._window(day, part, anytime)
        # The earliest possible start is the window start or right after a busy block (+ break).
        candidates = {start}
        for busy in self._busy.values():
            after = _round_up((busy.end + self.gap).astimezone(self.tz))
            if start <= after < end:
                candidates.add(after)
        yield from sorted(candidates)

    def _fits(
        self, slot: Slot, day: date, part: Part, deadline: datetime | None, anytime: bool = False
    ) -> bool:
        window_start, window_end = self._window(day, part, anytime)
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
