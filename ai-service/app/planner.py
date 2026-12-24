"""Planner: the LLM decides what to change and roughly when; code places it exactly.

The model answers in its own format (LLMPlan): labels like "E2", a day and a
part of the day ("2026-11-27", "morning"). to_plan() turns that into the API
contract's Plan, using the Scheduler to find exact free minutes. So prompt
changes never touch the contract, and overlaps can't come from the model.
"""

import math
import re
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from app import lang
from app.context import PlannerContext, planned_minutes
from app.llm import OllamaClient
from app.scheduler import Part, Slot, SlotFinder
from app.schemas import CreateOp, DeleteOp, MessageRequest, MoveOp, Operation, Plan, ResizeOp

PROMPT_VERSION = "planner-v12"
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "planner.md").read_text(encoding="utf-8")
DEFAULT_MINUTES = 60
LONGEST_BLOCK = 120  # longer task blocks are split (the prompt asks for blocks of 60-120 min)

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
# Month name stems (English, Azerbaijani, Russian) for dates like "15 dekabr", "dekabrın 15-i", "15 декабря".
MONTHS = [
    ("jan", "yanvar", "январ"),
    ("feb", "fevral", "феврал"),
    ("mar", "mart", "март"),
    ("apr", "aprel", "апрел"),
    ("may", "may", "ма[яй]"),
    ("jun", "iyun", "июн"),
    ("jul", "iyul", "июл"),
    ("aug", "avqust", "август"),
    ("sep", "sentyabr", "сентябр"),
    ("oct", "oktyabr", "октябр"),
    ("nov", "noyabr", "ноябр"),
    ("dec", "dekabr", "декабр"),
]
MONTH_WORD = "|".join(f"(?P<m{i}>{'|'.join(stems)})" for i, stems in enumerate(MONTHS, 1))
DATES = [
    re.compile(
        rf"\b(?P<d>\d{{1,2}})(-?(i|ı|u|ü|ci|cı|cu|cü|th|st|nd|rd))?\s*(?:{MONTH_WORD})", re.IGNORECASE
    ),
    re.compile(rf"(?:{MONTH_WORD})[a-zəıüöğçşа-я]*\s+(?P<d>\d{{1,2}})\b", re.IGNORECASE),
]
NUMERIC_DATE = re.compile(r"\b(?P<d>\d{1,2})[./](?P<m>\d{2})\b")  # "15.12"; "1.5 saat" is not a date
TODAY_WORDS = re.compile(r"\btoday\b|bu ?gün|сегодня", re.IGNORECASE)
TOMORROW_WORDS = re.compile(r"\btomorrow\b|sabah|завтра", re.IGNORECASE)
# Part of the note _true_reason() adds, in each language: relaxed() looks for it.
RELAXED_MARKERS = (
    ", so I used the first free time that fits on ",
    " günü ilk uyğun boş vaxta qoydum",
    ", поэтому я поставил",
)
RELAXED_REPLY = lang.t("relaxed_reply", "en")
# "Move the presentation to Saturday": the task's block should move, not be scheduled a second time.
MOVE_WORDS = re.compile(
    r"\b(move|reschedule|shift|push)\b|köçür|keçir|sürüşdür|перенес|перенест|передвин|сдвин", re.IGNORECASE
)
# "Another session", "30 more minutes": the user wants time on top of what the task already has.
MORE_WORDS = re.compile(r"\b(another|more|extra|again)\b|daha bir|əlavə|ещё|еще|дополнительн", re.IGNORECASE)
# "Make the meeting 30 minutes shorter": a new length, same start.
LENGTH_WORDS = re.compile(
    r"\b(shorter|longer|shorten|lengthen|extend)\b|qısalt|uzat|короче|длиннее|сократ|продли|укорот",
    re.IGNORECASE,
)
# "Every Tuesday", "hər çərşənbə axşamı", "каждый вторник": a weekly event.
EVERY_WORDS = re.compile(
    r"\b(every|each)\s+(mon|tue|wed|thu|fri|sat|sun|week)|\bweekly\b|\bhər\s+(həftə|bazar|çərşənbə|cümə|şənbə)"
    r"|каждую|каждый|каждое|еженедельно",
    re.IGNORECASE,
)
# "30 minutes shorter", "1 saat uzat", "на 30 минут короче": by how much an event's length changes.
AMOUNT_OF_TIME = re.compile(
    r"(?P<n>\d+)\s*-?\s*(?P<unit>min\w*|hours?|hrs?|h\b|saat\w*|dəq\w*|deq\w*|час\w*|мин\w*)", re.IGNORECASE
)
LESS_WORDS = re.compile(r"\b(shorter|shorten|less)\b|qısa|azalt|короче|сократ|укорот|меньше", re.IGNORECASE)
# An amount of time in the message ("two 30-minute sessions", "2 saat"): then the amount is the user's.
AMOUNT = re.compile(r"\d+\s*-?\s*(min|minute|hour|hr|h\b|saat|dəq|deq|час|мин)", re.IGNORECASE)


class Problem(str):
    """An error for the repair round that also carries what the user should be told, in their language."""

    def __new__(cls, text: str, user: str | None = None):
        self = super().__new__(cls, text)
        self.user = user
        return self


class NoRoom(ValueError):
    def __init__(self, text: str, user: str):
        super().__init__(text)
        self.user = user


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
    if (day.day, day.month) in _dates_in(message):
        return True
    return bool(WEEKDAY_WORDS[day.weekday()].search(message))


def names_when(text: str) -> bool:
    """True if the text names a day, a part of the day or a clock time."""
    return bool(
        any(words.search(text) for words in WEEKDAY_WORDS)
        or any(words.search(text) for words in PART_WORDS.values())
        or TODAY_WORDS.search(text)
        or TOMORROW_WORDS.search(text)
        or _dates_in(text)
        or re.search(r"\b([01]?\d|2[0-3]):[0-5]\d\b", text)
    )


def _dates_in(message: str) -> set[tuple[int, int]]:
    """(day, month) pairs written in the message: "15 dekabr", "Dec 15", "dekabrın 15-i", "15.12"."""
    found = set()
    for pattern in DATES:
        for m in pattern.finditer(message):
            month = next(int(k[1:]) for k, v in m.groupdict().items() if k.startswith("m") and v)
            found.add((int(m["d"]), month))
    for m in NUMERIC_DATE.finditer(message):
        if 1 <= int(m["m"]) <= 12:
            found.add((int(m["d"]), int(m["m"])))
    return found


def relaxed(plan: Plan) -> bool:
    """True if code had to place a block somewhere else than the model asked (its reply may be wrong then)."""
    return any(marker in op.reason for op in plan.operations for marker in RELAXED_MARKERS)


# The model's answer format, deliberately separate from the API contract: the model picks what and roughly
# when (day + part of day); exact minutes come from the scheduler, because small models get interval
# arithmetic wrong.
class LLMOperation(BaseModel):
    """One change as the model writes it. Which fields are needed depends on `op`."""

    op: Literal["schedule", "move", "resize", "delete"]
    task: str | None = None  # "T1" for a scheduled block that works on a task
    event: str | None = None  # "E2" for move / resize / delete
    title: str | None = None
    minutes: int | None = None
    day: str | None = None  # "2026-11-27", or null for any day
    part: Part = "any"
    time: str | None = None  # "18:00", only when the user named an exact time
    keep_day: bool = False  # the user named this day: never move the block to another day
    keep_part: bool = False  # the user named this part of the day: never use another part
    weekly: bool = False  # the user said it repeats every week ("every Tuesday")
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
        {
            "role": "user",
            "content": f"{ctx.text}\n\nUser request: {request_text}\n"
            f'Write "reason" and "reply" in {lang.NAMES[lang.detect(request_text)]}.',
        },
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


def to_plan(
    proposal: LLMPlan, ctx: PlannerContext, req: MessageRequest, need_titles: bool = False
) -> tuple[Plan | None, list[str]]:
    """Turn the model's answer into a contract Plan with exact times.

    Returns (plan, []) on success, (None, errors) if something can't be placed or
    refers to unknown labels, and (None, []) if the model proposed no operations.
    """
    finder = SlotFinder(req)
    events = {e.id: e for e in req.calendar.events}
    tasks = {t.id: t for t in req.tasks}
    proposed, errors = _fit_to_need(proposal.operations, ctx, req)

    # Deletes, resizes and moves free their old time first, so new blocks can use it.
    order = {"delete": 0, "resize": 1, "move": 2, "schedule": 3}
    ordered = sorted(proposed, key=lambda op: order[op.op])
    operations: list[Operation] = []
    short_of_time: set = set()  # tasks with a block that found no time before the deadline
    single = len(proposed) == 1
    for op in ordered:
        try:
            if op.op == "move" and LENGTH_WORDS.search(req.message) and not MOVE_WORDS.search(req.message):
                op = _as_resize(op, events, ctx, req.message)
            elif op.op == "resize" and single:
                op = _users_length(op, events, ctx, req.message)
            if single and op.op not in ("delete", "resize") and not (op.op == "schedule" and op.task):
                op = _users_time(_users_day(op, req.message, finder), req.message)
            if op.op == "delete":
                event = events[_label(op.event, ctx.event_ids, "event")]
                _check_not_fixed(event, op.event)
                finder.release(event.id)
                operations.append(DeleteOp(event_id=event.id, reason=op.reason))

            elif op.op == "resize":
                event = events[_label(op.event, ctx.event_ids, "event")]
                _check_not_fixed(event, op.event)
                finder.release(event.id)
                slot = _resize(finder, event, op.minutes, lang.detect(req.message))
                finder.reserve(event.id, slot)
                operations.append(
                    ResizeOp(event_id=event.id, start=slot.start, end=slot.end, reason=op.reason)
                )

            elif op.op == "move":
                event = events[_label(op.event, ctx.event_ids, "event")]
                _check_not_fixed(event, op.event)
                finder.release(event.id)
                minutes = op.minutes or int((event.end - event.start).total_seconds() // 60)
                task = tasks.get(event.task_id)
                deadline = task.deadline if task else None
                personal = task is None  # not tied to a task: a personal event, free of work hours
                slot, reason = _place(finder, op, minutes, event.title, deadline, req.message, personal)
                finder.reserve(event.id, slot)
                operations.append(MoveOp(event_id=event.id, start=slot.start, end=slot.end, reason=reason))

            else:  # schedule
                task = tasks[_label(op.task, ctx.task_ids, "task")] if op.task else None
                if not (op.title or task) and need_titles:
                    # live: "kino" became "New block" in the calendar; the repair round asks for a name
                    raise ValueError('A new block without a task needs a short "title", e.g. "Kino".')
                title = op.title or (task.title if task else lang.t("new_block", lang.detect(req.message)))
                minutes = op.minutes or (planned_minutes(task, req) if task else DEFAULT_MINUTES)
                slot, reason = _place(
                    finder,
                    op,
                    minutes,
                    title,
                    task.deadline if task else None,
                    req.message,
                    task is None,
                )
                finder.reserve(object(), slot)
                # Weekly only when the user said so: the model sometimes marks a one-off as repeating.
                weekly = task is None and bool(EVERY_WORDS.search(req.message)) and (op.weekly or single)
                # Eval: "football every Tuesday" landed on a Wednesday; repeating that every week is worse
                named = [i for i, words in enumerate(WEEKDAY_WORDS) if words.search(req.message)]
                weekly = weekly and (not named or slot.start.astimezone(finder.tz).weekday() in named)
                operations.append(
                    CreateOp(
                        task_id=task.id if task else None,
                        title=title,
                        start=slot.start,
                        end=slot.end,
                        reason=reason,
                        recurrence="weekly" if weekly else "none",
                    )
                )
        # Collect every problem instead of stopping at the first, so one repair round can fix them all.
        except ValueError as exc:
            errors.append(Problem(str(exc), getattr(exc, "user", None)))
            if op.op == "schedule" and "before its deadline" in str(exc):
                short_of_time.add(ctx.task_ids.get(op.task or ""))

    errors += _short_splits(operations, tasks, req, finder)
    for task_id in short_of_time - {None}:
        got = sum(_minutes(op) for op in operations if isinstance(op, CreateOp) and op.task_id == task_id)
        problem = _deadline_problem(tasks[task_id], got, req, finder)
        if problem is not None:
            errors.insert(0, problem)
    if errors:
        return None, errors
    if not operations:
        return None, []
    return Plan(operations=_number_repeated_reasons(operations)), []


def _short_splits(
    operations: list[Operation], tasks: dict, req: MessageRequest, finder: SlotFinder
) -> list[str]:
    """A task split into blocks must get its full time (eval: 90 + 90 + 30 for an essay that needs 300).

    Time already in the calendar for the task counts. Skipped when the user gave a number ("two 30-minute
    sessions"): then the amount is theirs to choose. When the deadline is what makes the time short, the
    user is told how much fits (live: 600 min of thesis due tomorrow got a generic "couldn't plan" reply).
    """
    if re.search(r"\d", req.message):
        return []
    blocks: dict = {}
    for op in operations:
        if isinstance(op, CreateOp) and op.task_id in tasks:
            blocks.setdefault(op.task_id, []).append(op)
    deleted = {op.event_id for op in operations if isinstance(op, DeleteOp)}
    errors = []
    for task_id, ops in blocks.items():
        task = tasks[task_id]
        got = sum(_minutes(op) for op in ops)
        need = planned_minutes(task, req) - _scheduled(task_id, req, deleted)
        if len(ops) < 2 or got >= need:
            continue
        text = f"'{task.title}' is split into blocks that add up to {got} min, but it needs {need} min."
        problem = _deadline_problem(task, got, req, finder)
        errors.append(problem or Problem(text))
    return errors


def _deadline_problem(task, got: int, req: MessageRequest, finder: SlotFinder) -> Problem | None:
    """When the deadline leaves too little time, say how much fits (live: 600 min of thesis due the next noon
    got only "I couldn't find a schedule that fits all your constraints").
    """
    if task.deadline is None:
        return None
    need = planned_minutes(task, req) - _scheduled(task.id, req)
    fits = got + finder.free_minutes(task.deadline)
    if fits >= need:
        return None
    language = lang.detect(req.message)
    due = lang.when_day(task.deadline.astimezone(finder.tz), language)
    user = lang.t("short_before_deadline", language, title=task.title, fits=fits, need=need, due=due)
    return Problem(f"'{task.title}' needs {need} min, but only {fits} min fit before its deadline.", user)


def _minutes(op) -> int:
    return int((op.end - op.start).total_seconds() // 60)


def _scheduled(task_id, req: MessageRequest, deleted: set = frozenset()) -> int:
    """Minutes of the task's blocks still ahead in the calendar. Past blocks were done or missed already."""
    return sum(
        _minutes(e)
        for e in req.calendar.events
        if e.task_id == task_id and e.end > req.now and e.id not in deleted
    )


def _fit_to_need(
    ops: list[LLMOperation], ctx: PlannerContext, req: MessageRequest
) -> tuple[list[LLMOperation], list[str]]:
    """Keep new blocks within what each task still needs.

    Live: "Read chapter 5" (90 min) came back as 90 + 60 + 30 min, and "move the presentation to Saturday"
    as two new blocks next to the one already in the calendar. So a request to move a task moves its block,
    the task's future blocks count toward its time, and new blocks beyond what is left are trimmed or
    dropped. Not when the user names an amount or asks for more ("another 30 minutes"): that is their call.
    """
    tasks = {t.id: t for t in req.tasks}
    labels = {event_id: label for label, event_id in ctx.event_ids.items()}
    touched = {op.event for op in ops if op.op != "schedule"}
    deleted = {ctx.event_ids.get(op.event) for op in ops if op.op == "delete"}
    moving = bool(MOVE_WORDS.search(req.message))
    capped = not (AMOUNT.search(req.message) or MORE_WORDS.search(req.message))
    more = bool(MORE_WORDS.search(req.message))
    used = {task_id: _scheduled(task_id, req, deleted) for task_id in tasks}
    converted: set = set()
    result: list[LLMOperation] = []
    errors: list[str] = []
    dropped: list[str] = []
    for op in ops:
        if op.op == "schedule" and not op.task:
            op = _linked_by_title(op, ctx, tasks)
        task_id = ctx.task_ids.get(op.task or "") if op.op == "schedule" else None
        if task_id not in tasks:
            result.append(op)
            continue
        task = tasks[task_id]
        if task_id in converted:  # a second new block for a task whose block is being moved
            continue
        movable = [
            e
            for e in req.calendar.events
            if e.task_id == task_id and e.end > req.now and not e.is_fixed and labels.get(e.id) not in touched
        ]
        if moving and movable:
            if len(movable) > 1:
                names = ", ".join(labels[e.id] for e in movable)
                errors.append(
                    f"'{task.title}' is already in the calendar as {names}: use \"move\" on those events "
                    "instead of scheduling it again."
                )
                continue
            converted.add(task_id)
            label = labels[movable[0].id]
            touched.add(label)
            result.append(op.model_copy(update={"op": "move", "event": label, "task": None, "minutes": None}))
            continue
        left = planned_minutes(task, req) - used[task_id]
        # Live: "...finish the essay, read chapter 5 and go running 3 x 30 min" scheduled the essay and the
        # reading a second time; the "30 min" was the running's. A fully scheduled task gets nothing new.
        if left < 15 and not more:
            dropped.append(task.title)
            continue
        if capped:
            minutes = min(op.minutes or left, left)
            used[task_id] += minutes
            op = op.model_copy(update={"minutes": minutes})
            result += _split(op, minutes, task, req)
        else:
            result.append(op)
    if dropped and not result and not errors:
        language = lang.detect(req.message)
        if len(set(dropped)) > 1:
            user = lang.t("all_planned", language)
        else:
            user = lang.t("already_planned", language, title=dropped[0])
        errors.append(Problem(f"'{dropped[0]}' already has all its time in the calendar.", user))
    return result, errors


def _linked_by_title(op: LLMOperation, ctx: PlannerContext, tasks: dict) -> LLMOperation:
    """A new block titled like an open task works on that task (live: "Thesis draft" blocks with "task": null
    ignored the task's deadline and ran past it).
    """
    title = (op.title or "").strip().lower()
    titles = {label: tasks[task_id].title.lower() for label, task_id in ctx.task_ids.items()}
    found = [label for label, name in titles.items() if title == name] if len(title) >= 4 else []
    if not found and len(title) >= 6:
        found = [label for label, name in titles.items() if title in name or name in title]
    if not found and not title:
        # Eval: untitled "New block"s whose reasons said "...for the History essay"
        found = [label for label, name in titles.items() if name in op.reason.lower()]
    return op.model_copy(update={"task": found[0]}) if len(found) == 1 else op


def _split(op: LLMOperation, minutes: int, task, req: MessageRequest) -> list[LLMOperation]:
    """A task block longer than LONGEST_BLOCK becomes equal blocks on the following days (live: a 4-hour essay
    block). On the user's named day they stay on that day; never past the deadline or the week.
    """
    if minutes <= LONGEST_BLOCK:
        return [op]
    count = math.ceil(minutes / LONGEST_BLOCK)
    size = math.ceil(minutes / count / 5) * 5
    sizes = [size] * (count - 1) + [minutes - size * (count - 1)]
    last = req.calendar.week_start + timedelta(days=6)
    if task.deadline is not None:
        last = min(last, task.deadline.astimezone(ZoneInfo(req.profile.timezone)).date())
    try:
        first = date.fromisoformat(op.day) if op.day else None
    except ValueError:
        first = None
    blocks = []
    for i, length in enumerate(sizes):
        day = op.day
        if first is not None and not op.keep_day and i > 0:
            later = first + timedelta(days=i)
            day = later.isoformat() if later <= last else None
        part = op.part if i == 0 else "any"
        blocks.append(op.model_copy(update={"minutes": length, "day": day, "part": part}))
    return blocks


def _users_length(op: LLMOperation, events: dict, ctx: PlannerContext, message: str) -> LLMOperation:
    """The length the user asked for, worked out in code ("30 minutes shorter" on 90 min = 60).

    Live: "make the team meeting 30 minutes shorter" came back as a resize to its own length.
    """
    event = events.get(ctx.event_ids.get(op.event or ""))
    if event is None:
        return op
    current = _minutes(event)
    amounts = AMOUNT_OF_TIME.findall(message)
    if len(amounts) == 1 and LENGTH_WORDS.search(message):
        n, unit = amounts[0]
        change = int(n) * (60 if unit.lower().startswith(("h", "saat", "час")) else 1)
        to = re.search(rf"\b(to|до)\s+{n}\b", message, re.IGNORECASE)
        new = change if to else current - change if LESS_WORDS.search(message) else current + change
        return op.model_copy(update={"minutes": new})
    if op.minutes == current:
        raise ValueError(f'{op.event}: "minutes" is the new length; {current} is the length it already has.')
    return op


def _as_resize(op: LLMOperation, events: dict, ctx: PlannerContext, message: str) -> LLMOperation:
    """ "Make the team meeting 30 minutes shorter" came back as a move with the same length (live)."""
    event = events.get(ctx.event_ids.get(op.event or ""))
    if event is None:
        return op
    if AMOUNT_OF_TIME.search(message):
        return _users_length(op.model_copy(update={"op": "resize"}), events, ctx, message)
    if op.minutes and op.minutes != _minutes(event):
        return op.model_copy(update={"op": "resize"})
    raise ValueError(
        f'{op.event}: to make an event shorter or longer, use "resize" with the new length in "minutes"; '
        "it keeps the start time."
    )


def _resize(finder: SlotFinder, event, minutes: int | None, language: str) -> Slot:
    """Same start, new length. Shorter always fits; longer must not run into the next event."""
    if not minutes or not 5 <= minutes <= 12 * 60:
        raise ValueError(f'\'{event.title}\': "resize" needs the new length in "minutes".')
    start = event.start.astimezone(finder.tz)
    slot = Slot(start, start + timedelta(minutes=minutes))
    if minutes <= _minutes(event) or finder.free_between(slot):
        return slot
    user = lang.t("no_resize", language, title=event.title, minutes=minutes)
    raise NoRoom(f"No room to make '{event.title}' {minutes} min: something else starts too soon.", user)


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
    personal: bool = False,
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
    # Work hours are for tasks Tempo places on its own. Football the user wants "this evening", a time they
    # named, or any personal event may use the whole waking day (live: 2 h of football with work hours
    # 09:00-18:00 never fit the evening and ended up in the afternoon).
    anytime = personal or keep_part or at is not None
    language = lang.detect(message)

    # Relax only what the user did not ask for (keep_day / keep_part); the deadline is never relaxed.
    attempts = [(day, op.part)]
    if not keep_part:
        attempts.append((day, "any"))
    if not keep_day:
        attempts.append((None, op.part))
        if not keep_part:
            attempts.append((None, "any"))

    for try_day, try_part in attempts:
        # Work hours first ("Friday morning" reading at 09:00, not 07:00); the waking day only when allowed
        # and needed ("football in the evening" when work ends at 18:00).
        slot = finder.find(minutes, day=try_day, part=try_part, at=at, deadline=deadline) or (
            finder.find(minutes, day=try_day, part=try_part, at=at, deadline=deadline, anytime=True)
            if anytime
            else None
        )
        if slot is not None:
            outside_hours = (
                (try_day, try_part) != (day, op.part)
                and not anytime
                and (
                    finder.find(minutes, day=day, part=op.part, at=at, deadline=deadline, anytime=True)
                    is not None
                )
            )
            return slot, _true_reason(op, day, (try_day, try_part), slot, outside_hours, language)

    where = f"on {day:%a %d %b}" if day else "this week"
    when = f" at {op.time}" if at else ("" if op.part == "any" else f" in the {op.part}")
    last_day, last_part = attempts[-1]
    if deadline is not None and finder.find(
        minutes, day=last_day, part=last_part, at=at, deadline=None, anytime=anytime
    ):
        due = f"{deadline:%a %d %b %H:%M}"
        raise ValueError(f"No free {minutes} min for '{title}' before its deadline ({due}).")
    free = finder.free_time(day) if day else ""
    hint = f" Free time that day: {free}." if day else ""
    if free == "none":
        free = lang.t("no_free", language)
    user = lang.t(
        "no_room",
        language,
        minutes=minutes,
        title=title,
        where=lang.where(day, op.part, op.time if at else None, language),
        free=lang.t("free", language, free=free) if day else "",
    )
    raise NoRoom(f"No free {minutes} min for '{title}' {where}{when}.{hint}", user)


def _users_day(op: LLMOperation, message: str, finder: SlotFinder) -> LLMOperation:
    """Use the one day the user named when the model chose another day for their single new or moved block.

    Live: "15 dekabr axşam futbol" went to Sat 19 and "Cümə axşamı" (Thursday) to Friday; the model reads
    dates and Azerbaijani weekdays badly. Only for one personal block: in "plan my week, exam on Friday"
    the day named is the exam's, not the study blocks'.
    """
    named = _named_day(message, finder)
    if named is None:
        return op
    try:
        day = _parse_day(op.day, op.title or "block", finder.last_day)
    except ValueError:
        return op  # a day outside the week stays an error for the repair round
    if day is not None and names_day(message, day, finder.now.date()):
        return op
    part = _named_part(message) if op.part == "any" else op.part
    return op.model_copy(update={"day": named.isoformat(), "keep_day": True, "part": part})


# "19:30", "saat 19:30-da". Only with ":"; "17.12" is a date.
CLOCK = re.compile(r"(?<![\d:])([01]?\d|2[0-3]):([0-5]\d)(?![\d:])")


def _users_time(op: LLMOperation, message: str) -> LLMOperation:
    """Use the one clock time the user wrote, if the model left it out or changed it.

    Live: "17.12 saat 19:30-da 2 saat kino" came back with no time and went to 19:10.
    """
    times = {(int(h), int(m)) for h, m in CLOCK.findall(message)}
    if len(times) != 1:
        return op
    h, m = times.pop()
    return op.model_copy(update={"time": f"{h:02d}:{m:02d}"})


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


def _true_reason(
    op: LLMOperation,
    day: date | None,
    used: tuple,
    slot: Slot,
    outside_hours: bool = False,
    language: str = "en",
) -> str:
    """The model's reason, plus a note when code had to search another day or part of the day than asked.

    `used` is the (day, part) search that found the slot; anything but the first one means code relaxed.
    outside_hours: the asked time was free but outside work hours (then "was full" would be untrue).
    """
    if used == (day, op.part):
        return op.reason
    # The model's reason is about the time it asked for ("...for tomorrow morning"), not the time used.
    own = "" if names_when(op.reason) else f"{op.reason.rstrip()} "
    asked = lang.day_and_part(day, op.part, language)
    if outside_hours:
        full = lang.t("outside_hours", language, asked=asked)
    elif day:
        full = lang.t("was_full", language, asked=asked)
    else:
        part = (
            op.part if language == "en" else lang.PARTS.get(language, lang.PARTS["en"]).get(op.part, op.part)
        )
        full = lang.t("week_full", language, part=part)
    used_day = lang.weekday(slot.start.date(), language)
    if language == "en":
        full = full[:1].upper() + full[1:]
    return f"{own}{full}{lang.t('relaxed', language, day=used_day)}"


FIXED_CLAIM = re.compile(r"\bfixed\b|sabit|фиксир", re.IGNORECASE)


def false_refusal(reply: str, req: MessageRequest) -> list[str]:
    """An error for the repair round when the model refused a change because an event is fixed, but the event
    the user named is not (live: "cancel my dentist appointment" -> "it's a fixed event"; it wasn't).
    """
    if not FIXED_CLAIM.search(reply):
        return []
    message = req.message.lower()
    named = [
        e
        for e in req.calendar.events
        if any(len(word) > 3 and word in message for word in re.findall(r"\w+", e.title.lower()))
    ]
    if not named or any(e.is_fixed for e in named):
        return []
    titles = ", ".join(f"'{e.title}'" for e in named)
    return [f"{titles} is not [FIXED]: it can be moved, resized or deleted. Do what the user asked."]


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
