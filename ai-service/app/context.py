"""Context Builder: turns a MessageRequest into the text the Planner reads.

Choices that make an 8B model plan well:
- Short labels (E1, T1) instead of UUIDs. Small models copy "E2" reliably but
  often damage 36-character IDs. The labels are mapped back in planner.py.
- Local times only, so the model never does timezone arithmetic.
- Free time is computed here, in code. The model chooses among free slots
  instead of working out gaps itself, which LLMs do badly.
- Task durations already include the Analyzer's correction factor.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from app.schemas import MessageRequest, Task

MAX_TASKS = 20  # keeps the prompt within the context budget; most urgent tasks first


@dataclass
class PlannerContext:
    text: str
    timezone: ZoneInfo
    event_ids: dict[str, UUID] = field(default_factory=dict)  # "E1" -> event UUID
    task_ids: dict[str, UUID] = field(default_factory=dict)  # "T1" -> task UUID


def build_context(req: MessageRequest) -> PlannerContext:
    tz = ZoneInfo(req.profile.timezone)
    now = req.now.astimezone(tz)
    events = sorted(req.calendar.events, key=lambda e: e.start)
    tasks = _open_tasks(req)
    ctx = PlannerContext(text="", timezone=tz)
    ctx.event_ids = {f"E{i}": e.id for i, e in enumerate(events, 1)}
    ctx.task_ids = {f"T{i}": t.id for i, t in enumerate(tasks, 1)}
    task_labels = {task_id: label for label, task_id in ctx.task_ids.items()}

    hours = req.profile.work_hours
    lines = [
        f"Now: {now:%a %d %b %Y %H:%M} ({req.profile.timezone}). All times are local.",
        f"Work hours: {hours.start:%H:%M}-{hours.end:%H:%M}. "
        f"Leave at least {req.profile.break_minutes} min between blocks.",
    ]
    if req.profile.goals:
        lines.append("Goals: " + "; ".join(req.profile.goals))

    lines += ["", f"Calendar (week of {req.calendar.week_start:%a %d %b}):"]
    for label, event in zip(ctx.event_ids, events, strict=True):
        start, end = event.start.astimezone(tz), event.end.astimezone(tz)
        extra = " [FIXED]" if event.is_fixed else ""
        if event.task_id in task_labels:
            extra += f" (task {task_labels[event.task_id]})"
        lines.append(f"{label}  {start:%a %d %b %H:%M}-{end:%H:%M}  {event.title}{extra}")
    if not events:
        lines.append("(empty)")

    lines += ["", "Open tasks:"]
    for label, task in zip(ctx.task_ids, tasks, strict=True):
        lines.append(f"{label}  {_describe_task(task, req, tz)}")
    if not tasks:
        lines.append("(none)")

    lines += ["", "Free time (events and breaks already removed):"]
    lines += _free_time_lines(req, tz) or ["(none left this week)"]

    history = _history_lines(req)
    if history:
        lines += ["", "What this user's history shows:", *history]

    ctx.text = "\n".join(lines)
    return ctx


# ------------------------------------------------------------------ helpers


def _open_tasks(req: MessageRequest) -> list[Task]:
    """Unfinished tasks, most urgent first: deadline, then priority."""
    rank = {"high": 0, "medium": 1, "low": 2}
    far_future = datetime.max.replace(tzinfo=req.now.tzinfo)
    tasks = [t for t in req.tasks if t.status != "done"]
    tasks.sort(key=lambda t: (t.deadline or far_future, rank[t.priority]))
    return tasks[:MAX_TASKS]


def planned_minutes(task: Task, req: MessageRequest) -> int:
    """Estimated minutes corrected by how long this category really takes this user."""
    factor = req.analyzer_summary.duration_factor.get(task.category, 1.0) if req.analyzer_summary else 1.0
    return round(task.est_minutes * factor)


def _describe_task(task: Task, req: MessageRequest, tz: ZoneInfo) -> str:
    minutes = planned_minutes(task, req)
    needs = f"needs {minutes} min"
    if minutes != task.est_minutes:
        needs += f" (user estimated {task.est_minutes}, usually takes longer)"
    deadline = f"deadline {task.deadline.astimezone(tz):%a %d %b %H:%M}" if task.deadline else "no deadline"
    return f"{task.title} | {task.category} | priority {task.priority} | {needs} | {deadline}"


def _free_time_lines(req: MessageRequest, tz: ZoneInfo) -> list[str]:
    """Free intervals per day, from now until the end of the calendar week, inside work hours."""
    now = req.now.astimezone(tz)
    gap = timedelta(minutes=req.profile.break_minutes)
    busy = sorted((e.start.astimezone(tz) - gap, e.end.astimezone(tz) + gap) for e in req.calendar.events)
    lines = []
    day = max(now.date(), req.calendar.week_start)
    last_day = req.calendar.week_start + timedelta(days=6)
    while day <= last_day:
        slots = _free_slots(day, now, busy, req, tz)
        if slots:
            lines.append(f"{day:%a %d %b}: " + ", ".join(f"{s:%H:%M}-{e:%H:%M}" for s, e in slots))
        day += timedelta(days=1)
    return lines


def _free_slots(day: date, now: datetime, busy, req: MessageRequest, tz: ZoneInfo):
    hours = req.profile.work_hours
    start = max(datetime.combine(day, hours.start, tz), now)
    end = datetime.combine(day, hours.end, tz)
    slots = []
    for busy_start, busy_end in busy:
        if busy_end <= start or busy_start >= end:
            continue
        if busy_start > start:
            slots.append((start, busy_start))
        start = max(start, busy_end)
    if start < end:
        slots.append((start, end))
    return [(s, e) for s, e in slots if e - s >= timedelta(minutes=15)]  # ignore crumbs


def _history_lines(req: MessageRequest) -> list[str]:
    summary = req.analyzer_summary
    if summary is None:
        return []
    lines = []
    if summary.best_slots:
        best = ", ".join(f"{s.weekday} {s.hours}h ({s.completion_rate:.0%} done)" for s in summary.best_slots)
        lines.append(f"- Best times: {best}. Put important or hard tasks here.")
    if summary.worst_slots:
        worst = ", ".join(
            f"{s.weekday} {s.hours}h ({s.completion_rate:.0%} done)" for s in summary.worst_slots
        )
        lines.append(f"- Worst times: {worst}. Avoid important tasks here.")
    if summary.often_missed:
        missed = ", ".join(f"{m.category} ({m.miss_rate:.0%} missed)" for m in summary.often_missed)
        lines.append(f"- Often missed: {missed}. Prefer shorter blocks at good times.")
    return lines
