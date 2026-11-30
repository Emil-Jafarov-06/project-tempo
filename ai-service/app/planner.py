"""Planner: asks the LLM for calendar changes and turns its answer into a contract Plan.

The model answers in its own simple format (LLMPlan): short labels like "E2"
and local times like "2026-11-27 09:00". to_plan() converts that into the
API contract's Plan with real UUIDs and timezone-aware datetimes. Keeping the
model's format separate from the contract means prompt changes never touch
the API the backend depends on.
"""

from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.context import PlannerContext
from app.llm import OllamaClient
from app.schemas import CreateOp, DeleteOp, MoveOp, Operation, Plan, ResizeOp

PROMPT_VERSION = "planner-v1"  # bump when prompts/planner.md changes, never edit an old version silently
SYSTEM_PROMPT = (Path(__file__).parent / "prompts" / "planner.md").read_text(encoding="utf-8")
TIME_FORMAT = "%Y-%m-%d %H:%M"


class LLMOperation(BaseModel):
    """One change as the model writes it. Which fields are needed depends on `op`."""

    op: Literal["create", "move", "resize", "delete"]
    event: str | None = None  # "E2" for move / resize / delete
    task: str | None = None  # "T1" for a create that works on a task
    title: str | None = None  # name of a created block
    start: str | None = None  # "2026-11-27 09:00", local time
    end: str | None = None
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
            {"role": "user", "content": f"Your plan was rejected:\n{problems}\nReturn a corrected plan."},
        ]
    return await llm.chat_json("planner", messages, LLMPlan)


def to_plan(proposal: LLMPlan, ctx: PlannerContext) -> tuple[Plan | None, list[str]]:
    """Convert the model's answer into a contract Plan.

    Returns (plan, []) on success, (None, errors) if labels or times are unusable,
    and (None, []) if the model proposed no operations.
    """
    operations: list[Operation] = []
    errors: list[str] = []
    for op in proposal.operations:
        try:
            operations.append(_convert(op, ctx))
        except ValueError as exc:
            errors.append(str(exc))
    if errors:
        return None, errors
    if not operations:
        return None, []
    return Plan(operations=operations), []


def _convert(op: LLMOperation, ctx: PlannerContext) -> Operation:
    if op.op == "create":
        task_id = _label(op.task, ctx.task_ids, "task") if op.task else None
        title = op.title or op.task or "New block"
        return CreateOp(
            task_id=task_id, title=title, start=_time(op.start, ctx), end=_time(op.end, ctx), reason=op.reason
        )
    event_id = _label(op.event, ctx.event_ids, "event")
    if op.op == "delete":
        return DeleteOp(event_id=event_id, reason=op.reason)
    cls = MoveOp if op.op == "move" else ResizeOp
    return cls(event_id=event_id, start=_time(op.start, ctx), end=_time(op.end, ctx), reason=op.reason)


def _label(label: str | None, ids: dict, kind: str):
    if not label or label not in ids:
        raise ValueError(f"Unknown {kind} label '{label}'. Use only labels from the input.")
    return ids[label]


def _time(value: str | None, ctx: PlannerContext) -> datetime:
    try:
        return datetime.strptime(value or "", TIME_FORMAT).replace(tzinfo=ctx.timezone)
    except ValueError:
        raise ValueError(f"Time '{value}' is not in the format YYYY-MM-DD HH:MM.") from None
