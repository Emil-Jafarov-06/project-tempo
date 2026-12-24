"""Atomic applicator for AI-proposed Plan operations (FR-04, FR-18)."""

from datetime import datetime

from django.db import transaction
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import ValidationError

from apps.planner.history import snapshot_event
from apps.planner.models import ActionLog, CalendarEvent, Task


def _parse_aware(value: str, field_name: str) -> datetime:
    if not isinstance(value, str):
        raise ValidationError({field_name: "Must be an ISO-8601 datetime string."})
    dt = parse_datetime(value)
    if dt is None or dt.tzinfo is None:
        raise ValidationError({field_name: "Must be a timezone-aware ISO-8601 datetime."})
    return dt


def apply_plan_operations(user, operations: list[dict]) -> list[dict]:
    """Validate and apply a list of plan operations atomically for `user`.

    Returns the normalized list of applied operations (saved as `final_operations`)
    and records a reversible ActionLog entry so the user can undo the whole plan.
    """
    applied: list[dict] = []
    undo_steps: list[dict] = []

    with transaction.atomic():
        for idx, raw_op in enumerate(operations):
            if not isinstance(raw_op, dict):
                raise ValidationError({"operations": f"Operation #{idx + 1} must be an object."})

            op_type = raw_op.get("op")
            reason = str(raw_op.get("reason") or "")

            if op_type == "create":
                title = str(raw_op.get("title") or "").strip()
                if not title:
                    raise ValidationError(
                        {"operations": f"Operation #{idx + 1}: title is required."}
                    )
                start = _parse_aware(raw_op.get("start"), "start")
                end = _parse_aware(raw_op.get("end"), "end")
                if end <= start:
                    raise ValidationError(
                        {"operations": f"Operation #{idx + 1}: end must be after start."}
                    )

                task = None
                task_id = raw_op.get("task_id")
                if task_id:
                    task = Task.objects.filter(id=task_id, user=user).first()

                # "Football every Tuesday" comes back as one weekly event
                weekly = raw_op.get("recurrence") == CalendarEvent.Recurrence.WEEKLY
                created_ev = CalendarEvent.objects.create(
                    user=user,
                    task=task,
                    title=title,
                    start=start,
                    end=end,
                    is_fixed=False,
                    source=CalendarEvent.Source.AI,
                    recurrence=(
                        CalendarEvent.Recurrence.WEEKLY if weekly else CalendarEvent.Recurrence.NONE
                    ),
                )
                undo_steps.append({"kind": "delete_created", "event_id": str(created_ev.id)})
                applied.append(
                    {
                        "op": "create",
                        "task_id": str(task.id) if task else None,
                        "title": title,
                        "start": start.isoformat(),
                        "end": end.isoformat(),
                        "reason": reason,
                        "recurrence": created_ev.recurrence,
                    }
                )

            elif op_type in ("move", "resize"):
                event_id = raw_op.get("event_id")
                event = CalendarEvent.objects.filter(id=event_id, user=user).first()
                if event is None:
                    raise ValidationError(
                        {"operations": f"Operation #{idx + 1}: calendar event not found."}
                    )
                if event.is_fixed:
                    raise ValidationError(
                        {
                            "operations": (
                                f'Cannot {op_type} fixed event "{event.title}". '
                                "Fixed commitments cannot be modified by AI plans."
                            )
                        }
                    )
                start = _parse_aware(raw_op.get("start"), "start")
                end = _parse_aware(raw_op.get("end"), "end")
                if end <= start:
                    raise ValidationError(
                        {"operations": f"Operation #{idx + 1}: end must be after start."}
                    )

                undo_steps.append({"kind": "restore_event", "before": snapshot_event(event)})
                event.start = start
                event.end = end
                event.source = CalendarEvent.Source.AI
                event.save(update_fields=["start", "end", "source", "updated_at"])
                applied.append(
                    {
                        "op": op_type,
                        "event_id": str(event.id),
                        "start": start.isoformat(),
                        "end": end.isoformat(),
                        "reason": reason,
                    }
                )

            elif op_type == "delete":
                event_id = raw_op.get("event_id")
                event = CalendarEvent.objects.filter(id=event_id, user=user).first()
                if event is None:
                    raise ValidationError(
                        {"operations": f"Operation #{idx + 1}: calendar event not found."}
                    )
                if event.is_fixed:
                    raise ValidationError(
                        {
                            "operations": (
                                f'Cannot delete fixed event "{event.title}". '
                                "Fixed commitments cannot be removed by AI plans."
                            )
                        }
                    )
                undo_steps.append({"kind": "restore_event", "before": snapshot_event(event)})
                ev_id_str = str(event.id)
                event.delete()
                applied.append(
                    {
                        "op": "delete",
                        "event_id": ev_id_str,
                        "reason": reason,
                    }
                )

            else:
                raise ValidationError(
                    {"operations": f"Operation #{idx + 1}: unknown op '{op_type}'."}
                )

        if applied:
            count = len(applied)
            ActionLog.objects.create(
                user=user,
                action_type=ActionLog.ActionType.PLAN_APPLIED,
                summary=f"Applied AI plan ({count} {'change' if count == 1 else 'changes'})",
                revert_payload={"undo_steps": undo_steps},
            )

    return applied
