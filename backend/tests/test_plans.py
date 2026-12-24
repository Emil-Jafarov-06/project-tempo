import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.chat.models import PlanProposal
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
    user = User.objects.get(email=email)
    return client, user


@pytest.mark.django_db
def test_plan_approve_applies_create_move_resize_delete_with_ai_source():
    alice, user = _auth_client("plan-approve@example.com")

    task = alice.post(
        "/api/tasks/",
        {"title": "Study Networks", "category": "Study", "est_minutes": 60},
        format="json",
    ).json()

    movable_ev = alice.post(
        "/api/calendar/events/",
        {
            "title": "Read Chapter 2",
            "start": "2026-12-09T10:00:00+04:00",
            "end": "2026-12-09T11:00:00+04:00",
            "is_fixed": False,
        },
        format="json",
    ).json()

    deletable_ev = alice.post(
        "/api/calendar/events/",
        {
            "title": "Optional Review",
            "start": "2026-12-09T15:00:00+04:00",
            "end": "2026-12-09T16:00:00+04:00",
            "is_fixed": False,
        },
        format="json",
    ).json()

    proposal = PlanProposal.objects.create(
        user=user,
        model_version="qwen3:8b+planner-v1",
        request_id="req-plan-1",
        operations=[
            {
                "op": "create",
                "task_id": task["id"],
                "title": "Study Networks",
                "start": "2026-12-10T09:00:00+04:00",
                "end": "2026-12-10T10:00:00+04:00",
                "reason": "Open morning slot.",
            },
            {
                "op": "move",
                "event_id": movable_ev["id"],
                "start": "2026-12-10T11:00:00+04:00",
                "end": "2026-12-10T12:00:00+04:00",
                "reason": "Avoid afternoon fatigue.",
            },
            {
                "op": "delete",
                "event_id": deletable_ev["id"],
                "reason": "Low priority block.",
            },
        ],
    )

    res = alice.post(
        f"/api/plans/{proposal.id}/resolve/",
        {"action": "approve"},
        format="json",
    )
    assert res.status_code == 200
    body = res.json()
    assert body["applied_count"] == 3
    assert body["proposal"]["status"] == "accepted"
    assert body["proposal"]["decision"] == "approved"
    assert len(body["proposal"]["final_operations"]) == 3

    # Verify DB state
    assert not CalendarEvent.objects.filter(id=deletable_ev["id"]).exists()
    moved = CalendarEvent.objects.get(id=movable_ev["id"])
    assert moved.source == CalendarEvent.Source.AI
    created = CalendarEvent.objects.get(user=user, title="Study Networks")
    assert created.source == CalendarEvent.Source.AI
    assert str(created.task_id) == task["id"]

    # Re-resolving is rejected
    again = alice.post(f"/api/plans/{proposal.id}/resolve/", {"action": "decline"}, format="json")
    assert again.status_code == 400


@pytest.mark.django_db
def test_plan_partial_edit_decline_and_fixed_event_guard():
    alice, user = _auth_client("plan-edit@example.com")
    bob, _ = _auth_client("plan-bob@example.com")

    fixed_ev = alice.post(
        "/api/calendar/events/",
        {
            "title": "CSCI 3509 Lecture",
            "start": "2026-12-09T09:00:00+04:00",
            "end": "2026-12-09T10:30:00+04:00",
            "is_fixed": True,
        },
        format="json",
    ).json()

    # 1. Partial + time-edited approval -> decision == "edited"
    proposal = PlanProposal.objects.create(
        user=user,
        operations=[
            {
                "op": "create",
                "task_id": None,
                "title": "Gym Session",
                "start": "2026-12-10T17:00:00+04:00",
                "end": "2026-12-10T18:00:00+04:00",
                "reason": "Evening workout.",
            },
            {
                "op": "create",
                "task_id": None,
                "title": "Skipped Block",
                "start": "2026-12-10T19:00:00+04:00",
                "end": "2026-12-10T20:00:00+04:00",
                "reason": "Extra study.",
            },
        ],
    )

    # Bob cannot resolve Alice's plan
    bob_res = bob.post(
        f"/api/plans/{proposal.id}/resolve/", {"action": "approve"}, format="json"
    )
    assert bob_res.status_code == 404

    edited_res = alice.post(
        f"/api/plans/{proposal.id}/resolve/",
        {
            "action": "approve",
            "operations": [
                {
                    "op": "create",
                    "task_id": None,
                    "title": "Gym Session",
                    "start": "2026-12-10T18:00:00+04:00",
                    "end": "2026-12-10T19:00:00+04:00",
                    "reason": "Evening workout.",
                }
            ],
        },
        format="json",
    )
    assert edited_res.status_code == 200
    assert edited_res.json()["proposal"]["decision"] == "edited"
    assert edited_res.json()["applied_count"] == 1
    assert CalendarEvent.objects.filter(user=user, title="Gym Session").exists()
    assert not CalendarEvent.objects.filter(user=user, title="Skipped Block").exists()

    # 2. Decline leaves calendar untouched
    p_decline = PlanProposal.objects.create(
        user=user,
        operations=[
            {
                "op": "create",
                "task_id": None,
                "title": "Declined Block",
                "start": "2026-12-11T10:00:00+04:00",
                "end": "2026-12-11T11:00:00+04:00",
                "reason": "Test decline.",
            }
        ],
    )
    dec_res = alice.post(
        f"/api/plans/{p_decline.id}/resolve/", {"action": "decline"}, format="json"
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["proposal"]["decision"] == "declined"
    assert dec_res.json()["proposal"]["status"] == "rejected"
    assert not CalendarEvent.objects.filter(user=user, title="Declined Block").exists()

    # 3. Attempting to move a fixed event fails atomically
    p_fixed = PlanProposal.objects.create(
        user=user,
        operations=[
            {
                "op": "move",
                "event_id": fixed_ev["id"],
                "start": "2026-12-11T09:00:00+04:00",
                "end": "2026-12-11T10:30:00+04:00",
                "reason": "Should fail.",
            }
        ],
    )
    bad_res = alice.post(
        f"/api/plans/{p_fixed.id}/resolve/", {"action": "approve"}, format="json"
    )
    assert bad_res.status_code == 400
    p_fixed.refresh_from_db()
    assert p_fixed.status == PlanProposal.Status.PENDING


@pytest.mark.django_db
def test_deleting_event_dismisses_stale_pending_plan():
    alice, user = _auth_client("plan-stale@example.com")

    ev = alice.post(
        "/api/calendar/events/",
        {
            "title": "Temporary Block",
            "start": "2026-12-09T10:00:00+04:00",
            "end": "2026-12-09T11:00:00+04:00",
        },
        format="json",
    ).json()

    proposal = PlanProposal.objects.create(
        user=user,
        operations=[
            {
                "op": "move",
                "event_id": ev["id"],
                "start": "2026-12-10T10:00:00+04:00",
                "end": "2026-12-10T11:00:00+04:00",
                "reason": "Move to tomorrow.",
            }
        ],
    )

    assert len(alice.get("/api/plans/?status=pending").json()) == 1

    # Manually delete the event -> stale pending plan is automatically dismissed
    assert alice.delete(f"/api/calendar/events/{ev['id']}/").status_code == 204
    assert alice.get("/api/plans/?status=pending").json() == []
    proposal.refresh_from_db()
    assert proposal.status == PlanProposal.Status.REJECTED


@pytest.mark.django_db
def test_a_weekly_create_makes_a_repeating_event():
    # "I play football every Tuesday at 18:00" -> one weekly event, not a single Tuesday
    bob, user = _auth_client("plan-weekly@example.com")
    proposal = PlanProposal.objects.create(
        user=user,
        model_version="qwen3.5:9b+planner-v12",
        request_id="req-weekly",
        operations=[
            {
                "op": "create",
                "task_id": None,
                "title": "Football",
                "start": "2026-12-29T18:00:00+04:00",
                "end": "2026-12-29T19:30:00+04:00",
                "reason": "You play every Tuesday.",
                "recurrence": "weekly",
            }
        ],
    )
    res = bob.post(f"/api/plans/{proposal.id}/resolve/", {"action": "approve"}, format="json")
    assert res.status_code == 200
    event = CalendarEvent.objects.get(user=user, title="Football")
    assert event.recurrence == CalendarEvent.Recurrence.WEEKLY
