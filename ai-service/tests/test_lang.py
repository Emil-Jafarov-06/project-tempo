from datetime import date

import pytest

from app.lang import day_and_part, detect, where


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Plan my week, I have an exam on Friday", "en"),  # "i" in Friday is not the Azerbaijani "ı"
        ("Move my reading to Friday morning", "en"),
        ("Bu gün axşam 2 saat futbol", "az"),
        ("sabah axsam futbol", "az"),  # typed without Azerbaijani letters
        ("İdmanı cüməyə keçir", "az"),
        ("Хочу читать полчаса", "ru"),
    ],
)
def test_detect(message, expected):
    assert detect(message) == expected


def test_where_and_day_and_part():
    tue = date(2026, 12, 15)
    assert where(tue, "evening", None, "en") == "on Tue 15 Dec in the evening"
    assert where(tue, "evening", None, "az") == "15 dekabr (çərşənbə axşamı) axşam"
    assert where(tue, "any", "19:00", "ru") == "во вторник, 15 декабря в 19:00"
    assert where(None, "any", None, "az") == "bu həftə"
    assert day_and_part(tue, "evening", "en") == "Tuesday evening"
    assert day_and_part(tue, "morning", "az") == "Çərşənbə axşamı səhər"
