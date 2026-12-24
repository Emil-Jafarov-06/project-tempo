"""Keep the model's words from contradicting the times code chose.

The model writes its reply and reasons before code places the blocks, and a small model often names a day
or date anyway (live: a workout placed on Thu 17 Dec, with the reason "...this day (20 December)..." and a
reply about a conflict that did not exist). The times in the plan are true; text that names another day,
date or time is replaced by a summary code writes from the plan itself.
"""

import re
from datetime import date, datetime, timedelta

from app import lang
from app.planner import (
    CLOCK,
    PART_WORDS,
    RELAXED_MARKERS,
    TODAY_WORDS,
    TOMORROW_WORDS,
    WEEKDAY_WORDS,
    _dates_in,
)
from app.schemas import CreateOp, DeleteOp, MoveOp, Operation, Plan, ResizeOp

ANY_DIGIT_IN_BRACKETS = re.compile(r"\s*\([^()]*\d[^()]*\)")
# Live reasons in Azerbaijani: "İstifadəçi ... istəyir" (the user, in the third person) and the prompt's own
# words ("'afternoon' və ya 'evening' hissəsi seçilir"). Neither belongs in text shown to the user.
THIRD_PERSON = re.compile(r"\bthe user\b|istifadəçi|пользовател", re.IGNORECASE)
PROMPT_WORDS = re.compile(r"\b(morning|afternoon|evening|part|keep_day|schedule)\b", re.IGNORECASE)


TIMED = (CreateOp, MoveOp, ResizeOp)


def _days(ops: list[Operation]) -> set[date]:
    return {op.start.date() for op in ops if isinstance(op, TIMED)}


def _wrong_day(text: str, days: set[date], today: date | None = None) -> bool:
    """True if the text names a weekday, a date, or today / tomorrow that is none of the plan's days.

    Live: a block on Friday, written the day before, was "bu gün" (today) in the reply.
    """
    weekdays = {d.weekday() for d in days}
    if any(words.search(text) and i not in weekdays for i, words in enumerate(WEEKDAY_WORDS)):
        return True
    if today is not None:
        if TODAY_WORDS.search(text) and today not in days:
            return True
        if TOMORROW_WORDS.search(text) and today + timedelta(days=1) not in days:
            return True
    return any((d, m) not in {(x.day, x.month) for x in days} for d, m in _dates_in(text))


def _wrong_part(text: str, start: datetime) -> bool:
    """True if the text names a part of the day the block isn't in (live: "...for tomorrow morning" at 12:10).

    The note code adds when it had to use another time names the asked part on purpose, so it is skipped.
    """
    if any(marker in text for marker in RELAXED_MARKERS):
        return False
    actual = "morning" if start.hour < 12 else "afternoon" if start.hour < 18 else "evening"
    return any(words.search(text) for part, words in PART_WORDS.items() if part != actual)


def _names_a_day(text: str) -> bool:
    return bool(
        any(words.search(text) for words in WEEKDAY_WORDS)
        or TODAY_WORDS.search(text)
        or TOMORROW_WORDS.search(text)
        or _dates_in(text)
        or CLOCK.search(text)
    )


def _wrong_time(text: str, ops: list[Operation]) -> bool:
    times = {f"{t:%H:%M}" for op in ops if isinstance(op, TIMED) for t in (op.start, op.end)}
    return any(f"{int(h):02d}:{m}" not in times for h, m in CLOCK.findall(text))


def reason(text: str, op: Operation, language: str, today: date | None = None) -> str:
    """Drop "(20 dekabr)"-style asides; a reason that still names another day becomes a plain one."""
    text = ANY_DIGIT_IN_BRACKETS.sub("", text).strip()
    wrong = THIRD_PERSON.search(text) or (language != "en" and PROMPT_WORDS.search(text))
    if isinstance(op, DeleteOp):
        return lang.t("as_asked", language) if wrong else text
    if not wrong and not _wrong_day(text, {op.start.date()}, today) and not _wrong_part(text, op.start):
        return text
    # A task block Tempo placed on its own was never "asked for" in those words (live: "plan my tasks").
    task_block = isinstance(op, CreateOp) and op.task_id is not None
    return lang.t("planned_free" if task_block else "as_asked", language)


def reply(text: str, plan: Plan, titles: dict, language: str, today: date | None = None) -> str:
    """The model's reply, or a summary of the plan if the reply names a day, date or time the plan lacks."""
    ops = plan.operations
    # One block outside English: the exact summary says everything. The model's Azerbaijani was unreliable
    # (live: "Səhər saat 19:30-da..." for an evening film, "today or any day next week will be chosen" for a
    # block already placed on Tue 15); its English replies were fine.
    short = len(ops) == 1 and language != "en"
    # Blocks on several days: a day in the reply may belong to another block (live: "the presentation for
    # tomorrow and Saturday", both days in the plan, neither the presentation's). The exact summary is safer.
    mixed = len(_days(ops)) >= 2 and _names_a_day(text)
    if not short and not mixed and not _wrong_day(text, _days(ops), today) and not _wrong_time(text, ops):
        return text
    return summary(plan, titles, language)


def when(start: datetime, end: datetime, language: str) -> str:
    day = start.date()
    if language == "az":
        on = f"{day.day} {lang.MONTHS['az'][day.month - 1]} ({lang.weekday(day, 'az')})"
    elif language == "ru":
        on = f"{day.day} {lang.MONTHS['ru'][day.month - 1]} ({lang.weekday(day, 'ru')})"
    else:
        on = f"{day:%a} {day.day} {lang.MONTHS['en'][day.month - 1]}"
    return f"{on}, {start:%H:%M}–{end:%H:%M}"


def summary(plan: Plan, titles: dict, language: str) -> str:
    """ "Done: Kino — 17 dekabr (cümə axşamı), 19:30–21:30." in the user's language."""
    parts = []
    for op in plan.operations:
        if isinstance(op, CreateOp):
            weekly = lang.t("weekly", language) if op.recurrence == "weekly" else ""
            parts.append(f"{op.title} — {when(op.start, op.end, language)}{weekly}")
        elif isinstance(op, (MoveOp, ResizeOp)):
            parts.append(f"{titles.get(op.event_id, '?')} → {when(op.start, op.end, language)}")
        else:
            parts.append(lang.t("removed", language, title=titles.get(op.event_id, "?")))
    return lang.t("done", language, items="; ".join(parts))
