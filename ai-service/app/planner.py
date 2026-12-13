"""Planner: the LLM decides what to change and roughly when; code places it exactly.

The model answers in its own format (LLMPlan): labels like "E2", a day and a
part of the day ("2026-11-27", "morning"). to_plan() turns that into the API
contract's Plan, using the Scheduler to find exact free minutes. So prompt
changes never touch the contract, and overlaps can't come from the model.
"""

import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.context import PlannerContext, planned_minutes
from app.llm import OllamaClient
from app.scheduler import Part, Slot, SlotFinder
from app.schemas import CreateOp, DeleteOp, MessageRequest, MoveOp, Operation, Plan

PROMPT_VERSION = "planner-v7"
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "planner.md").read_text(encoding="utf-8")
DEFAULT_MINUTES = 60

PART_WORDS = {
    "morning": re.compile(r"morning|before work|before lunch|səhər|утр", re.IGNORECASE),
    "afternoon": re.compile(r"afternoon|noon|after lunch|günorta|днём|днем|обед", re.IGNORECASE),
    # "çərşənbə axşamı" and "cümə axşamı" are Tuesday and Thursday in Azerbaijani, not evenings
    "evening": re.compile(
        r"evening|tonight|night|after work|(?<!çərşənbə )(?<!cümə )axşam|gecə|вечер|ноч", re.IGNORECASE
    ),
}
# Words that name a weekday (index 0 = Monday), and today / tomorrow. Same idea as PART_WORDS, for keep_day.
WEEKDAY_WORDS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bmon(day)?\b|bazar ertəsi|понедельник",
        r"\btue(s|sday)?\b|çərşənbə axşamı|вторник",
        r"\bwed(nesday)?\b|çərşənbə(?! axşamı)|сред[ау]",
        r"\bthu(rs|rsday)?\b|cümə axşamı|четверг",
        r"\bfri(day)?\b|cümə(?! axşamı)|пятниц",
        r"\bsat(urday)?\b|(?<![a-zəçşğıöü])şənbə|суббот",
        r"\bsun(day)?\b|bazar(?! ertəsi)|воскресень",
    )
]
TODAY_WORDS = re.compile(r"\btoday\b|bu ?gün|сегодня", re.IGNORECASE)
TOMORROW_WORDS = re.compile(r"\btomorrow\b|sabah|завтра", re.IGNORECASE)
RELAXED = ", so I used the first free time that fits on "  # part of the note _true_reason() adds
RELAXED_REPLY = (
    "Here's a plan, but not everything fit where you asked: each block's reason says where it went instead."
)


def names_part(message: str, part: str) -> bool:
    """True if the user's message names this part of the day."""
    return part in PART_WORDS and bool(PART_WORDS[part].search(message))


def names_day(message: str, day: date | None, today: date) -> bool:
    """True if the user's message names this day: its weekday, or "today" / "tomorrow" when it is one."""
    if day is None:
        return False
    if day == today and TODAY_WORDS.search(message):
        return True
    if day == today + timedelta(days=1) and TOMORROW_WORDS.search(message):
        return True
    return bool(WEEKDAY_WORDS[day.weekday()].search(message))


def relaxed(plan: Plan) -> bool:
    """True if code had to place a block somewhere else than the model asked (its reply may be wrong then)."""
    return any(RELAXED in op.reason for op in plan.operations)


# The model's answer format, deliberately separate from the API contract: the model picks what and roughly
# when (day + part of day); exact minutes come from the scheduler, because small models get interval
# arithmetic wrong.
class LLMOperation(BaseModel):
    """One change as the model writes it. Which fields are needed depends on `op`."""

    op: Literal["schedule", "move", "delete"]
    task: str | None = None  # "T1" for a scheduled block that works on a task
    event: str | None = None  # "E2" for move / delete
    title: str | None = None
    minutes: int | None = None
    day: str | None = None  # "2026-11-27", or null for any day
    part: Part = "any"
    time: str | None = None  # "18:00", only when the user named an exact time
    keep_day: bool = False  # the user named this day: never move the block to another day
    keep_part: bool = False  # the user named this part of the day: never use another part
    reason: str


class LLMPlan(BaseModel):
    reply: str
    operations: list[LLMOperation]


async def propose(
    llm: OllamaClient,
    ctx: PlannerContext,
    request_text: str,
    previous: LLMPlan | None = None,
    errors: list[str] | None = None,
) -> LLMPlan:
    """Ask the model for a plan. With `previous` and `errors`, ask it to repair that plan."""
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"{ctx.text}\n\nUser request: {request_text}"},
    ]
    if previous is not None:
        problems = "\n".join(f"- {e}" for e in errors or [])
        messages += [
            {"role": "assistant", "content": previous.model_dump_json()},
            {
                "role": "user",
                "content": f"Your plan could not be used:\n{problems}\nReturn a corrected plan.",
            },
        ]
    return await llm.chat_json("planner", messages, LLMPlan)


def to_plan(proposal: LLMPlan, ctx: PlannerContext, req: MessageRequest) -> tuple[Plan | None, list[str]]:
    """Turn the model's answer into a contract Plan with exact times.

    Returns (plan, []) on success, (None, errors) if something can't be placed or
    refers to unknown labels, and (None, []) if the model proposed no operations.
    """
    finder = SlotFinder(req)
    events = {e.id: e for e in req.calendar.events}
    tasks = {t.id: t for t in req.tasks}

    # Deletes and moves free their old time first, so new blocks can use it.
    ordered = sorted(proposal.operations, key=lambda op: {"delete": 0, "move": 1, "schedule": 2}[op.op])
    operations: list[Operation] = []
    errors: list[str] = []
    for op in ordered:
        try:
            if op.op == "delete":
                event = events[_label(op.event, ctx.event_ids, "event")]
                _check_not_fixed(event, op.event)
                finder.release(event.id)
                operations.append(DeleteOp(event_id=event.id, reason=op.reason))

            elif op.op == "move":
                event = events[_label(op.event, ctx.event_ids, "event")]
                _check_not_fixed(event, op.event)
                finder.release(event.id)
                minutes = op.minutes or int((event.end - event.start).total_seconds() // 60)
                task = tasks.get(event.task_id)
                deadline = task.deadline if task else None
                slot, reason = _place(finder, op, minutes, event.title, deadline, req.message)
                finder.reserve(event.id, slot)
                operations.append(MoveOp(event_id=event.id, start=slot.start, end=slot.end, reason=reason))

            else:  # schedule
                task = tasks[_label(op.task, ctx.task_ids, "task")] if op.task else None
                title = op.title or (task.title if task else "New block")
                minutes = op.minutes or (planned_minutes(task, req) if task else DEFAULT_MINUTES)
                slot, reason = _place(
                    finder, op, minutes, title, task.deadline if task else None, req.message
                )
                finder.reserve(object(), slot)
                operations.append(
                    CreateOp(
                        task_id=task.id if task else None,
                        title=title,
                        start=slot.start,
                        end=slot.end,
                        reason=reason,
                    )
                )
        # Collect every problem instead of stopping at the first, so one repair round can fix them all.
        except ValueError as exc:
            errors.append(str(exc))

    errors += _short_splits(operations, tasks, req)
    if errors:
        return None, errors
    if not operations:
        return None, []
    return Plan(operations=_number_repeated_reasons(operations)), []


def _short_splits(operations: list[Operation], tasks: dict, req: MessageRequest) -> list[str]:
    """A task split into blocks must get its full time (eval: 90 + 90 + 30 for an essay that needs 300).

    Skipped when the user gave a number ("two 30-minute sessions"): then the amount is theirs to choose.
    """
    if re.search(r"\d", req.message):
        return []
    blocks: dict = {}
    for op in operations:
        if isinstance(op, CreateOp) and op.task_id in tasks:
            blocks.setdefault(op.task_id, []).append(op)
    errors = []
    for task_id, ops in blocks.items():
        got = sum(int((op.end - op.start).total_seconds() // 60) for op in ops)
        need = planned_minutes(tasks[task_id], req)
        if len(ops) >= 2 and got < need:
            title = tasks[task_id].title
            errors.append(
                f"'{title}' is split into blocks that add up to {got} min, but it needs {need} min."
            )
    return errors


def _number_repeated_reasons(operations: list[Operation]) -> list[Operation]:
    """Blocks of one split task often share a reason: add "(part 1 of 3)" so they read differently."""
    groups: dict[tuple, list[int]] = {}
    for i, op in enumerate(operations):
        if isinstance(op, CreateOp):
            groups.setdefault((op.task_id or op.title, op.reason), []).append(i)
    result = list(operations)
    for indexes in groups.values():
        if len(indexes) < 2:
            continue
        ordered = sorted(indexes, key=lambda i: operations[i].start)
        for n, i in enumerate(ordered, 1):
            reason = f"{operations[i].reason.rstrip()} (part {n} of {len(ordered)})"
            result[i] = operations[i].model_copy(update={"reason": reason})
    return result


def _place(
    finder: SlotFinder,
    op: LLMOperation,
    minutes: int,
    title: str,
    deadline: datetime | None,
    message: str,
) -> tuple[Slot, str]:
    """Find exact times, relaxing only what the user did NOT ask for. Returns the slot and a true reason.

    The model often adds its own guess ("morning", because mornings are the user's
    best time). Those guesses are preferences; the user's own words are rules.
    Order: as proposed -> any part of that day -> that part on any day -> anywhere.
    """
    if not 5 <= minutes <= 12 * 60:
        raise ValueError(f"'{title}': {minutes} min is not a sensible block length.")
    day = _parse_day(op.day, title, finder.last_day)
    at = _parse_time(op.time, title)
    if day is None and op.part == "any" and at is None:
        # The model gave no timing at all ("move E1" for "move my reading to Friday morning"): use the day and
        # part of the day the user named, if they named exactly one of each.
        op = op.model_copy(update={"part": _named_part(message)})
        day = _named_day(message, finder)
    keep_part = names_part(message, op.part)
    # The model sometimes leaves keep_day false for "tomorrow evening" (then the gym moved to another day).
    # Unlike keep_part, its true is still trusted: day names come in more forms than these words cover.
    keep_day = op.keep_day or names_day(message, day, finder.now.date())

    # Relax only what the user did not ask for (keep_day / keep_part); the deadline is never relaxed.
    attempts = [(day, op.part)]
    if not keep_part:
        attempts.append((day, "any"))
    if not keep_day:
        attempts.append((None, op.part))
        if not keep_part:
            attempts.append((None, "any"))

    for try_day, try_part in attempts:
        slot = finder.find(minutes, day=try_day, part=try_part, at=at, deadline=deadline)
        if slot is not None:
            return slot, _true_reason(op, day, (try_day, try_part), slot)

    where = f"on {day:%a %d %b}" if day else "this week"
    when = f" at {op.time}" if at else ("" if op.part == "any" else f" in the {op.part}")
    last_day, last_part = attempts[-1]
    if deadline is not None and finder.find(minutes, day=last_day, part=last_part, at=at, deadline=None):
        due = f"{deadline:%a %d %b %H:%M}"
        raise ValueError(f"No free {minutes} min for '{title}' before its deadline ({due}).")
    hint = f" Free time that day: {finder.free_time(day)}." if day else ""
    raise ValueError(f"No free {minutes} min for '{title}' {where}{when}.{hint}")


def _named_day(message: str, finder: SlotFinder) -> date | None:
    today = finder.now.date()
    days = [
        finder.first_day + timedelta(days=i) for i in range((finder.last_day - finder.first_day).days + 1)
    ]
    named = [d for d in days if names_day(message, d, today)]
    return named[0] if len(named) == 1 else None


def _named_part(message: str) -> str:
    named = [part for part in PART_WORDS if names_part(message, part)]
    return named[0] if len(named) == 1 else "any"


def _true_reason(op: LLMOperation, day: date | None, used: tuple, slot: Slot) -> str:
    """The model's reason, plus a note when code had to search another day or part of the day than asked.

    `used` is the (day, part) search that found the slot; anything but the first one means code relaxed.
    """
    if used == (day, op.part):
        return op.reason
    if day and op.part != "any":
        full = f"{day:%A} {op.part} was full"
    elif day:
        full = f"{day:%A} was full"
    else:
        full = f"No {op.part} time was free this week"
    return f"{op.reason.rstrip()} {full}{RELAXED}{slot.start:%A}."


def _check_not_fixed(event, label: str | None) -> None:
    if event.is_fixed:
        raise ValueError(f"{label} '{event.title}' is [FIXED] and cannot be changed.")


def _label(label: str | None, ids: dict, kind: str):
    if not label or label not in ids:
        raise ValueError(f"Unknown {kind} label '{label}'. Use only labels from the input.")
    return ids[label]


def _parse_day(value: str | None, title: str, week_end: date) -> date | None:
    """YYYY-MM-DD, or "Fri 27 Nov" / "Fri" as written in the free time list (the model often copies that)."""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        pass
    week = [week_end - timedelta(days=i) for i in range(6, -1, -1)]
    if re.fullmatch(r"[A-Za-z]+", value.strip()):  # a weekday alone is unique within the week
        for day in week:
            if WEEKDAY_WORDS[day.weekday()].fullmatch(value.strip()):
                return day
    found = re.search(r"(\d{1,2})\s+([A-Za-z]{3})", value)
    if found:
        for year in (week_end.year, week_end.year - 1):  # a week can start in December and end in January
            try:
                day = datetime.strptime(f"{found[1]} {found[2]} {year}", "%d %b %Y").date()
            except ValueError:
                continue
            if timedelta(0) <= week_end - day <= timedelta(days=6):
                return day
    raise ValueError(f"'{title}': day '{value}' is not YYYY-MM-DD.")


def _parse_time(value: str | None, title: str) -> time | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError:
        raise ValueError(f"'{title}': time '{value}' is not HH:MM.") from None
