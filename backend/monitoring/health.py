"""GET /health/live and GET /health/ready, called by the Watchdog every 30 seconds.

live  : touches nothing. If it answers, the process is up.
ready : PostgreSQL, Qdrant and Ollama with 2-second timeouts. 503 if any is down. Error TYPES only.
        Also reports heartbeat ages ("worker_age_s", "alert_manager_age_s") for the Watchdog.
Unauthenticated, so block /health/ in the public nginx config. Never runs a generation request.
"""

import concurrent.futures as futures
import json
import time
import urllib.request

from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.utils import timezone

from monitoring.models import Heartbeat


def _get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=2) as response:  # noqa: S310 (internal URL)
        if response.status != 200:
            raise RuntimeError("bad status")
        return json.loads(response.read() or b"{}")


def _check_postgres() -> None:
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")


def _check_qdrant() -> None:
    _get_json(getattr(settings, "QDRANT_URL", "http://qdrant:6333") + "/readyz")


def _check_ollama() -> None:
    tags = _get_json(getattr(settings, "OLLAMA_URL", "http://ollama:11434") + "/api/tags")
    installed = {m["name"] for m in tags.get("models", [])}
    installed |= {name.removesuffix(":latest") for name in installed}
    wanted = [
        getattr(settings, "LLM_MODEL", "qwen3:8b"),
        getattr(settings, "EMBED_MODEL", "bge-m3"),
    ]
    missing = [m for m in wanted if m not in installed]
    if missing:
        raise RuntimeError("missing model: " + ", ".join(missing))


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


def ready(request):
    with futures.ThreadPoolExecutor(
        max_workers=2
    ) as pool:  # network checks in threads, ORM on this thread
        qdrant, ollama = pool.submit(_timed, _check_qdrant), pool.submit(_timed, _check_ollama)
        checks = {
            "postgres": _timed(_check_postgres),
            "qdrant": qdrant.result(),
            "ollama": ollama.result(),
        }
    healthy = all(c["ok"] for c in checks.values())
    info = {}
    if checks["postgres"]["ok"]:  # heartbeats live in PostgreSQL
        now = timezone.now()
        for beat in Heartbeat.objects.all():
            info[f"{beat.component}_age_s"] = int((now - beat.last_seen).total_seconds())
    status = "ok" if healthy else "degraded"
    return JsonResponse(
        {"status": status, "checks": checks, "info": info}, status=200 if healthy else 503
    )
