"""Structured logging: JSON shape, request_id on every line, allowlist, request ID validation."""

import json
import logging

from app.logging_setup import (
    JsonFormatter,
    accept_request_id,
    fields,
    request_id_var,
    user_id_var,
)


def format_record(message="hello", extra=None, exc_info=None) -> dict:
    record = logging.LogRecord("ai.test", logging.INFO, __file__, 1, message, None, exc_info)
    for key, value in (extra or {}).items():
        setattr(record, key, value)
    return json.loads(JsonFormatter("ai-service").format(record))


def test_line_is_json_with_required_keys():
    doc = format_record("request.done")
    assert doc["message"] == "request.done"
    assert doc["level"] == "INFO"
    assert doc["service"] == "ai-service"
    assert doc["request_id"] == "-"
    assert doc["user_id"] == "-"
    assert doc["ts"].endswith("Z")


def test_request_and_user_id_come_from_context():
    t1, t2 = request_id_var.set("req-1"), user_id_var.set("user-1")
    try:
        doc = format_record()
    finally:
        request_id_var.reset(t1)
        user_id_var.reset(t2)
    assert (doc["request_id"], doc["user_id"]) == ("req-1", "user-1")


def test_allowed_fields_are_kept_and_unknown_fields_are_dropped():
    doc = format_record(extra=fields(status=200, duration_ms=12, message_text="SECRET", prompt="SECRET"))
    assert doc["status"] == 200
    assert doc["duration_ms"] == 12
    assert "SECRET" not in json.dumps(doc)


def test_exception_logs_only_the_type():
    try:
        raise ValueError("user typed SECRET here")
    except ValueError:
        import sys

        doc = format_record(exc_info=sys.exc_info())
    assert doc["error_type"] == "ValueError"
    assert "SECRET" not in json.dumps(doc)


def test_plain_request_ids_are_kept():
    assert accept_request_id("abc123") == "abc123"
    assert accept_request_id("demo-1") == "demo-1"
    assert accept_request_id("a3e1c2d4-0b7f-4c1e-9d55-1f2a3b4c5d6e") == "a3e1c2d4-0b7f-4c1e-9d55-1f2a3b4c5d6e"


def test_bad_request_ids_are_replaced():
    for bad in (None, "", "has space", "line\nbreak", "x" * 65, '{"forged": true}'):
        new = accept_request_id(bad)
        assert new != bad
<<<<<<< HEAD
        assert len(new) == 32  # uuid4 hex
=======
        assert len(new) == 32  # uuid4 hex
>>>>>>> main
