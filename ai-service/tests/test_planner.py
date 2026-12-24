"""Planner conversion: the model's day/part choices become exact, valid times."""

import asyncio

import pytest

from app.context import build_context
from app.planner import SYSTEM_PROMPT, LLMPlan, false_refusal, names_part, propose, relaxed, to_plan
from app.schemas import CreateOp, DeleteOp, MessageRequest, MoveOp
from app.validator import validate
from tests.fakes import ScriptedLLM

READING_EVENT = "22222222-2222-4222-8222-222222222222"  # E1 (Tue, past), task T1
GYM_TASK = "44444444-4444-4444-8444-444444444444"  # T2


@pytest.fixture
def req(base_request) -> MessageRequest:
    return MessageRequest.model_validate(base_request)


@pytest.fixture
def ctx(req):
    return build_context(req)


def llm_plan(*ops, reply="ok") -> LLMPlan:
    return LLMPlan.model_validate({"reply": reply, "operations": [{"reason": "r", **o} for o in ops]})


def times(op) -> str:
    return f"{op.start.isoformat()} / {op.end.isoformat()}"


def test_move_to_a_day_and_part(req, ctx):
    plan, errors = to_plan(
        llm_plan({"op": "move", "event": "E1", "day": "2026-11-27", "part": "morning"}), ctx, req
    )
    assert errors == []
    [op] = plan.operations
    assert isinstance(op, MoveOp) and str(op.event_id) == READING_EVENT
    assert times(op) == "2026-11-27T09:00:00+04:00 / 2026-11-27T10:30:00+04:00"  # keeps its 90 min


def test_schedule_task_uses_corrected_length_by_default(req, ctx):
    plan, _ = to_plan(llm_plan({"op": "schedule", "task": "T1", "day": "2026-11-27"}), ctx, req)
    [op] = plan.operations
    assert isinstance(op, CreateOp) and op.title == "Reading - Chapter 4"
    assert (op.end - op.start).total_seconds() == 117 * 60  # 90 min x 1.3


def test_several_blocks_never_overlap_and_pass_validation(req, ctx):
    proposal = llm_plan(
        {"op": "schedule", "task": "T1", "minutes": 90, "day": "2026-11-27", "part": "morning"},
        {"op": "schedule", "task": "T2", "minutes": 60, "day": "2026-11-27", "part": "morning"},
    )
    plan, errors = to_plan(proposal, ctx, req)
    assert errors == []
    first, second = plan.operations
    assert first.start.hour == 9 and second.start >= first.end  # placed one after the other
    assert validate(plan, req) == []


def test_exact_time_when_the_user_named_one(req, ctx):
    plan, _ = to_plan(
        llm_plan({"op": "schedule", "task": "T2", "day": "2026-11-27", "time": "18:00"}), ctx, req
    )
    assert plan.operations[0].start.isoformat() == "2026-11-27T18:00:00+04:00"


def test_moved_event_frees_its_old_time_for_new_blocks(base_request):
    base_request["calendar"]["events"][1]["start"] = "2026-11-27T09:00:00+04:00"  # reading on Fri 09:00
    base_request["calendar"]["events"][1]["end"] = "2026-11-27T10:30:00+04:00"
    req = MessageRequest.model_validate(base_request)
    ctx = build_context(req)  # E1 = lecture (Thu), E2 = reading (Fri 09:00)
    proposal = llm_plan(
        {"op": "schedule", "task": "T2", "minutes": 60, "day": "2026-11-27", "part": "morning"},
        {"op": "move", "event": "E2", "day": "2026-11-28", "part": "morning"},
    )
    plan, errors = to_plan(proposal, ctx, req)
    assert errors == []
    gym = next(op for op in plan.operations if isinstance(op, CreateOp))
    assert gym.start.isoformat() == "2026-11-27T09:00:00+04:00"  # uses the time the move freed


def test_delete(req, ctx):
    plan, _ = to_plan(llm_plan({"op": "delete", "event": "E1"}), ctx, req)
    assert isinstance(plan.operations[0], DeleteOp)


def test_fixed_event_is_refused_with_a_clear_message(req, ctx):
    _, errors = to_plan(llm_plan({"op": "move", "event": "E2", "day": "2026-11-27"}), ctx, req)
    assert errors == ["E2 'Algorithms lecture' is [FIXED] and cannot be changed."]


GYM_THU_MORNING = {
    "op": "schedule",
    "task": "T2",
    "minutes": 60,
    "day": "2026-11-26",
    "part": "morning",
    "keep_day": True,
    "keep_part": True,
}


def test_named_morning_may_start_before_work_hours(req, ctx):
    # work hours start 09:00 and 09:00-09:50 is too short; the user said "morning", so 07:00 is allowed
    req = req.model_copy(update={"message": "Gym on Thursday morning"})
    plan, errors = to_plan(llm_plan(GYM_THU_MORNING), ctx, req)
    assert errors == [] and plan.operations[0].start.isoformat() == "2026-11-26T07:00:00+04:00"


def test_no_room_explains_the_free_time(base_request):
    base_request["message"] = "Gym on Thursday morning"
    base_request["calendar"]["events"].append(
        {
            "id": "88888888-8888-4888-8888-888888888888",
            "title": "Hospital",
            "is_fixed": True,
            "start": "2026-11-26T07:00:00+04:00",
            "end": "2026-11-26T09:30:00+04:00",
        }
    )
    req = MessageRequest.model_validate(base_request)
    _, errors = to_plan(llm_plan(GYM_THU_MORNING), build_context(req), req)
    assert errors == [
        "No free 60 min for 'Gym' on Thu 26 Nov in the morning. Free time that day: 11:40-23:00."
    ]


def test_deadline_is_respected(req, ctx):
    # reading's deadline is Sat 28 Nov 23:59; the user insists on Sunday, which is too late
    _, errors = to_plan(
        llm_plan({"op": "schedule", "task": "T1", "day": "2026-11-29", "keep_day": True}), ctx, req
    )
    # the error names the real cause (the deadline), which the failure reply passes on to the user
    assert errors == ["No free 117 min for 'Reading - Chapter 4' before its deadline (Sat 28 Nov 23:59)."]


def test_invented_or_missing_labels(req, ctx):
    _, errors = to_plan(llm_plan({"op": "move", "event": "E9"}, {"op": "delete", "event": None}), ctx, req)
    # deletes are handled before moves, so the delete's error comes first
    assert errors == [
        "Unknown event label 'None'. Use only labels from the input.",
        "Unknown event label 'E9'. Use only labels from the input.",
    ]


def test_bad_day_or_time_format(req, ctx):
    _, errors = to_plan(
        llm_plan(
            {"op": "schedule", "title": "Walk", "day": "next week"},
            {"op": "schedule", "title": "Run", "time": "6pm"},
        ),
        ctx,
        req,
    )
    assert errors == ["'Walk': day 'next week' is not YYYY-MM-DD.", "'Run': time '6pm' is not HH:MM."]


def test_no_operations_means_no_plan_and_no_errors(req, ctx):
    assert to_plan(llm_plan(), ctx, req) == (None, [])


def test_propose_sends_system_prompt_context_and_request(ctx):
    llm = ScriptedLLM({"reply": "ok", "operations": []})
    asyncio.run(propose(llm, ctx, "Move my reading"))
    [messages] = llm.calls
    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["content"].endswith(
        'User request: Move my reading\nWrite "reason" and "reply" in English.'
    )


def test_repair_sends_previous_plan_and_errors(ctx):
    llm = ScriptedLLM({"reply": "fixed", "operations": []})
    previous = llm_plan({"op": "delete", "event": "E2"})
    asyncio.run(propose(llm, ctx, "x", previous=previous, errors=["E2 is [FIXED]."]))
    messages = llm.calls[0]
    assert messages[2]["role"] == "assistant" and '"E2"' in messages[2]["content"]
    assert messages[3]["content"].startswith("Your plan could not be used:\n- E2 is [FIXED].")


# ------------------------------------------------------------------ relaxing the model's own guesses


def test_models_guess_of_a_past_morning_is_relaxed_to_later_that_day(req, ctx):
    # today is Wed, now 14:00: the morning is over. The user didn't ask for the morning.
    plan, errors = to_plan(
        llm_plan({"op": "schedule", "task": "T2", "day": "2026-11-25", "part": "morning"}), ctx, req
    )
    assert errors == []
    assert plan.operations[0].start.isoformat() == "2026-11-25T14:00:00+04:00"


def test_users_day_is_kept_but_part_is_relaxed(req, ctx):
    # "gym tomorrow": Thursday is kept, but the model's "morning" gives way (no room before the lecture)
    op = {
        "op": "schedule",
        "task": "T2",
        "minutes": 60,
        "day": "2026-11-26",
        "part": "morning",
        "keep_day": True,
    }
    plan, _ = to_plan(llm_plan(op), ctx, req)
    assert plan.operations[0].start.isoformat() == "2026-11-26T11:40:00+04:00"


def test_users_part_of_day_is_kept_but_day_is_relaxed(base_request):
    # Friday evening is full; the user asked for "an evening", not for Friday
    base_request["calendar"]["events"].append(
        {
            "id": "77777777-7777-4777-8777-777777777777",
            "title": "Party",
            "start": "2026-11-27T17:00:00+04:00",
            "end": "2026-11-27T22:00:00+04:00",
            "is_fixed": True,
        }
    )
    base_request["message"] = "Gym in the evening please"
    req = MessageRequest.model_validate(base_request)
    op = {
        "op": "schedule",
        "task": "T2",
        "minutes": 60,
        "day": "2026-11-27",
        "part": "evening",
        "keep_part": True,
    }
    plan, _ = to_plan(llm_plan(op), build_context(req), req)
    start = plan.operations[0].start
    assert start.hour >= 17 and start.date().isoformat() != "2026-11-27"  # an evening, another day


def test_nothing_is_relaxed_when_the_user_asked_for_both(base_request):
    base_request["message"] = "Gym on Thursday morning"
    base_request["calendar"]["events"].append(
        {
            "id": "88888888-8888-4888-8888-888888888888",
            "title": "Hospital",
            "is_fixed": True,
            "start": "2026-11-26T07:00:00+04:00",
            "end": "2026-11-26T09:30:00+04:00",
        }
    )
    req = MessageRequest.model_validate(base_request)
    _, errors = to_plan(llm_plan(GYM_THU_MORNING), build_context(req), req)
    assert errors[0].startswith("No free 60 min for 'Gym' on Thu 26 Nov in the morning.")


def test_relaxing_never_breaks_a_deadline(req, ctx):
    # reading (117 min) must end by Sat 28 Nov 23:59; Sunday is not allowed even when relaxing
    plan, _ = to_plan(llm_plan({"op": "schedule", "task": "T1", "day": "2026-11-29"}), ctx, req)
    assert plan.operations[0].end <= req.tasks[0].deadline


# ------------------------------------------------------------------ step 5 fixes


@pytest.mark.parametrize(
    "message, part, named",
    [
        ("Gym in the evening", "evening", True),
        ("gym tonight", "evening", True),
        ("Sabah axşam idman", "evening", True),  # Azerbaijani: tomorrow evening sport
        ("Перенеси на утро", "morning", True),  # Russian: move to the morning
        ("Gym in the evening", "morning", False),  # named a part, but not this one
        ("Gym tomorrow", "evening", False),
        ("Plan my week, I have an exam on Friday", "morning", False),
        ("anything", "any", False),
    ],
)
def test_names_part(message, part, named):
    assert names_part(message, part) is named


def test_keep_part_is_ignored_when_the_user_named_no_part_of_day(base_request):
    # "Gym tomorrow" on a day whose evening is full: the model guessed "evening" and set keep_part anyway.
    base_request["message"] = "Gym tomorrow"
    base_request["calendar"]["events"].append(
        {
            "id": "77777777-7777-4777-8777-777777777777",
            "title": "Party",
            "start": "2026-11-26T17:00:00+04:00",
            "end": "2026-11-26T22:00:00+04:00",
            "is_fixed": True,
        }
    )
    req = MessageRequest.model_validate(base_request)
    op = {
        "op": "schedule",
        "task": "T2",
        "minutes": 60,
        "day": "2026-11-26",
        "part": "evening",
        "keep_day": True,
        "keep_part": True,
        "reason": "Evenings suit a workout.",
    }
    plan, errors = to_plan(
        LLMPlan.model_validate({"reply": "ok", "operations": [op]}), build_context(req), req
    )
    assert errors == []
    [block] = plan.operations
    assert block.start.date().isoformat() == "2026-11-26" and block.start.hour < 17  # tomorrow, earlier
    # the model's reason was about the evening it asked for; code says what really happened instead
    assert block.reason == "Thursday evening was full, so I used the first free time that fits on Thursday."


def test_reason_is_unchanged_when_placed_as_proposed(req, ctx):
    op = {"op": "move", "event": "E1", "day": "2026-11-27", "part": "morning", "reason": "Fresh mind."}
    plan, _ = to_plan(LLMPlan.model_validate({"reply": "ok", "operations": [op]}), ctx, req)
    assert plan.operations[0].reason == "Fresh mind."


def test_split_blocks_with_the_same_reason_are_numbered(req, ctx):
    same = {"op": "schedule", "task": "T1", "minutes": 60, "reason": "Before the exam."}
    plan, errors = to_plan(
        LLMPlan.model_validate(
            {"reply": "ok", "operations": [{**same, "day": "2026-11-27"}, {**same, "day": "2026-11-26"}]}
        ),
        ctx,
        req,
    )
    assert errors == []
    by_time = sorted(plan.operations, key=lambda op: op.start)
    assert [op.reason for op in by_time] == [
        "Before the exam. (part 1 of 2)",
        "Before the exam. (part 2 of 2)",
    ]


def test_named_part_is_kept_even_if_the_model_forgets_keep_part(base_request):
    # "Gym tomorrow evening", evening full: the user named the evening, so it isn't moved to the morning
    base_request["message"] = "Schedule my gym tomorrow evening"
    base_request["calendar"]["events"].append(
        {
            "id": "77777777-7777-4777-8777-777777777777",
            "title": "Party",
            "start": "2026-11-26T17:00:00+04:00",
            "end": "2026-11-26T22:00:00+04:00",
            "is_fixed": True,
        }
    )
    req = MessageRequest.model_validate(base_request)
    op = {
        "op": "schedule",
        "task": "T2",
        "minutes": 60,
        "day": "2026-11-26",
        "part": "evening",
        "keep_day": True,
    }
    plan, errors = to_plan(llm_plan(op), build_context(req), req)
    assert plan is None and errors[0].startswith("No free 60 min for 'Gym' on Thu 26 Nov in the evening.")


def test_relaxed_plan_is_detected(req, ctx):
    # 117 min doesn't fit Thursday morning (free 09:00-09:50 and 11:40-12:00), so code uses the afternoon
    moved = {"op": "schedule", "task": "T1", "minutes": 117, "day": "2026-11-26", "part": "morning"}
    plan, _ = to_plan(llm_plan(moved), ctx, req)
    assert plan and relaxed(plan)
    plan, _ = to_plan(
        llm_plan({"op": "move", "event": "E1", "day": "2026-11-27", "part": "morning"}), ctx, req
    )
    assert not relaxed(plan)


@pytest.mark.parametrize("day", ["2026-11-27", "Fri 27 Nov", "Fri 27 Nov 2026", "27 Nov"])
def test_day_written_like_the_free_time_list_is_accepted(req, ctx, day):
    plan, errors = to_plan(llm_plan({"op": "move", "event": "E1", "day": day, "part": "morning"}), ctx, req)
    assert errors == [] and plan.operations[0].start.date().isoformat() == "2026-11-27"


def test_day_outside_the_week_is_still_an_error(req, ctx):
    _, errors = to_plan(
        llm_plan({"op": "move", "event": "E1", "day": "Fri 4 Dec", "part": "morning"}), ctx, req
    )
    assert errors == ["'Reading - Chapter 4': day 'Fri 4 Dec' is not YYYY-MM-DD."]


# ------------------------------------------------------------------ found while comparing models


@pytest.mark.parametrize(
    "message, day, named",
    [
        ("Schedule my gym tomorrow evening", "2026-11-26", True),  # now is Wed 25 Nov
        ("gym today", "2026-11-25", True),
        ("Put it on Friday", "2026-11-27", True),
        ("fri works", "2026-11-27", True),
        ("Cümə günü idman", "2026-11-27", True),  # Azerbaijani: Friday
        ("Cümə axşamı idman", "2026-11-26", True),  # Azerbaijani: Thursday
        ("Cümə axşamı idman", "2026-11-27", False),  # ...which is not Friday
        ("Çərşənbə axşamı", "2026-11-24", True),  # Tuesday
        ("Şənbə günü", "2026-11-28", True),  # Saturday
        ("Çərşənbə günü", "2026-11-28", False),  # Wednesday contains "şənbə" but is not Saturday
        ("В пятницу", "2026-11-27", True),  # Russian: on Friday
        ("Gym please", "2026-11-26", False),
        ("Plan a friendly chat", "2026-11-27", False),  # "fri" inside a word doesn't count
    ],
)
def test_names_day(message, day, named):
    from datetime import date

    from app.planner import names_day

    assert names_day(message, date.fromisoformat(day), date(2026, 11, 25)) is named


def test_azerbaijani_weekday_is_not_an_evening():
    assert not names_part("Cümə axşamı idman", "evening")  # Thursday, sport
    assert names_part("Sabah axşam idman", "evening")  # tomorrow evening, sport


def test_tomorrow_is_kept_even_if_the_model_forgets_keep_day(base_request):
    # live comparison: qwen3.5:9b set keep_day false for "tomorrow evening" and the gym went to Wednesday
    base_request["message"] = "Schedule my gym tomorrow"
    base_request["calendar"]["events"].append(
        {
            "id": "77777777-7777-4777-8777-777777777777",
            "title": "Party",
            "start": "2026-11-26T09:00:00+04:00",
            "end": "2026-11-26T22:00:00+04:00",
            "is_fixed": True,
        }
    )
    req = MessageRequest.model_validate(base_request)
    op = {"op": "schedule", "task": "T2", "minutes": 60, "day": "2026-11-26", "keep_day": False}
    plan, errors = to_plan(llm_plan(op), build_context(req), req)
    assert plan is None and errors[0].startswith("No free 60 min for 'Gym' on Thu 26 Nov")  # not moved to Wed


@pytest.mark.parametrize("day", ["Fri", "Friday", "fri"])
def test_weekday_alone_is_accepted(req, ctx, day):
    # live comparison: qwen3:8b wrote "day": "Fri" in every memory-case answer
    plan, errors = to_plan(llm_plan({"op": "move", "event": "E1", "day": day, "part": "morning"}), ctx, req)
    assert errors == [] and plan.operations[0].start.date().isoformat() == "2026-11-27"


def test_timing_left_out_by_the_model_comes_from_the_users_words(req, ctx):
    # live test with qwen3.5:9b: "move my reading to Friday morning" came back as only
    # {"op": "move", "event": "E1"}; the reading landed on Wednesday 14:00 while the reply said Friday morning
    req = req.model_copy(update={"message": "Move my reading to Friday morning please"})
    plan, errors = to_plan(llm_plan({"op": "move", "event": "E1"}), ctx, req)
    assert errors == [] and plan.operations[0].start.isoformat() == "2026-11-27T09:00:00+04:00"


def test_timing_from_the_model_is_not_overridden(req, ctx):
    # the model gave a day; one named weekday in the message ("exam on Friday") must not replace it
    req = req.model_copy(update={"message": "Plan my week, I have an exam on Friday"})
    plan, _ = to_plan(
        llm_plan({"op": "schedule", "task": "T2", "minutes": 60, "day": "2026-11-26"}), ctx, req
    )
    assert plan.operations[0].start.date().isoformat() == "2026-11-26"


def test_two_named_days_are_not_guessed(req, ctx):
    req = req.model_copy(update={"message": "Gym on Thursday or Friday"})
    plan, _ = to_plan(llm_plan({"op": "schedule", "task": "T2", "minutes": 60}), ctx, req)
    assert plan.operations[0].start.date().isoformat() == "2026-11-25"  # first free time, as before


def test_split_that_falls_short_goes_back_for_repair(req, ctx):
    # eval with qwen3.5:9b: an essay needing 300 min got 90 + 90 + 30
    req = req.model_copy(update={"message": "Plan my reading before the deadline"})
    enough = [{"op": "schedule", "task": "T1", "minutes": 60, "day": d} for d in ("2026-11-26", "2026-11-27")]
    _, errors = to_plan(llm_plan(*enough), ctx, req)
    assert errors == []  # 120 >= 117
    short = [{"op": "schedule", "task": "T1", "minutes": 30, "day": d} for d in ("2026-11-26", "2026-11-27")]
    _, errors = to_plan(llm_plan(*short), ctx, req)
    assert errors == [
        "'Reading - Chapter 4' is split into blocks that add up to 60 min, but it needs 117 min."
    ]


def test_split_amount_chosen_by_the_user_is_kept(req, ctx):
    req = req.model_copy(update={"message": "Two 30 minute reading sessions please"})
    short = [{"op": "schedule", "task": "T1", "minutes": 30, "day": d} for d in ("2026-11-26", "2026-11-27")]
    plan, errors = to_plan(llm_plan(*short), ctx, req)
    assert errors == [] and len(plan.operations) == 2


# ------------------------------------------------------------------ live test fixes (24 Dec)

GYM_EVENT = "66666666-6666-4666-8666-666666666666"


def with_event(base_request, title, start, end, task_id=None, event_id=GYM_EVENT, message=None):
    base_request["calendar"]["events"].append(
        {"id": event_id, "task_id": task_id, "title": title, "start": start, "end": end, "is_fixed": False}
    )
    if message:
        base_request["message"] = message
    req = MessageRequest.model_validate(base_request)
    return req, build_context(req)


def minutes(op) -> int:
    return int((op.end - op.start).total_seconds() // 60)


def test_split_blocks_are_trimmed_to_what_the_task_needs(req, ctx):
    # live: "Read chapter 5" (90 min) came back as 90 + 60 + 30
    proposal = llm_plan(
        {"op": "schedule", "task": "T1", "minutes": 90, "day": "2026-11-26"},
        {"op": "schedule", "task": "T1", "minutes": 60, "day": "2026-11-27"},
        {"op": "schedule", "task": "T1", "minutes": 30, "day": "2026-11-28"},
    )
    plan, errors = to_plan(proposal, ctx, req)
    assert errors == []
    assert [minutes(op) for op in plan.operations] == [90, 27]  # needs 117 (90 x 1.3)


def test_moving_a_scheduled_task_moves_its_block_instead_of_adding_new_ones(base_request):
    # live: "move the presentation to Saturday morning" became two new blocks next to the existing one
    req, ctx = with_event(
        base_request,
        "Gym",
        "2026-11-26T18:00:00+04:00",
        "2026-11-26T19:00:00+04:00",
        task_id=GYM_TASK,
        message="Move the gym to Saturday morning",
    )
    proposal = llm_plan(
        {"op": "schedule", "task": "T2", "day": "2026-11-27", "part": "morning"},
        {"op": "schedule", "task": "T2", "day": "2026-11-28", "part": "morning"},
    )
    plan, errors = to_plan(proposal, ctx, req)
    assert errors == []
    [op] = plan.operations
    assert isinstance(op, MoveOp) and str(op.event_id) == GYM_EVENT
    assert times(op) == "2026-11-28T09:00:00+04:00 / 2026-11-28T10:00:00+04:00"


def test_a_fully_scheduled_task_is_not_scheduled_again(base_request):
    req, ctx = with_event(
        base_request, "Gym", "2026-11-26T18:00:00+04:00", "2026-11-26T19:00:00+04:00", task_id=GYM_TASK
    )
    assert "Gym | health" in ctx.text and "fully scheduled as E3" in ctx.text
    plan, errors = to_plan(llm_plan({"op": "schedule", "task": "T2", "day": "2026-11-27"}), ctx, req)
    assert plan is None
    assert errors[0].user == "'Gym' already has all its time in your calendar, so there's nothing to add."


def test_asking_for_more_time_is_not_trimmed(base_request):
    req, ctx = with_event(
        base_request,
        "Gym",
        "2026-11-26T18:00:00+04:00",
        "2026-11-26T19:00:00+04:00",
        task_id=GYM_TASK,
        message="Add another gym session on Friday",
    )
    plan, errors = to_plan(llm_plan({"op": "schedule", "task": "T2", "day": "2026-11-27"}), ctx, req)
    assert errors == [] and minutes(plan.operations[0]) == 60


def test_resize_keeps_the_start(base_request):
    # live: "make the team meeting 30 minutes shorter" moved 11:00-12:30 to 12:00-13:30
    req, ctx = with_event(
        base_request,
        "Team meeting",
        "2026-11-27T11:00:00+04:00",
        "2026-11-27T12:30:00+04:00",
        message="Make the team meeting 30 minutes shorter",
    )
    for kind in ("resize", "move"):  # the model's own "move" with a new length is read as a resize
        plan, errors = to_plan(llm_plan({"op": kind, "event": "E3", "minutes": 60}), ctx, req)
        assert errors == []
        [op] = plan.operations
        assert op.op == "resize" and times(op) == "2026-11-27T11:00:00+04:00 / 2026-11-27T12:00:00+04:00"
    vague = req.model_copy(update={"message": "Make the team meeting shorter"})
    _, errors = to_plan(llm_plan({"op": "move", "event": "E3", "day": "2026-11-27"}), ctx, vague)
    assert "resize" in errors[0]  # no new length anywhere: back to the model to give one


def test_a_longer_event_must_not_run_into_the_next(base_request):
    req, ctx = with_event(
        base_request,
        "Team meeting",
        "2026-11-26T08:00:00+04:00",
        "2026-11-26T09:00:00+04:00",
        message="Make the team meeting longer",
    )
    _, errors = to_plan(llm_plan({"op": "resize", "event": "E2", "minutes": 120}), ctx, req)
    assert errors[0].user == "I can't make 'Team meeting' 120 min long: the next event starts too soon."


def test_false_fixed_refusal_goes_to_repair(base_request):
    # live: "cancel my dentist appointment" -> "it's a fixed event"; it was not fixed
    req, _ = with_event(
        base_request,
        "Dentist",
        "2026-11-27T15:00:00+04:00",
        "2026-11-27T16:00:00+04:00",
        message="Cancel my dentist appointment",
    )
    [error] = false_refusal("That's a fixed event, so I can't cancel it.", req)
    assert "'Dentist' is not [FIXED]" in error
    lecture = req.model_copy(update={"message": "Move the algorithms lecture"})
    assert false_refusal("The Algorithms lecture is fixed.", lecture) == []
    assert false_refusal("Sure, which day?", req) == []


def test_too_little_time_before_a_deadline_says_how_much_fits(base_request):
    # live: 600 min of thesis due the next noon got the generic "I couldn't find a schedule..." reply
    base_request["tasks"].append(
        {
            "id": "77777777-7777-4777-8777-777777777777",
            "title": "Thesis draft",
            "category": "writing",
            "priority": "high",
            "deadline": "2026-11-26T12:00:00+04:00",
            "est_minutes": 600,
            "status": "open",
        }
    )
    base_request["message"] = "Plan my thesis draft"
    req = MessageRequest.model_validate(base_request)
    ctx = build_context(req)
    label = next(k for k, v in ctx.task_ids.items() if str(v).startswith("7777"))
    proposal = llm_plan(*[{"op": "schedule", "task": label, "minutes": 120} for _ in range(5)])
    _, errors = to_plan(proposal, ctx, req)
    assert errors[0].user.startswith("Only ") and "of the 600 min 'Thesis draft' needs" in errors[0].user
    assert "(Thu 26 Nov, 12:00)" in errors[0].user


# ------------------------------------------------------------------ second live round (24 Dec)


def test_a_block_titled_like_a_task_works_on_that_task(req, ctx):
    # live: "Thesis draft" blocks came with "task": null, so its deadline was ignored
    plan, _ = to_plan(llm_plan({"op": "schedule", "title": "Reading - Chapter 4", "minutes": 60}), ctx, req)
    assert str(plan.operations[0].task_id) == "33333333-3333-4333-8333-333333333333"


def test_a_long_task_block_is_split_over_the_following_days(base_request):
    # live: the history essay (240 min) was one 4-hour block
    base_request["tasks"][0]["est_minutes"] = 200  # x 1.3 = 260 min
    req = MessageRequest.model_validate(base_request)
    plan, errors = to_plan(
        llm_plan({"op": "schedule", "task": "T1", "day": "2026-11-26"}), build_context(req), req
    )
    assert errors == []
    assert [minutes(op) for op in plan.operations] == [90, 90, 80]
    assert [op.start.day for op in plan.operations] == [26, 27, 28]  # before the deadline (Sat 28)


def test_a_fully_scheduled_task_is_dropped_even_when_the_message_has_amounts(base_request):
    # live: "...finish the essay and go running 3 times for 30 minutes" scheduled the essay a second time
    req, ctx = with_event(
        base_request,
        "Gym",
        "2026-11-26T18:00:00+04:00",
        "2026-11-26T19:00:00+04:00",
        task_id=GYM_TASK,
        message="Do the gym and go running for 30 minutes",
    )
    proposal = llm_plan(
        {"op": "schedule", "task": "T2", "day": "2026-11-27"},
        {"op": "schedule", "title": "Running", "minutes": 30, "day": "2026-11-27"},
    )
    plan, errors = to_plan(proposal, ctx, req)
    assert errors == [] and [op.title for op in plan.operations] == ["Running"]


def test_the_new_length_is_worked_out_from_the_message(base_request):
    # live: "30 minutes shorter" came back as a resize to the length it already had
    req, ctx = with_event(
        base_request,
        "Team meeting",
        "2026-11-27T11:00:00+04:00",
        "2026-11-27T12:30:00+04:00",
        message="Make the team meeting 30 minutes shorter",
    )
    plan, errors = to_plan(llm_plan({"op": "resize", "event": "E3", "minutes": 90}), ctx, req)
    assert errors == [] and minutes(plan.operations[0]) == 60
    longer = req.model_copy(update={"message": "Extend the team meeting by 1 hour"})
    plan, _ = to_plan(llm_plan({"op": "resize", "event": "E3", "minutes": 90}), ctx, longer)
    assert minutes(plan.operations[0]) == 150


def test_every_week_makes_a_weekly_block(req, ctx):
    weekly = req.model_copy(update={"message": "I play football every Friday at 18:00"})
    proposal = llm_plan(
        {"op": "schedule", "title": "Football", "minutes": 90, "day": "2026-11-27", "time": "18:00"}
    )
    plan, _ = to_plan(proposal, ctx, weekly)
    assert plan.operations[0].recurrence == "weekly"
    once = req.model_copy(update={"message": "Football on Friday at 18:00"})
    plan, _ = to_plan(proposal.model_copy(), ctx, once)
    assert plan.operations[0].recurrence == "none"


def test_an_untitled_block_whose_reason_names_a_task_works_on_it(req, ctx):
    # eval: untitled "New block"s with the reason "...for the Reading - Chapter 4..." ignored its deadline
    op = {"op": "schedule", "minutes": 60, "reason": "First block for Reading - Chapter 4."}
    plan, _ = to_plan(LLMPlan.model_validate({"reply": "ok", "operations": [op]}), ctx, req)
    assert plan.operations[0].title == "Reading - Chapter 4" and plan.operations[0].task_id is not None


def test_a_weekly_block_on_another_weekday_than_named_is_a_one_off(req, ctx):
    # eval: "football every Tuesday" (Tuesday already past) landed on Wednesday as a weekly event
    message = "I have football practice every Tuesday at 18:00"
    proposal = llm_plan(
        {"op": "schedule", "title": "Football", "minutes": 90, "day": "2026-11-25", "time": "18:00"}
    )
    plan, _ = to_plan(proposal, ctx, req.model_copy(update={"message": message}))
    assert plan.operations[0].start.weekday() == 2 and plan.operations[0].recurrence == "none"
