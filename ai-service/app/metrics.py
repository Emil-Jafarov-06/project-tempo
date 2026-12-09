"""Metrics about LLM calls (ai.llm_calls) and plan outcomes (ai.plan_outcomes).

The LLM client doesn't know this module exists: it only receives a
"recorder" function when it is created (see main.py). That keeps the
client free of database code and easy to test.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from app import db
from app.reasons import reason_codes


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


async def record_plan_outcome(outcome: str, errors=()) -> None:
    """Save how a plan request ended: "valid", "repaired" or "rejected".

    `errors` are the validator's messages; only short reason codes are stored.
    Never raises: monitoring must not break a user request.
    """
    await db.execute(
        "INSERT INTO ai.plan_outcomes (outcome, reasons) VALUES ($1, $2)", outcome, reason_codes(errors)
    )
