"""Staff-only Ops Dashboard: service status, latest alerts, metric chart, weekly AI quality report."""

import json

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.shortcuts import render
from django.utils import timezone

from apps.monitoring.alerts.rules import rows, table_exists
from apps.monitoring.health import _check_postgres, _get_json, _timed
from apps.monitoring.models import AlertEvent, Heartbeat

# 7-day AI quality report. Rates are fractions (0.93 = 93%); None when there is no data yet.
LLM_SQL = """
SELECT count(*) FILTER (WHERE ok)                                                       AS calls,
       avg(latency_ms) / 1000.0                                                         AS avg_seconds,
       1 - count(*) FILTER (WHERE json_valid IS FALSE)::float
           / nullif(count(*) FILTER (WHERE ok AND json_valid IS NOT NULL), 0)           AS json_valid_rate
FROM ai.llm_calls WHERE created_at >= now() - interval '7 days'
"""
PLAN_SQL = """
SELECT count(*)                                                                         AS plans,
       count(*) FILTER (WHERE outcome = 'repaired')::float / nullif(count(*), 0)        AS repair_rate,
       count(*) FILTER (WHERE outcome = 'rejected')::float / nullif(count(*), 0)        AS rejection_rate
FROM ai.plan_outcomes WHERE created_at >= now() - interval '7 days'
"""
DECISION_SQL = """
SELECT labels->>'decision' AS decision, count(*) FROM monitoring_metric
WHERE name = 'plan.decision' AND ts >= now() - interval '7 days' GROUP BY 1
"""
INTENT_SQL = """
SELECT labels->>'intent', count(*) FROM monitoring_metric
WHERE name = 'ai.intent' AND ts >= now() - interval '7 days' GROUP BY 1 ORDER BY 2 DESC
"""
MEMORY_SQL = """
SELECT created_at::date, op, count(*) FROM ai.memory_ops
WHERE created_at >= now() - interval '7 days' GROUP BY 1, 2 ORDER BY 1 DESC, 2
"""
LATENCY_SQL = """
SELECT to_char(date_trunc('minute', ts), 'HH24:MI'), round(avg(value)::numeric, 3) FROM monitoring_metric
WHERE name = 'api.latency_s' AND ts >= now() - interval '1 hour' GROUP BY date_trunc('minute', ts) ORDER BY 1
"""


def _ai_service_checks() -> dict:
    """Qdrant and Ollama as the AI service sees them (its /health/ready). Values: "ok", "down", "missing model: X"."""
    try:
        body = _get_json(settings.AI_SERVICE_URL + "/health/ready")
    except Exception as exc:  # 503 (degraded) also lands here: the body is then read from the error
        body = getattr(exc, "read", lambda: b"")()
        try:
            body = json.loads(body or b"{}")
        except ValueError:
            body = {}
    if body.get("mode") == "mock":
        return {"AI service": {"ok": True, "error": "mock mode"}}
    checks = body.get("checks") or {}
    if not checks:
        return {"AI service": {"ok": False, "error": "unreachable"}}
    return {
        f"AI service: {name}": {
            "ok": value == "ok",
            "error": "" if value == "ok" else str(value)[:60],
        }
        for name, value in checks.items()
        if name != "postgres"
    }


def ops_dashboard(request):
    if not request.user.is_staff:
        raise PermissionDenied
    now = timezone.now()
    llm = plans = None
    if table_exists("ai.llm_calls"):
        llm = rows(LLM_SQL)[0]
    if table_exists("ai.plan_outcomes"):
        plans = rows(PLAN_SQL)[0]
    memory_ops = rows(MEMORY_SQL) if table_exists("ai.memory_ops") else []
    decisions = dict(rows(DECISION_SQL))
    decided = sum(decisions.values())
    context = {
        "services": {
            "PostgreSQL": _timed(_check_postgres),
            **_ai_service_checks(),
        },
        "heartbeats": {
            b.component: int((now - b.last_seen).total_seconds()) for b in Heartbeat.objects.all()
        },
        "alerts": AlertEvent.objects.order_by("-ts")[:20],
        "latency": [[label, float(value)] for label, value in rows(LATENCY_SQL)],
        "llm": llm,
        "plans": plans,
        "decision_rates": {k: (v / decided if decided else None) for k, v in decisions.items()},
        "intents": rows(INTENT_SQL),
        "memory_ops": memory_ops,
    }
    return render(request, "monitoring/ops.html", context)
