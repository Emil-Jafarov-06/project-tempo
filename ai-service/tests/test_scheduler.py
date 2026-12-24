"""SlotFinder: exact placement in code.

Calendar in base_request.json (Asia/Baku, now = Wed 25 Nov 14:00, work hours 09:00-22:00, break 10 min):
  Tue 24 Nov 19:00-20:30  Reading (past)
  Thu 26 Nov 10:00-11:30  Algorithms lecture (FIXED)
"""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from app.scheduler import Slot, SlotFinder, _round_up
from app.schemas import MessageRequest

BAKU = ZoneInfo("Asia/Baku")
LECTURE = "11111111-1111-4111-8111-111111111111"
WED, THU, FRI, SUN = date(2026, 11, 25), date(2026, 11, 26), date(2026, 11, 27), date(2026, 11, 29)


@pytest.fixture
def finder(base_request) -> SlotFinder:
    return SlotFinder(MessageRequest.model_validate(base_request))


def at(day: date, hm: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(hm), BAKU)


def hhmm(slot: Slot) -> str:
    return f"{slot.start:%a %H:%M}-{slot.end:%H:%M}"


def test_no_day_means_earliest_time_from_now(finder):
    assert hhmm(finder.find(60)) == "Wed 14:00-15:00"


def test_short_block_fits_before_a_fixed_event(finder):
    # Thu: 09:00-09:50 is free (lecture at 10:00 minus the 10 min break)
    assert hhmm(finder.find(45, day=THU, part="morning")) == "Thu 09:00-09:45"


def test_block_never_starts_where_free_time_ends(finder):
    # 60 min fits neither 09:00-09:50 nor 11:40-12:00, so there is no Thursday-morning slot
    assert finder.find(60, day=THU, part="morning") is None
    # on any part of Thursday it goes right after the lecture and its break
    assert hhmm(finder.find(60, day=THU)) == "Thu 11:40-12:40"


def test_evening_part(finder):
    assert hhmm(finder.find(60, day=FRI, part="evening")) == "Fri 18:00-19:00"  # evening starts at 18:00


def test_reserved_blocks_are_respected_with_break(finder):
    first = finder.find(90, day=FRI, part="morning")
    finder.reserve("essay", first)
    second = finder.find(60, day=FRI, part="morning")
    assert hhmm(first) == "Fri 09:00-10:30"
    assert hhmm(second) == "Fri 10:40-11:40"  # never on top of the first block


def test_exact_time(finder):
    assert hhmm(finder.find(60, day=FRI, at=time(18, 0))) == "Fri 18:00-19:00"
    assert finder.find(60, day=THU, at=time(10, 0)) is None  # lecture is there


def test_deadline(finder):
    deadline = at(WED, "15:00")
    assert finder.find(180, deadline=deadline) is None
    assert hhmm(finder.find(60, deadline=deadline)) == "Wed 14:00-15:00"


def test_released_event_frees_its_time(finder):
    from uuid import UUID

    assert finder.find(60, day=THU, at=time(10, 0)) is None
    finder.release(UUID(LECTURE))
    assert hhmm(finder.find(60, day=THU, at=time(10, 0))) == "Thu 10:00-11:00"


def test_days_outside_the_week_or_in_the_past_have_nothing(finder):
    assert finder.find(60, day=date(2026, 11, 24)) is None  # yesterday
    assert finder.find(60, day=date(2026, 12, 1)) is None  # next week: calendar unknown


def test_free_time_text(finder):
    # the waking day (07:00-23:00), not work hours: the user may ask for times outside them
    assert finder.free_time(THU) == "07:00-09:50, 11:40-23:00"
    assert finder.free_time(WED) == "14:00-23:00"


def test_round_up():
    assert f"{_round_up(datetime(2026, 1, 1, 14, 0, tzinfo=BAKU)):%H:%M}" == "14:00"
    assert f"{_round_up(datetime(2026, 1, 1, 14, 7, tzinfo=BAKU)):%H:%M}" == "14:10"
    assert f"{_round_up(datetime(2026, 1, 1, 14, 5, 30, tzinfo=BAKU)):%H:%M}" == "14:10"


def test_free_minutes_until_a_deadline(base_request):
    finder = SlotFinder(MessageRequest.model_validate(base_request))
    noon = datetime(2026, 11, 26, 12, 0, tzinfo=ZoneInfo("Asia/Baku"))
    assert finder.free_minutes(noon) == 480 + 50 + 20  # Wed 14-22, Thu 09:00-09:50 and 11:40-12:00
