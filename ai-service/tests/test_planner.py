import asyncio

import pytest

from app.context import build_context
from app.planner import SYSTEM_PROMPT, LLMPlan, propose, to_plan
from app.schemas import CreateOp, DeleteOp, MessageRequest, MoveOp
from tests.fakes import ScriptedLLM


@pytest.fixture
def ctx(base_request):
    return build_context(MessageRequest.model_validate(base_request))


def llm_plan(*ops, reply="ok") -> LLMPlan:
    return LLMPlan.model_validate({"reply": reply, "operations": [{"reason": "r", **o} for o in ops]})


def test_move_label_and_local_time_become_uuid_and_aware_datetime(ctx):
    plan, errors = to_plan(
        llm_plan({"op": "move", "event": "E1", "start": "2026-11-27 09:00", "end": "2026-11-27 10:30"}), ctx
    )
    assert errors == []
    [op] = plan.operations
    assert isinstance(op, MoveOp)
    assert str(op.event_id) == "22222222-2222-4222-8222-222222222222"
    assert op.start.isoformat() == "2026-11-27T09:00:00+04:00"


def test_create_with_task(ctx):
    plan, _ = to_plan(
        llm_plan(
            {
                "op": "create",
                "task": "T2",
                "title": "Gym",
                "start": "2026-11-27 18:00",
                "end": "2026-11-27 19:00",
            }
        ),
        ctx,
    )
    [op] = plan.operations
    assert isinstance(op, CreateOp) and str(op.task_id) == "44444444-4444-4444-8444-444444444444"


def test_delete(ctx):
    plan, _ = to_plan(llm_plan({"op": "delete", "event": "E1"}), ctx)
    assert isinstance(plan.operations[0], DeleteOp)


def test_invented_label_is_an_error(ctx):
    plan, errors = to_plan(
        llm_plan({"op": "move", "event": "E9", "start": "2026-11-27 09:00", "end": "2026-11-27 10:00"}), ctx
    )
    assert plan is None and errors == ["Unknown event label 'E9'. Use only labels from the input."]


def test_bad_time_format_is_an_error(ctx):
    _, errors = to_plan(
        llm_plan({"op": "move", "event": "E1", "start": "Friday 9am", "end": "2026-11-27 10:00"}), ctx
    )
    assert "not in the format YYYY-MM-DD HH:MM" in errors[0]


def test_no_operations_means_no_plan_and_no_errors(ctx):
    assert to_plan(llm_plan(), ctx) == (None, [])


def test_propose_sends_system_prompt_context_and_request(ctx):
    llm = ScriptedLLM({"reply": "ok", "operations": []})
    asyncio.run(propose(llm, ctx, "Move my reading"))
    [messages] = llm.calls
    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["content"].endswith("User request: Move my reading")
    assert "Free time" in messages[1]["content"]


def test_repair_sends_previous_plan_and_errors(ctx):
    llm = ScriptedLLM({"reply": "fixed", "operations": []})
    previous = llm_plan({"op": "delete", "event": "E2"})
    asyncio.run(propose(llm, ctx, "x", previous=previous, errors=["'Lecture' is a fixed event."]))
    messages = llm.calls[0]
    assert messages[2]["role"] == "assistant" and '"E2"' in messages[2]["content"]
    assert messages[3]["content"].startswith("Your plan was rejected:\n- 'Lecture' is a fixed event.")
