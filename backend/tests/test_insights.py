from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.chat.ai_client import build_message_request
from apps.chat.models import AnalyzerReport, TaskOutcomeLog


def _auth_client(email: str) -> tuple[APIClient, User]:
    client = APIClient()
    res = client.post(
        "/api/auth/register/",
        {"email": email, "password": "strongpassword123", "timezone": "Asia/Baku"},
        format="json",
    )
    assert res.status_code == 201
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['tokens']['access']}")
    return client, User.objects.get(email=email)


@pytest.mark.django_db
def test_insights_empty_and_task_done_autolog():
    alice, user = _auth_client("insights-empty@example.com")

    empty = alice.get("/api/insights/").json()
    assert empty["sample_size"] == 0
    assert empty["ai_ready"] is False
    assert empty["analyzer_summary"] is None
    assert len(empty["weekly_history"]) == 4

    # Completing a task auto-logs a "done" outcome
    task = alice.post(
        "/api/tasks/",
        {"title": "Read Ch 5", "category": "Study", "est_minutes": 45},
        format="json",
    ).json()
    alice.patch(f"/api/tasks/{task['id']}/", {"status": "done"}, format="json")

    after = alice.get("/api/insights/").json()
    assert after["sample_size"] == 1
    assert after["counts"]["done"] == 1
    assert after["current_streak"] == 1
    # Below 20 outcomes -> analyzer_summary sent to AI is still None
    assert build_message_request(user, "Plan my week")["analyzer_summary"] is None


@pytest.mark.django_db
def test_analyzer_computes_slots_duration_factor_often_missed_and_ai_payload():
    alice, user = _auth_client("insights-full@example.com")
    tz = ZoneInfo("Asia/Baku")
    today = timezone.now().astimezone(tz).date()

    # 12 morning weekday Study outcomes (all done, taking 1.3x estimated)
    for i in range(12):
        day = today - timedelta(days=i % 5)
        # Ensure weekday (Mon..Fri)
        while day.weekday() >= 5:
            day -= timedelta(days=1)
        TaskOutcomeLog.objects.create(
            user=user,
            task_ref=f"Study session {i}",
            category="Study",
            outcome=TaskOutcomeLog.Outcome.DONE,
            date=day,
            scheduled_start=datetime(day.year, day.month, day.day, 10, 0, tzinfo=tz),
            estimated_minutes=60,
            actual_minutes=78,
            source=TaskOutcomeLog.Source.MANUAL,
        )

    # 10 late-evening Reading outcomes (8 missed, 2 done -> 80% miss rate, worst slot)
    for i in range(10):
        day = today - timedelta(days=i % 5)
        while day.weekday() >= 5:
            day -= timedelta(days=1)
        TaskOutcomeLog.objects.create(
            user=user,
            task_ref=f"Night reading {i}",
            category="Reading",
            outcome=(
                TaskOutcomeLog.Outcome.DONE if i < 2 else TaskOutcomeLog.Outcome.MISSED
            ),
            date=day,
            scheduled_start=datetime(day.year, day.month, day.day, 22, 0, tzinfo=tz),
            estimated_minutes=30,
            actual_minutes=30 if i < 2 else None,
            source=TaskOutcomeLog.Source.CHAT,
        )

    # Also test manual POST /api/insights/outcomes/
    manual = alice.post(
        "/api/insights/outcomes/",
        {
            "task_ref": "Gym Workout",
            "category": "Health",
            "outcome": "done",
            "estimated_minutes": 60,
            "actual_minutes": 60,
        },
        format="json",
    )
    assert manual.status_code == 201

    res = alice.get("/api/insights/")
    assert res.status_code == 200
    data = res.json()

    assert data["sample_size"] == 23
    assert data["ai_ready"] is True
    assert data["duration_factor"]["Study"] == 1.3
    assert data["duration_factor"]["Health"] == 1.0
    assert any(s["hours"] == "09-12" for s in data["best_slots"])
    assert any(s["hours"] == "21-24" for s in data["worst_slots"])
    assert any(m["category"] == "Reading" and m["miss_rate"] >= 0.4 for m in data["often_missed"])

    # Verify build_message_request sends strict AnalyzerSummary to ai-service
    ai_req = build_message_request(user, "Plan my week")
    summary = ai_req["analyzer_summary"]
    assert summary is not None
    assert set(summary.keys()) == {
        "period_end",
        "sample_size",
        "best_slots",
        "worst_slots",
        "duration_factor",
        "often_missed",
    }
    assert summary["sample_size"] == 23

    # Verify nightly management command persists AnalyzerReport
    call_command("run_analyzer")
    assert AnalyzerReport.objects.filter(user=user).count() == 1

    # Delete manual outcome works
    assert alice.delete(f"/api/insights/outcomes/{manual.json()['id']}/").status_code == 204
