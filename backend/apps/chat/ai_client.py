"""HTTP bridge between Django backend and Tempo AI Service."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import httpx
from django.conf import settings
from django.db.models import Q

from apps.accounts.models import UserProfile
from apps.chat.analyzer import get_ai_analyzer_summary
from apps.chat.models import ChatMessage, Conversation, PlanProposal
from apps.planner.models import CalendarEvent, Task
from apps.planner.views import expand_events_for_week


class AIServiceError(Exception):
    """Raised when ai-service is unreachable, times out, or returns an error."""

    def __init__(self, message: str, status_code: int = 503):
        super().__init__(message)
        self.status_code = status_code


def _user_zone(profile: UserProfile) -> ZoneInfo:
    try:
        return ZoneInfo(profile.timezone)
    except Exception:
        return ZoneInfo("UTC")


def _monday_of_week(d: date) -> date:
    return d - timedelta(days=d.weekday())


def build_message_request(
    user,
    message: str,
    week_start: date | None = None,
    conversation: Conversation | None = None,
) -> dict:
    """Assemble a strict MessageRequest matching ai-service/app/schemas.py."""
    profile, _ = UserProfile.objects.get_or_create(user=user)
    tz = _user_zone(profile)
    now = datetime.now(tz)
    target_week_start = week_start or _monday_of_week(now.date())
    # The AI plans inside the 7 days from week_start. For the current (or a past) week, start
    # today instead of Monday: otherwise on a Sunday "tomorrow" lies outside the window and the
    # AI ignores the named day. A future week the user is looking at is kept as it is.
    if target_week_start <= now.date():
        target_week_start = now.date()

    # Recent chat history scoped to the active conversation (up to last 10 turns, oldest first)
    msg_qs = ChatMessage.objects.filter(user=user)
    if conversation is not None:
        msg_qs = msg_qs.filter(conversation=conversation)
    recent_qs = list(msg_qs.order_by("-created_at")[:10])
    recent_qs.reverse()
    recent_turns = [{"role": m.role, "text": m.text} for m in recent_qs]

    # Concrete calendar events for the target week (including weekly recurring expansion)
    window_start = datetime.combine(target_week_start, time.min, tzinfo=tz)
    window_end = window_start + timedelta(days=7)
    candidates = list(
        CalendarEvent.objects.filter(user=user).filter(
            Q(
                recurrence=CalendarEvent.Recurrence.NONE,
                end__gt=window_start,
                start__lt=window_end,
            )
            | Q(recurrence=CalendarEvent.Recurrence.WEEKLY, start__lt=window_end)
        )
    )
    expanded_events = expand_events_for_week(candidates, target_week_start, tz)
    calendar_events = [
        {
            "id": str(ev.id),
            "task_id": str(ev.task_id) if ev.task_id else None,
            "title": ev.title,
            "start": ev.start.astimezone(tz).isoformat(),
            "end": ev.end.astimezone(tz).isoformat(),
            "is_fixed": ev.is_fixed,
        }
        for ev in expanded_events
    ]

    # User tasks
    tasks = [
        {
            "id": str(t.id),
            "title": t.title,
            "category": t.category,
            "priority": t.priority,
            "deadline": t.deadline.astimezone(tz).isoformat() if t.deadline else None,
            "est_minutes": t.est_minutes,
            "status": t.status,
        }
        for t in Task.objects.filter(user=user)
    ]

    # Latest plan proposal (if any) so follow-up "why" / feedback questions have context
    latest_plan = PlanProposal.objects.filter(user=user).order_by("-created_at").first()
    last_plan = (
        {
            "plan_id": str(latest_plan.id),
            "operations": latest_plan.operations,
        }
        if latest_plan
        else None
    )

    return {
        "user_id": str(user.id),
        "message": message,
        "recent_turns": recent_turns,
        "now": now.isoformat(),
        "profile": {
            "timezone": profile.timezone,
            "language": profile.language,
            "work_hours": {
                "start": profile.work_hours_start.strftime("%H:%M"),
                "end": profile.work_hours_end.strftime("%H:%M"),
            },
            "break_minutes": profile.break_minutes,
            "goals": profile.goals or [],
        },
        "calendar": {
            "week_start": target_week_start.isoformat(),
            "events": calendar_events,
        },
        "tasks": tasks,
        "analyzer_summary": get_ai_analyzer_summary(user),
        "last_plan": last_plan,
    }


def send_to_ai(payload: dict, request_id: str) -> dict:
    """POST MessageRequest to ai-service and return parsed MessageResponse JSON."""
    url = f"{settings.AI_SERVICE_URL}/v1/messages"
    headers = {
        "X-Internal-Token": settings.AI_INTERNAL_TOKEN,
        "X-Request-ID": request_id,
    }
    try:
        response = httpx.post(
            url,
            json=payload,
            headers=headers,
            timeout=settings.AI_SERVICE_TIMEOUT_SECONDS,
        )
    except httpx.TimeoutException as exc:
        raise AIServiceError("AI service timed out. Please try again.", status_code=503) from exc
    except httpx.HTTPError as exc:
        raise AIServiceError("AI service is currently unavailable.", status_code=503) from exc

    if response.status_code == 503:
        raise AIServiceError("AI service is temporarily unavailable.", status_code=503)
    if response.status_code >= 400:
        raise AIServiceError(
            f"AI service returned an error ({response.status_code}).",
            status_code=502,
        )

    return response.json()


def fetch_user_memories(user_id: str, request_id: str) -> dict:
    """Proxy GET /v1/users/{id}/memories from ai-service (graceful fallback until M4)."""
    url = f"{settings.AI_SERVICE_URL}/v1/users/{user_id}/memories"
    headers = {
        "X-Internal-Token": settings.AI_INTERNAL_TOKEN,
        "X-Request-ID": request_id,
    }
    try:
        response = httpx.get(url, headers=headers, timeout=5.0)
    except httpx.HTTPError:
        return {
            "available": False,
            "memories": [],
            "detail": "AI service is currently unavailable.",
        }

    if response.status_code in (404, 405, 501):
        return {
            "available": False,
            "memories": [],
            "detail": "AI Memory Manager is not enabled yet on the AI service.",
        }
    if response.status_code >= 400:
        return {
            "available": False,
            "memories": [],
            "detail": f"Could not load memories (status {response.status_code}).",
        }

    data = response.json()
    items = data if isinstance(data, list) else data.get("memories", [])
    return {"available": True, "memories": items, "detail": None}


def delete_user_memory(user_id: str, memory_id: str, request_id: str) -> None:
    """Proxy DELETE /v1/users/{id}/memories/{memory_id} to ai-service."""
    url = f"{settings.AI_SERVICE_URL}/v1/users/{user_id}/memories/{memory_id}"
    headers = {
        "X-Internal-Token": settings.AI_INTERNAL_TOKEN,
        "X-Request-ID": request_id,
    }
    try:
        response = httpx.delete(url, headers=headers, timeout=5.0)
    except httpx.HTTPError as exc:
        raise AIServiceError("AI service is currently unavailable.", status_code=503) from exc

    if response.status_code >= 400:
        raise AIServiceError(
            f"Could not delete memory (status {response.status_code}).",
            status_code=response.status_code,
        )
