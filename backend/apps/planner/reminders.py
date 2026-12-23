"""Idempotent reminder generator for upcoming events, deadlines & missed tasks (FR-13)."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.accounts.models import UserProfile
from apps.planner.models import CalendarEvent, Notification, Task


def _user_zone(user) -> ZoneInfo:
    profile = UserProfile.objects.filter(user=user).first()
    try:
        return ZoneInfo(profile.timezone if profile else "UTC")
    except Exception:
        return ZoneInfo("UTC")


def sync_user_reminders(user) -> int:
    """Create any due Notification rows for `user` without duplicates.

    Returns the number of newly created notifications.
    """
    from apps.chat.models import TaskOutcomeLog

    now = timezone.now()
    tz = _user_zone(user)
    created = 0

    # 1. Upcoming events starting within the next 2 hours
    soon_end = now + timedelta(hours=2)
    upcoming_events = CalendarEvent.objects.filter(
        user=user,
        start__gte=now,
        start__lte=soon_end,
    )
    for ev in upcoming_events:
        local_start = ev.start.astimezone(tz)
        dedup = f"upcoming:{ev.id}:{local_start.date().isoformat()}"
        _, was_created = Notification.objects.get_or_create(
            user=user,
            dedup_key=dedup,
            defaults={
                "kind": Notification.Kind.UPCOMING_EVENT,
                "title": f'Upcoming: "{ev.title}"',
                "body": f"Starts at {local_start.strftime('%H:%M')} today.",
            },
        )
        if was_created:
            created += 1

    # 2. Task deadlines due within 24 hours or recently overdue (last 48h)
    deadline_window_start = now - timedelta(hours=48)
    deadline_window_end = now + timedelta(hours=24)
    due_tasks = Task.objects.filter(
        user=user,
        status__in=[Task.Status.OPEN, Task.Status.IN_PROGRESS],
        deadline__isnull=False,
        deadline__gte=deadline_window_start,
        deadline__lte=deadline_window_end,
    )
    for task in due_tasks:
        local_dl = task.deadline.astimezone(tz)
        is_overdue = task.deadline < now
        state = "overdue" if is_overdue else "due"
        dedup = f"deadline:{task.id}:{local_dl.date().isoformat()}:{state}"
        _, was_created = Notification.objects.get_or_create(
            user=user,
            dedup_key=dedup,
            defaults={
                "kind": Notification.Kind.DEADLINE,
                "title": (
                    f'Overdue task: "{task.title}"'
                    if is_overdue
                    else f'Deadline soon: "{task.title}"'
                ),
                "body": f"Due {local_dl.strftime('%b %d at %H:%M')} ({task.est_minutes}m est.).",
            },
        )
        if was_created:
            created += 1

    # 3. Recently missed tasks (last 3 days)
    missed_cutoff = now.date() - timedelta(days=3)
    missed_logs = TaskOutcomeLog.objects.filter(
        user=user,
        outcome=TaskOutcomeLog.Outcome.MISSED,
        date__gte=missed_cutoff,
    )[:5]
    for entry in missed_logs:
        dedup = f"missed:{entry.id}"
        _, was_created = Notification.objects.get_or_create(
            user=user,
            dedup_key=dedup,
            defaults={
                "kind": Notification.Kind.MISSED_TASK,
                "title": f'Missed task: "{entry.task_ref}"',
                "body": (
                    f"Logged on {entry.date.isoformat()}. Ask Tempo AI to reschedule it into an "
                    "open slot."
                ),
            },
        )
        if was_created:
            created += 1

    return created
