"""GET /health/live and GET /health/ready, called by the Watchdog every 30 seconds.

live  : touches nothing. If it answers, the process is up.
ready : PostgreSQL with a 2-second timeout. 503 if it is down. Error TYPES only.
        Qdrant and Ollama are checked by the AI service's own /health/ready (the Watchdog polls both).
        Also reports heartbeat ages ("worker_age_s", "alert_manager_age_s", "ai_worker_age_s") for the Watchdog.
Unauthenticated, so block /health/ in the public nginx config. Never runs a generation request.
"""

import json
import time
import urllib.request

from django.db import connection
from django.http import JsonResponse
from django.utils import timezone

from apps.monitoring.models import Heartbeat


def _get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=2) as response:  # noqa: S310 (internal URL)
        if response.status != 200:
            raise RuntimeError("bad status")
        return json.loads(response.read() or b"{}")


def _check_postgres() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")


def _timed(check) -> dict:
    started = time.perf_counter()
    try:
        check()
        result = {"ok": True}
    except Exception as exc:
        result = {"ok": False, "error": type(exc).__name__}  # the type only, never the message
    result["ms"] = int((time.perf_counter() - started) * 1000)
    return result


def live(request):
    return JsonResponse({"status": "ok"})


def _ai_worker_age(now):
    """Seconds since the AI worker's last heartbeat (ai.heartbeats, written by ai-service). None if unknown."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT to_regclass('ai.heartbeats')")
            if cursor.fetchone()[0] is None:
                return None
            cursor.execute("SELECT last_seen FROM ai.heartbeats WHERE component = 'ai-worker'")
            row = cursor.fetchone()
    except Exception:  # never let a monitoring read break the health endpoint
        return None
    return int((now - row[0]).total_seconds()) if row else None


def ready(request):
    checks = {"postgres": _timed(_check_postgres)}
    healthy = checks["postgres"]["ok"]
    info = {}
    if healthy:  # heartbeats live in PostgreSQL
        now = timezone.now()
        for beat in Heartbeat.objects.all():
            info[f"{beat.component}_age_s"] = int((now - beat.last_seen).total_seconds())
        ai_age = _ai_worker_age(now)
        if ai_age is not None:
            info["ai_worker_age_s"] = ai_age
    status = "ok" if healthy else "degraded"
    return JsonResponse(
        {"status": status, "checks": checks, "info": info}, status=200 if healthy else 503
    )
