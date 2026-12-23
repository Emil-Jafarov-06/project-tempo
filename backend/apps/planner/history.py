"""Reversible action history recording & atomic undo helpers (FR-06)."""

from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.exceptions import ValidationError

from apps.planner.models import ActionLog, CalendarEvent, Task


def snapshot_event(ev: CalendarEvent) -> dict:
    return {
        "id": str(ev.id),
        "task_id": str(ev.task_id) if ev.task_id else None,
        "title": ev.title,
        "start": ev.start.isoformat(),
        "end": ev.end.isoformat(),
        "is_fixed": ev.is_fixed,
        "source": ev.source,
        "recurrence": ev.recurrence,
        "recurrence_until": ev.recurrence_until.isoformat() if ev.recurrence_until else None,
    }


def _restore_event_snapshot(user, snap: dict) -> None:
    task = None
    if snap.get("task_id"):
        task = Task.objects.filter(id=snap["task_id"], user=user).first()
    start = parse_datetime(snap["start"])
    end = parse_datetime(snap["end"])
    until = parse_date(snap["recurrence_until"]) if snap.get("recurrence_until") else None
    CalendarEvent.objects.update_or_create(
        id=snap["id"],
        defaults={
            "user": user,
            "task": task,
            "title": snap["title"],
            "start": start,
            "end": end,
            "is_fixed": bool(snap.get("is_fixed", False)),
            "source": snap.get("source") or CalendarEvent.Source.MANUAL,
            "recurrence": snap.get("recurrence") or CalendarEvent.Recurrence.NONE,
            "recurrence_until": until,
        },
    )


def revert_action_log(user, action: ActionLog) -> ActionLog:
    """Atomically revert an ActionLog entry for `user`."""
    if action.reverted_at is not None:
        raise ValidationError({"detail": "This action has already been reverted."})

    payload = action.revert_payload or {}

    with transaction.atomic():
        if action.action_type == ActionLog.ActionType.EVENT_CREATED:
            event_id = payload.get("event_id")
            if event_id:
                CalendarEvent.objects.filter(id=event_id, user=user).delete()

        elif action.action_type == ActionLog.ActionType.EVENT_UPDATED:
            before = payload.get("before")
            if before:
                _restore_event_snapshot(user, before)

        elif action.action_type == ActionLog.ActionType.EVENT_DELETED:
            before = payload.get("before")
            if before:
                _restore_event_snapshot(user, before)

        elif action.action_type == ActionLog.ActionType.PLAN_APPLIED:
            # Undo in reverse order of application
            steps = list(payload.get("undo_steps") or [])
            for step in reversed(steps):
                kind = step.get("kind")
                if kind == "delete_created":
                    CalendarEvent.objects.filter(id=step["event_id"], user=user).delete()
                elif kind == "restore_event" and step.get("before"):
                    _restore_event_snapshot(user, step["before"])

        action.reverted_at = timezone.now()
        action.save(update_fields=["reverted_at"])

    return action
