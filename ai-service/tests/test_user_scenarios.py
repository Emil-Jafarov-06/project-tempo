"""Cases a user reported from the live app (new user, default work hours 09:00-18:00, Azerbaijani messages).

The model's answer is written by hand here; these tests check what code does with it.
"""

import copy

import pytest

from app.context import build_context
from app.lang import detect
from app.pipeline import explain_failure
from app.planner import LLMPlan, relaxed, to_plan
from app.schemas import MessageRequest
from app.validator import validate

NEW_USER = {
    "user_id": "6f1c2d3e-4b5a-4c7d-8e9f-0a1b2c3d4e5f",
    "message": "",
    "recent_turns": [],
    "now": "2026-12-14T11:00:00+04:00",  # Monday
    "profile": {
        "timezone": "Asia/Baku",
        "language": "az",
        "work_hours": {"start": "09:00", "end": "18:00"},  # the backend's default for a new user
        "break_minutes": 10,
        "goals": [],
    },
    "calendar": {"week_start": "2026-12-14", "events": []},
    "tasks": [
        {
            "id": "33333333-3333-4333-8333-333333333333",
            "title": "Reading - Chapter 4",
            "category": "study",
            "priority": "high",
            "deadline": None,
            "est_minutes": 90,
            "status": "open",
        }
    ],
    "analyzer_summary": None,
    "last_plan": None,
}
FOOTBALL = {"op": "schedule", "title": "Futbol", "minutes": 120, "reason": "Axşam futbol."}


def run(message, ops, events=(), week_start="2026-12-14", now="2026-12-14T11:00:00+04:00"):
    raw = copy.deepcopy(NEW_USER)
    raw.update(message=message, now=now)
    raw["calendar"] = {"week_start": week_start, "events": list(events)}
    req = MessageRequest.model_validate(raw)
    plan, errors = to_plan(
        LLMPlan.model_validate({"reply": "ok", "operations": ops}), build_context(req), req
    )
    if plan is not None:
        errors = validate(plan, req)
    return plan, errors


def hhmm(plan):
    return [f"{op.start:%a %d %H:%M}-{op.end:%H:%M}" for op in plan.operations]


def test_evening_football_goes_in_the_evening_although_work_ends_at_18():
    plan, errors = run(
        "Bu gün axşam 2 saatlıq futbola baxmaq istəyirəm",
        [{**FOOTBALL, "day": "2026-12-14", "part": "evening", "keep_part": True}],
    )
    assert errors == [] and hhmm(plan) == ["Mon 14 18:00-20:00"]  # was: the afternoon, or "evening is full"


def test_second_evening_event_goes_after_the_first():
    football = {
        "id": "11111111-1111-4111-8111-111111111111",
        "title": "Futbol",
        "start": "2026-12-14T18:00:00+04:00",
        "end": "2026-12-14T20:00:00+04:00",
        "is_fixed": False,
    }
    plan, errors = run(
        "Bu axşam dostlarla 1 saatlıq görüş əlavə et",
        [
            {
                "op": "schedule",
                "title": "Görüş",
                "minutes": 60,
                "day": "2026-12-14",
                "part": "evening",
                "reason": "r",
            }
        ],
        events=[football],
    )
    assert errors == [] and hhmm(plan) == ["Mon 14 20:10-21:10"]  # after the football + 10 min break


def test_recreated_after_delete_uses_the_evening_again():
    # the backend really deletes events, so the calendar is empty again: the evening must be free
    plan, errors = run("Axşam futbol, 2 saat", [{**FOOTBALL, "day": "2026-12-14", "part": "evening"}])
    assert errors == [] and hhmm(plan) == ["Mon 14 18:00-20:00"]


def test_named_date_is_used_when_the_model_gives_no_timing():
    plan, errors = run("15 dekabr axşam futbola baxacağam, 2 saat", [FOOTBALL])
    assert errors == [] and hhmm(plan) == ["Tue 15 18:00-20:00"]


@pytest.mark.parametrize(
    "message", ["dekabrın 17-də axşam futbol", "17.12 axşam futbol", "Cümə axşamı axşam futbol"]
)
def test_named_day_keeps_its_day(message):
    # the model picked another day without keep_day; the user's day must not be traded away when it is full
    busy = {
        "id": "22222222-2222-4222-8222-222222222222",
        "title": "Party",
        "start": "2026-12-17T18:00:00+04:00",
        "end": "2026-12-17T23:00:00+04:00",
        "is_fixed": True,
    }
    plan, errors = run(message, [{**FOOTBALL, "day": "2026-12-17", "part": "evening"}], events=[busy])
    assert plan is None and errors[0].startswith("No free 120 min for 'Futbol' on Thu 17 Dec in the evening.")


def test_tomorrow_is_plannable_on_sunday_with_a_rolling_week():
    # the backend now sends the 7 days from today; on Sunday, Monday is inside the window
    plan, errors = run(
        "Sabah axşam futbol",
        [{**FOOTBALL, "day": "2026-12-14", "part": "evening"}],
        week_start="2026-12-13",
        now="2026-12-13T20:00:00+04:00",
    )
    assert errors == [] and hhmm(plan) == ["Mon 14 18:00-20:00"]


def test_tasks_still_respect_work_hours_when_the_user_names_no_time():
    plan, errors = run(
        "Reading-i bu gün planla",
        [{"op": "schedule", "task": "T1", "day": "2026-12-14", "part": "evening", "reason": "r"}],
    )
    # the model guessed "evening" for a task; work hours end at 18:00, so code keeps it inside them
    assert errors == [] and plan.operations[0].end.hour <= 18


@pytest.mark.parametrize(
    ("message", "outside", "full"),
    [
        ("Plan my reading today", "only had time outside your work hours", "was full"),
        ("Reading-i bu gün planla", "yalnız iş saatlarından kənarda boş idi", "dolu idi"),
    ],
)
def test_reason_says_outside_work_hours_not_full(message, outside, full):
    # live: "evening is full, so I used the morning" while the evening was empty, only outside work hours
    plan, _ = run(
        message,
        [{"op": "schedule", "task": "T1", "day": "2026-12-14", "part": "evening", "reason": "Focus."}],
    )
    reason = plan.operations[0].reason
    assert outside in reason and full not in reason
    assert relaxed(plan)  # the model's reply is replaced, in any language


def test_no_room_is_explained_in_the_users_language():
    # live: an Azerbaijani message got "No free 120 min for 'Football'..." back in English
    busy = {
        "id": "22222222-2222-4222-8222-222222222222",
        "title": "Party",
        "start": "2026-12-15T17:00:00+04:00",
        "end": "2026-12-15T23:00:00+04:00",
        "is_fixed": True,
    }
    _, errors = run(
        "Sabah axşam 2 saat futbol", [{**FOOTBALL, "day": "2026-12-15", "part": "evening"}], events=[busy]
    )
    assert errors[0].startswith("No free 120 min")  # the repair round still gets English
    assert explain_failure(errors, detect("Sabah axşam 2 saat futbol")) == (
        "'Futbol' üçün 15 dekabr (çərşənbə axşamı) axşam 120 dəqiqəlik boş vaxt tapmadım. "
        "O gün boş vaxt: 07:00-16:50. Bir az vaxt boşalda və ya başqa gün seçə bilərsən?"
    )


@pytest.mark.parametrize(
    ("message", "model_day", "expected"),
    [
        ("15 dekabr axşam 2 saat futbola baxmaq istəyirəm", "2026-12-19", "Tue 15 18:00-20:00"),
        ("Cümə axşamı axşam 2 saat futbol", "2026-12-18", "Thu 17 18:00-20:00"),  # Thursday, not Friday
        ("Cümə günü axşam 2 saat futbol", "2026-12-17", "Fri 18 18:00-20:00"),
    ],
)
def test_the_day_the_user_named_wins_over_the_models_day(message, model_day, expected):
    # live: the model put "15 dekabr" on Sat 19 and "Cümə axşamı" on Friday
    plan, errors = run(message, [{**FOOTBALL, "day": model_day, "part": "evening"}])
    assert errors == [] and hhmm(plan) == [expected]


def test_a_named_day_does_not_pull_task_blocks_onto_it():
    # "exam on Friday": the day belongs to the exam; the study block keeps the day the model chose
    plan, errors = run(
        "Cümə imtahanım var, reading-i planla",
        [{"op": "schedule", "task": "T1", "day": "2026-12-16", "part": "morning", "reason": "r"}],
    )
    assert errors == [] and hhmm(plan)[0].startswith("Wed 16")


def test_the_time_the_user_wrote_wins_when_the_model_leaves_it_out():
    # live: "17.12 saat 19:30-da 2 saat kino" was placed at 19:10 (first free time after an 18:00 workout)
    gym = {
        "id": "22222222-2222-4222-8222-222222222222",
        "title": "İdman",
        "start": "2026-12-17T18:00:00+04:00",
        "end": "2026-12-17T19:00:00+04:00",
        "is_fixed": False,
    }
    kino = {**FOOTBALL, "title": "Kino", "day": "2026-12-17", "part": "evening"}
    plan, errors = run("17.12 saat 19:30-da 2 saat kino", [kino], events=[gym])
    assert errors == [] and hhmm(plan) == ["Thu 17 19:30-21:30"]


def test_a_new_block_without_a_title_is_sent_back_for_one():
    # live: "kino" showed up as "New block"; the first attempt asks the model for a title
    raw = copy.deepcopy(NEW_USER)
    raw["message"] = "17.12 saat 19:30-da 2 saat kino"
    req = MessageRequest.model_validate(raw)
    untitled = LLMPlan.model_validate(
        {"reply": "ok", "operations": [{"op": "schedule", "minutes": 120, "reason": "r"}]}
    )
    _, errors = to_plan(untitled, build_context(req), req, need_titles=True)
    assert errors and "title" in errors[0]
    plan, errors = to_plan(untitled, build_context(req), req)  # after the repair round: a plain name
    assert errors == [] and plan.operations[0].title == "Yeni blok"
