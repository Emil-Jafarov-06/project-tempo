import uuid

import pytest
from rest_framework.test import APIClient


def _auth_client(email: str, timezone: str = "Asia/Baku") -> APIClient:
    client = APIClient()
    res = client.post(
        "/api/auth/register/",
        {"email": email, "password": "strongpassword123", "timezone": timezone},
        format="json",
    )
    assert res.status_code == 201
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['tokens']['access']}")
    return client


@pytest.mark.django_db
def test_task_crud_filtering_and_isolation():
    alice = _auth_client("alice@example.com")
    bob = _auth_client("bob@example.com")

    # Create task
    create_res = alice.post(
        "/api/tasks/",
        {
            "title": "Finish CSCI 3509 report",
            "category": "Study",
            "priority": "high",
            "est_minutes": 90,
            "deadline": "2026-12-12T18:00:00+04:00",
        },
        format="json",
    )
    assert create_res.status_code == 201
    task = create_res.json()
    assert uuid.UUID(task["id"])
    assert task["status"] == "open"
    assert task["est_minutes"] == 90

    # Invalid est_minutes
    bad_task = alice.post(
        "/api/tasks/",
        {"title": "Zero min", "est_minutes": 0},
        format="json",
    )
    assert bad_task.status_code == 400

    # Update status
    patch_res = alice.patch(
        f"/api/tasks/{task['id']}/",
        {"status": "in_progress"},
        format="json",
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "in_progress"

    # Filter by status
    assert len(alice.get("/api/tasks/?status=in_progress").json()) == 1
    assert len(alice.get("/api/tasks/?status=done").json()) == 0

    # User isolation: Bob cannot see or edit Alice's task
    assert bob.get("/api/tasks/").json() == []
    assert bob.get(f"/api/tasks/{task['id']}/").status_code == 404

    # Delete task
    assert alice.delete(f"/api/tasks/{task['id']}/").status_code == 204
    assert alice.get("/api/tasks/").json() == []


@pytest.mark.django_db
def test_calendar_event_crud_week_filter_and_task_link():
    alice = _auth_client("alice2@example.com")
    bob = _auth_client("bob2@example.com")

    alice_task = alice.post(
        "/api/tasks/",
        {"title": "Algorithms homework", "category": "Study", "est_minutes": 60},
        format="json",
    ).json()

    # Create flexible task event in target week (2026-12-07..13)
    ev1 = alice.post(
        "/api/calendar/events/",
        {
            "task_id": alice_task["id"],
            "title": "Algorithms homework",
            "start": "2026-12-08T10:00:00+04:00",
            "end": "2026-12-08T11:00:00+04:00",
            "is_fixed": False,
        },
        format="json",
    )
    assert ev1.status_code == 201
    assert ev1.json()["task_id"] == alice_task["id"]

    # Create fixed event in next week (2026-12-15)
    ev2 = alice.post(
        "/api/calendar/events/",
        {
            "title": "CSCI 3509 Lecture",
            "start": "2026-12-15T09:00:00+04:00",
            "end": "2026-12-15T10:30:00+04:00",
            "is_fixed": True,
        },
        format="json",
    )
    assert ev2.status_code == 201
    assert ev2.json()["is_fixed"] is True

    # Invalid end <= start
    bad_ev = alice.post(
        "/api/calendar/events/",
        {
            "title": "Backwards",
            "start": "2026-12-08T14:00:00+04:00",
            "end": "2026-12-08T13:00:00+04:00",
        },
        format="json",
    )
    assert bad_ev.status_code == 400

    # Week filtering returns only the event in 2026-12-07..13
    week_events = alice.get("/api/calendar/events/?week_start=2026-12-07").json()
    assert len(week_events) == 1
    assert week_events[0]["id"] == ev1.json()["id"]

    # Bob cannot link Alice's task_id to his event
    bob_bad = bob.post(
        "/api/calendar/events/",
        {
            "task_id": alice_task["id"],
            "title": "Steal task",
            "start": "2026-12-08T10:00:00+04:00",
            "end": "2026-12-08T11:00:00+04:00",
        },
        format="json",
    )
    assert bob_bad.status_code == 400


@pytest.mark.django_db
def test_weekly_recurring_events_and_until_date():
    alice = _auth_client("weekly@example.com")

    # Weekly class starting Tue 2026-12-08 until end of semester 2026-12-22 (3 Tuesdays)
    res = alice.post(
        "/api/calendar/events/",
        {
            "title": "CSCI 3509 Lecture",
            "start": "2026-12-08T09:00:00+04:00",
            "end": "2026-12-08T10:30:00+04:00",
            "is_fixed": True,
            "recurrence": "weekly",
            "recurrence_until": "2026-12-22",
        },
        format="json",
    )
    assert res.status_code == 201
    assert res.json()["recurrence"] == "weekly"
    assert res.json()["recurrence_until"] == "2026-12-22"

    # Before start week (2026-11-30): should NOT appear
    assert alice.get("/api/calendar/events/?week_start=2026-11-30").json() == []

    # Week 1 (2026-12-07): Tue 2026-12-08 (09:00+04:00 == 05:00:00Z)
    w1 = alice.get("/api/calendar/events/?week_start=2026-12-07").json()
    assert len(w1) == 1
    assert w1[0]["start"] == "2026-12-08T05:00:00Z"

    # Week 2 (2026-12-14): projected to Tue 2026-12-15
    w2 = alice.get("/api/calendar/events/?week_start=2026-12-14").json()
    assert len(w2) == 1
    assert w2[0]["start"] == "2026-12-15T05:00:00Z"

    # Week 3 (2026-12-21): projected to Tue 2026-12-22 (inclusive)
    w3 = alice.get("/api/calendar/events/?week_start=2026-12-21").json()
    assert len(w3) == 1
    assert w3[0]["start"] == "2026-12-22T05:00:00Z"

    # Week 4 (2026-12-28): past recurrence_until -> empty
    assert alice.get("/api/calendar/events/?week_start=2026-12-28").json() == []

    # Invalid recurrence_until before start date
    bad = alice.post(
        "/api/calendar/events/",
        {
            "title": "Bad repeat",
            "start": "2026-12-08T09:00:00+04:00",
            "end": "2026-12-08T10:00:00+04:00",
            "recurrence": "weekly",
            "recurrence_until": "2026-12-01",
        },
        format="json",
    )
    assert bad.status_code == 400
