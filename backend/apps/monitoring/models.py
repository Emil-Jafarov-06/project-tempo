from django.db import models
from django.utils import timezone


class Metric(models.Model):
    """One measurement. Numbers, IDs and enums only: never message text, prompts or memory text."""

    ts = models.DateTimeField(default=timezone.now)
    name = models.CharField(max_length=64)
    value = models.FloatField(default=1)
    labels = models.JSONField(default=dict)

    class Meta:
        indexes = [models.Index(fields=["name", "ts"], name="monitoring_metric_name_ts")]


class Heartbeat(models.Model):
    """Last time a component proved it is alive ("worker", "alert_manager")."""

    component = models.CharField(max_length=32, primary_key=True)
    last_seen = models.DateTimeField()


class AlertState(models.Model):
    """Current state of one alert (rule + key). Used for cooldown and [RESOLVED]."""

    rule = models.CharField(max_length=64)
    key = models.CharField(
        max_length=64, blank=True, default=""
    )  # account ref for per-account rules
    severity = models.CharField(max_length=8)
    state = models.CharField(max_length=8, default="ok")  # "firing" or "ok"
    message = models.CharField(max_length=300, blank=True)
    first_fired_at = models.DateTimeField(null=True)
    last_sent_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["rule", "key"], name="alertstate_rule_key")]


class AlertEvent(models.Model):
    """The alert log shown on the Ops Dashboard. Pruned after 30 days."""

    ts = models.DateTimeField(default=timezone.now, db_index=True)
    rule = models.CharField(max_length=64)
    severity = models.CharField(max_length=8)
    kind = models.CharField(max_length=10)  # fired, reminder, resolved
    message = models.CharField(max_length=300)
    via = models.CharField(max_length=10)  # telegram or fallback
