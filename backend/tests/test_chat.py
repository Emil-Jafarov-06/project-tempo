from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import httpx
import pytest
from rest_framework.test import APIClient

from apps.chat.models import PlanProposal, TaskOutcomeLog


def _auth_client(email: str) -> APIClient:
    client = APIClient()
    res = client.post(
        "/api/auth/register/",
        {"email": email, "password": "strongpassword123", "timezone": "Asia/Baku"},
        format="json",
    )
    assert res.status_code == 201
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.json()['tokens']['access']}")
    return client


@pytest.mark.django_db
def test_chat_bridge_builds_valid_payload_and_persists_plan_and_events():
    alice = _auth_client("chat@example.com")

    task = alice.post(
        "/api/tasks/",
        {"title": "Study Linear Algebra", "category": "Study", "est_minutes": 60},
        format="json",
    ).json()

    fake_ai_response = {
        "request_id": "req-123",
        "intents": ["schedule_change", "reflection"],
        "reply": "Got it! I logged your reflection and proposed a new study block.",
        "events": [
            {
                "task_id": task["id"],
                "task_ref": "Linear Algebra",
                "outcome": "missed",
                "date": "2026-12-08",
                "note": "Felt tired",
            }
        ],
        "plan": {
            "operations": [
                {
                    "op": "create",
                    "task_id": task["id"],
                    "title": "Study Linear Algebra",
                    "start": "2026-12-09T10:00:00+04:00",
                    "end": "2026-12-09T11:00:00+04:00",
                    "reason": "Fits inside your morning work hours.",
                }
            ]
        },
        "plan_error": None,
        "model_version": "mock-v0",
    }

    mock_http_resp = MagicMock()
    mock_http_resp.status_code = 200
    mock_http_resp.json.return_value = fake_ai_response

    with patch("apps.chat.ai_client.httpx.post", return_value=mock_http_resp) as mock_post:
        res = alice.post(
            "/api/chat/messages/",
            {
                "message": "I missed Linear Algebra today, please schedule it tomorrow",
                "week_start": "2026-12-07",
            },
            format="json",
        )

    assert res.status_code == 201
    data = res.json()
    assert data["user_message"]["role"] == "user"
    assert data["assistant_message"]["role"] == "assistant"
    assert data["assistant_message"]["plan_proposal"]["status"] == "pending"
    assert len(data["assistant_message"]["plan_proposal"]["operations"]) == 1
    assert len(data["assistant_message"]["detected_events"]) == 1

    # Verify strict payload keys sent to ai-service
    sent_payload = mock_post.call_args.kwargs["json"]
    assert set(sent_payload.keys()) == {
        "user_id",
        "message",
        "recent_turns",
        "now",
        "profile",
        "calendar",
        "tasks",
        "analyzer_summary",
        "last_plan",
    }
    # a current or past week is sent as the 7 days from today ("tomorrow" is always in the window)
    today_in_baku = datetime.now(ZoneInfo("Asia/Baku")).date()
    assert sent_payload["calendar"]["week_start"] == today_in_baku.isoformat()
    assert len(sent_payload["tasks"]) == 1

    # Verify DB persistence
    assert PlanProposal.objects.count() == 1
    assert TaskOutcomeLog.objects.count() == 1
    log_entry = TaskOutcomeLog.objects.first()
    assert log_entry is not None
    assert log_entry.category == "Study"
    assert log_entry.outcome == "missed"


    # GET returns full conversation history
    history = alice.get("/api/chat/messages/").json()
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[1]["role"] == "assistant"


@pytest.mark.django_db
def test_chat_returns_503_when_ai_service_unavailable():
    alice = _auth_client("offline@example.com")

    with patch(
        "apps.chat.ai_client.httpx.post",
        side_effect=httpx.ConnectError("Connection refused"),
    ):
        res = alice.post(
            "/api/chat/messages/",
            {"message": "Plan my week"},
            format="json",
        )

    assert res.status_code == 503
    # No partial messages saved when AI call fails
    assert alice.get("/api/chat/messages/").json() == []


@pytest.mark.django_db
def test_conversations_crud_isolation_and_memories_proxy():
    alice = _auth_client("conv-alice@example.com")
    bob = _auth_client("conv-bob@example.com")

    # Create two conversations
    c1 = alice.post("/api/chat/conversations/", {}, format="json").json()
    c2 = alice.post("/api/chat/conversations/", {"title": "Exam Prep"}, format="json").json()
    assert c1["title"] == "New conversation"
    assert c2["title"] == "Exam Prep"

    # Send a message to c1 -> auto-titles c1
    mock_http_resp = MagicMock()
    mock_http_resp.status_code = 200
    mock_http_resp.json.return_value = {
        "request_id": "req-1",
        "intents": ["chitchat"],
        "reply": "Hello!",
        "events": [],
        "plan": None,
        "plan_error": None,
        "model_version": "mock-v0",
    }

    with patch("apps.chat.ai_client.httpx.post", return_value=mock_http_resp):
        sent = alice.post(
            "/api/chat/messages/",
            {"message": "Plan my CSCI 3509 milestones", "conversation_id": c1["id"]},
            format="json",
        )
    assert sent.status_code == 201
    assert sent.json()["conversation"]["title"] == "Plan my CSCI 3509 milestones"

    # Messages are scoped per conversation
    assert len(alice.get(f"/api/chat/messages/?conversation_id={c1['id']}").json()) == 2
    assert len(alice.get(f"/api/chat/messages/?conversation_id={c2['id']}").json()) == 0

    # Rename c2
    renamed = alice.patch(
        f"/api/chat/conversations/{c2['id']}/",
        {"title": "Finals Week"},
        format="json",
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Finals Week"

    # Bob cannot access Alice's conversation
    assert bob.get(f"/api/chat/conversations/{c1['id']}/").status_code == 404

    # Delete c2
    assert alice.delete(f"/api/chat/conversations/{c2['id']}/").status_code == 204
    assert len(alice.get("/api/chat/conversations/").json()) == 1

    # Memories proxy: 404 from ai-service (Step 3) -> graceful available=False
    mock_404 = MagicMock()
    mock_404.status_code = 404
    with patch("apps.chat.ai_client.httpx.get", return_value=mock_404):
        mem_fallback = alice.get("/api/memories/")
    assert mem_fallback.status_code == 200
    assert mem_fallback.json()["available"] is False
    assert mem_fallback.json()["memories"] == []

    # Memories proxy: 200 from ai-service (Step 4) -> returns memories
    mock_200 = MagicMock()
    mock_200.status_code = 200
    mock_200.json.return_value = {
        "memories": [{"id": "m1", "content": "Focuses best in the morning", "type": "habit"}]
    }
    with patch("apps.chat.ai_client.httpx.get", return_value=mock_200):
        mem_ok = alice.get("/api/memories/")
    assert mem_ok.status_code == 200
    assert mem_ok.json()["available"] is True
    assert len(mem_ok.json()["memories"]) == 1

    # Delete memory proxy
    mock_del = MagicMock()
    mock_del.status_code = 204
    with patch("apps.chat.ai_client.httpx.delete", return_value=mock_del):
        del_res = alice.delete("/api/memories/m1/")
    assert del_res.status_code == 204


@pytest.mark.django_db
def test_ai_window_is_the_next_7_days_or_the_future_week_shown():
    from django.contrib.auth import get_user_model

    from apps.chat.ai_client import build_message_request

    user = get_user_model().objects.create_user(
        email="win@example.com", password="strongpassword123"
    )
    today = datetime.now(ZoneInfo("UTC")).date()  # profile default timezone
    monday = today - timedelta(days=today.weekday())

    # current week (or nothing): from today, so a Sunday's "tomorrow" is inside the window
    assert build_message_request(user, "x")["calendar"]["week_start"] == today.isoformat()
    assert (
        build_message_request(user, "x", week_start=monday)["calendar"]["week_start"]
        == today.isoformat()
    )
    # a future week the user is looking at is kept
    next_week = monday + timedelta(days=7)
    assert (
        build_message_request(user, "x", week_start=next_week)["calendar"]["week_start"]
        == next_week.isoformat()
    )

@pytest.mark.django_db
def test_a_reported_done_task_is_closed():
    # live: "I finished physics" was logged, but the task stayed open
    bob = _auth_client("done@example.com")
    task = bob.post(
        "/api/tasks/", {"title": "Physics homework", "est_minutes": 90}, format="json"
    ).json()
    reply = {
        "request_id": "req-1",
        "intents": ["reflection"],
        "reply": "Nice work!",
        "events": [
            {"task_id": task["id"], "task_ref": "physics", "outcome": "done", "date": "2026-12-08"}
        ],
        "plan": None,
        "plan_error": None,
        "model_version": "mock-v0",
    }
    response = MagicMock(status_code=200)
    response.json.return_value = reply
    with patch("apps.chat.ai_client.httpx.post", return_value=response):
        res = bob.post(
            "/api/chat/messages/", {"message": "I finished physics today"}, format="json"
        )
    assert res.status_code == 201
    assert bob.get(f"/api/tasks/{task['id']}/").json()["status"] == "done"
