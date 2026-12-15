"""Validator rules: one passing and one failing case per rule.

Calendar in base_request.json (Asia/Baku, now = Wed 25 Nov 14:00, work hours 09:00-22:00, break 10 min):
  E1 Algorithms lecture   Thu 26 Nov 10:00-11:30  FIXED
  E2 Reading - Chapter 4  Tue 24 Nov 19:00-20:30  (task T1, deadline Sat 28 Nov 23:59)
  T2 Gym                  no deadline
"""

import pytest

from app.schemas import MessageRequest, Plan
from app.validator import validate

LECTURE = "11111111-1111-4111-8111-111111111111"
READING_EVENT = "22222222-2222-4222-8222-222222222222"
READING_TASK = "33333333-3333-4333-8333-333333333333"
GYM_TASK = "44444444-4444-4444-8444-444444444444"
UNKNOWN = "99999999-9999-4999-8999-999999999999"


@pytest.fixture
def req(base_request) -> MessageRequest:
    return MessageRequest.model_validate(base_request)


def plan(*operations: dict) -> Plan:
    return Plan.model_validate({"operations": [{"reason": "test", **op} for op in operations]})


def t(day: int, hm: str) -> str:
    return f"2026-11-{day:02d}T{hm}:00+04:00"


def move(event_id, day, start, end):
    return {"op": "move", "event_id": event_id, "start": t(day, start), "end": t(day, end)}


def create(title, day, start, end, task_id=None):
    return {"op": "create", "title": title, "task_id": task_id, "start": t(day, start), "end": t(day, end)}


# ------------------------------------------------------------------ valid plans


def test_valid_move(req):
    assert validate(plan(move(READING_EVENT, 27, "09:00", "10:30")), req) == []


def test_valid_create_right_after_break(req):
    # lecture ends 11:30, break 10 min -> 11:40 is allowed
    assert validate(plan(create("Gym", 26, "11:40", "12:40", GYM_TASK)), req) == []


def test_delete_is_valid(req):
    assert validate(plan({"op": "delete", "event_id": READING_EVENT}), req) == []


def test_existing_overlaps_the_plan_did_not_touch_are_ignored(req, base_request):
    # the user already has two overlapping events; the plan doesn't touch either
    base_request["calendar"]["events"].append(
        {**base_request["calendar"]["events"][0], "id": UNKNOWN, "title": "Clash", "is_fixed": False}
    )
    req = MessageRequest.model_validate(base_request)
    assert validate(plan(create("Gym", 27, "18:00", "19:00", GYM_TASK)), req) == []


# ------------------------------------------------------------------ references


def test_unknown_event(req):
    [error] = validate(plan(move(UNKNOWN, 27, "09:00", "10:00")), req)
    assert "does not exist" in error


def test_unknown_task(req):
    [error] = validate(plan(create("Ghost", 27, "09:00", "10:00", UNKNOWN)), req)
    assert "task that does not exist" in error


def test_fixed_event_cannot_be_moved(req):
    [error] = validate(plan(move(LECTURE, 27, "10:00", "11:30")), req)
    assert "fixed event" in error and "moved" in error


def test_fixed_event_cannot_be_deleted(req):
    [error] = validate(plan({"op": "delete", "event_id": LECTURE}), req)
    assert "fixed event" in error and "deleted" in error


def test_same_event_changed_twice(req):
    errors = validate(
        plan(move(READING_EVENT, 27, "09:00", "10:30"), move(READING_EVENT, 27, "12:00", "13:30")), req
    )
    assert any("more than once" in e for e in errors)


# ------------------------------------------------------------------ single-block rules


def test_in_the_past(req):
    [error] = validate(plan(move(READING_EVENT, 25, "10:00", "11:30")), req)  # now is 25 Nov 14:00
    assert "in the past" in error


def test_before_work_hours(req):
    [error] = validate(plan(move(READING_EVENT, 27, "06:00", "06:50")), req)
    assert "outside planning hours (07:00-23:00)" in error


def test_after_work_hours(req):
    [error] = validate(plan(move(READING_EVENT, 27, "22:00", "23:30")), req)
    assert "outside planning hours" in error


def test_crosses_midnight(req):
    op = {"op": "move", "event_id": READING_EVENT, "start": t(27, "23:30"), "end": t(28, "00:30")}
    errors = validate(plan(op), req)
    assert any("crosses midnight" in e for e in errors)


def test_after_deadline(req):
    [error] = validate(plan(move(READING_EVENT, 29, "10:00", "11:30")), req)  # deadline 28 Nov 23:59
    assert "after its deadline (Sat 28 Nov 23:59)" in error


def test_times_are_checked_in_the_users_timezone(req):
    # 05:00 UTC is 09:00 in Baku: inside work hours
    op = {
        "op": "move",
        "event_id": READING_EVENT,
        "start": "2026-11-27T05:00:00Z",
        "end": "2026-11-27T06:30:00Z",
    }
    assert validate(plan(op), req) == []


# ------------------------------------------------------------------ overlaps and breaks


def test_overlap_with_fixed_lecture(req):
    [error] = validate(plan(move(READING_EVENT, 26, "11:00", "12:30")), req)
    assert "overlaps 'Algorithms lecture'" in error
    assert "Thu 26 Nov 11:00-12:30" in error


def test_break_too_short(req):
    [error] = validate(plan(create("Gym", 26, "11:35", "12:35", GYM_TASK)), req)  # only 5 min after lecture
    assert "less than 10 min after 'Algorithms lecture'" in error


def test_two_new_blocks_overlap_each_other(req):
    errors = validate(plan(create("Gym", 27, "18:00", "19:00"), create("Walk", 27, "18:30", "19:00")), req)
    assert errors == ["'Walk' at Fri 27 Nov 18:30-19:00 overlaps 'Gym' at Fri 27 Nov 18:00-19:00."]


def test_end_before_start(req):
    [error] = validate(plan(move(READING_EVENT, 27, "11:00", "10:00")), req)
    assert "ends before it starts" in error
