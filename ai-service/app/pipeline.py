"""Request path for /v1/messages in live mode.

    Router (1 LLM call) -> intents, events, facts, reply
      |-- facts  -> job queue (processed later by the Memory Manager in the worker)
      |-- schedule_change? -> recall memories -> Context Builder -> Planner -> Validator
                              (-> one repair) -> plan

The user waits for at most two LLM calls in the normal case: the Router,
and the Planner only when a schedule change was requested.
"""

import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from uuid import UUID

from app import jobs, metrics, planner, router
from app.context import build_context, build_router_context
from app.llm import LLMOutputError, OllamaClient
from app.memory_access import recall
from app.mock import mock_respond
from app.router import Fact, RouteResult
from app.schemas import MessageRequest, MessageResponse, Plan
from app.validator import validate
from app.vectors import QdrantStore

log = logging.getLogger("ai.pipeline")

FAILED_REPLY = (
    "I couldn't find a schedule that fits all your constraints. "
    "Could you free up some time or relax a deadline?"
)
QUOTED = re.compile(r"'([^']+)'")
LABEL = re.compile(r" ?\(?\b[ET]\d{1,2}\b\)?")

# How facts are saved. main.py uses jobs.enqueue_facts; tests pass a fake.
SaveFacts = Callable[[UUID, list[Fact]], Awaitable[None]]


@dataclass(frozen=True)
class PlanResult:
    plan: Plan | None
    reply: str
    error: str | None  # set when no plan is returned; goes to plan_error
    rejections: tuple[str, ...] = ()  # last validation errors, for logs and evals (never sent to the user)


async def respond(
    req: MessageRequest,
    request_id: str,
    llm: OllamaClient,
    chat_model: str,
    save_facts: SaveFacts = jobs.enqueue_facts,
    vectors: QdrantStore | None = None,
) -> MessageResponse:
    understood = await understand(req, llm)
    # Saved before planning, so facts aren't lost if the Planner call fails.
    if understood.facts:
        await save_facts(req.user_id, understood.facts)

    response = MessageResponse(
        request_id=request_id,
        intents=understood.intents,
        reply=understood.reply or "",
        events=understood.events,
        model_version=f"{chat_model}+{router.PROMPT_VERSION}",
    )
    # Chat, questions and reflections end here after a single LLM call.
    if "schedule_change" not in understood.intents:
        return response

    result = await make_plan(req, llm, vectors)
    return response.model_copy(
        update={
            "plan": result.plan,
            "plan_error": result.error,
            "reply": result.reply,
            "model_version": f"{chat_model}+{router.PROMPT_VERSION}+{planner.PROMPT_VERSION}",
        }
    )


async def understand(req: MessageRequest, llm: OllamaClient) -> RouteResult:
    """Run the Router, retrying once on unusable JSON, then falling back to keyword matching."""
    ctx = build_router_context(req)
    for _ in (1, 2):
        try:
            return router.to_result(await router.route(llm, ctx, req.message), ctx)
        except LLMOutputError:
            continue
    log.warning("router failed twice, falling back to keywords")
    fallback = mock_respond(req, request_id="-")
    return RouteResult(fallback.intents, fallback.events, facts=[], reply=fallback.reply)


async def make_plan(req: MessageRequest, llm: OllamaClient, vectors: QdrantStore | None = None) -> PlanResult:
    """Propose, validate, and repair once. Never returns a plan that failed validation."""
    remembered = await recall(req.user_id, req.message, llm, vectors) if vectors else []
    ctx = build_context(req, remembered)
    proposal: planner.LLMPlan | None = None
    errors: list[str] = []

    for attempt in (1, 2):
        try:
            proposal = await planner.propose(llm, ctx, req.message, previous=proposal, errors=errors)
        except LLMOutputError:
            # Unusable JSON: the second attempt starts fresh instead of repairing.
            proposal, errors = None, ["The previous answer was not valid JSON for the plan format."]
            continue

        plan, errors = planner.to_plan(proposal, ctx, req)
        if plan is None and not errors:  # the model chose to change nothing, and explained why
            await metrics.record_plan_outcome("no_change")
            reply = plain(proposal.reply)
            return PlanResult(None, reply, reply)
        if plan is not None:
            errors = validate(plan, req)
            if not errors:
                await metrics.record_plan_outcome("ok" if attempt == 1 else "repaired")
                # The model wrote its reply before code placed the blocks; if code moved one, it may be wrong.
                reply = planner.RELAXED_REPLY if planner.relaxed(plan) else plain(proposal.reply)
                # Reasons are shown in Plan Review too: "(T2)" leaked into them in the eval.
                plan = Plan(
                    operations=[op.model_copy(update={"reason": plain(op.reason)}) for op in plan.operations]
                )
                return PlanResult(plan, reply, None)
        if attempt == 1:
            log.info("plan rejected with %d error(s), repairing", len(errors))

    log.warning("scheduling_failed after repair: %d error(s)", len(errors))
    await metrics.record_plan_outcome("rejected", errors)
    reply = explain_failure(errors)
    return PlanResult(None, reply, reply, rejections=tuple(errors))


def plain(reply: str) -> str:
    """Remove internal markers the prompt forbids but a small model sometimes writes anyway."""
    return LABEL.sub("", reply.replace("[FIXED]", "fixed")).strip()


def explain_failure(errors: list[str]) -> str:
    """Tell the user the real reason a plan failed (a deadline, a full day, a fixed event).

    The errors were written for the repair round; the ones a user can act on are turned into a reply.
    Labels like "E1" and other model-facing errors never reach the user.
    """

    def title(error: str) -> str:
        found = QUOTED.search(error)
        return found.group(1) if found else "this"

    for error in errors:
        if "deadline" in error:
            return (
                f"There isn't enough free time for '{title(error)}' before its deadline. "
                "Could you free up some time before then, or move the deadline?"
            )
    for error in errors:
        if error.startswith("No free"):
            return f"I couldn't fit everything in: {error} Could you free up some time or pick another day?"
    for error in errors:
        if "[FIXED]" in error or "fixed event" in error:
            return f"'{title(error)}' is a fixed event, so I can't change it. I can plan around it instead."
    return FAILED_REPLY
