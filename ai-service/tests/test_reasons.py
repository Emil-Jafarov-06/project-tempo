from app.reasons import reason_code, reason_codes


def test_known_messages_map_to_codes():
    assert reason_code("'Gym' is a fixed event and must not be moved.") == "fixed_event"
    assert (
        reason_code("'Reading' at Fri 27 Nov 09:00-10:00 is outside work hours (09:00-22:00).")
        == "outside_hours"
    )
    assert reason_code("'A' at Fri 09:00-10:00 overlaps 'B' at Fri 09:30-10:30.") == "overlap"
    assert (
        reason_code("'A' at Fri 09:00-10:00 leaves less than 10 min after 'B' at Fri 08:00-09:00.")
        == "break_too_short"
    )
    assert reason_code("The previous answer was not valid JSON for the plan format.") == "bad_json"


def test_unknown_message_is_other_and_user_text_never_leaks():
    assert reason_code("something new with SECRET title") == "other"
    assert "SECRET" not in str(reason_codes(["something new with SECRET title"]))


def test_codes_are_distinct_and_sorted():
    msgs = ["'A' is in the past.", "'B' is in the past.", "'C' crosses midnight."]
    assert reason_codes(msgs) == ["crosses_midnight", "past"]