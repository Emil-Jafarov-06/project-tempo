"""Validator: checks a proposed plan with plain code before the user ever sees it.

An LLM is unreliable at hard constraints (it invented a "Baku Strait"), so
every rule here is exact Python. validate() returns a list of
human-readable errors; an empty list means the plan is safe to show.

The same error messages are sent back to the Planner in the repair round,
so they name the event and the local time, the way the model sees them.
"""

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from app.scheduler import DAY_END, DAY_START
from app.schemas import CreateOp, DeleteOp, MessageRequest, MoveOp, Plan, ResizeOp


@dataclass(frozen=True)
class Block:
    """One event on the calendar after the plan is applied."""

    title: str
    start: datetime
    end: datetime
    task_id: UUID | None
    is_fixed: bool
    changed: bool  # created, moved or resized by this plan


def validate(plan: Plan, req: MessageRequest) -> list[str]:
    tz = ZoneInfo(req.profile.timezone)
    errors = _check_references(plan, req)
    if errors:
        return errors  # applying a plan with unknown IDs would only produce confusing follow-up errors

    blocks = _apply(plan, req)
    changed = [b for b in blocks if b.changed]
    for block in changed:
        errors += _check_block(block, req, tz)
    errors += _check_overlaps(blocks, req.profile.break_minutes, tz)
    return errors


# ------------------------------------------------------------------ steps


def _check_references(plan: Plan, req: MessageRequest) -> list[str]:
    """Every ID must exist, fixed events must not be touched, and no event may be changed twice."""
    events = {e.id: e for e in req.calendar.events}
    tasks = {t.id for t in req.tasks}
    errors, seen = [], set()
    for op in plan.operations:
        if isinstance(op, CreateOp):
            if op.task_id is not None and op.task_id not in tasks:
                errors.append(f"'{op.title}' refers to a task that does not exist.")
            continue
        event = events.get(op.event_id)
        if event is None:
            errors.append(f"An operation refers to an event that does not exist ({op.op}).")
        elif event.is_fixed:
            errors.append(f"'{event.title}' is a fixed event and must not be {op.op}d.")
        elif op.event_id in seen:
            errors.append(f"'{event.title}' is changed more than once; use one operation per event.")
        seen.add(op.event_id)
    return errors


def _apply(plan: Plan, req: MessageRequest) -> list[Block]:
    """Return the calendar as it would look after the plan (references already checked)."""
    tasks = {t.id: t for t in req.tasks}
    blocks = {
        e.id: Block(e.title, e.start, e.end, e.task_id, e.is_fixed, changed=False)
        for e in req.calendar.events
    }
    new_blocks = []
    for op in plan.operations:
        if isinstance(op, CreateOp):
            title = tasks[op.task_id].title if op.task_id in tasks else op.title
            new_blocks.append(Block(title, op.start, op.end, op.task_id, is_fixed=False, changed=True))
        elif isinstance(op, (MoveOp, ResizeOp)):
            blocks[op.event_id] = replace(blocks[op.event_id], start=op.start, end=op.end, changed=True)
        elif isinstance(op, DeleteOp):
            del blocks[op.event_id]
    return list(blocks.values()) + new_blocks


def _check_block(block: Block, req: MessageRequest, tz: ZoneInfo) -> list[str]:
    """Rules for a single block the plan created or changed."""
    errors = []
    start, end = block.start.astimezone(tz), block.end.astimezone(tz)
    when = _fmt(block.start, block.end, tz)
    hours = req.profile.work_hours
    day_start, day_end = min(hours.start, DAY_START), max(hours.end, DAY_END)

    if block.end <= block.start:
        return [f"'{block.title}' at {when} ends before it starts."]
    if block.start < req.now:
        errors.append(f"'{block.title}' at {when} is in the past.")
    if start.date() != end.date():
        errors.append(f"'{block.title}' at {when} crosses midnight.")
    elif start.time() < day_start or end.time() > day_end:
        # Work hours only bind what Tempo places on its own, and the scheduler applies them; the hard limit is
        # the waking day, so "football this evening" is allowed when work ends at 18:00.
        errors.append(
            f"'{block.title}' at {when} is outside planning hours ({day_start:%H:%M}-{day_end:%H:%M})."
        )

    task = next((t for t in req.tasks if t.id == block.task_id), None)
    if task is not None and task.deadline is not None and block.end > task.deadline:
        deadline = task.deadline.astimezone(tz)
        errors.append(f"'{block.title}' at {when} ends after its deadline ({deadline:%a %d %b %H:%M}).")
    return errors


def _check_overlaps(blocks: list[Block], break_minutes: int, tz: ZoneInfo) -> list[str]:
    """Changed blocks must not overlap anything and must keep the break gap.

    Overlaps between two events the plan did not touch are the user's own
    choice and are not the Planner's fault, so they are ignored.
    """
    gap = timedelta(minutes=break_minutes)
    ordered = sorted(blocks, key=lambda b: b.start)
    errors = []
    for i, first in enumerate(ordered):
        for second in ordered[i + 1 :]:
            if second.start >= first.end + gap:
                break  # sorted by start: nothing later can be too close to `first`
            if not (first.changed or second.changed):
                continue
            what = "overlaps" if second.start < first.end else f"leaves less than {break_minutes} min after"
            errors.append(
                f"'{second.title}' at {_fmt(second.start, second.end, tz)} {what} "
                f"'{first.title}' at {_fmt(first.start, first.end, tz)}."
            )
    return errors


def _fmt(start: datetime, end: datetime, tz: ZoneInfo) -> str:
    """'Fri 27 Nov 18:00-19:00' in the user's local time."""
    start, end = start.astimezone(tz), end.astimezone(tz)
    return f"{start:%a %d %b %H:%M}-{end:%H:%M}"
