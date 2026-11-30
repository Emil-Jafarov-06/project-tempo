"""The repair loop, with a scripted LLM."""

import asyncio

import pytest

from app.llm import LLMError, LLMOutputError
from app.pipeline import FAILED_REPLY, make_plan, respond
from app.schemas import MessageRequest
from tests.fakes import ScriptedLLM

GOOD = {
    "reply": "Moved it to Friday morning.",
    "operations": [
        {
            "op": "move",
            "event": "E1",
            "start": "2026-11-27 09:00",
            "end": "2026-11-27 10:57",
            "reason": "Mornings suit you.",
        }
    ],
}
TOUCHES_FIXED = {
    "reply": "Done.",
    "operations": [
        {"op": "move", "event": "E2", "start": "2026-11-27 10:00", "end": "2026-11-27 11:30", "reason": "x"}
    ],
}
NOTHING = {"reply": "Your week is already full.", "operations": []}


@pytest.fixture
def req(base_request) -> MessageRequest:
    base_request["message"] = "I couldn't finish my reading, move it to Friday"
    return MessageRequest.model_validate(base_request)


def run(coro):
    return asyncio.run(coro)


def test_valid_plan_first_time(req):
    llm = ScriptedLLM(GOOD)
    result = run(make_plan(req, llm))
    assert result.plan is not None and result.error is None
    assert result.reply == "Moved it to Friday morning."
    assert len(llm.calls) == 1


def test_invalid_plan_is_repaired(req):
    llm = ScriptedLLM(TOUCHES_FIXED, GOOD)
    result = run(make_plan(req, llm))
    assert result.plan is not None
    assert len(llm.calls) == 2
    assert "fixed event" in llm.calls[1][-1]["content"]  # the repair message lists the error


def test_still_invalid_after_repair_gives_friendly_error(req):
    result = run(make_plan(req, ScriptedLLM(TOUCHES_FIXED, TOUCHES_FIXED)))
    assert result.plan is None and result.error == FAILED_REPLY


def test_model_declines_with_explanation(req):
    result = run(make_plan(req, ScriptedLLM(NOTHING)))
    assert result.plan is None and result.error == "Your week is already full."


def test_bad_json_is_retried_from_scratch(req):
    llm = ScriptedLLM(LLMOutputError("bad json"), GOOD)
    result = run(make_plan(req, llm))
    assert result.plan is not None
    assert len(llm.calls[1]) == 2  # fresh request: system + user, no repair turns


def test_outage_propagates(req):
    with pytest.raises(LLMError):
        run(make_plan(req, ScriptedLLM(LLMError("ollama down"))))


def test_respond_merges_mock_intents_with_real_plan(req):
    response = run(respond(req, "req-1", ScriptedLLM(GOOD), "qwen3:8b"))
    assert set(response.intents) == {"reflection", "schedule_change"}
    assert response.events[0].outcome == "missed"
    assert response.reply == "Thanks for telling me. Moved it to Friday morning."
    assert response.model_version == "qwen3:8b+planner-v1"
    assert response.plan.operations[0].op == "move"


def test_respond_skips_the_llm_without_schedule_request(req):
    req = req.model_copy(update={"message": "Thanks!"})
    llm = ScriptedLLM()
    response = run(respond(req, "req-2", llm, "qwen3:8b"))
    assert response.intents == ["chitchat"] and llm.calls == []
