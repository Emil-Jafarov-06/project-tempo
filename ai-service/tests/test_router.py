import asyncio
from datetime import date

import pytest

from app.context import build_router_context
from app.router import SYSTEM_PROMPT, RouterOutput, route, to_result
from app.schemas import MessageRequest
from tests.fakes import ScriptedLLM

READING_TASK = "33333333-3333-4333-8333-333333333333"


@pytest.fixture
def ctx(base_request):
    return build_router_context(MessageRequest.model_validate(base_request))


def output(**fields) -> RouterOutput:
    return RouterOutput.model_validate({"intents": ["chitchat"], "events": [], "facts": [], **fields})


def event(**fields) -> dict:
    return {"task": "T1", "task_words": "my reading", "outcome": "missed", "date": "2026-11-24", **fields}


def fact(**fields) -> dict:
    return {
        "text": "Feels too tired to study after the gym",
        "type": "habit",
        "importance": "medium",
        **fields,
    }


# ------------------------------------------------------------------ context


def test_context_has_date_table_and_task_labels(ctx):
    assert "Tue 24 Nov = 2026-11-24 (yesterday)" in ctx.text
    assert "Fri 27 Nov = 2026-11-27" in ctx.text
    assert "T1  Reading - Chapter 4 (open)" in ctx.text
    assert "user: Hi" in ctx.text
    assert str(ctx.task_ids["T1"]) == READING_TASK


def test_context_includes_last_plan_reasons(base_request):
    base_request["last_plan"] = {
        "plan_id": "55555555-5555-4555-8555-555555555555",
        "operations": [
            {
                "op": "move",
                "event_id": "22222222-2222-4222-8222-222222222222",
                "start": "2026-11-27T07:00:00+04:00",
                "end": "2026-11-27T08:30:00+04:00",
                "reason": "Mornings are your best time.",
            }
        ],
    }
    text = build_router_context(MessageRequest.model_validate(base_request)).text
    assert "- move Reading - Chapter 4 Fri 27 Nov 07:00: Mornings are your best time." in text
    assert "- Thu 26 Nov 10:00-11:30 Algorithms lecture (fixed)" in text  # the calendar, for "why" questions


# ------------------------------------------------------------------ conversion


@pytest.mark.parametrize(
    "message",
    [
        "Axşamlar futbola baxmağı xoşlayıram, 2 saatlıq",
        "I like watching football in the evenings, 2 hours",
        "Hər gün yarım saat kitab oxumaq istəyirəm",
        "Хочу читать полчаса каждый день",
    ],
)
def test_wanting_time_for_something_is_a_request(ctx, message):
    # Live: the model called this chitchat and replied "I'll set aside 2 hours" without planning anything.
    result = to_result(output(reply="I'll set aside 2 hours."), ctx, message)
    assert result.intents == ["schedule_change"]
    assert result.reply is None


@pytest.mark.parametrize(
    "message",
    ["I have football every Tuesday", "I like it", "Bu gün 2 saat oxudum, xoşladım", "я часто устаю"],
)
def test_statements_without_a_wish_for_time_stay_chitchat(ctx, message):
    assert to_result(output(), ctx, message).intents == ["chitchat"]


def test_a_report_with_a_duration_is_not_turned_into_a_request(ctx):
    result = to_result(
        output(intents=["reflection"], events=[event()]), ctx, "I wanted 2 hours but missed it"
    )
    assert "schedule_change" not in result.intents


def test_event_label_becomes_task_id(ctx):
    result = to_result(output(intents=["reflection"], events=[event()]), ctx)
    [e] = result.events
    assert str(e.task_id) == READING_TASK and e.date == date(2026, 11, 24) and e.outcome == "missed"


def test_unknown_task_label_keeps_event_without_task(ctx):
    [e] = to_result(output(events=[event(task="T9", task_words="piano")]), ctx).events
    assert e.task_id is None and e.task_ref == "piano"


def test_future_or_unreadable_event_dates_are_dropped(ctx):
    events = [event(date="2026-11-27"), event(date="last Tuesday")]
    assert to_result(output(events=events), ctx).events == []


def test_events_imply_reflection(ctx):
    assert "reflection" in to_result(output(intents=["chitchat"], events=[event()]), ctx).intents


def test_fact_with_expiry_lasts_until_end_of_that_day(ctx):
    [f] = to_result(output(facts=[fact(text="Is sick this week", expires="2026-11-29")]), ctx).facts
    assert f.expires_at.isoformat().startswith("2026-11-29T23:59:59")


def test_fact_with_bad_expiry_is_kept_without_expiry(ctx):
    [f] = to_result(output(facts=[fact(expires="soon")]), ctx).facts
    assert f.expires_at is None


def test_reply_is_left_to_the_planner_for_schedule_changes(ctx):
    assert to_result(output(intents=["schedule_change"], reply="Sure!"), ctx).reply is None


def test_empty_or_duplicate_intents_are_cleaned(ctx):
    assert to_result(output(intents=[]), ctx).intents == ["chitchat"]
    assert to_result(output(intents=["question", "question"], reply="x"), ctx).intents == ["question"]


def test_route_sends_prompt_context_and_message(ctx):
    llm = ScriptedLLM({"intents": ["chitchat"], "events": [], "facts": [], "reply": "Hi!"})
    asyncio.run(route(llm, ctx, "hello"))
    [messages] = llm.calls
    assert messages[0]["content"] == SYSTEM_PROMPT
    assert messages[1]["content"].endswith('Latest user message: hello\nWrite "reply" in English.')


def test_missing_label_is_matched_by_title_words(ctx):
    # live test: "I skipped the reading yesterday" came back with task_words "reading" and no label
    [e] = to_result(output(events=[event(task=None, task_words="the reading")]), ctx).events
    assert str(e.task_id) == "33333333-3333-4333-8333-333333333333"


def test_title_match_must_be_unambiguous(base_request):
    base_request["tasks"].append(
        {
            **base_request["tasks"][0],
            "id": "55555555-5555-4555-8555-555555555555",
            "title": "Reading - Chapter 5",
        }
    )
    ctx = build_router_context(MessageRequest.model_validate(base_request))
    [e] = to_result(output(events=[event(task=None, task_words="reading")]), ctx).events
    assert e.task_id is None  # two readings: don't guess


def test_dated_fact_without_expiry_is_dropped(ctx):
    made_up = fact(text="Has gym on Wed 26 Nov", type="constraint", importance="high")
    kept = fact(text="Has an exam on 27 Nov", type="constraint", importance="high", expires="2026-11-27")
    lasting = fact()
    result = to_result(output(facts=[made_up, kept, lasting]), ctx)
    assert [f.text for f in result.facts] == [
        "Has an exam on 27 Nov",
        "Feels too tired to study after the gym",
    ]


def test_a_reply_that_promises_calendar_changes_is_replaced(ctx):
    # live: a reflection got "...gələn planlarda dinləmə vaxtlarına yer ayırdım" (no plan was made)
    said = output(intents=["reflection"], reply="Afərin! Gələn planlarda dinləmə vaxtlarına yer ayırdım.")
    result = to_result(said, ctx, "Bu gün fizikanı bitirdim, amma çox yoruldum")
    assert result.reply == "Aydındır, növbəti planlarda bunu nəzərə alacağam."
    english = to_result(output(reply="Great, I've scheduled a rest block."), ctx, "Thanks")
    assert english.reply == "Got it, I'll keep that in mind for your next plans."


def test_a_reply_in_another_language_is_replaced(ctx):
    # live: "idmandan dərhal sonra dərs oxuya bilmirəm" got an English reply
    said = output(reply="Got it, no studying right after the gym.")
    result = to_result(said, ctx, "İdmandan dərhal sonra dərs oxuya bilmirəm")
    assert result.reply == "Aydındır, növbəti planlarda bunu nəzərə alacağam."
    kept = to_result(output(intents=["question"], reply="Bu, sənin seçdiyin vaxtdır."), ctx, "Niyə bazar?")
    assert kept.reply == "Bu, sənin seçdiyin vaxtdır."


def test_a_fact_about_one_coming_weekday_expires_that_day(ctx):
    # live: "dinner with my parents on Sunday at 19:00" was saved as a lasting constraint
    once = fact(text="Has dinner with parents on Sunday at 19:00", type="constraint", importance="high")
    weekly = fact(text="Plays football every Tuesday at 18:00", type="constraint", importance="high")
    first, second = to_result(output(facts=[once, weekly]), ctx).facts
    assert first.expires_at is not None and first.expires_at.date().isoformat() == "2026-11-29"  # Sunday
    assert second.expires_at is None
