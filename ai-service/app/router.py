"""Router / Extractor: one LLM call that understands a user message.

It decides the intents and pulls out events (things that happened) and facts
(lasting truths about the user). Like the Planner, the model answers in its
own simple format (labels, plain dates) and to_result() converts that into
contract types, dropping anything unusable instead of failing the request.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from app import lang
from app.context import RouterContext
from app.llm import OllamaClient
from app.schemas import DetectedEvent, Intent

# The examples in prompts/router.md use the year 2030 on purpose: if the model copies an example date,
# _event() drops it as a future date instead of storing a wrong one.
PROMPT_VERSION = "router-v5"
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "router.md").read_text(encoding="utf-8")


# ------------------------------------------------------------------ the model's format


class RouterEvent(BaseModel):
    task: str | None = None  # "T1"
    task_words: str
    outcome: Literal["done", "missed", "partial", "rescheduled"]
    date: str  # "2026-11-24"
    note: str | None = None


class RouterFact(BaseModel):
    text: str
    type: Literal["constraint", "preference", "habit", "goal"]
    importance: Literal["high", "medium", "low"]
    expires: str | None = None  # "2026-11-29" for temporary facts


class RouterOutput(BaseModel):
    intents: list[Intent]
    events: list[RouterEvent]
    facts: list[RouterFact]
    reply: str | None = None


# ------------------------------------------------------------------ the result the pipeline uses


@dataclass(frozen=True)
class Fact:
    """A lasting truth about the user, waiting for the Memory Manager (Step 4)."""

    text: str
    type: str
    importance: str
    expires_at: datetime | None


@dataclass(frozen=True)
class RouteResult:
    intents: list[Intent]
    events: list[DetectedEvent]
    facts: list[Fact]
    reply: str | None


async def route(llm: OllamaClient, ctx: RouterContext, message: str) -> RouterOutput:
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": f"{ctx.text}\n\nLatest user message: {message}\n"
            f'Write "reply" in {lang.NAMES[lang.detect(message)]}.',
        },
    ]
    return await llm.chat_json("router", messages, RouterOutput, temperature=0.1)


# "2 saat", "30 min", "an hour", "полчаса": an amount of time. With a wish ("I'd like", "istəyirəm") and
# nothing that already happened, the user is asking for that time in the calendar.
DURATION = re.compile(
    r"\b(\d+([.,]\d+)?|bir|iki|üç|yarım|an|one|two|three|half an?|один|одну|два|две|три)\s*-?\s*"
    r"(saat|dəq|deq|min|minutes?|hours?|hrs?|час|мин)|полчаса",
    re.IGNORECASE,
)
WISH = re.compile(
    r"xoşla(y|yı)ram|sevirəm|istəyirəm|istərdim|\bi(?:'d| would)? (like|love|want)\b|\bi'd love\b"
    r"|хочу|хотел|люблю|нравится",
    re.IGNORECASE,
)


# The Router never changes the calendar, so a reply saying it did is false (live, after "I finished physics
# but I'm very tired": "...gələn planlarda dinləmə vaxtlarına yer ayırdım", "I set aside rest time").
PROMISED = re.compile(
    r"\bI(?:'ve| have)? (scheduled|added|booked|set aside|reserved|planned|moved|blocked|put)\b"
    r"|ayırdım|əlavə etdim|planladım|qoydum|köçürdüm|yerləşdirdim|ayırmışam|planlamışam"
    r"|запланировал|добавил|поставил|выделил|перенёс|перенес",
    re.IGNORECASE,
)


def wants_time(message: str) -> bool:
    return bool(DURATION.search(message) and WISH.search(message))


def to_result(output: RouterOutput, ctx: RouterContext, message: str = "") -> RouteResult:
    """Convert the model's answer into contract types. Bad items are dropped, not fatal."""
    intents = list(dict.fromkeys(output.intents)) or ["chitchat"]  # unique, keep order, never empty
    events = [e for e in (_event(raw, ctx) for raw in output.events) if e is not None]
    facts = [f for f in (_fact(raw, ctx) for raw in output.facts) if f is not None]
    # Something that happened is a reflection, even if the model forgot to say so.
    if events and "reflection" not in intents:
        intents.append("reflection")
    # Live: "Axşamlar futbola baxmağı xoşlayıram, 2 saatlıq" came back as chitchat with the reply "I'll set
    # aside 2 hours", and nothing was planned. Wanting an amount of time for something is a request.
    if not events and "schedule_change" not in intents and wants_time(message):
        intents = [i for i in intents if i != "chitchat"] + ["schedule_change"]
    # When a plan follows, the Planner writes the reply.
    reply = None if "schedule_change" in intents else _reply(output.reply, intents, message)
    return RouteResult(intents, events, facts, reply)


def _reply(text: str | None, intents: list[str], message: str) -> str:
    """The model's reply, unless it promises a calendar change or (except for answers) is in another language.

    Live: an Azerbaijani message about the gym got an English reply.
    """
    language = lang.detect(message)
    if not text or PROMISED.search(text):
        return lang.t("noted", language)
    if lang.detect(text) != language and "question" not in intents:
        return lang.t("noted", language)
    return text


def _event(raw: RouterEvent, ctx: RouterContext) -> DetectedEvent | None:
    day = _parse_date(raw.date)
    if day is None or day > ctx.today:  # an event can't have happened in the future
        return None
    task_id: UUID | None = ctx.task_ids.get(raw.task or "") or _task_by_words(raw.task_words, ctx)
    return DetectedEvent(
        task_id=task_id, task_ref=raw.task_words, outcome=raw.outcome, date=day, note=raw.note
    )


def _task_by_words(words: str, ctx: RouterContext) -> UUID | None:
    """The model sometimes leaves out the label: match "the reading" to "Reading - Chapter 4" by title words.

    Only a single clear match counts; two tasks sharing the word means we don't know which one.
    """
    said = {w for w in re.findall(r"\w+", words.lower()) if len(w) > 2}
    found = [
        ctx.task_ids[label]
        for label, title in ctx.task_titles.items()
        if said & {w for w in re.findall(r"\w+", title.lower()) if len(w) > 2}
    ]
    return found[0] if len(found) == 1 else None


# "26 Nov", "Nov 26", "2026-11-26": a specific date. A lasting fact has none unless it expires.
DATED = re.compile(
    r"\d{4}-\d{2}-\d{2}|\b\d{1,2}\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b"
    r"|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2}\b",
    re.IGNORECASE,
)


WEEKDAY_NAMES = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
REPEATS = re.compile(r"\b(every|each|always|usually|weekly|on \w+days)\b", re.IGNORECASE)


def _one_day(text: str, today: date) -> date | None:
    """The date of the one weekday a fact names without saying it repeats ("dinner with parents on Sunday").

    Live: that one-off was saved as a lasting constraint, so it would block every Sunday after.
    """
    named = [i for i, name in enumerate(WEEKDAY_NAMES) if re.search(rf"\b{name}\b", text, re.IGNORECASE)]
    if len(named) != 1 or REPEATS.search(text):
        return None
    return today + timedelta(days=(named[0] - today.weekday()) % 7)


def _fact(raw: RouterFact, ctx: RouterContext) -> Fact | None:
    text = raw.text.strip()
    if not text:
        return None
    if DATED.search(text) and not raw.expires:
        # A one-off with a date is not a lasting truth. Live test with qwen3.5:9b: "I'm always exhausted after
        # the gym" also produced "Has gym on Wed 26 Nov" (constraint, high), which nobody said.
        return None
    expires_at = None
    one_day = None if raw.expires else _one_day(text, ctx.today)
    if one_day is not None:
        expires_at = datetime.combine(one_day, time.max, ctx.timezone)
    if raw.expires:
        day = _parse_date(raw.expires)
        if day is None or day < ctx.today:  # unreadable or already expired: keep the fact, drop the expiry
            day = None
        expires_at = datetime.combine(day, time.max, ctx.timezone) if day else None
    return Fact(text, raw.type, raw.importance, expires_at)


def _parse_date(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None
