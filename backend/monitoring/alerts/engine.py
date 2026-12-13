"""Alert Manager: evaluate every rule, send what is due. Runs as a Django-Q2 job every minute."""

import logging
from dataclasses import dataclass

import sentry_sdk
from django.db import connection
from django.utils import timezone

from monitoring.alerts.logic import format_message, next_action
from monitoring.logging_setup import fields
from monitoring.models import AlertEvent, AlertState, Heartbeat
from monitoring.telegram import notify

log = logging.getLogger("monitoring.alerts")
RULES = []  # (name, severity, function(now) -> list[Hit]), filled by monitoring.alerts.rules


@dataclass
class Hit:
    message: str  # counts and IDs only
    key: str = ""  # set for per-account rules so two accounts do not hide each other


def rule(name: str, severity: str):
    def decorator(function):
        RULES.append((name, severity, function))
        return function

    return decorator


def run_once(now=None, send=notify) -> None:
    """Evaluate all rules at time `now`. `send` is injectable so tests need no Telegram."""
    from monitoring.alerts import rules  # noqa: F401  (registers the rules)

    now = now or timezone.now()
    for name, severity, function in RULES:
        try:
            hits = {hit.key: hit for hit in function(now)}
        except Exception as exc:  # one broken rule must not silence the others
            log.error("alert.rule_failed", extra=fields(error_type=type(exc).__name__))
            sentry_sdk.capture_exception(exc)
            continue
        for key, hit in hits.items():
            state, _ = AlertState.objects.get_or_create(
                rule=name, key=key, defaults={"severity": severity}
            )
            action = next_action(True, state.state, state.last_sent_at, now)
            if action == "fire":
                state.state, state.first_fired_at, state.last_sent_at = "firing", now, None
            if action:
                via = send(format_message(severity, action, hit.message))
                AlertEvent.objects.create(
                    ts=now,
                    rule=name,
                    severity=severity,
                    kind="fired" if action == "fire" else "reminder",
                    message=hit.message,
                    via=via,
                )  # fmt: skip
                state.last_sent_at = now
            state.message = hit.message
            state.save()
        for state in AlertState.objects.filter(rule=name, state="firing").exclude(
            key__in=list(hits)
        ):
            state.state = "ok"
            state.save()
            via = send(format_message(severity, "resolve", state.message))
            AlertEvent.objects.create(
                ts=now,
                rule=name,
                severity=severity,
                kind="resolved",
                message=state.message,
                via=via,
            )  # fmt: skip
    Heartbeat.objects.update_or_create(
        component="alert_manager", defaults={"last_seen": timezone.now()}
    )


def run_with_lock() -> None:
    """Skip this minute if the previous run is still going (a second worker, or a slow Telegram)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(7001)")
        if not cursor.fetchone()[0]:
            return
        try:
            run_once()
        finally:
            cursor.execute("SELECT pg_try_advisory_unlock(7001)")
