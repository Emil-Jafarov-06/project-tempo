"""Rules and engine against a real PostgreSQL (the SQL uses PostgreSQL features). Run with the Django test runner:

    python manage.py test monitoring

These create a minimal copy of the AI service's tables (ai.llm_calls, ai.plan_outcomes) in the test database.
"""

from datetime import timedelta

from django.db import connection
from django.test import TestCase
from django.utils import timezone

from apps.monitoring.alerts import engine
from apps.monitoring.models import AlertEvent, Metric

AI_TABLES = """
CREATE SCHEMA IF NOT EXISTS ai;
CREATE TABLE IF NOT EXISTS ai.llm_calls (id bigserial PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
  component text NOT NULL, model text NOT NULL DEFAULT 'm', latency_ms integer NOT NULL, ok boolean NOT NULL,
  json_valid boolean, tokens integer);
CREATE TABLE IF NOT EXISTS ai.plan_outcomes (id bigserial PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now(),
  outcome text NOT NULL, reasons text[] NOT NULL DEFAULT '{}');
TRUNCATE ai.llm_calls, ai.plan_outcomes;
"""


def minutes(n):
    return timedelta(minutes=n)


class RuleTests(TestCase):
    def setUp(self):
        with connection.cursor() as cursor:
            cursor.execute(AI_TABLES)
        self.sent = []
        self.now = timezone.now()

    def send(self, text):
        self.sent.append(text)
        return "telegram"

    def seed_llm(self, at, total, failed, latency_ms=500):
        with connection.cursor() as cursor:
            for i in range(total):
                cursor.execute(
                    "INSERT INTO ai.llm_calls (created_at, component, latency_ms, ok, json_valid) VALUES (%s,'planner',%s,%s,true)",
                    [at, latency_ms, i >= failed],
                )

    def test_ai_failure_alert_lifecycle(self):
        for minute in (0, 5, 16):  # failures keep arriving
            self.seed_llm(self.now + minutes(minute), total=12, failed=6)
            engine.run_once(self.now + minutes(minute), send=self.send)
        engine.run_once(
            self.now + minutes(23), send=self.send
        )  # the 5-minute window is empty again
        self.assertEqual([m.split("]")[0] for m in self.sent], ["[ALERT", "[ALERT", "[RESOLVED"])
        self.assertIn("still firing", self.sent[1])
        self.assertEqual(AlertEvent.objects.count(), 3)

    def test_fewer_than_ten_calls_never_alerts(self):
        self.seed_llm(self.now, total=9, failed=9)
        engine.run_once(self.now + minutes(1), send=self.send)
        self.assertEqual(self.sent, [])

    def test_scheduling_error_fires_on_any_rejected_plan(self):
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO ai.plan_outcomes (created_at, outcome) VALUES (%s, 'rejected')",
                [self.now],
            )
        engine.run_once(self.now + minutes(1), send=self.send)
        self.assertTrue(any("scheduling validation failed" in m for m in self.sent))

    def test_api_slow_needs_five_slow_minutes(self):
        start = self.now.replace(second=0, microsecond=0) - minutes(5)
        for i in range(4):
            Metric.objects.create(
                ts=start + minutes(i) + timedelta(seconds=10), name="api.latency_s", value=4.0
            )
        engine.run_once(self.now, send=self.send)
        self.assertFalse(any("API is slow" in m for m in self.sent))
        Metric.objects.create(
            ts=start + minutes(4) + timedelta(seconds=10), name="api.latency_s", value=4.0
        )
        engine.run_once(self.now, send=self.send)
        self.assertTrue(any("API is slow" in m for m in self.sent))

    def test_failed_logins_alert_per_account(self):
        for _ in range(10):
            Metric.objects.create(ts=self.now, name="auth.login_failed", labels={"user_ref": "u-1"})
        for _ in range(3):
            Metric.objects.create(ts=self.now, name="auth.login_failed", labels={"user_ref": "u-2"})
        engine.run_once(self.now + minutes(1), send=self.send)
        self.assertEqual(len([m for m in self.sent if "brute-force" in m]), 1)
        self.assertTrue(any("account u-1" in m for m in self.sent))

    def test_job_failing_three_times_in_a_row(self):
        for i, ok in enumerate([True, False, False, False]):
            Metric.objects.create(
                ts=self.now - minutes(10 - i), name="job.run", labels={"job": "analyzer", "ok": ok}
            )
        engine.run_once(self.now, send=self.send)
        self.assertTrue(any('job "analyzer" failed 3 consecutive' in m for m in self.sent))
