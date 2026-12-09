import uuid

from django.conf import settings
from django.db import models


class Task(models.Model):
    """User task matching ai-service/app/schemas.py -> Task."""

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        IN_PROGRESS = "in_progress", "In Progress"
        DONE = "done", "Done"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    title = models.CharField(max_length=200)
    category = models.CharField(max_length=80, default="General")
    priority = models.CharField(
        max_length=16,
        choices=Priority.choices,
        default=Priority.MEDIUM,
    )
    deadline = models.DateTimeField(null=True, blank=True)
    est_minutes = models.PositiveIntegerField(default=60)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.OPEN,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["status", "deadline", "-created_at"]

    def __str__(self) -> str:
        return self.title


class CalendarEvent(models.Model):
    """Calendar block matching ai-service/app/schemas.py -> CalendarEvent."""

    class Recurrence(models.TextChoices):
        NONE = "none", "None"
        WEEKLY = "weekly", "Weekly"

    class Source(models.TextChoices):
        MANUAL = "manual", "Manual"
        AI = "ai", "AI"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="calendar_events",
    )
    task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="events",
    )
    title = models.CharField(max_length=200)
    start = models.DateTimeField()
    end = models.DateTimeField()
    is_fixed = models.BooleanField(default=False)
    source = models.CharField(
        max_length=16,
        choices=Source.choices,
        default=Source.MANUAL,
    )
    recurrence = models.CharField(
        max_length=16,
        choices=Recurrence.choices,
        default=Recurrence.NONE,
    )
    recurrence_until = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["start"]

    def __str__(self) -> str:
        return f"{self.title} ({self.start.isoformat()})"


class ActionLog(models.Model):
    """Reversible log of calendar and AI plan actions (FR-06, Action History & Undo)."""

    class ActionType(models.TextChoices):
        EVENT_CREATED = "event_created", "Event created"
        EVENT_UPDATED = "event_updated", "Event updated"
        EVENT_DELETED = "event_deleted", "Event deleted"
        PLAN_APPLIED = "plan_applied", "AI plan applied"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="action_logs",
    )
    action_type = models.CharField(max_length=32, choices=ActionType.choices)
    summary = models.CharField(max_length=255)
    revert_payload = models.JSONField(default=dict)
    reverted_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.action_type}: {self.summary}"


class Notification(models.Model):
    """In-app reminders for upcoming events, deadlines, and missed tasks (FR-13)."""

    class Kind(models.TextChoices):
        UPCOMING_EVENT = "upcoming_event", "Upcoming event"
        DEADLINE = "deadline", "Deadline"
        MISSED_TASK = "missed_task", "Missed task"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    kind = models.CharField(max_length=24, choices=Kind.choices)
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, default="")
    dedup_key = models.CharField(max_length=160, db_index=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "dedup_key"],
                name="uniq_notification_user_dedup",
            )
        ]

    def __str__(self) -> str:
        return f"[{self.kind}] {self.title}"
