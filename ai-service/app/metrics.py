"""Metrics about LLM calls, stored in ai.llm_calls.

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
