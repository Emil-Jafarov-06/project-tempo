"""The full live-mode request path with a scripted LLM: Router, then Planner + repair."""

import asyncio

import pytest

from app import db, metrics, planner
from app.llm import LLMError, LLMOutputError
from app.pipeline import FAILED_REPLY, explain_failure, make_plan, plain, respond, understand
from app.schemas import MessageRequest
from tests.fakes import ScriptedLLM

GOOD_PLAN = {
    "reply": "Moved it to Friday morning.",
    "operations": [
        {
            "op": "move",
            "event": "E1",
            "day": "2026-11-27",
            "part": "morning",
            "reason": "Mornings.",
        }
    ],
}
TOUCHES_FIXED = {
    "reply": "Done.",
    "operations": [{"op": "move", "event": "E2", "day": "2026-11-27", "reason": "x"}],
}
NOTHING = {"reply": "Your week is already full.", "operations": []}

ROUTED_RESCHEDULE = {
    "intents": ["reflection", "schedule_change"],
    "events": [
        {
            "task": "T1",
            "task_words": "reading",
            "outcome": "missed",
            "date": "2026-11-24",
            "note": "tired after gym",
        }
    ],
    "facts": [
        {"text": "Feels too tired to study right after the gym", "type": "habit", "importance": "medium"}
    ],
    "reply": None,
}
ROUTED_THANKS = {"intents": ["chitchat"], "events": [], "facts": [], "reply": "You're welcome!"}


@pytest.fixture
def req(base_request) -> MessageRequest:
    base_request["message"] = "I couldn't finish my reading, I'm exhausted after the gym. Move it to Friday"
    return MessageRequest.model_validate(base_request)


class FactStore:
    def __init__(self):
        self.saved = []

    async def __call__(self, user_id, facts):
        self.saved.append((user_id, facts))


def run(coro):
    return asyncio.run(coro)


# ------------------------------------------------------------------ respond: router + planner


def test_reschedule_message_uses_router_then_planner(req):
    store = FactStore()
    llm = ScriptedLLM(ROUTED_RESCHEDULE, GOOD_PLAN)
    response = run(respond(req, "req-1", llm, "qwen3:8b", save_facts=store))

    assert response.intents == ["reflection", "schedule_change"]
    assert response.events[0].outcome == "missed" and response.events[0].note == "tired after gym"
    assert response.plan.operations[0].op == "move"
    assert response.reply == "Moved it to Friday morning."
    assert response.model_version == "qwen3:8b+router-v5+planner-v12"
    [(user_id, facts)] = store.saved
    assert facts[0].text == "Feels too tired to study right after the gym"
    assert len(llm.calls) == 2  # exactly two LLM calls: router + planner


def test_chitchat_uses_one_llm_call_and_saves_nothing(req):
    store = FactStore()
    llm = ScriptedLLM(ROUTED_THANKS)
    response = run(
        respond(req.model_copy(update={"message": "Thanks!"}), "r", llm, "qwen3:8b", save_facts=store)
    )
    assert response.intents == ["chitchat"] and response.reply == "You're welcome!"
    assert response.plan is None and store.saved == [] and len(llm.calls) == 1
    assert response.model_version == "qwen3:8b+router-v5"


def test_router_bad_json_twice_falls_back_to_keywords(req):
    llm = ScriptedLLM(LLMOutputError("bad"), LLMOutputError("bad"))
    result = run(understand(req, llm))
    assert "schedule_change" in result.intents and result.facts == []


def test_router_outage_propagates(req):
    with pytest.raises(LLMError):
        run(understand(req, ScriptedLLM(LLMError("down"))))


# ------------------------------------------------------------------ make_plan: repair loop


def test_valid_plan_first_time(req):
    llm = ScriptedLLM(GOOD_PLAN)
    result = run(make_plan(req, llm))
    assert result.plan is not None and result.error is None and len(llm.calls) == 1


def test_invalid_plan_is_repaired(req):
    llm = ScriptedLLM(TOUCHES_FIXED, GOOD_PLAN)
    result = run(make_plan(req, llm))
    assert result.plan is not None and len(llm.calls) == 2
    assert "[FIXED]" in llm.calls[1][-1]["content"]


def test_still_invalid_after_repair_explains_the_cause(req):
    result = run(make_plan(req, ScriptedLLM(TOUCHES_FIXED, TOUCHES_FIXED)))
    assert result.plan is None and "[FIXED]" in result.rejections[0]
    assert result.error == result.reply
    assert result.reply.startswith("'Algorithms lecture' is a fixed event, so I can't change it.")


@pytest.mark.parametrize(
    "errors, expected",
    [
        (
            [
                "'Gym' at Fri 27 Nov 18:00-19:00 overlaps 'Party' at Fri 27 Nov 17:00-22:00.",
                "No free 117 min for 'Reading' before its deadline (Sat 28 Nov 23:59).",
            ],
            "There isn't enough free time for 'Reading' before its deadline. "
            "Could you free up some time before then, or move the deadline?",
        ),
        (
            ["No free 60 min for 'Gym' on Thu 26 Nov in the morning. Free time that day: 11:40-22:00."],
            "I couldn't fit everything in: No free 60 min for 'Gym' on Thu 26 Nov in the morning. "
            "Free time that day: 11:40-22:00. Could you free up some time or pick another day?",
        ),
        (["Unknown event label 'E9'. Use only labels from the input."], FAILED_REPLY),  # never shown raw
        (["The previous answer was not valid JSON for the plan format."], FAILED_REPLY),
    ],
)
def test_failure_reply_names_the_real_cause(errors, expected):
    assert explain_failure(errors) == expected


def test_model_declines_with_explanation(req):
    result = run(make_plan(req, ScriptedLLM(NOTHING)))
    assert result.plan is None and result.error == "Your week is already full."


def test_bad_json_is_retried_from_scratch(req):
    llm = ScriptedLLM(LLMOutputError("bad json"), GOOD_PLAN)
    assert run(make_plan(req, llm)).plan is not None
    assert len(llm.calls[1]) == 2  # fresh request: system + user, no repair turns


def test_planner_outage_propagates(req):
    with pytest.raises(LLMError):
        run(make_plan(req, ScriptedLLM(LLMError("ollama down"))))


def test_recalled_memories_reach_the_planner_prompt(req, monkeypatch):
    from uuid import uuid4

    from app import pipeline
    from app.memories import Memory

    async def fake_recall(user_id, text, llm, vectors):
        return [Memory(uuid4(), user_id, "Tired after the gym", "habit", "medium", "active")]

    monkeypatch.setattr(pipeline, "recall", fake_recall)
    llm = ScriptedLLM(GOOD_PLAN)
    run(make_plan(req, llm, vectors=object()))
    assert "- Tired after the gym (habit)" in llm.calls[0][1]["content"]


def test_no_vector_store_means_no_recall(req):
    llm = ScriptedLLM(GOOD_PLAN)
    run(make_plan(req, llm))  # vectors=None: memory is skipped, planning still works
    assert "What you know" not in llm.calls[0][1]["content"]


# ------------------------------------------------------------ ai.plan_outcomes (read by the Alert Manager)


@pytest.fixture
def outcomes(monkeypatch):
    seen = []

    async def execute(query, *args):
        if "ai.plan_outcomes" in query:
            seen.append(args)
        return True

    monkeypatch.setattr(db, "execute", execute)
    return seen


def test_plan_outcomes_are_recorded(req, outcomes):
    run(make_plan(req, ScriptedLLM(GOOD_PLAN)))
    run(make_plan(req, ScriptedLLM(TOUCHES_FIXED, GOOD_PLAN)))
    run(make_plan(req, ScriptedLLM(TOUCHES_FIXED, TOUCHES_FIXED)))
    run(make_plan(req, ScriptedLLM(NOTHING)))
    assert outcomes == [("ok", []), ("repaired", []), ("rejected", ["fixed_event"]), ("no_change", [])]


@pytest.mark.parametrize(
    "error, code",
    [
        ("No free 117 min for 'Reading' before its deadline (Sat 28 Nov 23:59).", "deadline"),
        ("'Gym' at Fri 27 Nov 18:00-19:00 ends after its deadline (Fri 27 Nov 12:00).", "deadline"),
        ("No free 60 min for 'Gym' on Thu 26 Nov in the morning.", "no_free_time"),
        ("'Gym' at Fri 27 Nov 18:00-19:00 overlaps 'Party' at Fri 27 Nov 17:00-22:00.", "overlap"),
        ("'Gym' at Fri 27 Nov 07:00-08:00 is outside work hours (09:00-22:00).", "work_hours"),
        ("Unknown event label 'E9'. Use only labels from the input.", "unknown_reference"),
        ("something new", "other"),
    ],
)
def test_reason_codes_hold_no_user_text(error, code):
    assert metrics.reason_code(error) == code


# ------------------------------------------------------------------ replies say only what is true and plain


def test_internal_markers_never_reach_the_user():
    assert (
        plain("I can't move E2 because it is marked as [FIXED].")
        == "I can't move because it is marked as fixed."
    )
    assert plain("Moved your reading (T1) to Friday.") == "Moved your reading to Friday."


def test_reply_is_replaced_when_code_moved_a_block(req):
    # the model asks for Thursday morning; 117 min doesn't fit there, so code uses later that day
    asks_morning = {
        "reply": "Your reading is on Thursday morning.",
        "operations": [
            {
                "op": "schedule",
                "task": "T1",
                "minutes": 117,
                "day": "2026-11-26",
                "part": "morning",
                "reason": "Focus.",
            }
        ],
    }
    result = run(make_plan(req, ScriptedLLM(asks_morning)))
    assert result.plan is not None and result.reply == planner.RELAXED_REPLY


def test_labels_are_removed_from_reasons_too(req):
    with_label = {
        "reply": "Done.",
        "operations": [
            {"op": "move", "event": "E1", "day": "2026-11-27", "part": "morning", "reason": "Gym (T2) later."}
        ],
    }
    result = run(make_plan(req, ScriptedLLM(with_label)))
    assert result.plan.operations[0].reason == "Gym later."


def test_a_no_change_reply_that_claims_a_change_is_replaced(req):
    # live: "keep tomorrow light" -> no operations, reply "I have kept tomorrow very light"
    said = {"reply": "I have kept tomorrow very light so you can rest.", "operations": []}
    result = run(make_plan(req.model_copy(update={"message": "Keep tomorrow light"}), ScriptedLLM(said)))
    assert result.plan is None and result.reply.startswith("I didn't change your calendar")
    honest = {"reply": "Tomorrow is already free, so there's nothing to move.", "operations": []}
    assert (
        run(make_plan(req, ScriptedLLM(honest))).reply
        == "Tomorrow is already free, so there's nothing to move."
    )
