"""The Alert Manager rules (design doc 9.2). Each returns the list of things wrong right now.

Backend metrics are in monitoring_metric. AI metrics come straight from the AI service's own tables,
ai.llm_calls and ai.plan_outcomes, in the same PostgreSQL database. The six availability rules
(backend, database, Qdrant, Ollama, worker, disk) are the Watchdog's job: it must work when this
code is not running.
"""

from datetime import timedelta

from django.db import connection

from apps.monitoring.alerts.engine import Hit, rule


def rows(sql, params=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, params)
        return cursor.fetchall()


def table_exists(name: str) -> bool:
    """The ai.* tables appear when the AI service first starts; until then its rules stay quiet."""
    return rows("SELECT to_regclass(%s)", [name])[0][0] is not None


def minutes(n: int) -> timedelta:
    return timedelta(minutes=n)


@rule("api_slow", "WARNING")
def api_slow(now):
    # Five COMPLETE one-minute buckets, every one averaging above 3 s. A minute without traffic means no alert.
    found = rows(
        """SELECT date_trunc('minute', ts) AS m, avg(value) FROM monitoring_metric
           WHERE name = 'api.latency_s'
             AND ts >= date_trunc('minute', %s::timestamptz) - interval '5 minutes'
             AND ts <  date_trunc('minute', %s::timestamptz)
           GROUP BY m""",
        [now, now],
    )
    if len(found) == 5 and all(avg > 3 for _, avg in found):
        average = sum(avg for _, avg in found) / 5
        return [Hit(f"Tempo API is slow. Average response time: {average:.1f}s over 5 minutes (threshold: 3s).")]
    return []


@rule("app_errors", "ALERT")
def app_errors(now):
    (count,) = rows(
        "SELECT count(*) FROM monitoring_metric WHERE name = 'api.unhandled_error' AND ts >= %s",
        [now - minutes(5)],
    )[0]
    return (
        [Hit(f"Tempo backend error spike: {count} errors in the last 5 minutes (threshold: 10).")]
        if count >= 10
        else []
    )


@rule("failed_logins", "WARNING")
def failed_logins(now):
    found = rows(
        """SELECT labels->>'user_ref', count(*) FROM monitoring_metric
           WHERE name = 'auth.login_failed' AND ts >= %s GROUP BY 1 HAVING count(*) >= 10""",
        [now - minutes(5)],
    )
    return [
        Hit(
            f"Possible brute-force login attempt detected for account {ref}: "
            f"{n} failed logins in 5 minutes (threshold: 10).",
            key=ref,
        )
        for ref, n in found
    ]


@rule("ai_failures", "ALERT")
def ai_failures(now):
    if not table_exists("ai.llm_calls"):
        return []
    total, failed = rows(
        "SELECT count(*), count(*) FILTER (WHERE NOT ok) FROM ai.llm_calls WHERE created_at >= %s",
        [now - minutes(5)],
    )[0]
    if total >= 10 and failed / total > 0.20:
        return [
            Hit(
                f"Tempo AI service failure rate is {round(100 * failed / total)}% in the last 5 minutes (threshold: 20%). "
                "Check Ollama and model availability."
            )
        ]
    return []


@rule("ai_slow", "WARNING")
def ai_slow(now):
    if not table_exists("ai.llm_calls"):
        return []
    found = rows(
        """SELECT latency_ms FROM ai.llm_calls
           WHERE created_at >= %s AND component IN ('router', 'planner')
           ORDER BY created_at DESC LIMIT 5""",
        [now - minutes(30)],
    )
    if len(found) == 5 and all(ms > 30_000 for (ms,) in found):
        return [Hit("Tempo AI responses are unusually slow: 5 consecutive calls took over 30 s (threshold: 30 s).")]
    return []


@rule("invalid_ai_output", "WARNING")
def invalid_ai_output(now):
    if not table_exists("ai.llm_calls"):
        return []
    total, bad = rows(
        """SELECT count(*), count(*) FILTER (WHERE json_valid IS FALSE) FROM ai.llm_calls
           WHERE component IN ('router', 'planner') AND ok AND created_at >= %s""",
        [now - minutes(30)],
    )[0]
    if total >= 20 and bad / total > 0.10:
        return [
            Hit(
                f"AI output format degraded: {round(100 * bad / total)}% of outputs failed the JSON schema (threshold: 10%)."
            )
        ]
    return []


def _plan_counts(now, window):
    return rows(
        """SELECT count(*), count(*) FILTER (WHERE outcome = 'rejected') FROM ai.plan_outcomes
           WHERE created_at >= %s""",
        [now - window],
    )[0]


@rule("scheduling_errors", "ALERT")
def scheduling_errors(now):
    if not table_exists("ai.plan_outcomes"):
        return []
    _, rejected = _plan_counts(now, minutes(5))
    if rejected:
        return [
            Hit(
                f"Tempo scheduling validation failed. Invalid schedule rejected; check scheduling logic. "
                f"{rejected} plan(s) rejected in the last 5 minutes (threshold: 1)."
            )
        ]
    return []


@rule("plan_rejection_rate", "WARNING")
def plan_rejection_rate(now):
    if not table_exists("ai.plan_outcomes"):
        return []
    total, rejected = _plan_counts(now, timedelta(hours=1))
    # The minimum of 5 plans is an addition to the design doc, so one rejected plan out of two pages nobody.
    if total >= 5 and rejected / total > 0.15:
        return [
            Hit(
                f"Planner quality dropped: {round(100 * rejected / total)}% of plans rejected in the last hour (threshold: 15%)."
            )
        ]
    return []


@rule("background_jobs", "ALERT")
def background_jobs(now):
    found = rows(
        """SELECT job FROM (
             SELECT labels->>'job' AS job, (labels->>'ok')::boolean AS ok,
                    row_number() OVER (PARTITION BY labels->>'job' ORDER BY ts DESC) AS rn
             FROM monitoring_metric WHERE name = 'job.run' AND ts >= %s) latest
           WHERE rn <= 3 GROUP BY job HAVING count(*) = 3 AND bool_and(NOT ok)""",
        [now - timedelta(days=2)],
    )
    return [
        Hit(f'Tempo background job "{job}" failed 3 consecutive times.', key=job)
        for (job,) in found
    ]


@rule("memory_consistency", "WARNING")
def memory_consistency(now):
    found = rows(
        """SELECT (labels->>'pg_count')::int, (labels->>'qdrant_count')::int FROM monitoring_metric
           WHERE name = 'memory.consistency' AND ts >= %s ORDER BY ts DESC LIMIT 1""",
        [now - timedelta(hours=26)],
    )
    if found and found[0][0] != found[0][1]:
        return [
            Hit(
                f"Qdrant out of sync (PostgreSQL {found[0][0]}, Qdrant {found[0][1]}); rebuild the index."
            )
        ]
    return []
