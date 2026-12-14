import uuid

from django.conf import settings
from django.db import models

from apps.planner.models import Task


class Conversation(models.Model):
    """A chat thread grouping user and assistant turns."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="conversations",
    )
    title = models.CharField(max_length=120, default="New conversation")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]

    def __str__(self) -> str:
        return f"{self.title} ({self.user.email})"


class ChatMessage(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_messages",
    )
    conversation = models.ForeignKey(
        Conversation,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="messages",
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    text = models.TextField()
    intents = models.JSONField(default=list, blank=True)
    detected_events = models.JSONField(default=list, blank=True)
    plan_error = models.TextField(null=True, blank=True)
    model_version = models.CharField(max_length=120, blank=True, default="")
    request_id = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.role}({self.user.email}): {self.text[:40]}"


class PlanProposal(models.Model):
    """Pending or resolved schedule proposal + Feedback Logger preference pair."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"

    class Decision(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        EDITED = "edited", "Edited"
        DECLINED = "declined", "Declined"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="plan_proposals",
    )
    chat_message = models.OneToOneField(
        ChatMessage,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="plan_proposal",
    )
    operations = models.JSONField(default=list)
    final_operations = models.JSONField(default=list, blank=True)
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.PENDING,
    )
    decision = models.CharField(
        max_length=16,
        choices=Decision.choices,
        default=Decision.PENDING,
    )
    model_version = models.CharField(max_length=120, blank=True, default="")
    request_id = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"PlanProposal({self.id}, {self.status}, {len(self.operations)} ops)"


class TaskOutcomeLog(models.Model):
    """Logged task outcomes from chat reflections or manual updates (feeds AnalyzerSummary)."""

    class Outcome(models.TextChoices):
        DONE = "done", "Done"
        MISSED = "missed", "Missed"
        PARTIAL = "partial", "Partial"
        RESCHEDULED = "rescheduled", "Rescheduled"

    class Source(models.TextChoices):
        CHAT = "chat", "Chat"
        MANUAL = "manual", "Manual"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="task_outcomes",
    )
    task = models.ForeignKey(
        Task,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="outcomes",
    )
    task_ref = models.CharField(max_length=200)
    category = models.CharField(max_length=80, default="General")
    outcome = models.CharField(max_length=16, choices=Outcome.choices)
    date = models.DateField()
    scheduled_start = models.DateTimeField(null=True, blank=True)
    estimated_minutes = models.PositiveIntegerField(null=True, blank=True)
    actual_minutes = models.PositiveIntegerField(null=True, blank=True)
    note = models.TextField(null=True, blank=True)
    source = models.CharField(max_length=16, choices=Source.choices, default=Source.CHAT)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.task_ref}: {self.outcome} ({self.date})"


class AnalyzerReport(models.Model):
    """Persisted snapshot of user productivity stats (FR-08, FR-09, FR-12, FR-15)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="analyzer_reports",
    )
    period_end = models.DateField()
    sample_size = models.PositiveIntegerField(default=0)
    summary = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"AnalyzerReport({self.user.email}, n={self.sample_size}, {self.period_end})"
