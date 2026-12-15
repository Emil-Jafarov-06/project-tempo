import pytest

from app.context import build_context
from app.schemas import MessageRequest


@pytest.fixture
def req(base_request) -> MessageRequest:
    return MessageRequest.model_validate(base_request)


def test_events_get_short_labels_in_time_order(req):
    ctx = build_context(req)
    assert str(ctx.event_ids["E1"]) == "22222222-2222-4222-8222-222222222222"  # Tue reading
    assert str(ctx.event_ids["E2"]) == "11111111-1111-4111-8111-111111111111"  # Thu lecture
    assert "E2  Thu 26 Nov 10:00-11:30  Algorithms lecture [FIXED]" in ctx.text
    assert "E1  Tue 24 Nov 19:00-20:30  Reading - Chapter 4 (task T1)" in ctx.text


def test_no_uuids_reach_the_model(req):
    assert "-4111-" not in build_context(req).text


def test_tasks_most_urgent_first_with_corrected_duration(req):
    ctx = build_context(req)
    assert str(ctx.task_ids["T1"]) == "33333333-3333-4333-8333-333333333333"  # has a deadline
    assert "needs 117 min (user estimated 90" in ctx.text  # 90 x study factor 1.3


def test_done_tasks_are_left_out(base_request):
    base_request["tasks"][1]["status"] = "done"
    assert "Gym" not in build_context(MessageRequest.model_validate(base_request)).text


def test_free_time_starts_now_and_respects_events_and_breaks(req):
    text = build_context(req).text
    # free time covers the waking day (07:00-23:00): the user may ask for times outside work hours
    assert "Wed 25 Nov = 2026-11-25 (today): 14:00-23:00" in text  # now is 14:00
    assert "Thu 26 Nov = 2026-11-26 (tomorrow): 07:00-09:50, 11:40-23:00" in text  # lecture + 10 min breaks
    assert "Fri 27 Nov = 2026-11-27: 07:00-23:00" in text
    assert "Work hours: 09:00-22:00 (where tasks go unless the user says otherwise)" in text


def test_history_only_when_available(base_request):
    with_history = build_context(MessageRequest.model_validate(base_request)).text
    assert "Best times: mon-fri 09-12h (82% done)" in with_history
    base_request["analyzer_summary"] = None
    without = build_context(MessageRequest.model_validate(base_request)).text
    assert "history" not in without and "needs 90 min |" in without


def test_times_are_shown_in_the_users_timezone(base_request):
    base_request["calendar"]["events"][0]["start"] = "2026-11-26T06:00:00Z"  # 10:00 in Baku
    base_request["calendar"]["events"][0]["end"] = "2026-11-26T07:30:00Z"
    assert (
        "Thu 26 Nov 10:00-11:30  Algorithms lecture"
        in build_context(MessageRequest.model_validate(base_request)).text
    )


def test_memories_section_when_given(req):
    from uuid import uuid4

    from app.memories import Memory

    remembered = [Memory(uuid4(), req.user_id, "Tired after the gym", "habit", "medium", "active")]
    text = build_context(req, remembered).text
    assert "What you know about this user (check every block against it):" in text
    assert text.endswith("- Tired after the gym (habit)")  # last, closest to the request
    assert "What you know" not in build_context(req).text
