"""Create (or update) the Django-Q2 schedules monitoring needs. Safe to run many times.

python manage.py setup_monitoring_schedules
"""

from django.core.management.base import BaseCommand
from django.utils import timezone
from django_q.models import Schedule

SCHEDULES = [
    # name, function, type, minutes
    ("monitoring_heartbeat", "apps.monitoring.jobs.heartbeat", Schedule.MINUTES, 1),
    ("monitoring_alert_manager", "apps.monitoring.jobs.alert_manager_job", Schedule.MINUTES, 1),
    ("monitoring_prune", "apps.monitoring.jobs.prune_monitoring", Schedule.DAILY, None),
    (
        "monitoring_memory_consistency",
        "apps.monitoring.jobs.memory_consistency_check",
        Schedule.DAILY,
        None,
    ),
]


class Command(BaseCommand):
    help = "Create the heartbeat, Alert Manager, pruning and memory-consistency schedules."

    def handle(self, *args, **options):
        for name, func, kind, minutes in SCHEDULES:
            defaults = {"func": func, "schedule_type": kind, "repeats": -1}
            if minutes:
                defaults["minutes"] = minutes
            else:
                defaults["next_run"] = timezone.now().replace(
                    hour=3, minute=0, second=0, microsecond=0
                )
            Schedule.objects.update_or_create(name=name, defaults=defaults)
            self.stdout.write(f"schedule ready: {name}")
