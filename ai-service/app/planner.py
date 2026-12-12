"""Planner: the LLM decides what to change and roughly when; code places it exactly.

The model answers in its own format (LLMPlan): labels like "E2", a day and a
part of the day ("2026-11-27", "morning"). to_plan() turns that into the API
contract's Plan, using the Scheduler to find exact free minutes. So prompt
changes never touch the contract, and overlaps can't come from the model.
"""

import re
from datetime import date, datetime, time
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.context import PlannerContext, planned_minutes
from app.llm import OllamaClient
from app.scheduler import Part, Slot, SlotFinder
from app.schemas import CreateOp, DeleteOp, MessageRequest, MoveOp, Operation, Plan

PROMPT_VERSION = "planner-v6"  # bump when prompts/planner.md changes, never edit an old version silently
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "planner.md").read_text(encoding="utf-8")
DEFAULT_MINUTES = 60

# Words that name a part of the day (English, Azerbaijani, Russian) or a clock time. The model sometimes sets
# keep_part although the user said nothing about the time of day; without these words, code ignores it.
PART_OF_DAY = re.compile(
    r"morning|afternoon|evening|night|tonight|noon|lunch|after work|before work"
    r"|səhər|günorta|axşam|gecə|утр|днём|днем|вечер|ноч|обед"
    r"|\b\d{1,2}(:\d{2})?\s*(am|pm)\b|\b\d{1,2}:\d{2}\b",
    re.IGNORECASE,
)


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
    named_part = bool(PART_OF_DAY.search(req.message))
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
                slot, reason = _place(finder, op, minutes, event.title, deadline, named_part)
                finder.reserve(event.id, slot)
                operations.append(MoveOp(event_id=event.id, start=slot.start, end=slot.end, reason=reason))

            else:  # schedule
                task = tasks[_label(op.task, ctx.task_ids, "task")] if op.task else None
                title = op.title or (task.title if task else "New block")
                minutes = op.minutes or (planned_minutes(task, req) if task else DEFAULT_MINUTES)
                slot, reason = _place(finder, op, minutes, title, task.deadline if task else None, named_part)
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

    if errors:
        return None, errors
    if not operations:
        return None, []
    return Plan(operations=_number_repeated_reasons(operations)), []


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
    named_part: bool,
) -> tuple[Slot, str]:
    """Find exact times, relaxing only what the user did NOT ask for. Returns the slot and a true reason.

    The model often adds its own guess ("morning", because mornings are the user's
    best time). Those guesses are preferences; the user's own words are rules.
    Order: as proposed -> any part of that day -> that part on any day -> anywhere.
    """
    if not 5 <= minutes <= 12 * 60:
        raise ValueError(f"'{title}': {minutes} min is not a sensible block length.")
    day = _parse_day(op.day, title)
    at = _parse_time(op.time, title)
    keep_part = op.keep_part and named_part

    # Relax only what the user did not ask for (keep_day / keep_part); the deadline is never relaxed.
    attempts = [(day, op.part)]
    if not keep_part:
        attempts.append((day, "any"))
    if not op.keep_day:
        attempts.append((None, op.part))
        if not keep_part:
            attempts.append((None, "any"))

    for try_day, try_part in attempts:
        slot = finder.find(minutes, day=try_day, part=try_part, at=at, deadline=deadline)
        if slot is not None:
            return slot, _true_reason(op, day, slot)

    where = f"on {day:%a %d %b}" if day else "this week"
    when = f" at {op.time}" if at else ("" if op.part == "any" else f" in the {op.part}")
    last_day, last_part = attempts[-1]
    if deadline is not None and finder.find(minutes, day=last_day, part=last_part, at=at, deadline=None):
        due = f"{deadline:%a %d %b %H:%M}"
        raise ValueError(f"No free {minutes} min for '{title}' before its deadline ({due}).")
    hint = f" Free time that day: {finder.free_time(day)}." if day else ""
    raise ValueError(f"No free {minutes} min for '{title}' {where}{when}.{hint}")


def _true_reason(op: LLMOperation, day: date | None, slot: Slot) -> str:
    """The model's reason, plus a note when code had to use another day or part of the day than asked."""
    got_day, got_part = slot.start.date(), part_of(slot.start)
    moved_day = day is not None and got_day != day
    moved_part = op.part != "any" and got_part != op.part
    if not (moved_day or moved_part):
        return op.reason
    if day and op.part != "any":
        full = f"{day:%A} {op.part} was full"
    elif day:
        full = f"{day:%A} was full"
    else:
        full = f"No {op.part} time was free this week"
    note = f"{full}, so I used the first free time on {got_day:%A} {got_part}."
    return f"{op.reason.rstrip()} {note}"


def part_of(moment: datetime) -> str:
    """Part of the day a time falls in (same boundaries as the scheduler: 12:00 and 17:00)."""
    return "morning" if moment.hour < 12 else "afternoon" if moment.hour < 17 else "evening"


def _check_not_fixed(event, label: str | None) -> None:
    if event.is_fixed:
        raise ValueError(f"{label} '{event.title}' is [FIXED] and cannot be changed.")


def _label(label: str | None, ids: dict, kind: str):
    if not label or label not in ids:
        raise ValueError(f"Unknown {kind} label '{label}'. Use only labels from the input.")
    return ids[label]


def _parse_day(value: str | None, title: str) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"'{title}': day '{value}' is not YYYY-MM-DD.") from None


def _parse_time(value: str | None, title: str) -> time | None:
    if not value:
        return None
    try:
        return datetime.strptime(value, "%H:%M").time()
    except ValueError:
        raise ValueError(f"'{title}': time '{value}' is not HH:MM.") from None
