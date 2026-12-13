"""The Sentry scrubber must remove user text from every part of an event."""

import json

from app import sentry_setup
from app.sentry_setup import scrub_event


def canary_event() -> dict:
    return {
        "request": {
            "url": "http://ai/v1/messages",
            "method": "POST",
            "data": {"message": "CANARY my therapist appointment"},
            "cookies": {"sessionid": "CANARY"},
            "query_string": "q=CANARY",
            "headers": {"X-Internal-Token": "CANARY", "Cookie": "CANARY", "X-Request-ID": "req-1"},
        },
        "user": {"id": "u-1", "email": "CANARY@example.com", "ip_address": "1.2.3.4"},
        "extra": {"prompt": "CANARY", "attempt": 2},
        "exception": {
            "values": [
                {
                    "type": "ValidationError",
                    "value": "input was CANARY",
                    "stacktrace": {"frames": [{"function": "f", "vars": {"message": "CANARY"}}]},
                }
            ]
        },
        "breadcrumbs": {"values": [{"message": "CANARY"}]},
    }


def test_no_user_text_survives():
    cleaned = scrub_event(canary_event())
    assert "CANARY" not in json.dumps(cleaned)
    assert "1.2.3.4" not in json.dumps(cleaned)


def test_useful_debugging_context_is_kept():
    cleaned = scrub_event(canary_event())
    assert cleaned["request"]["method"] == "POST"
    assert cleaned["request"]["headers"]["X-Request-ID"] == "req-1"
    assert cleaned["user"] == {"id": "u-1"}
    assert cleaned["extra"]["attempt"] == 2
    assert cleaned["exception"]["values"][0]["type"] == "ValidationError"
    assert cleaned["exception"]["values"][0]["stacktrace"]["frames"][0]["function"] == "f"


def test_infrastructure_error_messages_are_kept():
    event = {"exception": {"values": [{"type": "ConnectError", "value": "connection refused"}]}}
    assert scrub_event(event)["exception"]["values"][0]["value"] == "connection refused"


def test_event_without_optional_parts_does_not_crash():
    assert scrub_event({"message": "hello"}) == {"message": "hello"}


def test_init_does_nothing_without_a_dsn():
    assert sentry_setup.init("", "dev") is False
