"""Monitoring data the backend's Alert Manager and Ops Dashboard read: numbers and codes, never user text.

ai.llm_calls     one row per LLM call (latency, ok, JSON valid, tokens)
ai.plan_outcomes one row per planning request (ok / repaired / rejected / no_change + error codes)
ai.memory_ops    one row per memory change (add, update, expire, forget, ...)
ai.heartbeats    when the worker was last alive

The LLM client doesn't know this module exists: it only receives a
"recorder" function when it is created (see main.py). That keeps the
client free of database code and easy to test.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app import db


@dataclass(frozen=True)
class LLMCall:
    """What we measure about one call. Numbers only, never prompt or reply text."""

    component: str  # who called: router, planner, memory, embed, ...
    model: str
    latency_ms: int
    ok: bool
    json_valid: bool | None  # None for calls that don't return JSON (embeddings)
    tokens: int | None


# The type of function the LLM client accepts for reporting calls.
Recorder = Callable[[LLMCall], Awaitable[None]]


async def record_llm_call(call: LLMCall) -> None:
    """Save one row. Failing to save metrics never breaks a user request (db.execute doesn't raise)."""
    await db.execute(
        "INSERT INTO ai.llm_calls (component, model, latency_ms, ok, json_valid, tokens)"
        " VALUES ($1, $2, $3, $4, $5, $6)",
        call.component,
        call.model,
        call.latency_ms,
        call.ok,
        call.json_valid,
        call.tokens,
    )


REASON_CODES = (
    ("deadline", "deadline"),
    ("No free", "no_free_time"),
    ("[FIXED]", "fixed_event"),
    ("fixed event", "fixed_event"),
    ("overlaps", "overlap"),
    ("leaves less than", "break"),
    ("outside work hours", "work_hours"),
    ("in the past", "past"),
    ("crosses midnight", "midnight"),
    ("does not exist", "unknown_reference"),
    ("Unknown", "unknown_reference"),
    ("more than once", "duplicate_change"),
    ("not valid JSON", "invalid_json"),
)


def reason_code(error: str) -> str:
    return next((code for text, code in REASON_CODES if text in error), "other")


async def record_plan_outcome(outcome: str, errors: list[str] | tuple[str, ...] = ()) -> None:
    codes = sorted({reason_code(e) for e in errors})
    await db.execute("INSERT INTO ai.plan_outcomes (outcome, reasons) VALUES ($1, $2)", outcome, codes)


async def record_memory_op(op: str, source: str = "user", count: int = 1) -> None:
    if count > 0:
        query = "INSERT INTO ai.memory_ops (op, source) SELECT $1, $2 FROM generate_series(1, $3)"
        await db.execute(query, op, source, count)


async def heartbeat(component: str) -> None:
    await db.execute(
        "INSERT INTO ai.heartbeats (component, last_seen) VALUES ($1, now())"
        " ON CONFLICT (component) DO UPDATE SET last_seen = now()",
        component,
    )
