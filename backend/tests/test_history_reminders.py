from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.chat.models import PlanProposal, TaskOutcomeLog
from apps.planner.models import CalendarEvent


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
def test_action_history_and_undo_for_events_and_ai_plans():
    alice, user = _auth_client("undo@example.com")
    bob, _ = _auth_client("undo-bob@example.com")

    # 1. Create event -> Undo deletes it
    ev = alice.post(
        "/api/calendar/events/",
        {
            "title": "Deep Work",
            "start": "2026-12-10T09:00:00+04:00",
            "end": "2026-12-10T10:00:00+04:00",
        },
        format="json",
    ).json()

    history = alice.get("/api/history/").json()
    assert len(history) == 1
    assert history[0]["action_type"] == "event_created"

    # Bob cannot revert Alice's action
    assert bob.post(f"/api/history/{history[0]['id']}/revert/").status_code == 404

    # Alice reverts create -> event removed
    rev1 = alice.post(f"/api/history/{history[0]['id']}/revert/")
    assert rev1.status_code == 200
    assert rev1.json()["can_revert"] is False
    assert not CalendarEvent.objects.filter(id=ev["id"]).exists()

    # Re-reverting rejected
    assert alice.post(f"/api/history/{history[0]['id']}/revert/").status_code == 400

    # 2. Create -> Update -> Delete -> Revert Delete recreates it
    ev2 = alice.post(
        "/api/calendar/events/",
        {
            "title": "Original Title",
            "start": "2026-12-10T11:00:00+04:00",
            "end": "2026-12-10T12:00:00+04:00",
        },
        format="json",
    ).json()
    alice.patch(f"/api/calendar/events/{ev2['id']}/", {"title": "Edited Title"}, format="json")
    alice.delete(f"/api/calendar/events/{ev2['id']}/")
    assert not CalendarEvent.objects.filter(id=ev2["id"]).exists()

    del_log = alice.get("/api/history/").json()[0]
    assert del_log["action_type"] == "event_deleted"
    assert alice.post(f"/api/history/{del_log['id']}/revert/").status_code == 200
    assert CalendarEvent.objects.get(id=ev2["id"]).title == "Edited Title"

    # Revert the update -> restores Original Title
    upd_log = [h for h in alice.get("/api/history/").json() if h["action_type"] == "event_updated"][
        0
    ]
    assert alice.post(f"/api/history/{upd_log['id']}/revert/").status_code == 200
    assert CalendarEvent.objects.get(id=ev2["id"]).title == "Original Title"

    # 3. Apply AI plan (create + move) -> one-click Undo reverses both atomically
    proposal = PlanProposal.objects.create(
        user=user,
        operations=[
            {
                "op": "create",
                "task_id": None,
                "title": "AI Created Study",
                "start": "2026-12-11T09:00:00+04:00",
                "end": "2026-12-11T10:00:00+04:00",
                "reason": "Free morning.",
            },
            {
                "op": "move",
                "event_id": ev2["id"],
                "start": "2026-12-11T14:00:00+04:00",
                "end": "2026-12-11T15:00:00+04:00",
                "reason": "Better slot.",
            },
        ],
    )
    approve_res = alice.post(
        f"/api/plans/{proposal.id}/resolve/", {"action": "approve"}, format="json"
    )
    assert approve_res.status_code == 200
    assert CalendarEvent.objects.filter(user=user, title="AI Created Study").exists()

    plan_log = alice.get("/api/history/").json()[0]
    assert plan_log["action_type"] == "plan_applied"
    assert alice.post(f"/api/history/{plan_log['id']}/revert/").status_code == 200

    assert not CalendarEvent.objects.filter(user=user, title="AI Created Study").exists()
    restored_ev2 = CalendarEvent.objects.get(id=ev2["id"])
    assert restored_ev2.start.isoformat().startswith("2026-12-10T07:00:00")


@pytest.mark.django_db
def test_reminders_generation_dedup_and_read_endpoints():
    alice, user = _auth_client("reminders@example.com")
    now = timezone.now()

    # Event starting in 45 minutes -> upcoming_event
    alice.post(
        "/api/calendar/events/",
        {
            "title": "Team Standup",
            "start": (now + timedelta(minutes=45)).isoformat(),
            "end": (now + timedelta(minutes=75)).isoformat(),
        },
        format="json",
    )

    # Task due in 6 hours -> deadline
    alice.post(
        "/api/tasks/",
        {
            "title": "Submit Lab Report",
            "category": "Study",
            "est_minutes": 45,
            "deadline": (now + timedelta(hours=6)).isoformat(),
        },
        format="json",
    )

    # Missed task logged today -> missed_task
    TaskOutcomeLog.objects.create(
        user=user,
        task_ref="Morning Gym",
        category="Health",
        outcome=TaskOutcomeLog.Outcome.MISSED,
        date=now.date(),
    )

    res1 = alice.get("/api/notifications/").json()
    assert res1["unread_count"] == 3
    kinds = {n["kind"] for n in res1["notifications"]}
    assert kinds == {"upcoming_event", "deadline", "missed_task"}

    # Calling again & running management command produces zero duplicates
    call_command("generate_reminders")
    res2 = alice.get("/api/notifications/").json()
    assert res2["unread_count"] == 3
    assert len(res2["notifications"]) == 3

    # Mark one read
    first_id = res2["notifications"][0]["id"]
    mark_one = alice.post(f"/api/notifications/{first_id}/read/")
    assert mark_one.status_code == 200
    assert mark_one.json()["is_read"] is True
    assert alice.get("/api/notifications/").json()["unread_count"] == 2

    # Mark all read
    mark_all = alice.post("/api/notifications/read-all/")
    assert mark_all.status_code == 200
    assert mark_all.json()["unread_count"] == 0
