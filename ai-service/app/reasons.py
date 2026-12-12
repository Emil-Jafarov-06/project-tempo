"""Turn validation error messages into short reason codes for monitoring.

Validator messages contain user text (task titles), so they are never stored or
sent anywhere. Only the code from this fixed list leaves the process.
"""

# (text that appears in the message, code). The first match wins.
_PATTERNS = [
    ("not valid JSON", "bad_json"),
    ("does not exist", "unknown_reference"),
    ("fixed event", "fixed_event"),
    ("changed more than once", "duplicate_operation"),
    ("ends before it starts", "bad_time"),
    ("is in the past", "past"),
    ("crosses midnight", "crosses_midnight"),
    ("outside work hours", "outside_hours"),
    ("after its deadline", "deadline"),
    ("overlaps", "overlap"),
    ("leaves less than", "break_too_short"),
]


def reason_code(message: str) -> str:
    for text, code in _PATTERNS:
        if text in message:
            return code
    return "other"


def reason_codes(messages) -> list[str]:
    """Distinct codes, in a stable order."""
    return sorted({reason_code(m) for m in messages})
