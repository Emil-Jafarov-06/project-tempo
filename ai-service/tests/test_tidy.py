"""Text the model wrote before code chose the times must not contradict those times (live cases)."""

from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from app.schemas import CreateOp, Plan
from app.tidy import reason, reply

BAKU = ZoneInfo("Asia/Baku")
GYM = CreateOp(
    task_id=None,
    title="İdman",
    start=datetime(2026, 12, 17, 18, 0, tzinfo=BAKU),  # Thursday
    end=datetime(2026, 12, 17, 19, 0, tzinfo=BAKU),
    reason="r",
)
PLAN = Plan(operations=[GYM])


def test_bracketed_dates_are_dropped_from_reasons():
    text = "Axşam idman etmək istədin, ona görə bu günün (20 dekabr) axşamına qoydum."
    assert reason(text, GYM, "az") == "Axşam idman etmək istədin, ona görə bu günün axşamına qoydum."


def test_a_reason_naming_another_day_is_replaced():
    assert reason("Friday evenings suit a workout.", GYM, "en") == "As you asked."
    assert reason("Cümə axşamı axşam idman istədin.", GYM, "az") == "Cümə axşamı axşam idman istədin."


def test_a_reply_naming_another_day_or_time_becomes_a_summary():
    wrong = "Cümə axşamı (20 dekabr) üçün 1 saatlıq idman bloğunu təyin etdim."
    assert reply(wrong, PLAN, {}, "az") == "Hazırdır: İdman — 17 dekabr (cümə axşamı), 18:00–19:00."
    assert reply("Added a workout at 20:10.", PLAN, {}, "en") == "Done: İdman — Thu 17 Dec, 18:00–19:00."


def test_a_single_block_always_gets_the_exact_summary():
    # live: "Səhər saat 19:30-da kino" ("in the morning at 19:30") passed every day and time check
    text = "Səhər saat 18:00-da idman əlavə etdim."
    assert reply(text, PLAN, {}, "az") == "Hazırdır: İdman — 17 dekabr (cümə axşamı), 18:00–19:00."


def test_a_longer_plan_keeps_a_reply_that_agrees_with_it():
    later = GYM.model_copy(update={"title": "Kino", "start": GYM.end, "end": GYM.end.replace(hour=21)})
    plan = Plan(operations=[GYM, later])
    assert reply("Cümə axşamı idman və kino əlavə etdim.", plan, {}, "az").startswith("Cümə axşamı")
    assert reply("Workout at 18:00, then the film.", plan, {}, "en") == "Workout at 18:00, then the film."


def test_reasons_about_the_user_or_with_prompt_words_are_replaced():
    assert reason("İstifadəçi axşam idman istəyir.", GYM, "az") == "İstədiyin kimi."
    assert reason("Bu blok üçün 'evening' hissəsi seçilir.", GYM, "az") == "İstədiyin kimi."
    assert reason("Evenings suit a workout.", GYM, "en") == "Evenings suit a workout."


def test_moves_and_deletes_are_summarised_with_event_titles():
    from app.schemas import DeleteOp, MoveOp

    event = UUID("22222222-2222-4222-8222-222222222222")
    move = MoveOp(event_id=event, start=GYM.start, end=GYM.end, reason="r")
    plan = Plan(operations=[move, DeleteOp(event_id=event, reason="r")])
    assert reply("Moved it to Monday.", plan, {event: "Gym"}, "en") == (
        "Done: Gym → Thu 17 Dec, 18:00–19:00; Gym removed."
    )


def test_today_or_tomorrow_must_match_the_plan():
    # live: a block on Friday, planned on Thursday, was "bu gün" (today) in the reason
    wednesday = datetime(2026, 12, 16).date()
    assert reason("Bu gün səhər fokuslanırsan.", GYM, "az", wednesday) == "İstədiyin kimi."
    assert reason("Tomorrow evening is free.", GYM, "en", wednesday) == "Tomorrow evening is free."


def test_a_task_block_gets_a_plain_reason_not_as_you_asked():
    # live: "plan my open tasks" gave blocks the reason "As you asked."
    block = GYM.model_copy(update={"task_id": UUID("33333333-3333-4333-8333-333333333333")})
    assert reason("Friday is quiet.", block, "en") == "Planned in your free time."


def test_a_reply_naming_days_for_blocks_on_several_days_becomes_a_summary():
    # live: "the presentation for tomorrow and Saturday": both days were in the plan, neither was its
    later = GYM.model_copy(
        update={"title": "Kino", "start": GYM.start.replace(day=19), "end": GYM.end.replace(day=19)}
    )
    plan = Plan(operations=[GYM, later])
    text = "Workout on Thursday and the film on Saturday."  # true, but which is which can't be checked
    assert reply(text, plan, {}, "en").startswith("Done: İdman — Thu 17 Dec")
    assert reply("Both are in your free evenings.", plan, {}, "en") == "Both are in your free evenings."


def test_a_reason_naming_another_part_of_the_day_is_replaced():
    # live: "...for tomorrow morning" on a block at 12:10
    assert reason("Fits your morning focus.", GYM, "en") == "As you asked."
    assert reason("Evenings suit a workout.", GYM, "en") == "Evenings suit a workout."
