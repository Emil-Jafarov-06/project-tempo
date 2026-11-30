"""Request path for /v1/messages in live mode.

Step 2: the mock still decides intents and events (the Router replaces it in
Step 3). When the message asks for a schedule change, the real chain runs:

    Context Builder -> Planner -> Validator -> (one repair round) -> response
"""

import logging
from dataclasses import dataclass

from app.context import build_context
from app.llm import LLMOutputError, OllamaClient
from app.mock import mock_respond
from app.planner import PROMPT_VERSION, LLMPlan, propose, to_plan
from app.schemas import MessageRequest, MessageResponse, Plan
from app.validator import validate

log = logging.getLogger("ai.pipeline")

FAILED_REPLY = (
    "I couldn't find a schedule that fits all your constraints. "
    "Could you free up some time or relax a deadline?"
)


@dataclass(frozen=True)
class PlanResult:
    plan: Plan | None
    reply: str
    error: str | None  # set when no plan is returned; goes to plan_error


async def make_plan(req: MessageRequest, llm: OllamaClient) -> PlanResult:
    """Propose, validate, and repair once. Never returns a plan that failed validation."""
    ctx = build_context(req)
    proposal: LLMPlan | None = None
    errors: list[str] = []

    for attempt in (1, 2):
        try:
            proposal = await propose(llm, ctx, req.message, previous=proposal, errors=errors)
        except LLMOutputError:
            # Unusable JSON: the second attempt starts fresh instead of repairing.
            proposal, errors = None, ["The previous answer was not valid JSON for the plan format."]
            continue

        plan, errors = to_plan(proposal, ctx)
        if plan is None and not errors:  # the model chose to change nothing, and explained why
            return PlanResult(None, proposal.reply, proposal.reply)
        if plan is not None:
            errors = validate(plan, req)
            if not errors:
                return PlanResult(plan, proposal.reply, None)
        if attempt == 1:
            log.info("plan rejected with %d error(s), repairing", len(errors))

    # Picked up by monitoring ("Scheduling errors" alert). Only a count is logged, never user text.
    log.warning("scheduling_failed after repair: %d error(s)", len(errors))
    return PlanResult(None, FAILED_REPLY, FAILED_REPLY)


async def respond(
    req: MessageRequest, request_id: str, llm: OllamaClient, chat_model: str
) -> MessageResponse:
    """Build the full response: mock intents/events now, real plan when one is requested."""
    response = mock_respond(req, request_id)
    if "schedule_change" not in response.intents:
        return response

    result = await make_plan(req, llm)
    prefix = "Thanks for telling me. " if "reflection" in response.intents else ""
    return response.model_copy(
        update={
            "plan": result.plan,
            "plan_error": result.error,
            "reply": prefix + result.reply,
            "model_version": f"{chat_model}+{PROMPT_VERSION}",
        }
    )
