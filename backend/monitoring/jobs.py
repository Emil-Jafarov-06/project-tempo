"""Django-Q2 jobs for monitoring, plus the tracked_job wrapper every background job should use."""

import functools
import json
import logging
import os
import time
import urllib.request
from datetime import timedelta

import sentry_sdk
from django.conf import settings
from django.db import connection
from django.utils import timezone

from monitoring.alerts.engine import run_with_lock
from monitoring.logging_setup import accept_request_id, request_id_var
from monitoring.metrics import record
from monitoring.models import AlertEvent, Heartbeat, Metric

log = logging.getLogger("monitoring.jobs")


def tracked_job(name: str):
    """Records job.run (duration, ok) for the "Background jobs" alert and reports failures to Sentry.

    Django-Q2 catches job exceptions and marks the task failed, so Sentry would never see them otherwise.
    Pass request_id=... when enqueuing from a request to keep the trace; scheduled jobs get a new ID.
    """

    def decorator(function):
        @functools.wraps(function)
        def wrapper(*args, request_id=None, **kwargs):
            token = request_id_var.set(accept_request_id(request_id))
            started, ok = time.perf_counter(), True
            try:
                return function(*args, **kwargs)
            except Exception as exc:
                ok = False
                sentry_sdk.capture_exception(exc)
                raise  # Django-Q2 still marks the task as failed
            finally:
                record("job.run", time.perf_counter() - started, job=name, ok=ok)
                request_id_var.reset(token)

        return wrapper

    return decorator


@tracked_job("heartbeat")
def heartbeat():
    """Every minute. A stale heartbeat (over 2 minutes) means the worker is stalled."""
    Heartbeat.objects.update_or_create(component="worker", defaults={"last_seen": timezone.now()})


@tracked_job("alert_manager")
def alert_manager_job():
    run_with_lock()


@tracked_job("prune_monitoring")
def prune_monitoring():
    """Daily. Monitoring data is kept 30 days (privacy promise in the proposal)."""
    cutoff = timezone.now() - timedelta(days=30)
    Metric.objects.filter(ts__lt=cutoff).delete()
    AlertEvent.objects.filter(ts__lt=cutoff).delete()


@tracked_job("memory_consistency_check")
def memory_consistency_check():
    """Nightly. Compares memories in PostgreSQL with points in Qdrant; the alert rule reads the result.

    Skipped until the AI service's ai.memories table exists (Step 4). Agree which statuses have a vector:
    set MEMORY_VECTORIZED_STATUSES (default "active").
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT to_regclass('ai.memories')")
        if cursor.fetchone()[0] is None:
            return
        statuses = getattr(settings, "MEMORY_VECTORIZED_STATUSES", ["active"])
        cursor.execute("SELECT count(*) FROM ai.memories WHERE status = ANY(%s)", [statuses])
        pg_count = cursor.fetchone()[0]
    collection = getattr(settings, "QDRANT_MEMORY_COLLECTION", "memories")
    url = f"{getattr(settings, 'QDRANT_URL', os.getenv('QDRANT_URL', 'http://qdrant:6333'))}/collections/{collection}/points/count"
    request = urllib.request.Request(
        url, data=json.dumps({"exact": True}).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310
        qdrant_count = json.loads(response.read())["result"]["count"]
    record("memory.consistency", 1, pg_count=pg_count, qdrant_count=qdrant_count)
