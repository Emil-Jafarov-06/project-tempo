"""The alert state machine, with no database and no Django, so it is easy to test.

For one alert (a rule, plus an account for per-account rules) each minute:
  firing and not firing before          -> "fire"    send [ALERT]/[WARNING] now
  still firing, 15 minutes since a send -> "remind"  send again, marked "(still firing)"
  still firing, inside the cooldown     -> None      say nothing (deduplication)
  no longer firing, was firing          -> "resolve" send [RESOLVED]
"""

from datetime import timedelta

COOLDOWN = timedelta(minutes=15)


def next_action(firing: bool, state: str, last_sent_at, now, cooldown=COOLDOWN):
    if firing:
        if state != "firing":
            return "fire"
        if last_sent_at is None or now - last_sent_at >= cooldown:
            return "remind"
        return None
    return "resolve" if state == "firing" else None


def format_message(severity: str, action: str, message: str) -> str:
    if action == "resolve":
        return f"[RESOLVED] {message}"
    if action == "remind":
        return f"[{severity}] (still firing) {message}"
    return f"[{severity}] {message}"
