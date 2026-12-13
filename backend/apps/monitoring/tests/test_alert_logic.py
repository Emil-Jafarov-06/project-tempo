"""The alert state machine: fire once, stay quiet during the cooldown, remind after 15 minutes, resolve."""

from datetime import datetime, timedelta

from apps.monitoring.alerts.logic import format_message, next_action

T0 = datetime(2026, 12, 7, 10, 0)


def minutes(n):
    return T0 + timedelta(minutes=n)


class Store:
    """In-memory stand-in for one AlertState row, driven exactly like engine.run_once does."""

    def __init__(self):
        self.state, self.last_sent = "ok", None
        self.sent = []

    def step(self, firing, now):
        action = next_action(firing, self.state, self.last_sent, now)
        if action == "fire":
            self.state, self.last_sent = "firing", None
        if action in ("fire", "remind"):
            self.last_sent = now
        if action == "resolve":
            self.state = "ok"
        if action:
            self.sent.append(format_message("ALERT", action, "AI failure rate is 50%."))
        return action


def test_full_lifecycle():
    s = Store()
    actions = [s.step(True, minutes(m)) for m in (0, 1, 5, 14, 15, 16, 29, 30)]
    assert actions == ["fire", None, None, None, "remind", None, None, "remind"]
    assert s.step(False, minutes(31)) == "resolve"
    assert s.step(False, minutes(32)) is None  # resolved is sent once
    assert s.sent[0] == "[ALERT] AI failure rate is 50%."
    assert s.sent[1] == "[ALERT] (still firing) AI failure rate is 50%."
    assert s.sent[-1] == "[RESOLVED] AI failure rate is 50%."


def test_a_healthy_rule_says_nothing():
    s = Store()
    assert [s.step(False, minutes(m)) for m in range(5)] == [None] * 5


def test_it_can_fire_again_after_resolving():
    s = Store()
    s.step(True, minutes(0))
    s.step(False, minutes(1))
    assert s.step(True, minutes(2)) == "fire"  # a new incident is not held back by the old cooldown


def test_exactly_15_minutes_counts_as_due():
    assert next_action(True, "firing", minutes(0), minutes(15)) == "remind"
    assert next_action(True, "firing", minutes(0), minutes(14)) is None


def test_firing_state_with_no_send_time_sends_again():
    assert next_action(True, "firing", None, minutes(0)) == "remind"
