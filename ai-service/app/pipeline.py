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

from app import jobs, lang, metrics, planner, router, tidy
from app.context import build_context, build_router_context
from app.llm import LLMOutputError, OllamaClient
from app.memory_access import recall
from app.mock import mock_respond
from app.router import Fact, RouteResult
from app.schemas import MessageRequest, MessageResponse, Plan
from app.validator import validate
from app.vectors import QdrantStore

log = logging.getLogger("ai.pipeline")

FAILED_REPLY = lang.t("failed", "en")
QUOTED = re.compile(r"'([^']+)'")
LABEL = re.compile(r" ?\(?\b[ET]\d{1,2}\b\)?")
# A reply for a plan with no operations that says something was changed (live: "I have kept tomorrow very
# light" with nothing moved).
CHANGE_CLAIM = re.compile(
    rf"{router.PROMISED.pattern}"
    r"|\bI(?:'ve| have| will|'ll)? "
    r"(kept|cleared|freed|lightened|cancell?ed|cancel|deleted|removed|shortened|move)\b"
    r"|saxladım|boşaltdım|sildim|ləğv etdim|yüngülləşdirdim|освободил|удалил|отменил|облегчил",
    re.IGNORECASE,
)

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
            return router.to_result(await router.route(llm, ctx, req.message), ctx, req.message)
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

        plan, errors = planner.to_plan(proposal, ctx, req, need_titles=attempt == 1)
        if plan is None and not errors and attempt == 1:
            errors = planner.false_refusal(proposal.reply, req)  # "it's fixed" about an event that isn't
        if plan is None and not errors:  # the model chose to change nothing, and explained why
            await metrics.record_plan_outcome("no_change")
            reply = plain(proposal.reply)
            if CHANGE_CLAIM.search(reply):
                reply = lang.t("nothing_changed", lang.detect(req.message))
            return PlanResult(None, reply, reply)
        if plan is not None:
            errors = validate(plan, req)
            if not errors:
                await metrics.record_plan_outcome("ok" if attempt == 1 else "repaired")
                # The model wrote its reply and reasons before code placed the blocks: keep them true.
                language = lang.detect(req.message)
                today = req.now.astimezone(ctx.timezone).date()
                titles = {e.id: e.title for e in req.calendar.events}
                plan = Plan(
                    operations=[
                        op.model_copy(update={"reason": tidy.reason(plain(op.reason), op, language, today)})
                        for op in plan.operations
                    ]
                )
                # The general "not everything fit where you asked" only when the user asked for a time.
                if planner.relaxed(plan) and planner.names_when(req.message):
                    reply = lang.t("relaxed_reply", language)
                else:
                    reply = tidy.reply(plain(proposal.reply), plan, titles, language, today)
                return PlanResult(plan, reply, None)
        if attempt == 1:
            log.info("plan rejected with %d error(s), repairing", len(errors))

    log.warning("scheduling_failed after repair: %d error(s)", len(errors))
    await metrics.record_plan_outcome("rejected", errors)
    reply = explain_failure(errors, lang.detect(req.message))
    return PlanResult(None, reply, reply, rejections=tuple(errors))


def plain(reply: str) -> str:
    """Remove internal markers the prompt forbids but a small model sometimes writes anyway."""
    return LABEL.sub("", reply.replace("[FIXED]", "fixed")).strip()


def explain_failure(errors: list[str], language: str = "en") -> str:
    """Tell the user the real reason a plan failed (a deadline, a full day, a fixed event), in their language.

    The errors were written for the repair round; the ones a user can act on are turned into a reply.
    Labels like "E1" and other model-facing errors never reach the user.
    """

    def title(error: str) -> str:
        found = QUOTED.search(error)
        return found.group(1) if found else "this"

    for error in errors:  # errors code wrote a specific reply for (how much fits, nothing left to add)
        user = getattr(error, "user", None)
        if user and not error.startswith("No free"):
            return user
    for error in errors:
        if "deadline" in error:
            return lang.t("deadline", language, title=title(error))
    for error in errors:
        if error.startswith("No free"):
            return getattr(error, "user", None) or (
                f"I couldn't fit everything in: {error} Could you free up some time or pick another day?"
            )
    for error in errors:
        if "[FIXED]" in error or "fixed event" in error:
            return lang.t("fixed", language, title=title(error))
    return lang.t("failed", language)
